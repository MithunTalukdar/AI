"""Long-term semantic memory management endpoints."""

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_current_user, get_memory_service
from app.schemas.auth import UserProfile
from app.schemas.memory import (
    MemoryCategory,
    MemoryCreateRequest,
    MemoryItemOut,
    MemorySearchRequest,
    MemorySearchResponse,
)
from app.services.memory_service import MemoryService

router = APIRouter(prefix="/memories", tags=["memories"])


@router.get("", response_model=list[MemoryItemOut])
async def list_memories(
    category: MemoryCategory | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: UserProfile = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> list[MemoryItemOut]:
    """List long-term facts saved by Jarvis or the user."""
    return await memory_service.list_memories(
        user_id=current_user.user_id,
        category=category,
        limit=limit,
    )


@router.post("", response_model=MemoryItemOut, status_code=status.HTTP_201_CREATED)
async def create_memory(
    payload: MemoryCreateRequest,
    current_user: UserProfile = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> MemoryItemOut:
    """Store and embed a new long-term memory fact."""
    return await memory_service.save_memory(
        user_id=current_user.user_id,
        fact=payload.fact,
        category=payload.category,
    )


@router.post("/search", response_model=MemorySearchResponse)
async def search_memories(
    payload: MemorySearchRequest,
    current_user: UserProfile = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> MemorySearchResponse:
    """Semantic search via Atlas $vectorSearch with automatic local cosine fallback."""
    return await memory_service.search_memory(
        user_id=current_user.user_id,
        query=payload.query,
        category=payload.category,
        limit=payload.limit,
    )


@router.delete("/{memory_id}", response_model=MemoryItemOut)
async def delete_memory(
    memory_id: str,
    current_user: UserProfile = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> MemoryItemOut:
    """Delete a stored long-term memory by ID."""
    return await memory_service.delete_memory(
        user_id=current_user.user_id,
        memory_id=memory_id,
    )
