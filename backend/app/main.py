"""FastAPI application entrypoint and service wiring."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import (
    approvals,
    auth,
    bridge,
    chat,
    devices,
    google_auth,
    health,
    memories,
    voice,
    ws,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.db.mongo import MongoDatabaseManager
from app.services.antigravity_reviewer import AntigravityReviewer
from app.services.approval_service import ApprovalService
from app.services.auth_service import AuthService
from app.services.bridge_service import BridgeService
from app.services.device_service import DeviceService
from app.services.event_bus import EventBus
from app.services.gemini_client import GeminiService
from app.services.google_service import GoogleWorkspaceService
from app.services.memory_service import MemoryService
from app.services.orchestrator import JarvisOrchestrator
from app.services.voice_service import VoiceService
from app.tools.factory import build_default_tool_registry


def create_app(
    *,
    settings_override: Settings | None = None,
    db_manager_override: Any = None,
    gemini_service_override: Any = None,
) -> FastAPI:
    """Create and configure the Jarvis Master App FastAPI application."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)

    db_manager = db_manager_override or MongoDatabaseManager(settings)
    gemini_service = gemini_service_override or GeminiService(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if db_manager_override is None:
            await db_manager.connect()
        try:
            yield
        finally:
            if db_manager_override is None:
                await db_manager.close()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "Jarvis Master App Phase 1 Backend "
            "(Gemini 4 Hydrogen, MongoDB Atlas, Hybrid Voice)"
        ),
        lifespan=lifespan,
    )

    cors_origin_regex = (
        r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|"
        r"10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$"
        if settings.app_env == "development"
        else r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-TTS-Provider-Used",
            "X-TTS-Voice",
            "X-TTS-Fallback",
            "X-TTS-Fallback-Reason",
        ],
    )

    register_exception_handlers(app)

    # Wire modular services into app.state
    event_bus = EventBus(db_manager)
    auth_service = AuthService(db_manager, settings)
    memory_service = MemoryService(db_manager, settings, gemini_service)
    approval_service = ApprovalService(db_manager)
    device_service = DeviceService(db_manager)
    bridge_service = BridgeService(db_manager, settings)
    google_service = GoogleWorkspaceService(db_manager, settings)
    antigravity_reviewer = AntigravityReviewer(
        settings=settings,
        model_caller=gemini_service,
        bridge_service=bridge_service,
        event_bus=event_bus,
    )
    voice_service = VoiceService(settings, gemini_service)
    tool_registry = build_default_tool_registry(settings)
    orchestrator = JarvisOrchestrator(
        settings=settings,
        model_caller=gemini_service,
        registry=tool_registry,
        memory_service=memory_service,
        approval_service=approval_service,
        device_service=device_service,
        event_bus=event_bus,
        bridge_service=bridge_service,
        antigravity_reviewer=antigravity_reviewer,
        google_service=google_service,
    )

    app.state.settings = settings
    app.state.db_manager = db_manager
    app.state.gemini_service = gemini_service
    app.state.event_bus = event_bus
    app.state.auth_service = auth_service
    app.state.memory_service = memory_service
    app.state.approval_service = approval_service
    app.state.device_service = device_service
    app.state.bridge_service = bridge_service
    app.state.google_service = google_service
    app.state.antigravity_reviewer = antigravity_reviewer
    app.state.voice_service = voice_service
    app.state.tool_registry = tool_registry
    app.state.orchestrator = orchestrator

    api_prefix = "/api/v1"
    app.include_router(health.router, prefix=api_prefix)
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(chat.router, prefix=api_prefix)
    app.include_router(approvals.router, prefix=api_prefix)
    app.include_router(memories.router, prefix=api_prefix)
    app.include_router(voice.router, prefix=api_prefix)
    app.include_router(devices.router, prefix=api_prefix)
    app.include_router(bridge.router, prefix=api_prefix)
    app.include_router(google_auth.router, prefix=api_prefix)
    app.include_router(ws.router, prefix=api_prefix)

    return app


app = create_app()
