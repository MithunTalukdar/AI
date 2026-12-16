"""Authentication and user preferences schemas."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TTSProvider = Literal["auto", "elevenlabs", "edge_tts"]
VoiceLanguage = Literal["auto", "en", "bn"]
VoiceInputMode = Literal["gemini_direct", "web_speech"]


class UserPreferences(BaseModel):
    """Per-user Jarvis UI & voice preferences."""

    model_config = ConfigDict(extra="forbid")

    tts_provider: TTSProvider = "auto"
    language: VoiceLanguage = "auto"
    auto_speak: bool = True
    voice_input_mode: VoiceInputMode = "gemini_direct"


class AuthStatusResponse(BaseModel):
    """Indicates whether the personal owner account has been initialized."""

    initialized: bool


class SetupOwnerRequest(BaseModel):
    """Initial first-run owner account setup request."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=8, max_length=128)
    pin: str | None = Field(default=None, min_length=4, max_length=8)

    @field_validator("username")
    @classmethod
    def _validate_username(cls, value: str) -> str:
        cleaned = " ".join(value.strip().lower().split())
        if not re.fullmatch(r"[a-z0-9 _-]{3,40}", cleaned):
            raise ValueError(
                "Username must be 3-40 characters using letters, digits, spaces, '_' or '-'."
            )
        return cleaned

    @field_validator("pin")
    @classmethod
    def _validate_pin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned.isdigit():
            raise ValueError("PIN must contain digits only (4-8 digits).")
        return cleaned


class LoginRequest(BaseModel):
    """Login request supporting either password or quick PIN."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=3, max_length=40)
    password: str | None = Field(default=None, min_length=1, max_length=128)
    pin: str | None = Field(default=None, min_length=4, max_length=8)

    @field_validator("username")
    @classmethod
    def _normalize_username(cls, value: str) -> str:
        return " ".join(value.strip().lower().split())

    @field_validator("pin")
    @classmethod
    def _validate_pin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned.isdigit():
            raise ValueError("PIN must contain digits only.")
        return cleaned

    @model_validator(mode="after")
    def _require_secret(self) -> "LoginRequest":
        if not self.password and not self.pin:
            raise ValueError("Provide either 'password' or 'pin'.")
        return self


class UpdatePreferencesRequest(BaseModel):
    """Update user voice preferences or quick PIN."""

    model_config = ConfigDict(extra="forbid")

    tts_provider: TTSProvider | None = None
    language: VoiceLanguage | None = None
    auto_speak: bool | None = None
    voice_input_mode: VoiceInputMode | None = None
    new_pin: str | None = Field(default=None, min_length=4, max_length=8)

    @field_validator("new_pin")
    @classmethod
    def _validate_new_pin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned.isdigit():
            raise ValueError("PIN must contain digits only.")
        return cleaned


class UserProfile(BaseModel):
    """Public profile returned to authenticated frontend clients."""

    user_id: str
    username: str
    has_pin: bool
    preferences: UserPreferences
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserProfile
