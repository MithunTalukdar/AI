"""Human-in-the-Loop approval endpoints."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_approval_service, get_current_user, get_orchestrator
from app.schemas.approval import ApprovalDecisionRequest, ApprovalRequestOut, ApprovalStatus
from app.schemas.auth import UserProfile
from app.schemas.chat import ApprovalDecisionResponse
from app.services.approval_service import ApprovalService
from app.services.orchestrator import JarvisOrchestrator

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("", response_model=list[ApprovalRequestOut])
async def list_approvals(
    status: ApprovalStatus | None = Query(default=None),
    session_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: UserProfile = Depends(get_current_user),
    approval_service: ApprovalService = Depends(get_approval_service),
) -> list[ApprovalRequestOut]:
    """List pending or resolved approval cards for the owner."""
    return await approval_service.list_approvals(
        user_id=current_user.user_id,
        status=status,
        session_id=session_id,
        limit=limit,
    )


@router.post("/{approval_id}/decision", response_model=ApprovalDecisionResponse)
async def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    current_user: UserProfile = Depends(get_current_user),
    orchestrator: JarvisOrchestrator = Depends(get_orchestrator),
) -> ApprovalDecisionResponse:
    """Approve or reject a paused tool call and resume Gemini 4 Hydrogen."""
    return await orchestrator.resolve_approval(
        user_id=current_user.user_id,
        approval_id=approval_id,
        decision=payload.decision,
        reason=payload.reason,
    )
