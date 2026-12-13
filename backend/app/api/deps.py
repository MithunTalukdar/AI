"""FastAPI dependency injection helpers for services and JWT auth."""

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import decode_access_token
from app.db.mongo import MongoDatabaseManager
from app.schemas.auth import UserProfile
from app.services.approval_service import ApprovalService
from app.services.auth_service import AuthService
from app.services.bridge_service import BridgeService
from app.services.device_service import DeviceService
from app.services.event_bus import EventBus
from app.services.google_service import GoogleWorkspaceService
from app.services.memory_service import MemoryService
from app.services.orchestrator import JarvisOrchestrator
from app.services.voice_service import VoiceService
from app.tools.registry import ToolRegistry

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db_manager(request: Request) -> MongoDatabaseManager:
    return request.app.state.db_manager


def get_auth_service(request: Request) -> AuthService:
    return request.app.state.auth_service


def get_memory_service(request: Request) -> MemoryService:
    return request.app.state.memory_service


def get_approval_service(request: Request) -> ApprovalService:
    return request.app.state.approval_service


def get_orchestrator(request: Request) -> JarvisOrchestrator:
    return request.app.state.orchestrator


def get_voice_service(request: Request) -> VoiceService:
    return request.app.state.voice_service


def get_device_service(request: Request) -> DeviceService:
    return request.app.state.device_service


def get_bridge_service(request: Request) -> BridgeService:
    return request.app.state.bridge_service


def get_google_service(request: Request) -> GoogleWorkspaceService:
    return request.app.state.google_service


def get_event_bus(request: Request) -> EventBus:
    return request.app.state.event_bus


def get_tool_registry(request: Request) -> ToolRegistry:
    return request.app.state.tool_registry


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_app_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserProfile:
    """Validate Bearer JWT and return the active owner UserProfile."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Missing Bearer authentication token.")
    payload = decode_access_token(credentials.credentials, settings)
    user_id = str(payload["sub"])
    return await auth_service.get_profile(user_id=user_id)
