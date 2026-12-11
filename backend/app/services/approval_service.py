"""Human-in-the-Loop approval persistence and atomic state transitions."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pymongo import ReturnDocument

from app.core.exceptions import ApprovalStateError, NotFoundError
from app.db.mongo import MongoDatabaseManager
from app.schemas.approval import ApprovalRequestOut, ApprovalRiskLevel, ApprovalStatus


class ApprovalService:
    """Manages persistent HITL approval requests in MongoDB."""

    def __init__(self, db: MongoDatabaseManager) -> None:
        self._db = db

    async def create_pending(
        self,
        *,
        user_id: str,
        session_id: str,
        tool_name: str,
        tool_args: dict[str, Any],
        description: str,
        risk_level: ApprovalRiskLevel,
        serialized_state: dict[str, Any],
    ) -> ApprovalRequestOut:
        """Persist a new pending approval card and its serialized Gemini state."""
        now = datetime.now(UTC)
        approval_id = f"apr_{uuid4().hex[:16]}"
        doc = {
            "approval_id": approval_id,
            "user_id": user_id,
            "session_id": session_id,
            "tool_name": tool_name,
            "tool_args": tool_args,
            "description": description,
            "risk_level": risk_level,
            "status": "pending",
            "decision_note": None,
            "serialized_state": serialized_state,
            "created_at": now,
            "resolved_at": None,
        }
        await self._db.approvals.insert_one(doc)
        return self._to_out(doc)

    async def list_approvals(
        self,
        *,
        user_id: str,
        status: ApprovalStatus | None = None,
        session_id: str | None = None,
        limit: int = 50,
    ) -> list[ApprovalRequestOut]:
        """List approval cards for the user, optionally filtered by status or session."""
        query: dict[str, Any] = {"user_id": user_id}
        if status is not None:
            query["status"] = status
        if session_id is not None:
            query["session_id"] = session_id

        cursor = self._db.approvals.find(query).sort("created_at", -1).limit(limit)
        items: list[ApprovalRequestOut] = []
        async for doc in cursor:
            items.append(self._to_out(doc))
        return items

    async def decide_atomic(
        self,
        *,
        user_id: str,
        approval_id: str,
        decision: Literal["approve", "reject"],
        reason: str | None = None,
    ) -> tuple[ApprovalRequestOut, dict[str, Any]]:
        """Atomically transition a pending approval to approved or rejected."""
        new_status: ApprovalStatus = "approved" if decision == "approve" else "rejected"
        now = datetime.now(UTC)

        updated = await self._db.approvals.find_one_and_update(
            {"approval_id": approval_id, "user_id": user_id, "status": "pending"},
            {
                "$set": {
                    "status": new_status,
                    "decision_note": reason,
                    "resolved_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if updated is None:
            existing = await self._db.approvals.find_one(
                {"approval_id": approval_id, "user_id": user_id}
            )
            if existing is None:
                raise NotFoundError(f"Approval request '{approval_id}' not found.")
            raise ApprovalStateError(
                f"Approval request '{approval_id}' was already resolved as '{existing['status']}'."
            )

        return self._to_out(updated), dict(updated["serialized_state"])

    @staticmethod
    def _to_out(doc: dict[str, Any]) -> ApprovalRequestOut:
        return ApprovalRequestOut(
            approval_id=doc["approval_id"],
            session_id=doc["session_id"],
            tool_name=doc["tool_name"],
            tool_args=doc["tool_args"],
            description=doc["description"],
            risk_level=doc["risk_level"],
            status=doc["status"],
            decision_note=doc.get("decision_note"),
            created_at=doc["created_at"],
            resolved_at=doc.get("resolved_at"),
        )
