"""Windows 11 Bridge management, WebSocket authentication, and RPC dispatch service."""

import asyncio
import logging
import secrets
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import WebSocket

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, NotFoundError
from app.core.security import generate_bridge_token, verify_device_token
from app.db.mongo import MongoDatabaseManager
from app.schemas.bridge import (
    BridgeCommandEnvelope,
    BridgeCommandType,
    BridgeOut,
    BridgeRegisterRequest,
    BridgeRegisterResponse,
    BridgeResultEnvelope,
)

logger = logging.getLogger(__name__)


class BridgeService:
    """Manages authenticated Windows Bridge WebSockets and correlated command execution."""

    def __init__(self, db: MongoDatabaseManager, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._sockets: dict[str, WebSocket] = {}
        self._bridge_owners: dict[str, str] = {}
        self._pending_futures: dict[str, asyncio.Future[BridgeResultEnvelope]] = {}
        self._future_to_bridge: dict[str, str] = {}

    async def register_bridge(
        self,
        *,
        user_id: str,
        payload: BridgeRegisterRequest,
    ) -> BridgeRegisterResponse:
        """Register or rotate credentials for a Windows 11 Bridge node."""
        now = datetime.now(UTC)
        bridge_id = payload.bridge_id or f"brg_{uuid4().hex[:14]}"
        raw_token, token_hash = generate_bridge_token()
        existing = await self._db.bridges.find_one({"bridge_id": bridge_id, "user_id": user_id})

        if existing:
            await self._db.bridges.update_one(
                {"bridge_id": bridge_id, "user_id": user_id},
                {
                    "$set": {
                        "name": payload.name,
                        "hostname": payload.hostname,
                        "capabilities": payload.capabilities,
                        "bridge_token_hash": token_hash,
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
            await self._db.bridges.insert_one(
                {
                    "bridge_id": bridge_id,
                    "user_id": user_id,
                    "name": payload.name,
                    "hostname": payload.hostname,
                    "capabilities": payload.capabilities,
                    "bridge_token_hash": token_hash,
                    "status": status_val,
                    "last_seen_at": last_seen,
                    "created_at": created_at,
                }
            )

        bridge = BridgeOut(
            bridge_id=bridge_id,
            name=payload.name,
            hostname=payload.hostname,
            capabilities=payload.capabilities,
            status=status_val,
            last_seen_at=last_seen,
            created_at=created_at,
        )
        return BridgeRegisterResponse(
            bridge=bridge,
            bridge_token=raw_token,
            websocket_path="/api/v1/bridge/ws",
        )

    async def list_bridges(self, *, user_id: str) -> list[BridgeOut]:
        """List all registered Windows Bridges owned by user_id."""
        cursor = self._db.bridges.find({"user_id": user_id}).sort("created_at", -1)
        items: list[BridgeOut] = []
        async for doc in cursor:
            items.append(self._to_bridge_out(doc))
        return items

    async def delete_bridge(self, *, user_id: str, bridge_id: str) -> None:
        """Delete a registered Windows Bridge."""
        res = await self._db.bridges.delete_one({"bridge_id": bridge_id, "user_id": user_id})
        if res.deleted_count == 0:
            raise NotFoundError(f"Windows Bridge '{bridge_id}' not found.")
        ws = self._sockets.pop(bridge_id, None)
        self._bridge_owners.pop(bridge_id, None)
        if ws is not None:
            try:
                await ws.close(code=4000, reason="Bridge deleted")
            except Exception:
                pass

    async def authenticate_ws(self, *, bridge_id: str, raw_token: str) -> dict[str, Any]:
        """Verify bridge WebSocket credentials against SHA-256 hash in MongoDB."""
        doc = await self._db.bridges.find_one({"bridge_id": bridge_id})
        if doc is None:
            raise NotFoundError(f"Windows Bridge '{bridge_id}' is not registered.")
        if not verify_device_token(raw_token, doc.get("bridge_token_hash", "")):
            raise AuthenticationError("Invalid Windows Bridge token.")
        return doc

    async def authenticate_with_secret(
        self,
        *,
        raw_secret: str,
        bridge_id: str,
        hostname: str | None = None,
    ) -> dict[str, Any]:
        """Authenticate local Windows Bridge via shared BRIDGE_SECRET in .env."""
        expected = self._settings.get_bridge_secret()
        if not expected or not raw_secret or not secrets.compare_digest(raw_secret, expected):
            raise AuthenticationError("Invalid Windows Bridge shared secret.")

        existing = await self._db.bridges.find_one({"bridge_id": bridge_id})
        if existing is not None:
            return existing

        owner = await self._db.users.find_one({})
        if owner is None:
            raise NotFoundError("Owner account has not been initialized yet.")

        now = datetime.now(UTC)
        _, token_hash = generate_bridge_token()
        doc: dict[str, Any] = {
            "bridge_id": bridge_id,
            "user_id": str(owner["user_id"]),
            "name": hostname or "Windows 11 Master PC",
            "hostname": hostname,
            "capabilities": [],
            "bridge_token_hash": token_hash,
            "status": "offline",
            "last_seen_at": None,
            "created_at": now,
        }
        await self._db.bridges.insert_one(doc)
        return doc

    async def attach_ws(
        self,
        *,
        bridge_id: str,
        user_id: str,
        websocket: WebSocket,
        hostname: str | None = None,
    ) -> None:
        """Track live bridge WebSocket and mark online."""
        self._sockets[bridge_id] = websocket
        self._bridge_owners[bridge_id] = user_id
        updates: dict[str, Any] = {
            "status": "online",
            "last_seen_at": datetime.now(UTC),
        }
        if hostname:
            updates["hostname"] = hostname
        await self._db.bridges.update_one({"bridge_id": bridge_id}, {"$set": updates})

    async def detach_ws(self, *, bridge_id: str) -> None:
        """Clean up disconnected WebSocket and fail any in-flight command futures."""
        self._sockets.pop(bridge_id, None)
        self._bridge_owners.pop(bridge_id, None)
        await self._db.bridges.update_one(
            {"bridge_id": bridge_id},
            {"$set": {"status": "offline", "last_seen_at": datetime.now(UTC)}},
        )
        for cmd_id, owner_bridge in list(self._future_to_bridge.items()):
            if owner_bridge == bridge_id:
                fut = self._pending_futures.pop(cmd_id, None)
                self._future_to_bridge.pop(cmd_id, None)
                if fut is not None and not fut.done():
                    fut.set_result(
                        BridgeResultEnvelope(
                            command_id=cmd_id,
                            status="error",
                            error_message="Windows Bridge disconnected while executing command.",
                        )
                    )

    async def touch_heartbeat(
        self,
        *,
        bridge_id: str,
        hostname: str | None = None,
        capabilities: list[str] | None = None,
    ) -> None:
        """Update last_seen_at and optional host metadata from periodic bridge heartbeat."""
        updates: dict[str, Any] = {
            "status": "online",
            "last_seen_at": datetime.now(UTC),
        }
        if hostname:
            updates["hostname"] = hostname
        if capabilities is not None:
            updates["capabilities"] = capabilities
        await self._db.bridges.update_one({"bridge_id": bridge_id}, {"$set": updates})

    def get_active_bridge_id(
        self, *, user_id: str, preferred_bridge_id: str | None = None
    ) -> str | None:
        """Return an online bridge_id belonging to user_id, or None if offline."""
        if preferred_bridge_id:
            if (
                preferred_bridge_id in self._sockets
                and self._bridge_owners.get(preferred_bridge_id) == user_id
            ):
                return preferred_bridge_id
            return None

        for bridge_id, owner in self._bridge_owners.items():
            if owner == user_id and bridge_id in self._sockets:
                return bridge_id
        return None

    async def send_command(
        self,
        *,
        user_id: str,
        command_type: BridgeCommandType,
        target: str,
        arguments: dict[str, Any] | None = None,
        approval_id: str = "auto_approved",
        bridge_id: str | None = None,
        timeout_seconds: float | None = None,
    ) -> BridgeResultEnvelope:
        """Dispatch a command over authenticated WebSocket and await its BridgeResult."""
        active_id = self.get_active_bridge_id(user_id=user_id, preferred_bridge_id=bridge_id)
        command_id = f"cmd_{uuid4().hex[:14]}"
        if active_id is None:
            return BridgeResultEnvelope(
                command_id=command_id,
                status="error",
                output={"bridge_offline": True},
                error_message=(
                    "Windows Bridge is offline. Start windows_bridge on your Windows 11 laptop "
                    "to execute local commands."
                ),
            )

        ws = self._sockets.get(active_id)
        if ws is None:
            return BridgeResultEnvelope(
                command_id=command_id,
                status="error",
                output={"bridge_offline": True},
                error_message="Windows Bridge socket unavailable.",
            )

        envelope = BridgeCommandEnvelope(
            command_id=command_id,
            approval_id=approval_id,
            command_type=command_type,
            target=target,
            arguments=arguments or {},
        )
        loop = asyncio.get_running_loop()
        future: asyncio.Future[BridgeResultEnvelope] = loop.create_future()
        self._pending_futures[command_id] = future
        self._future_to_bridge[command_id] = active_id

        effective_timeout = timeout_seconds or self._settings.bridge_command_timeout_seconds
        try:
            await ws.send_json(envelope.model_dump(mode="json"))
            return await asyncio.wait_for(future, timeout=effective_timeout)
        except TimeoutError:
            return BridgeResultEnvelope(
                command_id=command_id,
                status="error",
                output={"timed_out": True},
                error_message=f"Windows Bridge command timed out after {effective_timeout:.0f}s.",
            )
        except Exception as exc:
            logger.warning("Bridge command '%s' failed on WS: %s", command_id, exc)
            await self.detach_ws(bridge_id=active_id)
            return BridgeResultEnvelope(
                command_id=command_id,
                status="error",
                error_message=f"WebSocket dispatch error: {exc}",
            )
        finally:
            self._pending_futures.pop(command_id, None)
            self._future_to_bridge.pop(command_id, None)

    def resolve_result(self, payload: dict[str, Any]) -> bool:
        """Complete an awaiting command future from an incoming BridgeResult frame."""
        parsed = BridgeResultEnvelope.model_validate(payload)
        future = self._pending_futures.get(parsed.command_id)
        if future is not None and not future.done():
            future.set_result(parsed)
            return True
        return False

    @staticmethod
    def _to_bridge_out(doc: dict[str, Any]) -> BridgeOut:
        return BridgeOut(
            bridge_id=doc["bridge_id"],
            name=doc["name"],
            hostname=doc.get("hostname"),
            capabilities=doc.get("capabilities", []),
            status=doc.get("status", "offline"),
            last_seen_at=doc.get("last_seen_at"),
            created_at=doc["created_at"],
        )
