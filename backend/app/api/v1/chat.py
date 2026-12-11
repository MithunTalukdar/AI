"""Chat sessions, message history, activity log, and Gemini 4 Hydrogen turn endpoints."""

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import (
    get_current_user,
    get_event_bus,
    get_memory_service,
    get_orchestrator,
)
from app.schemas.auth import UserProfile
from app.schemas.chat import (
    ChatMessageOut,
    ChatTurnRequest,
    ChatTurnResponse,
    CreateSessionRequest,
    SessionSummary,
)
from app.schemas.events import AgentActivityOut
from app.services.event_bus import EventBus
from app.services.memory_service import MemoryService
from app.services.orchestrator import JarvisOrchestrator

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/sessions", response_model=list[SessionSummary])
async def list_sessions(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: UserProfile = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> list[SessionSummary]:
    """List conversation sessions newest-updated first."""
    return await memory_service.list_sessions(user_id=current_user.user_id, limit=limit)


@router.post("/sessions", response_model=SessionSummary, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: CreateSessionRequest,
    current_user: UserProfile = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> SessionSummary:
    """Create a fresh conversation session."""
    return await memory_service.create_session(
        user_id=current_user.user_id,
        title=payload.title,
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: str,
    current_user: UserProfile = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> None:
    """Delete a conversation session and its short-term messages."""
    await memory_service.delete_session(
        user_id=current_user.user_id,
        session_id=session_id,
    )


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
async def get_session_messages(
    session_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: UserProfile = Depends(get_current_user),
    memory_service: MemoryService = Depends(get_memory_service),
) -> list[ChatMessageOut]:
    """Retrieve ordered short-term conversation messages for a session."""
    await memory_service.ensure_session(user_id=current_user.user_id, session_id=session_id)
    return await memory_service.get_recent_messages(
        user_id=current_user.user_id,
        session_id=session_id,
        limit=limit,
    )


@router.get("/activities", response_model=list[AgentActivityOut])
async def list_activities(
    session_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: UserProfile = Depends(get_current_user),
    event_bus: EventBus = Depends(get_event_bus),
) -> list[AgentActivityOut]:
    """Retrieve recent live agent activity entries."""
    return await event_bus.list_activities(
        user_id=current_user.user_id,
        session_id=session_id,
        limit=limit,
    )


@router.post("/message", response_model=ChatTurnResponse)
async def send_chat_message(
    payload: ChatTurnRequest,
    current_user: UserProfile = Depends(get_current_user),
    orchestrator: JarvisOrchestrator = Depends(get_orchestrator),
) -> ChatTurnResponse:
    """Process a user prompt through Gemini 4 Hydrogen, tools, and HITL approvals."""
    return await orchestrator.run_turn(
        user_id=current_user.user_id,
        session_id=payload.session_id,
        user_message=payload.message,
        thinking_level=payload.thinking_level,
    )
