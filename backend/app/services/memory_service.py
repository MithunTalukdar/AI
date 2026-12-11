"""Two-tier memory service (short-term chat history + long-term vector memory)."""

import asyncio
import logging
import math
from datetime import UTC, datetime
from typing import Any, Literal, Protocol
from uuid import uuid4

from pymongo.errors import OperationFailure, PyMongoError

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.db.mongo import MongoDatabaseManager
from app.schemas.chat import ChatMessageOut, SessionSummary
from app.schemas.memory import MemoryCategory, MemoryItemOut, MemorySearchResponse

logger = logging.getLogger(__name__)


class EmbeddingProvider(Protocol):
    """Protocol for embedding text into dense vectors."""

    async def embed_text(self, text: str) -> list[float]:
        """Generate embedding vector for text."""


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity safely without external array dependencies."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class MemoryService:
    """Handles MongoDB short-term messages and Atlas Vector Search long-term memories."""

    def __init__(
        self,
        db: MongoDatabaseManager,
        settings: Settings,
        embedder: EmbeddingProvider,
    ) -> None:
        self._db = db
        self._settings = settings
        self._embedder = embedder
        self._vector_fallback_warned = False

    # ------------------------------------------------------------------
    # Tier 1: Short-term Sessions & Conversation Messages
    # ------------------------------------------------------------------

    async def create_session(
        self, *, user_id: str, title: str = "New Conversation"
    ) -> SessionSummary:
        """Create a new chat session for the user."""
        now = datetime.now(UTC)
        session_id = f"sess_{uuid4().hex[:16]}"
        doc = {
            "session_id": session_id,
            "user_id": user_id,
            "title": title,
            "last_message_preview": "",
            "created_at": now,
            "updated_at": now,
        }
        await self._db.sessions.insert_one(doc)
        return SessionSummary(
            session_id=session_id,
            title=title,
            last_message_preview="",
            created_at=now,
            updated_at=now,
        )

    async def ensure_session(
        self,
        *,
        user_id: str,
        session_id: str | None,
        initial_title_source: str | None = None,
    ) -> SessionSummary:
        """Fetch an existing session owned by user_id or create a fresh one."""
        if session_id:
            existing = await self._db.sessions.find_one(
                {"session_id": session_id, "user_id": user_id}
            )
            if existing is None:
                raise NotFoundError(f"Session '{session_id}' not found.")
            existing.pop("_id", None)
            existing.pop("user_id", None)
            return SessionSummary.model_validate(existing)

        title = "New Conversation"
        if initial_title_source:
            cleaned = " ".join(initial_title_source.strip().split())
            if cleaned:
                title = cleaned[:48] + ("..." if len(cleaned) > 48 else "")
        return await self.create_session(user_id=user_id, title=title)

    async def list_sessions(self, *, user_id: str, limit: int = 30) -> list[SessionSummary]:
        """List recent sessions ordered newest-updated first."""
        cursor = self._db.sessions.find({"user_id": user_id}).sort("updated_at", -1).limit(limit)
        sessions: list[SessionSummary] = []
        async for doc in cursor:
            doc.pop("_id", None)
            doc.pop("user_id", None)
            sessions.append(SessionSummary.model_validate(doc))
        return sessions

    async def delete_session(self, *, user_id: str, session_id: str) -> None:
        """Delete a session and its associated messages."""
        result = await self._db.sessions.delete_one({"session_id": session_id, "user_id": user_id})
        if result.deleted_count == 0:
            raise NotFoundError(f"Session '{session_id}' not found.")
        await self._db.messages.delete_many({"session_id": session_id, "user_id": user_id})

    async def add_message(
        self,
        *,
        user_id: str,
        session_id: str,
        role: Literal["user", "assistant", "tool", "system"],
        content: str,
        tool_name: str | None = None,
        approval_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ChatMessageOut:
        """Append a short-term message and update parent session metadata."""
        now = datetime.now(UTC)
        msg = ChatMessageOut(
            message_id=f"msg_{uuid4().hex[:20]}",
            session_id=session_id,
            role=role,
            content=content,
            tool_name=tool_name,
            approval_id=approval_id,
            metadata=metadata or {},
            created_at=now,
        )
        doc = msg.model_dump()
        doc["user_id"] = user_id
        preview = " ".join(content.strip().split())[:100]
        await asyncio.gather(
            self._db.messages.insert_one(doc),
            self._db.sessions.update_one(
                {"session_id": session_id, "user_id": user_id},
                {"$set": {"updated_at": now, "last_message_preview": preview}},
            ),
        )
        return msg

    async def get_recent_messages(
        self,
        *,
        user_id: str,
        session_id: str,
        limit: int | None = None,
    ) -> list[ChatMessageOut]:
        """Return chronological conversation history (newest N items ordered oldest->newest)."""
        effective_limit = limit or self._settings.short_term_history_limit
        cursor = (
            self._db.messages.find({"user_id": user_id, "session_id": session_id})
            .sort("created_at", -1)
            .limit(effective_limit)
        )
        items: list[ChatMessageOut] = []
        async for doc in cursor:
            doc.pop("_id", None)
            doc.pop("user_id", None)
            items.append(ChatMessageOut.model_validate(doc))
        items.reverse()
        return items

    # ------------------------------------------------------------------
    # Tier 2: Long-Term Semantic Memories (Atlas $vectorSearch + Fallback)
    # ------------------------------------------------------------------

    async def save_memory(
        self,
        *,
        user_id: str,
        fact: str,
        category: MemoryCategory = "general",
    ) -> MemoryItemOut:
        """Embed a long-term user fact and store it in MongoDB memories collection."""
        embedding = await self._embedder.embed_text(fact)
        now = datetime.now(UTC)
        memory_id = f"mem_{uuid4().hex[:16]}"
        doc = {
            "memory_id": memory_id,
            "user_id": user_id,
            "fact": fact,
            "category": category,
            "embedding": embedding,
            "created_at": now,
            "updated_at": now,
        }
        await self._db.memories.insert_one(doc)
        return MemoryItemOut(
            memory_id=memory_id,
            fact=fact,
            category=category,
            score=1.0,
            created_at=now,
        )

    async def search_memory(
        self,
        *,
        user_id: str,
        query: str,
        category: MemoryCategory | None = None,
        limit: int = 5,
    ) -> MemorySearchResponse:
        """Query long-term memories via Atlas $vectorSearch with local cosine fallback."""
        query_embedding = await self._embedder.embed_text(query)

        vector_filter: dict[str, Any] = {"user_id": user_id}
        if category is not None:
            vector_filter["category"] = category

        pipeline = [
            {
                "$vectorSearch": {
                    "index": self._settings.atlas_vector_index_name,
                    "path": "embedding",
                    "queryVector": query_embedding,
                    "numCandidates": max(limit * 12, 60),
                    "limit": limit,
                    "filter": vector_filter,
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "memory_id": 1,
                    "fact": 1,
                    "category": 1,
                    "created_at": 1,
                    "score": {"$meta": "vectorSearchScore"},
                }
            },
        ]

        try:
            cursor = await self._db.memories.aggregate(pipeline)
            items: list[MemoryItemOut] = []
            async for doc in cursor:
                items.append(MemoryItemOut.model_validate(doc))

            # Atlas returns [] instead of raising OperationFailure when the Vector Search
            # index has not been created yet or is still building; fall back if docs exist.
            if not items and await self._db.memories.find_one(vector_filter) is not None:
                if not self._vector_fallback_warned:
                    logger.warning(
                        "Atlas Vector Search returned 0 results while memories exist "
                        "(index '%s' may not be created yet). "
                        "Using local cosine similarity fallback.",
                        self._settings.atlas_vector_index_name,
                    )
                    self._vector_fallback_warned = True
                fallback_items = await self._local_cosine_search(
                    user_id=user_id,
                    query_embedding=query_embedding,
                    category=category,
                    limit=limit,
                )
                return MemorySearchResponse(
                    items=fallback_items,
                    search_mode="local_cosine_fallback",
                )

            return MemorySearchResponse(items=items, search_mode="atlas_vector_search")
        except (OperationFailure, PyMongoError, NotImplementedError) as exc:
            if not self._vector_fallback_warned:
                logger.warning(
                    "MongoDB Atlas Vector Search unavailable (%s). "
                    "Using local cosine similarity fallback.",
                    exc,
                )
                self._vector_fallback_warned = True
            items = await self._local_cosine_search(
                user_id=user_id,
                query_embedding=query_embedding,
                category=category,
                limit=limit,
            )
            return MemorySearchResponse(items=items, search_mode="local_cosine_fallback")

    async def _local_cosine_search(
        self,
        *,
        user_id: str,
        query_embedding: list[float],
        category: MemoryCategory | None,
        limit: int,
    ) -> list[MemoryItemOut]:
        """Fallback semantic search when Atlas Vector Search index is not yet created."""
        query: dict[str, Any] = {"user_id": user_id}
        if category is not None:
            query["category"] = category

        cursor = self._db.memories.find(query)
        scored: list[tuple[float, MemoryItemOut]] = []
        async for doc in cursor:
            embedding = doc.get("embedding") or []
            sim = cosine_similarity(query_embedding, embedding)
            item = MemoryItemOut(
                memory_id=doc["memory_id"],
                fact=doc["fact"],
                category=doc["category"],
                score=round(sim, 6),
                created_at=doc["created_at"],
            )
            scored.append((sim, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]

    async def list_memories(
        self,
        *,
        user_id: str,
        category: MemoryCategory | None = None,
        limit: int = 50,
    ) -> list[MemoryItemOut]:
        """List stored long-term memories without raw vector arrays."""
        query: dict[str, Any] = {"user_id": user_id}
        if category is not None:
            query["category"] = category

        cursor = self._db.memories.find(query).sort("created_at", -1).limit(limit)
        items: list[MemoryItemOut] = []
        async for doc in cursor:
            items.append(
                MemoryItemOut(
                    memory_id=doc["memory_id"],
                    fact=doc["fact"],
                    category=doc["category"],
                    score=None,
                    created_at=doc["created_at"],
                )
            )
        return items

    async def delete_memory(self, *, user_id: str, memory_id: str) -> MemoryItemOut:
        """Delete a long-term memory owned by user_id."""
        doc = await self._db.memories.find_one_and_delete(
            {"memory_id": memory_id, "user_id": user_id}
        )
        if doc is None:
            raise NotFoundError(f"Memory '{memory_id}' not found.")
        return MemoryItemOut(
            memory_id=doc["memory_id"],
            fact=doc["fact"],
            category=doc["category"],
            score=None,
            created_at=doc["created_at"],
        )
