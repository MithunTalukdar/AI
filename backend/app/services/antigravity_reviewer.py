"""Antigravity delegation coordinator with a max 2-round Gemini brain review loop."""

import json
import logging
from typing import Any, Protocol

from google.genai import types

from app.core.config import Settings
from app.schemas.bridge import BridgeResultEnvelope
from app.services.bridge_service import BridgeService
from app.services.event_bus import EventBus

logger = logging.getLogger(__name__)


class ReviewModelCaller(Protocol):
    """Protocol matching GeminiService.generate_with_tools."""

    async def generate_with_tools(
        self,
        *,
        contents: list[types.Content],
        tools: list[types.Tool],
        system_instruction: str,
    ) -> types.GenerateContentResponse:
        """Call Gemini model."""


class AntigravityReviewer:
    """Runs delegate_to_antigravity on Windows Bridge with up to 2 Gemini review rounds."""

    def __init__(
        self,
        *,
        settings: Settings,
        model_caller: ReviewModelCaller,
        bridge_service: BridgeService,
        event_bus: EventBus,
    ) -> None:
        self._settings = settings
        self._model = model_caller
        self._bridge = bridge_service
        self._bus = event_bus

    async def delegate_with_review(
        self,
        *,
        user_id: str,
        session_id: str,
        task: str,
        workspace_path: str | None = None,
        project_name: str | None = None,
        open_in_vscode: bool = True,
        approval_id: str,
    ) -> dict[str, Any]:
        """Dispatch Antigravity task and run a capped max-2-round review with Gemini."""
        max_rounds = min(self._settings.bridge_max_review_rounds, 2)
        rounds_log: list[dict[str, Any]] = []
        current_task = task
        final_summary = ""
        final_passed = False
        target_label = workspace_path or project_name or "__project__"

        for round_num in range(1, max_rounds + 1):
            await self._bus.emit(
                user_id=user_id,
                session_id=session_id,
                event_type="tool_started",
                title=f"Antigravity Round {round_num}/{max_rounds}: running in workspace",
                detail={
                    "workspace_path": workspace_path,
                    "project_name": project_name,
                    "round": round_num,
                },
                status="running",
            )

            bridge_res = await self._bridge.send_command(
                user_id=user_id,
                command_type="delegate_to_antigravity",
                target=workspace_path or "__project__",
                arguments={
                    "task": current_task,
                    "round": round_num,
                    "project_name": project_name,
                    "open_in_vscode": open_in_vscode,
                },
                approval_id=approval_id,
                timeout_seconds=self._settings.bridge_antigravity_timeout_seconds,
            )

            if bridge_res.output.get("bridge_offline"):
                return {
                    "status": "bridge_offline",
                    "workspace_path": target_label,
                    "rounds_executed": 0,
                    "message": bridge_res.error_message,
                }

            review = await self._review_round(
                original_task=task,
                workspace_path=str(bridge_res.output.get("workspace") or target_label),
                round_num=round_num,
                bridge_result=bridge_res,
            )
            rounds_log.append(
                {
                    "round": round_num,
                    "bridge_status": bridge_res.status,
                    "output": bridge_res.output,
                    "error_message": bridge_res.error_message,
                    "review_approved": review["approved"],
                    "review_feedback": review["feedback"],
                }
            )
            final_summary = review["summary"]
            final_passed = bool(review["approved"])

            if bridge_res.status == "error" and not bridge_res.output.get("retryable", True):
                break

            if final_passed or round_num >= max_rounds:
                break

            await self._bus.emit(
                user_id=user_id,
                session_id=session_id,
                event_type="thinking",
                title="Gemini review requested Round 2 refinement",
                detail={"round": round_num, "feedback": review["feedback"]},
                status="running",
            )
            current_task = (
                f"{task}\n\n"
                f"[Gemini Brain Review Feedback from Round {round_num}]:\n"
                f"{review['feedback']}\n"
                "Please address the feedback above concisely inside the workspace."
            )

        resolved_workspace = (
            str(rounds_log[-1]["output"].get("workspace"))
            if rounds_log and isinstance(rounds_log[-1].get("output"), dict)
            and rounds_log[-1]["output"].get("workspace")
            else target_label
        )
        return {
            "status": "completed" if final_passed else "completed_with_warnings",
            "workspace_path": resolved_workspace,
            "rounds_executed": len(rounds_log),
            "review_passed": final_passed,
            "summary": final_summary,
            "rounds": rounds_log,
        }

    async def _review_round(
        self,
        *,
        original_task: str,
        workspace_path: str,
        round_num: int,
        bridge_result: BridgeResultEnvelope,
    ) -> dict[str, Any]:
        """Ask Gemini brain to review the Antigravity CLI execution result."""
        review_prompt = (
            f"You are reviewing Round {round_num} of an automated coding delegation.\n"
            f"Original Task: {original_task}\n"
            f"Workspace Path: {workspace_path}\n"
            f"Execution Status: {bridge_result.status}\n"
            f"Error Message: {bridge_result.error_message or 'None'}\n"
            f"Executor Output JSON:\n{json.dumps(bridge_result.output, indent=2)[:6000]}\n\n"
            "Evaluate whether the task appears satisfactorily completed or if another round "
            "of edits is needed. Return ONLY valid JSON with keys:\n"
            '- "approved": boolean\n'
            '- "feedback": string (fix instructions if approved=false, else brief praise)\n'
            '- "summary": string (concise user-facing summary of changes made and state)'
        )
        try:
            resp = await self._model.generate_with_tools(
                contents=[
                    types.Content(
                        role="user",
                        parts=[types.Part.from_text(text=review_prompt)],
                    )
                ],
                tools=[],
                system_instruction=(
                    "You are Jarvis's strict code-review verifier. Respond ONLY with valid JSON."
                ),
            )
            parsed = self._parse_review_json(
                (resp.text or "").strip(),
                fallback_summary=self._fallback_summary(bridge_result),
                default_approved=(bridge_result.status == "success"),
            )
            return parsed
        except Exception as exc:
            logger.warning("Gemini review call failed on round %d: %s", round_num, exc)
            return {
                "approved": bridge_result.status == "success",
                "feedback": bridge_result.error_message or "Automatic fallback review.",
                "summary": self._fallback_summary(bridge_result),
            }

    @staticmethod
    def _parse_review_json(
        raw_text: str,
        *,
        fallback_summary: str,
        default_approved: bool,
    ) -> dict[str, Any]:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            cleaned = "\n".join(line for line in lines if not line.startswith("```")).strip()
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return {
                    "approved": bool(data.get("approved", default_approved)),
                    "feedback": str(data.get("feedback", "")).strip(),
                    "summary": str(data.get("summary", fallback_summary)).strip()
                    or fallback_summary,
                }
        except json.JSONDecodeError:
            pass
        return {
            "approved": default_approved,
            "feedback": "",
            "summary": raw_text or fallback_summary,
        }

    @staticmethod
    def _fallback_summary(bridge_result: BridgeResultEnvelope) -> str:
        if bridge_result.output.get("summary"):
            return str(bridge_result.output["summary"])
        if bridge_result.error_message:
            return f"Execution returned {bridge_result.status}: {bridge_result.error_message}"
        return f"Antigravity delegation finished with status '{bridge_result.status}'."
