"""Mobile Companion & MacroDroid Device Registry and Action Dispatcher (Phase 4 contract)."""

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
from fastapi import WebSocket

from app.core.exceptions import AuthenticationError, NotFoundError
from app.core.security import generate_device_token, verify_device_token
from app.db.mongo import MongoDatabaseManager
from app.schemas.device import (
    DeviceActionRequest,
    DeviceActionResponse,
    DeviceOut,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
)

logger = logging.getLogger(__name__)


class DeviceService:
    """Manages registered mobile devices, WebSocket connections, and action webhooks."""

    def __init__(self, db: MongoDatabaseManager) -> None:
        self._db = db
        self._device_sockets: dict[str, WebSocket] = {}

    async def register_device(
        self,
        *,
        user_id: str,
        payload: DeviceRegisterRequest,
    ) -> DeviceRegisterResponse:
        """Register or update a mobile device and issue a one-time device token."""
        now = datetime.now(UTC)
        device_id = payload.device_id or f"dev_{uuid4().hex[:14]}"
        raw_token, token_hash = generate_device_token()

        webhook_str = str(payload.webhook_url) if payload.webhook_url else None
        existing = await self._db.devices.find_one({"device_id": device_id, "user_id": user_id})

        if existing:
            await self._db.devices.update_one(
                {"device_id": device_id, "user_id": user_id},
                {
                    "$set": {
                        "name": payload.name,
                        "platform": payload.platform,
                        "capabilities": payload.capabilities,
                        "webhook_url": webhook_str,
                        "device_token_hash": token_hash,
                    }
                },
            )
            created_at = existing["created_at"]
            status_val = existing.get("status", "offline")
            last_seen = existing.get("last_seen_at")
        else:
            created_at = now
            status_val = "offline"
            last_seen = None
            await self._db.devices.insert_one(
                {
                    "device_id": device_id,
                    "user_id": user_id,
                    "name": payload.name,
                    "platform": payload.platform,
                    "capabilities": payload.capabilities,
                    "webhook_url": webhook_str,
                    "device_token_hash": token_hash,
                    "status": status_val,
                    "last_seen_at": last_seen,
                    "created_at": created_at,
                }
            )

        device = DeviceOut(
            device_id=device_id,
            name=payload.name,
            platform=payload.platform,
            capabilities=payload.capabilities,
            webhook_url=webhook_str,
            status=status_val,
            last_seen_at=last_seen,
            created_at=created_at,
        )
        return DeviceRegisterResponse(
            device=device,
            device_token=raw_token,
            websocket_path=f"/api/v1/devices/{device_id}/ws",
        )

    async def list_devices(self, *, user_id: str) -> list[DeviceOut]:
        """List all registered devices belonging to the owner."""
        cursor = self._db.devices.find({"user_id": user_id}).sort("created_at", -1)
        devices: list[DeviceOut] = []
        async for doc in cursor:
            devices.append(self._to_device_out(doc))
        return devices

    async def authenticate_device_ws(self, *, device_id: str, raw_token: str) -> dict[str, Any]:
        """Validate device WebSocket token and return device document."""
        doc = await self._db.devices.find_one({"device_id": device_id})
        if doc is None:
            raise NotFoundError(f"Device '{device_id}' is not registered.")
        if not verify_device_token(raw_token, doc.get("device_token_hash", "")):
            raise AuthenticationError("Invalid device token.")
        return doc

    async def attach_device_ws(self, *, device_id: str, websocket: WebSocket) -> None:
        """Mark device online when its WebSocket connects."""
        self._device_sockets[device_id] = websocket
        await self._db.devices.update_one(
            {"device_id": device_id},
            {"$set": {"status": "online", "last_seen_at": datetime.now(UTC)}},
        )

    async def detach_device_ws(self, *, device_id: str) -> None:
        """Mark device offline when its WebSocket disconnects."""
        self._device_sockets.pop(device_id, None)
        await self._db.devices.update_one(
            {"device_id": device_id},
            {"$set": {"status": "offline", "last_seen_at": datetime.now(UTC)}},
        )

    async def touch_heartbeat(self, *, device_id: str) -> None:
        """Update device last_seen_at on WebSocket heartbeat."""
        await self._db.devices.update_one(
            {"device_id": device_id},
            {"$set": {"last_seen_at": datetime.now(UTC)}},
        )

    async def dispatch_action(
        self,
        *,
        user_id: str,
        device_id: str,
        request: DeviceActionRequest,
    ) -> DeviceActionResponse:
        """Dispatch an action to a registered device over WebSocket, webhook, or Phase 4 stub."""
        doc = await self._db.devices.find_one({"device_id": device_id, "user_id": user_id})
        if doc is None:
            raise NotFoundError(f"Device '{device_id}' not found.")

        now = datetime.now(UTC)
        correlation_id = request.correlation_id or f"corr_{uuid4().hex[:14]}"
        envelope = {
            "type": "device_action",
            "device_id": device_id,
            "correlation_id": correlation_id,
            "action": request.action,
            "payload": request.payload,
            "requires_ack": request.requires_ack,
            "dispatched_at": now.isoformat(),
        }

        ws = self._device_sockets.get(device_id)
        if ws is not None:
            try:
                await ws.send_json(envelope)
                return DeviceActionResponse(
                    device_id=device_id,
                    action=request.action,
                    correlation_id=correlation_id,
                    delivery_status="dispatched_ws",
                    detail={"channel": "websocket"},
                    dispatched_at=now,
                )
            except Exception as exc:
                logger.warning("Device WS dispatch failed for %s: %s", device_id, exc)
                await self.detach_device_ws(device_id=device_id)

        webhook_url = doc.get("webhook_url")
        if webhook_url:
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.post(webhook_url, json=envelope)
                return DeviceActionResponse(
                    device_id=device_id,
                    action=request.action,
                    correlation_id=correlation_id,
                    delivery_status="dispatched_webhook",
                    detail={"status_code": resp.status_code, "webhook_url": webhook_url},
                    dispatched_at=now,
                )
            except httpx.HTTPError as exc:
                logger.warning("Webhook delivery failed for %s: %s", device_id, exc)
                return DeviceActionResponse(
                    device_id=device_id,
                    action=request.action,
                    correlation_id=correlation_id,
                    delivery_status="queued_stub",
                    detail={
                        "reason": "Webhook unreachable; action queued in Phase 4 stub contract.",
                        "error": str(exc),
                        "envelope": envelope,
                    },
                    dispatched_at=now,
                )

        return DeviceActionResponse(
            device_id=device_id,
            action=request.action,
            correlation_id=correlation_id,
            delivery_status="queued_stub",
            detail={
                "reason": "Device offline and no webhook configured (Phase 4 stub contract).",
                "envelope": envelope,
            },
            dispatched_at=now,
        )

    @staticmethod
    def _to_device_out(doc: dict[str, Any]) -> DeviceOut:
        return DeviceOut(
            device_id=doc["device_id"],
            name=doc["name"],
            platform=doc["platform"],
            capabilities=doc.get("capabilities", []),
            webhook_url=doc.get("webhook_url"),
            status=doc.get("status", "offline"),
            last_seen_at=doc.get("last_seen_at"),
            created_at=doc["created_at"],
        )
