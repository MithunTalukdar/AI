"""Personal owner authentication and preferences service."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from app.core.security import create_access_token, hash_secret, verify_secret
from app.db.mongo import MongoDatabaseManager
from app.schemas.auth import (
    LoginRequest,
    SetupOwnerRequest,
    TokenResponse,
    UpdatePreferencesRequest,
    UserPreferences,
    UserProfile,
)


class AuthService:
    """Handles single-owner setup, password/PIN authentication, JWT issuance, and preferences."""

    def __init__(self, db: MongoDatabaseManager, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._initialized_cache: bool | None = None
        self._profile_cache: dict[str, UserProfile] = {}

    async def is_initialized(self) -> bool:
        """Return True once the personal owner account exists."""
        if self._initialized_cache is True:
            return True
        count = await self._db.users.count_documents({}, limit=1)
        if count > 0:
            self._initialized_cache = True
            return True
        return False

    async def setup_owner(self, payload: SetupOwnerRequest) -> TokenResponse:
        """Initialize the personal owner account on first run; locks permanently afterward."""
        if await self.is_initialized():
            raise ConflictError(
                "Owner account is already initialized. Sign in with your password or PIN."
            )

        now = datetime.now(UTC)
        user_id = f"usr_{uuid4().hex[:14]}"
        default_prefs = UserPreferences(tts_provider=self._settings.default_tts_provider)
        doc = {
            "user_id": user_id,
            "username": payload.username,
            "password_hash": hash_secret(payload.password),
            "pin_hash": hash_secret(payload.pin) if payload.pin else None,
            "preferences": default_prefs.model_dump(),
            "created_at": now,
            "updated_at": now,
        }
        await self._db.users.insert_one(doc)
        self._initialized_cache = True
        return self._issue_token_response(doc)

    async def login(self, payload: LoginRequest) -> TokenResponse:
        """Verify owner credentials via master password or quick numeric PIN."""
        doc = await self._db.users.find_one({"username": payload.username})
        if doc is None:
            raise AuthenticationError("Invalid credentials.")

        verified = False
        if payload.password:
            verified = verify_secret(payload.password, doc.get("password_hash", ""))
        elif payload.pin:
            pin_hash = doc.get("pin_hash")
            if not pin_hash:
                raise AuthenticationError("Quick PIN is not configured for this account.")
            verified = verify_secret(payload.pin, pin_hash)

        if not verified:
            raise AuthenticationError("Invalid credentials.")

        self._initialized_cache = True
        return self._issue_token_response(doc)

    async def get_profile(self, *, user_id: str) -> UserProfile:
        """Load public profile for an authenticated user_id."""
        cached = self._profile_cache.get(user_id)
        if cached is not None:
            return cached
        doc = await self._db.users.find_one({"user_id": user_id})
        if doc is None:
            raise NotFoundError("User account not found.")
        profile = self._to_profile(doc)
        self._profile_cache[user_id] = profile
        return profile

    async def update_preferences(
        self,
        *,
        user_id: str,
        payload: UpdatePreferencesRequest,
    ) -> UserProfile:
        """Update voice preferences or quick PIN cleanly."""
        doc = await self._db.users.find_one({"user_id": user_id})
        if doc is None:
            raise NotFoundError("User account not found.")

        prefs = UserPreferences.model_validate(doc.get("preferences") or {})
        if payload.tts_provider is not None:
            prefs.tts_provider = payload.tts_provider
        if payload.language is not None:
            prefs.language = payload.language
        if payload.auto_speak is not None:
            prefs.auto_speak = payload.auto_speak
        if payload.voice_input_mode is not None:
            prefs.voice_input_mode = payload.voice_input_mode

        updates: dict[str, Any] = {
            "preferences": prefs.model_dump(),
            "updated_at": datetime.now(UTC),
        }
        if payload.new_pin is not None:
            updates["pin_hash"] = hash_secret(payload.new_pin)

        await self._db.users.update_one({"user_id": user_id}, {"$set": updates})
        updated_doc = await self._db.users.find_one({"user_id": user_id})
        assert updated_doc is not None
        profile = self._to_profile(updated_doc)
        self._profile_cache[user_id] = profile
        return profile

    def _issue_token_response(self, doc: dict[str, Any]) -> TokenResponse:
        profile = self._to_profile(doc)
        self._profile_cache[profile.user_id] = profile
        token, expires_at = create_access_token(
            subject=profile.user_id,
            username=profile.username,
            settings=self._settings,
        )
        return TokenResponse(
            access_token=token,
            expires_at=expires_at,
            user=profile,
        )

    @staticmethod
    def _to_profile(doc: dict[str, Any]) -> UserProfile:
        prefs = UserPreferences.model_validate(doc.get("preferences") or {})
        return UserProfile(
            user_id=doc["user_id"],
            username=doc["username"],
            has_pin=bool(doc.get("pin_hash")),
            preferences=prefs,
            created_at=doc["created_at"],
        )
