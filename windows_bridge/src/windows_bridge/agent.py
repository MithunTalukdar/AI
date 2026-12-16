"""Windows 11 Bridge authenticated WebSocket agent and command dispatcher."""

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
from windows_bridge.executors.app_control import manage_window, open_app
from windows_bridge.executors.browser_control import (
    execute_browser_action,
    open_browser_tab,
)
from windows_bridge.executors.coding_agent import execute_antigravity_task
from windows_bridge.executors.file_control import (
    create_or_organize_file,
    open_file_or_folder,
    search_files,
)
from windows_bridge.executors.system_control import (
    execute_powershell,
    get_system_status,
    media_control,
    set_brightness,
    set_volume,
)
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
        caps = [
            "open_app",
            "manage_window",
            "open_browser_tab",
            "browser_action",
            "search_files",
            "open_file",
            "manage_file",
            "set_volume",
            "set_brightness",
            "media_control",
            "system_status",
            "run_powershell",
            "delegate_to_antigravity",
        ]
        if self._settings.wakeword_enabled:
            caps.append("wakeword_voice")
        return caps

    async def handle_command(self, command: BridgeCommand) -> BridgeResult:
        """Execute a validated BridgeCommand on this Windows 11 machine."""
        try:
            ctype = command.command_type
            args = command.arguments

            if ctype == "open_app":
                cmd_args = args.get("args") or []
                output = await asyncio.to_thread(
                    open_app,
                    command.target,
                    [str(a) for a in cmd_args],
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "manage_window":
                action = str(args.get("action") or command.target)
                app_name = str(args.get("app_name") or command.target)
                output = await asyncio.to_thread(manage_window, action, app_name)
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "open_browser_tab":
                target_url = (
                    args.get("url")
                    or (command.target if command.target != "__search__" else None)
                )
                output = await asyncio.to_thread(
                    open_browser_tab,
                    url=target_url,
                    search_query=args.get("search_query"),
                    engine=str(args.get("engine") or "google"),
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "browser_action":
                output = await execute_browser_action(
                    action=str(args.get("action") or command.target),
                    url=args.get("url"),
                    query=args.get("query"),
                    selector_or_text=args.get("selector_or_text"),
                    tab_query=args.get("tab_query"),
                    clear_previous=bool(args.get("clear_previous", True)),
                    settings=self._settings,
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "search_files":
                output = await asyncio.to_thread(
                    search_files,
                    command.target,
                    folder=str(args.get("folder") or "all"),
                    max_results=int(args.get("max_results") or 20),
                    settings=self._settings,
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "open_file":
                output = await asyncio.to_thread(
                    open_file_or_folder,
                    command.target,
                    open_in=str(args.get("open_in") or "default"),
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "manage_file":
                output = await asyncio.to_thread(
                    create_or_organize_file,
                    str(args.get("action") or "create"),
                    path=command.target,
                    content=args.get("content"),
                    destination=args.get("destination"),
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "set_volume":
                output = await asyncio.to_thread(
                    set_volume,
                    level=args.get("level"),
                    action=str(args.get("action") or "set"),
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "set_brightness":
                level = int(args.get("level") if args.get("level") is not None else command.target)
                output = await asyncio.to_thread(set_brightness, level=level)
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "media_control":
                output = await asyncio.to_thread(
                    media_control,
                    action=str(args.get("action") or command.target),
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype in {"system_status", "system_info"}:
                output = await asyncio.to_thread(get_system_status)
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            if ctype == "run_powershell":
                working_dir = args.get("working_dir")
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

            if ctype == "delegate_to_antigravity":
                task = str(args.get("task") or "")
                round_num = int(args.get("round") or 1)
                project_name = args.get("project_name")
                open_in_vscode = bool(args.get("open_in_vscode", True))
                output = await execute_antigravity_task(
                    task=task,
                    workspace_path=command.target if command.target != "__project__" else None,
                    project_name=str(project_name) if project_name else None,
                    round_num=round_num,
                    open_in_vscode=open_in_vscode,
                    settings=self._settings,
                )
                return BridgeResult(command_id=command.command_id, status="success", output=output)

            return BridgeResult(
                command_id=command.command_id,
                status="error",
                error_message=f"Unsupported command_type '{ctype}'.",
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
        secret = self._settings.get_bridge_secret()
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
                headers: dict[str, str] = {
                    "X-Bridge-Id": bridge_id,
                    "X-Bridge-Hostname": self._hostname,
                }
                if secret and token == secret:
                    headers["X-Bridge-Secret"] = secret
                else:
                    headers["X-Bridge-Token"] = token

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
