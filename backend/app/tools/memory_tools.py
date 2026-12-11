"""Two-tier memory tools exposed to Gemini 4 Hydrogen."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.memory import MemoryCategory
from app.tools.registry import RegisteredTool, ToolContext, ToolRegistry


class SaveMemoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact: str = Field(
        ...,
        min_length=2,
        max_length=2000,
        description=(
            "A durable fact, preference, goal, or detail about the user to remember long-term."
        ),
    )
    category: MemoryCategory = Field(
        default="general",
        description="Category: preference, personal, work, health, project, or general.",
    )


class SearchMemoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Semantic search query describing what memory or preference to recall.",
    )
    category: MemoryCategory | None = Field(
        default=None,
        description="Optional category filter.",
    )
    limit: int = Field(default=5, ge=1, le=20, description="Maximum number of memories to return.")


class DeleteMemoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    memory_id: str = Field(
        ...,
        min_length=3,
        max_length=64,
        description="Identifier of the memory record to permanently remove.",
    )
    reason: str = Field(
        ...,
        min_length=2,
        max_length=300,
        description="Brief explanation of why this memory should be deleted.",
    )


async def _exec_save_memory(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = SaveMemoryInput.model_validate(args.model_dump())
    item = await ctx.memory_service.save_memory(
        user_id=ctx.user_id,
        fact=parsed.fact,
        category=parsed.category,
    )
    return {
        "status": "saved",
        "memory_id": item.memory_id,
        "fact": item.fact,
        "category": item.category,
    }


async def _exec_search_memory(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = SearchMemoryInput.model_validate(args.model_dump())
    result = await ctx.memory_service.search_memory(
        user_id=ctx.user_id,
        query=parsed.query,
        category=parsed.category,
        limit=parsed.limit,
    )
    return {
        "status": "ok",
        "search_mode": result.search_mode,
        "count": len(result.items),
        "memories": [
            {
                "memory_id": item.memory_id,
                "fact": item.fact,
                "category": item.category,
                "score": item.score,
            }
            for item in result.items
        ],
    }


async def _exec_delete_memory(args: BaseModel, ctx: ToolContext) -> dict[str, Any]:
    parsed = DeleteMemoryInput.model_validate(args.model_dump())
    deleted = await ctx.memory_service.delete_memory(
        user_id=ctx.user_id,
        memory_id=parsed.memory_id,
    )
    return {
        "status": "deleted",
        "memory_id": deleted.memory_id,
        "deleted_fact": deleted.fact,
        "reason": parsed.reason,
    }


def register_memory_tools(registry: ToolRegistry) -> None:
    """Register save_memory, search_memory, and approval-gated delete_memory."""
    registry.register(
        RegisteredTool(
            name="save_memory",
            description=(
                "Persist a long-term user fact, preference, habit, or important detail "
                "into semantic vector memory."
            ),
            parameters_model=SaveMemoryInput,
            executor=_exec_save_memory,
            requires_approval=False,
            risk_level="low",
            category="memory",
        )
    )
    registry.register(
        RegisteredTool(
            name="search_memory",
            description=(
                "Search the user's long-term semantic memory for previously stored facts, "
                "preferences, or context."
            ),
            parameters_model=SearchMemoryInput,
            executor=_exec_search_memory,
            requires_approval=False,
            risk_level="low",
            category="memory",
        )
    )
    registry.register(
        RegisteredTool(
            name="delete_memory",
            description=(
                "Permanently delete a stored long-term memory entry by memory_id. "
                "Requires explicit user approval."
            ),
            parameters_model=DeleteMemoryInput,
            executor=_exec_delete_memory,
            requires_approval=True,
            risk_level="medium",
            category="memory",
        )
    )
