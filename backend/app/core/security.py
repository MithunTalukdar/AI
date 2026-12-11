"""Password/PIN hashing (Argon2id), JWT tokens, and device secret hashing."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import Settings
from app.core.exceptions import AuthenticationError

_password_hasher = PasswordHash((Argon2Hasher(),))


def hash_secret(plain_secret: str) -> str:
    """Hash a password or PIN with Argon2id."""
    return _password_hasher.hash(plain_secret)


def verify_secret(plain_secret: str, secret_hash: str) -> bool:
    """Verify a password or PIN against an Argon2id hash."""
    if not plain_secret or not secret_hash:
        return False
    try:
        return _password_hasher.verify(plain_secret, secret_hash)
    except Exception:
        return False


def generate_prefixed_token(prefix: str = "jrv_dev_") -> tuple[str, str]:
    """Generate a high-entropy token with prefix and its SHA-256 digest."""
    raw_token = f"{prefix}{secrets.token_urlsafe(32)}"
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    return raw_token, token_hash


def generate_device_token() -> tuple[str, str]:
    """Generate a high-entropy device token and its SHA-256 digest."""
    return generate_prefixed_token("jrv_dev_")


def generate_bridge_token() -> tuple[str, str]:
    """Generate a high-entropy Windows Bridge token and its SHA-256 digest."""
    return generate_prefixed_token("jrv_brg_")


def hash_device_token(raw_token: str) -> str:
    """Hash an incoming device token for constant-time comparison."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_device_token(raw_token: str, expected_hash: str) -> bool:
    """Constant-time check for a device token against its stored SHA-256 digest."""
    candidate_hash = hash_device_token(raw_token)
    return secrets.compare_digest(candidate_hash, expected_hash)


def create_access_token(
    *,
    subject: str,
    username: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, datetime]:
    """Create a signed JWT access token for the authenticated user."""
    now = datetime.now(UTC)
    expire_at = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )
    payload: dict[str, Any] = {
        "sub": subject,
        "username": username,
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
        "type": "access",
    }
    token = jwt.encode(
        payload,
        settings.require_jwt_secret(),
        algorithm=settings.jwt_algorithm,
    )
    return token, expire_at


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.require_jwt_secret(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "type"]},
        )
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise AuthenticationError("Invalid token payload.")
    return payload
