"""Gemini 4 Hydrogen Orchestrator with tool loop & Human-in-the-Loop pause/resume."""

import asyncio
import logging
from typing import Any, Literal, Protocol

from google.genai import types

from app.core.config import Settings
from app.core.exceptions import ExternalServiceError
from app.schemas.approval import ApprovalRequestOut
from app.schemas.chat import ApprovalDecisionResponse, ChatTurnResponse
from app.schemas.events import AgentActivityOut
from app.services.antigravity_reviewer import AntigravityReviewer
from app.services.approval_service import ApprovalService
from app.services.bridge_service import BridgeService
from app.services.device_service import DeviceService
from app.services.event_bus import EventBus
from app.services.google_service import GoogleWorkspaceService
from app.services.memory_service import MemoryService
from app.tools.registry import ToolContext, ToolRegistry

logger = logging.getLogger(__name__)

JARVIS_SYSTEM_INSTRUCTION = (
    "You are Jarvis, a proactive, calm, technically precise personal AI Assistant.\n"
    "You run inside the Jarvis Master App across the owner's Windows 11 laptop and "
    "Android phone PWA.\n\n"
    "Action-First Routing & Reliability Rules:\n"
    "1. Execute First, Never Pretend: When the user asks to open an app, website, email, search, "
    "file, or PC setting, ALWAYS invoke the required tool first and inspect its returned result. "
    "Never claim 'I opened it' or 'খুলে দিয়েছি' unless the tool response returned "
    "`status == 'success'` without `error` or `bridge_offline`.\n"
    "2. Clear Gmail Disambiguation:\n"
    "   - Open Gmail visually ('open Gmail', 'show Gmail tab', 'জিমেইল খোলো', 'জিমেইল দেখাও') -> "
    "call `open_browser_tab(url='https://mail.google.com')`.\n"
    "   - Read/check inbox ('read my emails', 'check inbox', 'কী মেইল এসেছে বলো') -> "
    "call `read_recent_emails` (Gmail API).\n"
    "3. Windows 11 & Chrome Control: Use `open_browser_tab` for websites/shortcuts ('gmail', "
    "'youtube', 'google', 'github', 'chatgpt', 'drive', 'calendar') or searches; `browser_control` "
    "for live CDP 9222 tab switching/closing/cyan highlighting; `open_app` / `manage_window` for "
    "apps & windows; `search_files` / `open_file_or_folder` / `create_or_organize_file` for files; "
    "`set_volume` / `set_brightness` / `media_control` / `get_system_status` / `run_powershell` "
    "for PC controls; and `delegate_to_antigravity` for coding projects.\n"
    "4. Honest Short Error Reporting: If any tool returns `status == 'error'`, `bridge_offline`, "
    "or a CDP 9222 notice, immediately state that exact short reason in English or Bengali.\n"
    "5. Long-Term Memory: Proactively call `search_memory` when personal facts/preferences help, "
    "and `save_memory` for durable user preferences.\n"
    "6. Human-in-the-Loop Safety: Deleting/overwriting/moving files, closing windows, coding "
    "delegation, and destructive PowerShell commands require explicit user approval.\n"
    "7. Bilingual Conciseness: Reply in 1-3 crisp spoken sentences matching the user's language "
    "(English, Bengali, or mixed Bengali-English)."
)

DIRECT_AUDIO_TURN_PROMPT = (
    "Listen directly to the attached user voice recording (English, Bengali, or mixed "
    "Bengali-English). If it contains ONLY silence, noise, or no clear request, output EXACTLY "
    "`[NO_SPEECH]` with zero tool calls. Otherwise, follow all Action-First routing rules, call "
    "needed tools immediately, verify success, and give a concise spoken reply in the user's "
    "spoken language."
)


