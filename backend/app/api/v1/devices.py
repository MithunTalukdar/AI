"""Future-proof Mobile Device API endpoints (Phase 4 Android Companion / MacroDroid)."""

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status

from app.api.deps import get_current_user, get_device_service
from app.core.exceptions import AuthenticationError, NotFoundError
from app.schemas.auth import UserProfile
from app.schemas.device import (
    DeviceActionRequest,
    DeviceActionResponse,
    DeviceOut,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
)
from app.services.device_service import DeviceService
from app.services.event_bus import EventBus

router = APIRouter(prefix="/devices", tags=["devices"])


@router.post(
    "/register",
    response_model=DeviceRegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_device(
    payload: DeviceRegisterRequest,
    current_user: UserProfile = Depends(get_current_user),
    device_service: DeviceService = Depends(get_device_service),
) -> DeviceRegisterResponse:
    """Register an Android Companion App, MacroDroid webhook, or desktop client."""
    return await device_service.register_device(
        user_id=current_user.user_id,
        payload=payload,
    )


@router.get("", response_model=list[DeviceOut])
async def list_devices(
    current_user: UserProfile = Depends(get_current_user),
    device_service: DeviceService = Depends(get_device_service),
) -> list[DeviceOut]:
    """List registered companion devices."""
    return await device_service.list_devices(user_id=current_user.user_id)


@router.post("/{device_id}/action", response_model=DeviceActionResponse)
async def trigger_device_action(
    device_id: str,
    payload: DeviceActionRequest,
    current_user: UserProfile = Depends(get_current_user),
    device_service: DeviceService = Depends(get_device_service),
) -> DeviceActionResponse:
    """Dispatch an action to a registered device over WebSocket, webhook, or Phase 4 stub."""
    return await device_service.dispatch_action(
        user_id=current_user.user_id,
        device_id=device_id,
        request=payload,
    )


@router.websocket("/{device_id}/ws")
async def device_websocket(
    websocket: WebSocket,
    device_id: str,
    token: str | None = Query(default=None),
) -> None:
    """Authenticated WebSocket channel for Phase 4 Android Companion App."""
    device_service: DeviceService = websocket.app.state.device_service
    event_bus: EventBus = websocket.app.state.event_bus
    raw_token = token or websocket.headers.get("x-device-token")

    if not raw_token:
        await websocket.close(code=4401, reason="Missing device token")
        return

    try:
        device_doc = await device_service.authenticate_device_ws(
            device_id=device_id,
            raw_token=raw_token,
        )
    except (AuthenticationError, NotFoundError):
        await websocket.close(code=4401, reason="Unauthorized device")
        return

    await websocket.accept()
    await device_service.attach_device_ws(device_id=device_id, websocket=websocket)
    owner_user_id = str(device_doc["user_id"])

    await event_bus.broadcast_raw(
        owner_user_id,
        {
            "type": "device_status",
            "data": {"device_id": device_id, "status": "online"},
        },
    )

    try:
        while True:
            message = await websocket.receive_json()
            msg_type = message.get("type")
            if msg_type == "heartbeat":
                await device_service.touch_heartbeat(device_id=device_id)
                await websocket.send_json({"type": "heartbeat_ack"})
            elif msg_type == "action_ack":
                await event_bus.broadcast_raw(
                    owner_user_id,
                    {"type": "device_action_ack", "data": message},
                )
    except WebSocketDisconnect:
        pass
    finally:
        await device_service.detach_device_ws(device_id=device_id)
        await event_bus.broadcast_raw(
            owner_user_id,
            {
                "type": "device_status",
                "data": {"device_id": device_id, "status": "offline"},
            },
        )
