"""Application configuration powered by Pydantic Settings v2."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.exceptions import ConfigurationError


class Settings(BaseSettings):
    """Typed runtime configuration loaded from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Core application
    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "Jarvis Master App API"
    app_host: str = "0.0.0.0"
    app_port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: str = "http://localhost:3001,http://127.0.0.1:3001,http://localhost:3000,http://127.0.0.1:3000"

    # Security & JWT
    jwt_secret: SecretStr | None = None
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=1440, ge=5, le=43200)

    # Google Gemini (google-genai SDK)
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-4-hydrogen"
    gemini_fallback_models: str = "gemini-3.5-flash-lite,gemini-3.5-flash,gemini-3.6-flash"
    gemini_thinking_level: Literal["minimal", "low", "medium", "high"] = "low"
    gemini_voice_thinking_level: Literal["minimal", "low", "medium", "high"] = "low"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = Field(default=768, ge=128, le=3072)
    max_tool_iterations: int = Field(default=8, ge=1, le=20)
    short_term_history_limit: int = Field(default=24, ge=4, le=100)

    # Fast Reasoning & Whisper STT (Groq LPU) + LlamaCloud
    groq_api_key: SecretStr | None = None
    groq_models: str = "qwen/qwen3.8-27b,openai/gpt-oss-120b,openai/gpt-oss-20b"
    groq_stt_model: str = "whisper-large-v3-turbo"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    llama_cloud_api_key: SecretStr | None = None
    llama_cloud_base_url: str = "https://api.cloud.llamaindex.ai/api/v1"

    # MongoDB Atlas
    mongodb_uri: SecretStr | None = None
    mongodb_db_name: str = "jarvis_master"
    atlas_vector_index_name: str = "jarvis_memories_vector_index"

    # Hybrid Voice Engine
    elevenlabs_api_key: SecretStr | None = None
    elevenlabs_voice_id: str = "JBFqnCBsd6RMkjVDRZzb"
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    default_tts_provider: Literal["auto", "elevenlabs", "edge_tts"] = "auto"
    edge_tts_voice_en: str = "en-GB-RyanNeural"
    edge_tts_voice_bn: str = "bn-IN-BashkarNeural"
    voice_max_upload_bytes: int = Field(default=15 * 1024 * 1024, ge=1024, le=20 * 1024 * 1024)

    # Phase 2 Windows Bridge
    bridge_command_timeout_seconds: float = Field(default=45.0, ge=5.0, le=600.0)
    bridge_antigravity_timeout_seconds: float = Field(default=300.0, ge=30.0, le=1800.0)
    bridge_max_review_rounds: int = Field(default=2, ge=1, le=2)
    powershell_auto_approve_readonly: bool = True
    bridge_secret: SecretStr | None = None

    # Google OAuth 2.0 (Gmail & Calendar)
    google_oauth_credentials_path: str | None = "credentials/google_client_secret.json"
    google_client_id: SecretStr | None = None
    google_client_secret: SecretStr | None = None
    google_project_id: str | None = None
    google_oauth_redirect_uri: str = "http://localhost:8000/api/v1/google/auth/callback"
    google_frontend_return_url: str = "http://localhost:3001"

    @field_validator("gemini_model", "embedding_model", "mongodb_db_name", mode="before")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = str(value).strip()
        if not cleaned:
            raise ValueError("Configuration value must not be empty.")
        return cleaned

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def gemini_candidate_models(self) -> list[str]:
        """Return primary Gemini model followed by deduplicated fallback models."""
        candidates = [self.gemini_model]
        for raw in self.gemini_fallback_models.split(","):
            name = raw.strip()
            if name and name not in candidates:
                candidates.append(name)
        return candidates

    def require_jwt_secret(self) -> str:
        """Return validated JWT secret or raise ConfigurationError."""
        raw = self.jwt_secret.get_secret_value().strip() if self.jwt_secret else ""
        if len(raw) < 32:
            raise ConfigurationError(
                "JWT_SECRET must be configured with at least 32 characters in .env."
            )
        return raw

    def require_gemini_api_key(self) -> str:
        """Return configured Gemini API key or raise ConfigurationError."""
        raw = self.gemini_api_key.get_secret_value().strip() if self.gemini_api_key else ""
        if not raw or raw == "your-gemini-api-key-here":
            raise ConfigurationError("GEMINI_API_KEY is missing or unconfigured in .env.")
        return raw

    def require_mongodb_uri(self) -> str:
        """Return configured MongoDB connection URI or raise ConfigurationError."""
        raw = self.mongodb_uri.get_secret_value().strip() if self.mongodb_uri else ""
        if not raw:
            raise ConfigurationError("MONGODB_URI is missing or unconfigured in .env.")
        return raw

    @property
    def groq_candidate_models(self) -> list[str]:
        """Return deduplicated ordered Groq chat/tool models."""
        return [m.strip() for m in self.groq_models.split(",") if m.strip()]

    def get_groq_api_key(self) -> str | None:
        """Return Groq API key if configured, else None."""
        if not self.groq_api_key:
            return None
        raw = self.groq_api_key.get_secret_value().strip()
        return raw or None

    def get_llama_cloud_api_key(self) -> str | None:
        """Return LlamaCloud API key if configured, else None."""
        if not self.llama_cloud_api_key:
            return None
        raw = self.llama_cloud_api_key.get_secret_value().strip()
        return raw or None

    def get_elevenlabs_api_key(self) -> str | None:
        """Return ElevenLabs API key if configured, else None."""
        if not self.elevenlabs_api_key:
            return None
        raw = self.elevenlabs_api_key.get_secret_value().strip()
        return raw or None

    def get_bridge_secret(self) -> str | None:
        """Return optional shared Windows Bridge secret if configured."""
        if not self.bridge_secret:
            return None
        val = (
            self.bridge_secret.get_secret_value()
            if isinstance(self.bridge_secret, SecretStr)
            else str(self.bridge_secret)
        )
        raw = val.strip()
        return raw or None

    def get_google_oauth_client(self) -> dict[str, Any] | None:
        """Load Google OAuth Desktop/Web client credentials from JSON file or env."""
        payload: dict[str, Any] = {}
        raw_path = (self.google_oauth_credentials_path or "").strip()
        if raw_path:
            candidate = Path(raw_path)
            if not candidate.is_absolute():
                backend_root = Path(__file__).resolve().parents[2]
                candidate = (
                    candidate if candidate.exists() else (backend_root / candidate)
                )
            if candidate.exists() and candidate.is_file():
                try:
                    raw_json = json.loads(candidate.read_text(encoding="utf-8"))
                    if isinstance(raw_json, dict):
                        section = raw_json.get("installed") or raw_json.get("web") or raw_json
                        if isinstance(section, dict):
                            payload = dict(section)
                except (OSError, ValueError):
                    payload = {}

        env_id = (
            self.google_client_id.get_secret_value().strip()
            if self.google_client_id
            else ""
        )
        env_secret = (
            self.google_client_secret.get_secret_value().strip()
            if self.google_client_secret
            else ""
        )

        client_id = env_id or str(payload.get("client_id") or "").strip()
        client_secret = env_secret or str(payload.get("client_secret") or "").strip()
        if not client_id or not client_secret:
            return None

        return {
            "client_id": client_id,
            "client_secret": client_secret,
            "project_id": (
                (self.google_project_id or "").strip()
                or str(payload.get("project_id") or "").strip()
            ),
            "auth_uri": str(
                payload.get("auth_uri") or "https://accounts.google.com/o/oauth2/auth"
            ),
            "token_uri": str(
                payload.get("token_uri") or "https://oauth2.googleapis.com/token"
            ),
            "redirect_uri": self.google_oauth_redirect_uri.strip(),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
