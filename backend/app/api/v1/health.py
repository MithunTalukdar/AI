"""Health check and tool capability inspection endpoints."""

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import (
    get_app_settings,
    get_current_user,
    get_db_manager,
    get_tool_registry,
)
from app.core.config import Settings
from app.db.mongo import MongoDatabaseManager
from app.schemas.auth import UserProfile
from app.tools.registry import ToolRegistry

router = APIRouter(tags=["system"])


@router.get("/health")
async def health_check(
    settings: Settings = Depends(get_app_settings),
    db: MongoDatabaseManager = Depends(get_db_manager),
    registry: ToolRegistry = Depends(get_tool_registry),
) -> dict[str, Any]:
    """Return service health, configured Gemini model, and MongoDB ping status."""
    db_ok = await db.ping()
    return {
        "status": "ok" if db_ok else "degraded",
        "model": settings.gemini_model,
        "embedding_model": settings.embedding_model,
        "db_connected": db_ok,
        "tools_registered": len(registry.list_tools()),
    }


@router.get("/tools")
async def list_registered_tools(
    _: UserProfile = Depends(get_current_user),
    registry: ToolRegistry = Depends(get_tool_registry),
) -> dict[str, Any]:
    """Return all registered Gemini tools and whether each requires HITL approval."""
    return {
        "tools": [
            {
                "name": tool.name,
                "description": tool.description,
                "requires_approval": tool.requires_approval,
                "risk_level": tool.risk_level,
                "category": tool.category,
            }
            for tool in registry.list_tools()
        ]
    }
