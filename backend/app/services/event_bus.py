"""Live WebSocket event broadcaster and persistent activity feed."""

import asyncio
import logging
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from fastapi import WebSocket

from app.db.mongo import MongoDatabaseManager
from app.schemas.events import AgentActivityOut, AgentEventType

logger = logging.getLogger(__name__)


class EventBus:
    """Persists agent activity events to MongoDB and pushes them to connected user WebSockets."""

    def __init__(self, db: MongoDatabaseManager) -> None:
        self._db = db
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def register_ws(self, user_id: str, websocket: WebSocket) -> None:
        """Track an authenticated client WebSocket connection."""
        self._connections[user_id].add(websocket)

    async def unregister_ws(self, user_id: str, websocket: WebSocket) -> None:
        """Remove a disconnected WebSocket cleanly."""
        sockets = self._connections.get(user_id)
        if sockets is not None:
            sockets.discard(websocket)
            if not sockets:
                self._connections.pop(user_id, None)

    async def emit(
        self,
        *,
        user_id: str,
        session_id: str,
        event_type: AgentEventType,
        title: str,
        detail: dict[str, Any] | None = None,
        status: Literal[
            "info", "running", "awaiting_approval", "success", "rejected", "error"
        ] = "info",
    ) -> AgentActivityOut:
        """Persist activity record and broadcast over active WebSockets."""
        activity = AgentActivityOut(
            event_id=f"evt_{uuid4().hex}",
            session_id=session_id,
            event_type=event_type,
            title=title,
            detail=detail or {},
            status=status,
            created_at=datetime.now(UTC),
        )
        doc = activity.model_dump()
        doc["user_id"] = user_id
        await asyncio.gather(
            self._db.agent_activities.insert_one(doc),
            self.broadcast_raw(
                user_id,
                {
                    "type": "agent_activity",
                    "data": activity.model_dump(mode="json"),
                },
            ),
        )
        return activity

    async def list_activities(
        self,
        *,
        user_id: str,
        session_id: str | None = None,
        limit: int = 50,
    ) -> list[AgentActivityOut]:
        """Retrieve recent activity timeline for the PWA Activity Panel."""
        query: dict[str, Any] = {"user_id": user_id}
        if session_id:
            query["session_id"] = session_id

        cursor = self._db.agent_activities.find(query).sort("created_at", -1).limit(limit)
        items: list[AgentActivityOut] = []
        async for doc in cursor:
            doc.pop("_id", None)
            doc.pop("user_id", None)
            items.append(AgentActivityOut.model_validate(doc))
        items.reverse()
        return items

    async def broadcast_raw(self, user_id: str, payload: dict[str, Any]) -> None:
        """Send JSON payload to every active WebSocket belonging to user_id."""
        sockets = list(self._connections.get(user_id, ()))
        if not sockets:
            return

        stale: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception as exc:
                logger.debug("Removing stale WebSocket for user %s: %s", user_id, exc)
                stale.append(ws)

        for ws in stale:
            await self.unregister_ws(user_id, ws)
