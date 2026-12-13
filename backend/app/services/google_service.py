"""Google OAuth 2.0 authentication, token refresh, and Workspace APIs."""

import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt import InvalidTokenError

from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    ConfigurationError,
    ExternalServiceError,
)
from app.db.mongo import MongoDatabaseManager
from app.schemas.google import GoogleAuthUrlResponse, GoogleStatusResponse

GOOGLE_PROVIDER = "google"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GMAIL_MESSAGES_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
CALENDAR_EVENTS_URL = (
    "https://www.googleapis.com/calendar/v3/calendars/primary/events"
)
DEFAULT_GOOGLE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
]


def _normalize_utc(value: Any) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _parse_scopes(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    if isinstance(raw, str):
        return [item.strip() for item in raw.split() if item.strip()]
    return []


class GoogleWorkspaceService:
    """Manages Google OAuth 2.0 offline refresh tokens and read-only Workspace calls."""

    def __init__(
        self,
        db_manager: MongoDatabaseManager,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._db = db_manager
        self._settings = settings
        self._http_client = http_client

    def _require_client(self) -> dict[str, Any]:
        client = self._settings.get_google_oauth_client()
        if client is None:
            raise ConfigurationError(
                "Google OAuth client JSON or client ID/secret is not configured."
            )
        return client

    async def _request(
        self,
        method: str,
        url: str,
        *,
        data: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        if self._http_client is not None:
            return await self._http_client.request(
                method, url, data=data, params=params, headers=headers
            )
        async with httpx.AsyncClient(timeout=20.0) as client:
            return await client.request(
                method, url, data=data, params=params, headers=headers
            )

    def is_configured(self) -> bool:
        """Return True when Google OAuth client credentials are available."""
        return self._settings.get_google_oauth_client() is not None

    def create_auth_url(self, *, user_id: str) -> GoogleAuthUrlResponse:
        """Create a signed offline Google OAuth consent URL with refresh_token support."""
        client = self._require_client()
        secret = self._settings.require_jwt_secret()
        now = datetime.now(UTC)
        state = jwt.encode(
            {
                "sub": user_id,
                "purpose": "google_oauth",
                "nonce": secrets.token_urlsafe(12),
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(minutes=10)).timestamp()),
            },
            secret,
            algorithm=self._settings.jwt_algorithm,
        )
        query = urlencode(
            {
                "client_id": client["client_id"],
                "redirect_uri": client["redirect_uri"],
                "response_type": "code",
                "scope": " ".join(DEFAULT_GOOGLE_SCOPES),
                "access_type": "offline",
                "include_granted_scopes": "true",
                "prompt": "consent",
                "state": state,
            }
        )
        return GoogleAuthUrlResponse(
            auth_url=f"{client['auth_uri']}?{query}",
            redirect_uri=client["redirect_uri"],
        )

    def verify_state(self, state: str) -> str:
        """Validate signed Google OAuth state token and return user_id."""
        secret = self._settings.require_jwt_secret()
        try:
            payload = jwt.decode(
                state,
                secret,
                algorithms=[self._settings.jwt_algorithm],
            )
        except InvalidTokenError as exc:
            raise AuthenticationError(
                "Invalid or expired Google verification state. Please try again."
            ) from exc
        if payload.get("purpose") != "google_oauth" or not payload.get("sub"):
            raise AuthenticationError("Invalid Google verification state payload.")
        return str(payload["sub"])

    async def handle_callback(self, *, code: str, state: str) -> GoogleStatusResponse:
        """Exchange authorization code for tokens and persist offline credentials."""
        user_id = self.verify_state(state)
        client = self._require_client()

        resp = await self._request(
            "POST",
            client["token_uri"],
            data={
                "code": code,
                "client_id": client["client_id"],
                "client_secret": client["client_secret"],
                "redirect_uri": client["redirect_uri"],
                "grant_type": "authorization_code",
            },
        )
        if resp.status_code >= 400:
            raise ExternalServiceError(
                f"Google token exchange failed ({resp.status_code}): {resp.text[:300]}"
            )
        token_data = resp.json()
        if "error" in token_data or not token_data.get("access_token"):
            msg = (
                token_data.get("error_description")
                or token_data.get("error")
                or "No access token"
            )
            raise ExternalServiceError(f"Google OAuth exchange failed: {msg}")

        access_token = str(token_data["access_token"])
        expires_in = int(token_data.get("expires_in", 3600))
        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=expires_in)

        existing = await self._db.oauth_tokens.find_one(
            {"user_id": user_id, "provider": GOOGLE_PROVIDER}
        )
        refresh_token = (
            token_data.get("refresh_token")
            or (existing or {}).get("refresh_token")
        )
        scopes = _parse_scopes(token_data.get("scope")) or DEFAULT_GOOGLE_SCOPES

        email = (existing or {}).get("email")
        name = (existing or {}).get("name")
        try:
            profile_resp = await self._request(
                "GET",
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if profile_resp.status_code == 200:
                profile = profile_resp.json()
                email = profile.get("email") or email
                name = profile.get("name") or name
        except httpx.HTTPError:
            pass

        await self._db.oauth_tokens.update_one(
            {"user_id": user_id, "provider": GOOGLE_PROVIDER},
            {
                "$set": {
                    "user_id": user_id,
                    "provider": GOOGLE_PROVIDER,
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "expires_at": expires_at,
                    "scopes": scopes,
                    "email": email,
                    "name": name,
                    "project_id": client.get("project_id") or None,
                    "updated_at": now,
                }
            },
            upsert=True,
        )
        return await self.get_status(user_id=user_id)

    async def get_status(self, *, user_id: str) -> GoogleStatusResponse:
        """Return whether Google OAuth is configured and connected for the owner."""
        client = self._settings.get_google_oauth_client()
        doc = await self._db.oauth_tokens.find_one(
            {"user_id": user_id, "provider": GOOGLE_PROVIDER}
        )
        has_token = bool(doc and (doc.get("refresh_token") or doc.get("access_token")))
        return GoogleStatusResponse(
            configured=client is not None,
            connected=has_token,
            email=doc.get("email") if doc else None,
            name=doc.get("name") if doc else None,
            project_id=(
                (doc.get("project_id") if doc else None)
                or (client.get("project_id") if client else None)
                or None
            ),
            scopes=_parse_scopes(doc.get("scopes")) if doc else [],
            expires_at=_normalize_utc(doc.get("expires_at")) if doc else None,
            has_refresh_token=bool(doc and doc.get("refresh_token")),
        )

    async def disconnect(self, *, user_id: str) -> GoogleStatusResponse:
        """Remove persisted Google OAuth credentials for the user."""
        await self._db.oauth_tokens.delete_one(
            {"user_id": user_id, "provider": GOOGLE_PROVIDER}
        )
        return await self.get_status(user_id=user_id)

    async def get_valid_access_token(self, *, user_id: str) -> str:
        """Return a fresh Google access token, silently refreshing via refresh_token."""
        doc = await self._db.oauth_tokens.find_one(
            {"user_id": user_id, "provider": GOOGLE_PROVIDER}
        )
        if not doc:
            raise AuthenticationError(
                "Google account is not connected yet. Open Settings and verify Google first."
            )

        now = datetime.now(UTC)
        access_token = str(doc.get("access_token") or "")
        expires_at = _normalize_utc(doc.get("expires_at"))
        if access_token and expires_at and expires_at > (now + timedelta(seconds=90)):
            return access_token

        refresh_token = str(doc.get("refresh_token") or "")
        if not refresh_token:
            raise AuthenticationError(
                "Google session expired without a refresh token. Please verify Google again."
            )

        client = self._require_client()
        resp = await self._request(
            "POST",
            client["token_uri"],
            data={
                "client_id": client["client_id"],
                "client_secret": client["client_secret"],
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code >= 400:
            raise ExternalServiceError(
                f"Failed to refresh Google access token ({resp.status_code}): {resp.text[:250]}"
            )
        refreshed = resp.json()
        new_access_token = str(refreshed.get("access_token") or "")
        if not new_access_token:
            raise ExternalServiceError("Google refresh response did not return an access_token.")

        new_expires_at = now + timedelta(seconds=int(refreshed.get("expires_in", 3600)))
        new_refresh = str(refreshed.get("refresh_token") or refresh_token)
        await self._db.oauth_tokens.update_one(
            {"user_id": user_id, "provider": GOOGLE_PROVIDER},
            {
                "$set": {
                    "access_token": new_access_token,
                    "refresh_token": new_refresh,
                    "expires_at": new_expires_at,
                    "updated_at": now,
                }
            },
            upsert=True,
        )
        return new_access_token

    async def list_unread_emails(
        self,
        *,
        user_id: str,
        max_results: int = 5,
        query: str = "is:unread",
    ) -> dict[str, Any]:
        """Fetch recent matching Gmail messages with subject, sender, date, and snippet."""
        clamped = max(1, min(int(max_results), 15))
        token = await self.get_valid_access_token(user_id=user_id)
        headers = {"Authorization": f"Bearer {token}"}

        list_resp = await self._request(
            "GET",
            GMAIL_MESSAGES_URL,
            params={"q": query, "maxResults": clamped},
            headers=headers,
        )
        if list_resp.status_code >= 400:
            raise ExternalServiceError(
                f"Gmail API error ({list_resp.status_code}): {list_resp.text[:250]}"
            )
        raw_messages = list_resp.json().get("messages") or []
        message_ids = [
            str(m["id"]) for m in raw_messages[:clamped] if isinstance(m, dict) and m.get("id")
        ]
        if not message_ids:
            return {"count": 0, "query": query, "emails": []}

        async def _fetch_meta(msg_id: str) -> dict[str, Any] | None:
            detail_resp = await self._request(
                "GET",
                f"{GMAIL_MESSAGES_URL}/{msg_id}",
                params=[
                    ("format", "metadata"),
                    ("metadataHeaders", "From"),
                    ("metadataHeaders", "Subject"),
                    ("metadataHeaders", "Date"),
                ],
                headers=headers,
            )
            if detail_resp.status_code >= 400:
                return None
            payload = detail_resp.json()
            hdr_list = (payload.get("payload") or {}).get("headers") or []
            hdr_map = {
                str(h.get("name", "")).lower(): str(h.get("value", ""))
                for h in hdr_list
                if isinstance(h, dict)
            }
            return {
                "id": msg_id,
                "subject": hdr_map.get("subject", "(No Subject)"),
                "from": hdr_map.get("from", "Unknown sender"),
                "date": hdr_map.get("date", ""),
                "snippet": str(payload.get("snippet") or ""),
            }

        fetched = await asyncio.gather(*(_fetch_meta(mid) for mid in message_ids))
        emails = [item for item in fetched if item is not None]
        return {"count": len(emails), "query": query, "emails": emails}

    async def list_upcoming_events(
        self,
        *,
        user_id: str,
        max_results: int = 5,
    ) -> dict[str, Any]:
        """Fetch upcoming events from the user's primary Google Calendar."""
        clamped = max(1, min(int(max_results), 15))
        token = await self.get_valid_access_token(user_id=user_id)
        resp = await self._request(
            "GET",
            CALENDAR_EVENTS_URL,
            params={
                "timeMin": datetime.now(UTC).isoformat(),
                "maxResults": clamped,
                "singleEvents": "true",
                "orderBy": "startTime",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        if resp.status_code >= 400:
            raise ExternalServiceError(
                f"Calendar API error ({resp.status_code}): {resp.text[:250]}"
            )
        items = resp.json().get("items") or []
        events: list[dict[str, Any]] = []
        for item in items[:clamped]:
            if not isinstance(item, dict):
                continue
            start = item.get("start") or {}
            end = item.get("end") or {}
            events.append(
                {
                    "id": str(item.get("id") or ""),
                    "summary": str(item.get("summary") or "(Untitled event)"),
                    "start": start.get("dateTime") or start.get("date") or "",
                    "end": end.get("dateTime") or end.get("date") or "",
                    "location": str(item.get("location") or ""),
                    "hangout_link": str(item.get("hangoutLink") or ""),
                }
            )
        return {"count": len(events), "events": events}
