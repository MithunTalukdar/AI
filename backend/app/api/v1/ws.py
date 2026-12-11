"""Authenticated WebSocket endpoint for live Agent Activity & HITL Approval updates."""

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import decode_access_token
from app.services.event_bus import EventBus

router = APIRouter(tags=["websocket"])


@router.websocket("/ws")
async def activity_websocket(
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Stream real-time agent thoughts, tool invocations, and approval cards to the PWA."""
    settings: Settings = websocket.app.state.settings
    event_bus: EventBus = websocket.app.state.event_bus

    await websocket.accept()
    raw_token = token

    if not raw_token:
        try:
            first_msg = await websocket.receive_json()
            if isinstance(first_msg, dict) and first_msg.get("type") == "auth":
                raw_token = str(first_msg.get("token", ""))
        except WebSocketDisconnect:
            return
        except Exception:
            try:
                await websocket.close(code=4401, reason="Authentication required")
            except Exception:
                pass
            return

    try:
        if not raw_token:
            raise AuthenticationError("Missing token.")
        payload = decode_access_token(raw_token, settings)
        user_id = str(payload["sub"])
    except AuthenticationError:
        try:
            await websocket.close(code=4401, reason="Invalid or expired token")
        except Exception:
            pass
        return

    await event_bus.register_ws(user_id, websocket)
    await websocket.send_json({"type": "connected", "user_id": user_id})

    try:
        while True:
            incoming = await websocket.receive_json()
            if isinstance(incoming, dict) and incoming.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await event_bus.unregister_ws(user_id, websocket)