class ModelCaller(Protocol):
    """Protocol implemented by GeminiService (allows easy deterministic mocking in tests)."""

    async def generate_with_tools(
        self,
        *,
        contents: list[types.Content],
        tools: list[types.Tool],
        system_instruction: str,
        thinking_level: str | None = None,
    ) -> types.GenerateContentResponse:
        """Invoke model with tools."""


class JarvisOrchestrator:
    """Coordinates Gemini 4 Hydrogen reasoning, tool execution, memory, and HITL approvals."""

    def __init__(
        self,
        *,
        settings: Settings,
        model_caller: ModelCaller,
        registry: ToolRegistry,
        memory_service: MemoryService,
        approval_service: ApprovalService,
        device_service: DeviceService,
        event_bus: EventBus,
        bridge_service: BridgeService | None = None,
        antigravity_reviewer: AntigravityReviewer | None = None,
        google_service: GoogleWorkspaceService | None = None,
    ) -> None:
        self._settings = settings
        self._model = model_caller
        self._registry = registry
        self._memory = memory_service
        self._approvals = approval_service
        self._devices = device_service
        self._bus = event_bus
        self._bridge = bridge_service
        self._antigravity = antigravity_reviewer
        self._google = google_service

    async def run_turn(
        self,
        *,
        user_id: str,
        session_id: str | None,
        user_message: str,
        thinking_level: str | None = None,
    ) -> ChatTurnResponse:
        """Handle a new user message through the multi-turn Gemini 4 Hydrogen loop."""
        if session_id:
            session, prior_messages = await asyncio.gather(
                self._memory.ensure_session(
                    user_id=user_id,
                    session_id=session_id,
                    initial_title_source=user_message,
                ),
                self._memory.get_recent_messages(
                    user_id=user_id,
                    session_id=session_id,
                ),
            )
        else:
            session = await self._memory.ensure_session(
                user_id=user_id,
                session_id=None,
                initial_title_source=user_message,
            )
            prior_messages = []

        await self._memory.add_message(
            user_id=user_id,
            session_id=session.session_id,
            role="user",
            content=user_message,
        )

        contents = self._build_contents(prior_messages, user_message)
        activities: list[AgentActivityOut] = []
        return await self._run_agent_loop(
            user_id=user_id,
            session_id=session.session_id,
            contents=contents,
            activities=activities,
            thinking_level=thinking_level,
        )

    async def run_audio_turn(
        self,
        *,
        user_id: str,
        session_id: str | None,
        audio_bytes: bytes,
        mime_type: str,
        thinking_level: str | None = None,
    ) -> tuple[str, ChatTurnResponse | None]:
        """Process raw voice audio directly via gemini-4-hydrogen in one multimodal loop."""
        prior_messages = (
            await self._memory.get_recent_messages(user_id=user_id, session_id=session_id)
            if session_id
            else []
        )
        contents = self._build_history_contents(prior_messages)
        contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                    types.Part.from_text(text=DIRECT_AUDIO_TURN_PROMPT),
                ],
            )
        )

        effective_thinking = thinking_level or self._settings.gemini_voice_thinking_level
        tools = self._registry.gemini_tools()
        try:
            response = await self._model.generate_with_tools(
                contents=contents,
                tools=tools,
                system_instruction=JARVIS_SYSTEM_INSTRUCTION,
                thinking_level=effective_thinking,
            )
        except ExternalServiceError as exc:
            err_lower = str(exc).lower()
            if any(
                token in err_lower
                for token in ("empty, corrupted, or malformed", "unable to process input")
            ):
                logger.warning("Ignoring malformed/empty audio clip cleanly: %s", exc)
                return ("", None)
            raise
        function_calls = list(response.function_calls or [])
        raw_text = (response.text or "").strip()

        if not function_calls and (not raw_text or "[NO_SPEECH]" in raw_text.upper()):
            return ("", None)

        voice_label = "Voice Command"
        session = await self._memory.ensure_session(
            user_id=user_id,
            session_id=session_id,
            initial_title_source=voice_label,
        )
        await self._memory.add_message(
            user_id=user_id,
            session_id=session.session_id,
            role="user",
            content=voice_label,
        )

        activities: list[AgentActivityOut] = []
        if not function_calls:
            turn = await self._finalize_assistant_reply(
                user_id=user_id,
                session_id=session.session_id,
                final_text=raw_text or "Completed.",
                activities=activities,
            )
            return (voice_label, turn)

        if not response.candidates or response.candidates[0].content is None:
            raise ExternalServiceError("Gemini returned function calls without candidate content.")
        contents.append(response.candidates[0].content)

        batch = [
            {
                "name": call.name,
                "args": dict(call.args or {}),
                "call_id": getattr(call, "id", None),
            }
            for call in function_calls
            if call.name
        ]
        completed_parts: list[types.Part] = []
        paused_response = await self._process_tool_batch(
            user_id=user_id,
            session_id=session.session_id,
            contents=contents,
            batch=batch,
            completed_parts=completed_parts,
            activities=activities,
        )
        if paused_response is not None:
            return (voice_label, paused_response)

        contents.append(types.Content(role="user", parts=completed_parts))
        turn = await self._run_agent_loop(
            user_id=user_id,
            session_id=session.session_id,
            contents=contents,
            activities=activities,
            thinking_level=effective_thinking,
        )
        return (voice_label, turn)

    async def resolve_approval(
        self,
        *,
        user_id: str,
        approval_id: str,
        decision: Literal["approve", "reject"],
        reason: str | None = None,
    ) -> ApprovalDecisionResponse:
        """Resume a paused Gemini tool turn after user approves or rejects a gated tool."""
        approval_out, state = await self._approvals.decide_atomic(
            user_id=user_id,
            approval_id=approval_id,
            decision=decision,
            reason=reason,
        )
        session_id = approval_out.session_id
        activities: list[AgentActivityOut] = []

        contents = [types.Content.model_validate(item) for item in state["contents_snapshot"]]
        completed_parts = [types.Part.model_validate(p) for p in state["completed_parts"]]
        pending_call: dict[str, Any] = state["pending_call"]
        remaining_calls: list[dict[str, Any]] = list(state.get("remaining_calls", []))

        tool_name = str(pending_call["name"])
        tool_args = dict(pending_call.get("args") or {})
        call_id = pending_call.get("call_id")

        if decision == "approve":
            activities.append(
                await self._bus.emit(
                    user_id=user_id,
                    session_id=session_id,
                    event_type="approval_resolved",
                    title=f"Approved tool: {tool_name}",
                    detail={"approval_id": approval_id, "decision": "approved"},
                    status="success",
                )
            )
            activities.append(
                await self._bus.emit(
                    user_id=user_id,
                    session_id=session_id,
                    event_type="tool_started",
                    title=f"Executing {tool_name}",
                    detail={"tool_name": tool_name, "args": tool_args},
                    status="running",
                )
            )
            ctx = self._make_tool_context(
                user_id=user_id,
                session_id=session_id,
                approval_id=approval_id,
            )
            tool_result = await self._registry.execute(tool_name, tool_args, ctx)
            activities.append(
                await self._bus.emit(
                    user_id=user_id,
                    session_id=session_id,
                    event_type="tool_completed",
                    title=f"Completed {tool_name}",
                    detail={"tool_name": tool_name, "result": tool_result},
                    status="success" if "error" not in tool_result else "error",
                )
            )
        else:
            rejection_note = reason or "User declined this action."
            activities.append(
                await self._bus.emit(
                    user_id=user_id,
                    session_id=session_id,
                    event_type="approval_resolved",
                    title=f"Rejected tool: {tool_name}",
                    detail={
                        "approval_id": approval_id,
                        "decision": "rejected",
                        "reason": rejection_note,
                    },
                    status="rejected",
                )
            )
            tool_result = {
                "status": "rejected_by_user",
                "reason": rejection_note,
            }

        completed_parts.append(
            types.Part.from_function_response(
                name=tool_name,
                id=call_id,
                response=tool_result,
            )
        )

        paused_response = await self._process_tool_batch(
            user_id=user_id,
            session_id=session_id,
            contents=contents,
            batch=remaining_calls,
            completed_parts=completed_parts,
            activities=activities,
        )
        if paused_response is not None:
            return ApprovalDecisionResponse(approval=approval_out, turn_result=paused_response)

        contents.append(types.Content(role="user", parts=completed_parts))
        turn_result = await self._run_agent_loop(
            user_id=user_id,
            session_id=session_id,
            contents=contents,
            activities=activities,
        )
        return ApprovalDecisionResponse(approval=approval_out, turn_result=turn_result)

    async def _run_agent_loop(
        self,
        *,
        user_id: str,
        session_id: str,
        contents: list[types.Content],
        activities: list[AgentActivityOut],
        thinking_level: str | None = None,
    ) -> ChatTurnResponse:
        tools = self._registry.gemini_tools()

        for _ in range(self._settings.max_tool_iterations):
            activities.append(
                await self._bus.emit(
                    user_id=user_id,
                    session_id=session_id,
                    event_type="thinking",
                    title="Processing request...",
                    detail={
                        "thinking_level": thinking_level or self._settings.gemini_thinking_level,
                    },
                    status="running",
                )
            )

            response = await self._model.generate_with_tools(
                contents=contents,
                tools=tools,
                system_instruction=JARVIS_SYSTEM_INSTRUCTION,
                thinking_level=thinking_level,
            )

            function_calls = list(response.function_calls or [])
            if not function_calls:
                final_text = (response.text or "").strip() or "Completed."
                return await self._finalize_assistant_reply(
                    user_id=user_id,
                    session_id=session_id,
                    final_text=final_text,
                    activities=activities,
                )

            if not response.candidates or response.candidates[0].content is None:
                raise ExternalServiceError(
                    "Gemini returned function calls without candidate content."
                )

            # Preserve entire model Content object so thought_signature stays intact
            contents.append(response.candidates[0].content)

            batch = [
                {
                    "name": call.name,
                    "args": dict(call.args or {}),
                    "call_id": getattr(call, "id", None),
                }
                for call in function_calls
                if call.name
            ]
            completed_parts: list[types.Part] = []
            paused_response = await self._process_tool_batch(
                user_id=user_id,
                session_id=session_id,
                contents=contents,
                batch=batch,
                completed_parts=completed_parts,
                activities=activities,
            )
            if paused_response is not None:
                return paused_response

            contents.append(types.Content(role="user", parts=completed_parts))

        fallback_text = (
            "I reached the maximum number of consecutive tool steps for this turn. "
            "Please narrow the request or review the Activity log."
        )
        assistant_msg = await self._memory.add_message(
            user_id=user_id,
            session_id=session_id,
            role="assistant",
            content=fallback_text,
        )
        return ChatTurnResponse(
            session_id=session_id,
            status="completed",
            assistant_message=assistant_msg,
            pending_approvals=[],
            activities=activities,
        )

    async def _process_tool_batch(
        self,
        *,
        user_id: str,
        session_id: str,
        contents: list[types.Content],
        batch: list[dict[str, Any]],
        completed_parts: list[types.Part],
        activities: list[AgentActivityOut],
    ) -> ChatTurnResponse | None:
        """Execute safe tools in batch and pause cleanly if a tool requires user approval."""
        ctx = self._make_tool_context(user_id=user_id, session_id=session_id)

        for index, call in enumerate(batch):
            tool_name = str(call["name"])
            tool_args = dict(call.get("args") or {})
            call_id = call.get("call_id")
            tool = self._registry.get(tool_name)

            if tool is not None and tool.should_require_approval(tool_args):
                serialized_state = {
                    "contents_snapshot": [c.model_dump(mode="json") for c in contents],
                    "completed_parts": [p.model_dump(mode="json") for p in completed_parts],
                    "pending_call": call,
                    "remaining_calls": batch[index + 1 :],
                }
                approval: ApprovalRequestOut = await self._approvals.create_pending(
                    user_id=user_id,
                    session_id=session_id,
                    tool_name=tool_name,
                    tool_args=tool_args,
                    description=tool.description,
                    risk_level=tool.risk_level,
                    serialized_state=serialized_state,
                )
                activities.append(
                    await self._bus.emit(
                        user_id=user_id,
                        session_id=session_id,
                        event_type="approval_required",
                        title=f"Approval required: {tool_name}",
                        detail={
                            "approval": approval.model_dump(mode="json"),
                        },
                        status="awaiting_approval",
                    )
                )
                return ChatTurnResponse(
                    session_id=session_id,
                    status="awaiting_approval",
                    assistant_message=None,
                    pending_approvals=[approval],
                    activities=activities,
                )

            activities.append(
                await self._bus.emit(
                    user_id=user_id,
                    session_id=session_id,
                    event_type="tool_started",
                    title=f"Running {tool_name}",
                    detail={"tool_name": tool_name, "args": tool_args},
                    status="running",
                )
            )
            result = await self._registry.execute(tool_name, tool_args, ctx)
            activities.append(
                await self._bus.emit(
                    user_id=user_id,
                    session_id=session_id,
                    event_type="tool_completed",
                    title=f"Finished {tool_name}",
                    detail={"tool_name": tool_name, "result": result},
                    status="success" if "error" not in result else "error",
                )
            )
            completed_parts.append(
                types.Part.from_function_response(
                    name=tool_name,
                    id=call_id,
                    response=result,
                )
            )

        return None

    def _make_tool_context(
        self,
        *,
        user_id: str,
        session_id: str,
        approval_id: str | None = None,
    ) -> ToolContext:
        return ToolContext(
            user_id=user_id,
            session_id=session_id,
            memory_service=self._memory,
            device_service=self._devices,
            bridge_service=self._bridge,
            antigravity_reviewer=self._antigravity,
            google_service=self._google,
            approval_id=approval_id,
        )

    async def _finalize_assistant_reply(
        self,
        *,
        user_id: str,
        session_id: str,
        final_text: str,
        activities: list[AgentActivityOut],
    ) -> ChatTurnResponse:
        assistant_msg = await self._memory.add_message(
            user_id=user_id,
            session_id=session_id,
            role="assistant",
            content=final_text,
        )
        activities.append(
            await self._bus.emit(
                user_id=user_id,
                session_id=session_id,
                event_type="assistant_message",
                title="Response delivered",
                detail={
                    "message_id": assistant_msg.message_id,
                    "message": assistant_msg.model_dump(mode="json"),
                    "model_used": getattr(
                        self._model, "last_model_used", self._settings.gemini_model
                    ),
                },
                status="success",
            )
        )
        return ChatTurnResponse(
            session_id=session_id,
            status="completed",
            assistant_message=assistant_msg,
            pending_approvals=[],
            activities=activities,
        )

    @staticmethod
    def _build_history_contents(prior_messages: list[Any]) -> list[types.Content]:
        """Convert persisted MongoDB messages into Gemini Content turns."""
        contents: list[types.Content] = []
        for msg in prior_messages:
            if msg.role == "user":
                role = "user"
            elif msg.role == "assistant":
                role = "model"
            else:
                continue
            if not msg.content:
                continue
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg.content)],
                )
            )
        return contents

    @classmethod
    def _build_contents(
        cls, prior_messages: list[Any], current_message: str
    ) -> list[types.Content]:
        """Convert prior turns plus current text user message into Gemini Content turns."""
        contents = cls._build_history_contents(prior_messages)
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=current_message)],
            )
        )
        return contents
