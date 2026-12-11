"""Long-term semantic memory schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MemoryCategory = Literal["preference", "personal", "work", "health", "project", "general"]


class MemoryCreateRequest(BaseModel):
    """Manual or tool-triggered long-term memory creation request."""

    model_config = ConfigDict(extra="forbid")

    fact: str = Field(..., min_length=2, max_length=2000)
    category: MemoryCategory = "general"

    @field_validator("fact")
    @classmethod
    def _clean_fact(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Memory fact must contain at least 2 characters.")
        return cleaned


class MemorySearchRequest(BaseModel):
    """Semantic search query against long-term memories."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, max_length=1000)
    category: MemoryCategory | None = None
    limit: int = Field(default=5, ge=1, le=20)


class MemoryItemOut(BaseModel):
    """Public memory record returned without raw embedding bloat."""

    memory_id: str
    fact: str
    category: MemoryCategory
    score: float | None = None
    created_at: datetime


class MemorySearchResponse(BaseModel):
    """Search result wrapper indicating whether Atlas Vector Search or local fallback ran."""

    items: list[MemoryItemOut]
    search_mode: Literal["atlas_vector_search", "local_cosine_fallback"]
