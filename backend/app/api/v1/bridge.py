"""Phase 2 Windows 11 Bridge registration, status, and authenticated WebSocket API."""

import asyncio
import base64
import logging
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status

from app.api.deps import get_bridge_service, get_current_user
from app.core.exceptions import AuthenticationError, NotFoundError
from app.schemas.auth import UserProfile
from app.schemas.bridge import (
    BridgeOut,
    BridgeRegisterRequest,
    BridgeRegisterResponse,
)
from app.services.bridge_service import BridgeService
from app.services.event_bus import EventBus
from app.services.orchestrator import JarvisOrchestrator
from app.services.voice_service import VoiceService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/bridge", tags=["bridge"])


@router.post(
    "/register",
    response_model=BridgeRegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_bridge(
    payload: BridgeRegisterRequest,
    current_user: UserProfile = Depends(get_current_user),
    bridge_service: BridgeService = Depends(get_bridge_service),
) -> BridgeRegisterResponse:
    """Register a Windows 11 Bridge node and issue a one-time bridge token."""
    return await bridge_service.register_bridge(
        user_id=current_user.user_id,
        payload=payload,
    )


@router.get("", response_model=list[BridgeOut])
async def list_bridges(
    current_user: UserProfile = Depends(get_current_user),
    bridge_service: BridgeService = Depends(get_bridge_service),
) -> list[BridgeOut]:
    """List registered Windows 11 Bridges and their online/offline status."""
    return await bridge_service.list_bridges(user_id=current_user.user_id)


@router.delete("/{bridge_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_bridge(
    bridge_id: str,
    current_user: UserProfile = Depends(get_current_user),
    bridge_service: BridgeService = Depends(get_bridge_service),
) -> None:
    """Delete a registered Windows 11 Bridge."""
    await bridge_service.delete_bridge(user_id=current_user.user_id, bridge_id=bridge_id)


async def _handle_voice_command(
    *,
    websocket: WebSocket,
    user_id: str,
    bridge_id: str,
    frame: dict[str, Any],
    voice_service: VoiceService,
    orchestrator: JarvisOrchestrator,
) -> None:
    """Process a hands-free wake-word audio capture from windows_bridge asynchronously."""
    request_id = str(frame.get("request_id") or "")
    try:
        audio_b64 = str(frame.get("audio_base64") or "")
        mime_type = str(frame.get("mime_type") or "audio/wav")
        session_id = frame.get("session_id")
        audio_bytes = base64.b64decode(audio_b64, validate=True)

        transcription = await voice_service.transcribe(
            audio_bytes=audio_bytes,
            mime_type=mime_type,
        )
        transcript = transcription.text.strip()
        if not transcript:
            await websocket.send_json(
                {
                    "type": "voice_reply",
                    "request_id": request_id,
                    "status": "empty_transcript",
                    "transcript": "",
                    "reply_text": "I heard the wake word, but no speech command was detected.",
                }
            )
            return

        turn = await orchestrator.run_turn(
            user_id=user_id,
            session_id=str(session_id) if session_id else None,
            user_message=transcript,
        )
        reply_text = (
            turn.assistant_message.content
            if turn.assistant_message
            else (
                f"Action paused for approval in your Jarvis PWA "
                f"({len(turn.pending_approvals)} pending)."
            )
        )
        await websocket.send_json(
            {
                "type": "voice_reply",
                "request_id": request_id,
                "status": turn.status,
                "session_id": turn.session_id,
                "transcript": transcript,
                "reply_text": reply_text,
            }
        )
    except Exception as exc:
        logger.warning("Bridge '%s' voice_command failed: %s", bridge_id, exc)
        try:
            await websocket.send_json(
                {
                    "type": "voice_reply",
                    "request_id": request_id,
                    "status": "error",
                    "error": str(exc),
                }
            )
        except Exception:
            pass


@router.websocket("/ws")
async def bridge_websocket(websocket: WebSocket) -> None:
    """Authenticated outbound WebSocket endpoint for the Windows 11 Bridge."""
    bridge_service: BridgeService = websocket.app.state.bridge_service
    event_bus: EventBus = websocket.app.state.event_bus
    voice_service: VoiceService = websocket.app.state.voice_service
    orchestrator: JarvisOrchestrator = websocket.app.state.orchestrator

    await websocket.accept()

    bridge_id = websocket.headers.get("x-bridge-id")
    raw_token = websocket.headers.get("x-bridge-token")
    shared_secret = websocket.headers.get("x-bridge-secret")
    hostname: str | None = websocket.headers.get("x-bridge-hostname")
    if not raw_token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            raw_token = auth_header[7:].strip()

    if not shared_secret and (not bridge_id or not raw_token):
        try:
            first_msg = await asyncio.wait_for(websocket.receive_json(), timeout=10.0)
            if isinstance(first_msg, dict) and first_msg.get("type") == "auth":
                bridge_id = str(first_msg.get("bridge_id") or bridge_id or "")
                raw_token = str(first_msg.get("token") or "")
                shared_secret = str(first_msg.get("secret") or "")
                hostname = first_msg.get("hostname") or hostname
        except Exception:
            await websocket.close(code=4401, reason="Bridge authentication required")
            return

    resolved_id = (bridge_id or "win11_master_pc").strip()
    try:
        if shared_secret:
            doc = await bridge_service.authenticate_with_secret(
                raw_secret=shared_secret,
                bridge_id=resolved_id,
                hostname=str(hostname) if hostname else None,
            )
            bridge_id = str(doc["bridge_id"])
        else:
            if not bridge_id or not raw_token:
                await websocket.close(code=4401, reason="Missing bridge credentials")
                return
            doc = await bridge_service.authenticate_ws(
                bridge_id=bridge_id, raw_token=raw_token
            )
    except (AuthenticationError, NotFoundError):
        await websocket.close(code=4401, reason="Unauthorized bridge")
        return

    owner_user_id = str(doc["user_id"])
    await bridge_service.attach_ws(
        bridge_id=bridge_id,
        user_id=owner_user_id,
        websocket=websocket,
        hostname=str(hostname) if hostname else None,
    )
    await websocket.send_json({"type": "connected", "bridge_id": bridge_id})
    await event_bus.broadcast_raw(
        owner_user_id,
        {"type": "bridge_status", "data": {"bridge_id": bridge_id, "status": "online"}},
    )

    background_tasks: set[asyncio.Task[None]] = set()
    try:
        while True:
            frame = await websocket.receive_json()
            if not isinstance(frame, dict):
                continue
            msg_type = frame.get("type")

            if msg_type == "heartbeat":
                await bridge_service.touch_heartbeat(
                    bridge_id=bridge_id,
                    hostname=frame.get("hostname"),
                    capabilities=frame.get("capabilities"),
                )
                await websocket.send_json({"type": "heartbeat_ack"})
            elif msg_type == "bridge_result":
                bridge_service.resolve_result(frame)
            elif msg_type == "voice_command":
                task = asyncio.create_task(
                    _handle_voice_command(
                        websocket=websocket,
                        user_id=owner_user_id,
                        bridge_id=bridge_id,
                        frame=frame,
                        voice_service=voice_service,
                        orchestrator=orchestrator,
                    )
                )
                background_tasks.add(task)
                task.add_done_callback(background_tasks.discard)
    except WebSocketDisconnect:
        pass
    finally:
        for task in list(background_tasks):
            task.cancel()
        await bridge_service.detach_ws(bridge_id=bridge_id)
        await event_bus.broadcast_raw(
            owner_user_id,
            {"type": "bridge_status", "data": {"bridge_id": bridge_id, "status": "offline"}},
        )
