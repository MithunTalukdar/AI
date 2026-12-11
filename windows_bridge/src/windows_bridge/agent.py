"""Phase 2 Windows 11 Bridge authenticated WebSocket agent."""

import asyncio
import base64
import json
import logging
import socket
from typing import Any
from uuid import uuid4

import websockets
from websockets.exceptions import ConnectionClosed

from windows_bridge.config import BridgeSettings
from windows_bridge.executors.antigravity import execute_antigravity_task
from windows_bridge.executors.apps import launch_windows_app
from windows_bridge.executors.powershell import execute_powershell
from windows_bridge.protocol import (
    BridgeCommand,
    BridgeHeartbeat,
    BridgeResult,
    BridgeVoiceCommand,
)
from windows_bridge.wakeword import LocalWakeWordListener

logger = logging.getLogger(__name__)


class WindowsBridgeAgent:
    """Connects outbound to Jarvis backend over WS/WSS and dispatches approved local tools."""

    def __init__(self, settings: BridgeSettings) -> None:
        self._settings = settings
        self._hostname = socket.gethostname()
        self._active_ws: Any = None
        self._send_lock = asyncio.Lock()

    def capabilities(self) -> list[str]:
        caps = ["open_app", "run_powershell", "delegate_to_antigravity"]
        if self._settings.wakeword_enabled:
            caps.append("wakeword_voice")
        return caps

    async def handle_command(self, command: BridgeCommand) -> BridgeResult:
        """Execute a validated BridgeCommand on this Windows 11 machine."""
        try:
            if command.command_type == "open_app":
                args = command.arguments.get("args") or []
                output = await asyncio.to_thread(
                    launch_windows_app,
                    command.target,
                    [str(a) for a in args],
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if command.command_type == "run_powershell":
                working_dir = command.arguments.get("working_dir")
                output = await execute_powershell(
                    command.target,
                    working_dir=str(working_dir) if working_dir else None,
                    timeout_seconds=self._settings.powershell_timeout_seconds,
                )
                status = "success" if output.get("exit_code") == 0 else "error"
                err = output.get("stderr") if status == "error" else None
                return BridgeResult(
                    command_id=command.command_id,
                    status=status,
                    output=output,
                    error_message=err,
                )

            if command.command_type == "delegate_to_antigravity":
                task = str(command.arguments.get("task") or "")
                round_num = int(command.arguments.get("round") or 1)
                output = await execute_antigravity_task(
                    task=task,
                    workspace_path=command.target,
                    round_num=round_num,
                    settings=self._settings,
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if command.command_type == "system_info":
                output = await execute_powershell(
                    "Get-ComputerInfo | Select-Object CsName,OsName,OsVersion | ConvertTo-Json",
                    timeout_seconds=self._settings.powershell_timeout_seconds,
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            return BridgeResult(
                command_id=command.command_id,
                status="error",
                error_message=f"Unsupported command_type '{command.command_type}'.",
            )
        except Exception as exc:
            logger.exception("Bridge command '%s' failed: %s", command.command_id, exc)
            return BridgeResult(
                command_id=command.command_id,
                status="error",
                error_message=str(exc),
            )

    async def _send_json(self, payload: dict[str, Any]) -> None:
        ws = self._active_ws
        if ws is None:
            return
        async with self._send_lock:
            await ws.send(json.dumps(payload))

    async def _send_voice_capture(self, wav_bytes: bytes) -> None:
        if self._active_ws is None:
            logger.warning("Bridge offline; dropping captured wake-word audio.")
            return
        frame = BridgeVoiceCommand(
            request_id=f"voc_{uuid4().hex[:12]}",
            audio_base64=base64.b64encode(wav_bytes).decode("ascii"),
            mime_type="audio/wav",
        )
        await self._send_json(frame.model_dump(mode="json"))

    async def connect_and_serve(self, stop_event: asyncio.Event | None = None) -> None:
        """Connect with exponential backoff and run command + heartbeat + optional wake-word."""
        bridge_id, token = self._settings.require_credentials()
        stop = stop_event or asyncio.Event()

        wakeword_task: asyncio.Task[None] | None = None
        if self._settings.wakeword_enabled:
            listener = LocalWakeWordListener(
                model_name=self._settings.wakeword_model,
                threshold=self._settings.wakeword_threshold,
                cooldown_seconds=self._settings.wakeword_cooldown_seconds,
                max_capture_seconds=self._settings.wakeword_max_capture_seconds,
                silence_seconds=self._settings.wakeword_silence_seconds,
                on_voice_captured=self._send_voice_capture,
            )
            wakeword_task = asyncio.create_task(listener.run(stop))

        attempt = 0
        try:
            while not stop.is_set():
                headers = {
                    "X-Bridge-Id": bridge_id,
                    "X-Bridge-Token": token,
                }
                try:
                    logger.info(
                        "Connecting Windows Bridge '%s' to %s...",
                        bridge_id,
                        self._settings.jarvis_backend_ws_url,
                    )
                    async with websockets.connect(
                        self._settings.jarvis_backend_ws_url,
                        additional_headers=headers,
                        ping_interval=20,
                        ping_timeout=20,
                    ) as ws:
                        self._active_ws = ws
                        attempt = 0
                        connected_raw = await asyncio.wait_for(ws.recv(), timeout=10.0)
                        logger.info("Bridge connected: %s", connected_raw)

                        heartbeat_task = asyncio.create_task(self._heartbeat_loop(bridge_id, stop))
                        cmd_tasks: set[asyncio.Task[None]] = set()
                        try:
                            async for raw_msg in ws:
                                if stop.is_set():
                                    break
                                data = json.loads(raw_msg)
                                if not isinstance(data, dict):
                                    continue
                                msg_type = data.get("type")
                                if msg_type == "bridge_command":
                                    cmd = BridgeCommand.model_validate(data)
                                    t = asyncio.create_task(self._run_and_reply(cmd))
                                    cmd_tasks.add(t)
                                    t.add_done_callback(cmd_tasks.discard)
                                elif msg_type == "voice_reply":
                                    logger.info(
                                        "[Voice Reply] Transcript=%r | Reply=%s",
                                        data.get("transcript"),
                                        data.get("reply_text"),
                                    )
                        finally:
                            heartbeat_task.cancel()
                            for t in list(cmd_tasks):
                                t.cancel()
                            self._active_ws = None

                except (ConnectionClosed, OSError, TimeoutError, Exception) as exc:
                    self._active_ws = None
                    if stop.is_set():
                        break
                    delay = min(2**attempt, 30)
                    attempt += 1
                    logger.warning(
                        "Bridge connection lost (%s); reconnecting in %ds...", exc, delay
                    )
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=delay)
                    except TimeoutError:
                        pass
        finally:
            if wakeword_task is not None:
                wakeword_task.cancel()

    async def _run_and_reply(self, cmd: BridgeCommand) -> None:
        result = await self.handle_command(cmd)
        await self._send_json(result.model_dump(mode="json"))

    async def _heartbeat_loop(self, bridge_id: str, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await asyncio.sleep(self._settings.bridge_heartbeat_seconds)
                hb = BridgeHeartbeat(
                    device_id=bridge_id,
                    hostname=self._hostname,
                    capabilities=self.capabilities(),
                )
                await self._send_json(hb.model_dump(mode="json"))
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug("Heartbeat send error: %s", exc)
                break
