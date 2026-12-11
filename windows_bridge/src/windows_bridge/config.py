"""Configuration settings for the Windows 11 Bridge."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class BridgeSettings(BaseSettings):
    """Typed Windows Bridge runtime configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    jarvis_backend_ws_url: str = "ws://localhost:8000/api/v1/bridge/ws"
    bridge_id: str = Field(default="", min_length=0)
    bridge_auth_token: SecretStr | None = None
    bridge_heartbeat_seconds: float = Field(default=20.0, ge=5.0, le=120.0)
    powershell_timeout_seconds: float = Field(default=45.0, ge=5.0, le=300.0)
    antigravity_timeout_seconds: float = Field(default=240.0, ge=30.0, le=1800.0)
    allowed_workspaces: str = r"d:\projects,d:\jarves"
    agy_cli_path: str = ""
    antigravity_ide_path: str = ""

    # Optional offline wake-word settings
    wakeword_enabled: bool = False
    wakeword_model: str = "hey_jarvis"
    wakeword_threshold: float = Field(default=0.55, ge=0.1, le=0.99)
    wakeword_cooldown_seconds: float = Field(default=3.0, ge=0.5, le=30.0)
    wakeword_max_capture_seconds: float = Field(default=8.0, ge=2.0, le=20.0)
    wakeword_silence_seconds: float = Field(default=1.2, ge=0.4, le=5.0)

    @property
    def allowed_workspace_paths(self) -> list[Path]:
        """Parse comma-separated workspace allowlist into resolved Path roots."""
        roots: list[Path] = []
        for raw in self.allowed_workspaces.split(","):
            cleaned = raw.strip()
            if cleaned:
                roots.append(Path(cleaned).resolve())
        return roots

    def require_credentials(self) -> tuple[str, str]:
        """Ensure bridge_id and bridge_auth_token are configured."""
        bid = self.bridge_id.strip()
        tok = self.bridge_auth_token.get_secret_value().strip() if self.bridge_auth_token else ""
        if not bid or bid == "replace-with-bridge-id":
            raise RuntimeError("BRIDGE_ID must be configured in windows_bridge/.env.")
        if not tok or tok == "replace-with-bridge-token":
            raise RuntimeError("BRIDGE_AUTH_TOKEN must be configured in windows_bridge/.env.")
        return bid, tok


@lru_cache(maxsize=1)
def get_bridge_settings() -> BridgeSettings:
    """Return cached BridgeSettings instance."""
    return BridgeSettings()
