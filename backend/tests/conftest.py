"""Shared test fixtures: async in-memory MongoDB double and deterministic Gemini fake."""

from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from google.genai import types
from httpx import ASGITransport, AsyncClient
from pymongo import ReturnDocument
from pymongo.errors import OperationFailure

from app.core.config import Settings
from app.db.indexes import ensure_indexes
from app.main import create_app
from app.services.memory_service import cosine_similarity


def _matches(doc: dict[str, Any], filt: dict[str, Any]) -> bool:
    for key, expected in filt.items():
        if doc.get(key) != expected:
            return False
    return True


@dataclass
class _DeleteResult:
    deleted_count: int


@dataclass
class _UpdateResult:
    matched_count: int
    modified_count: int


class InMemoryAsyncCursor:
    """Async cursor supporting .sort(), .limit(), and async iteration."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs
        self._sort_key: str | None = None
        self._sort_dir: int = 1
        self._limit: int | None = None
        self._idx = 0

    def sort(self, key: str, direction: int = 1) -> "InMemoryAsyncCursor":
        self._sort_key = key
        self._sort_dir = direction
        return self

    def limit(self, count: int) -> "InMemoryAsyncCursor":
        self._limit = count
        return self

    def _materialized(self) -> list[dict[str, Any]]:
        items = [deepcopy(d) for d in self._docs]
        if self._sort_key is not None:
            items.sort(
                key=lambda d: d.get(self._sort_key) or datetime.min.replace(tzinfo=UTC),
                reverse=(self._sort_dir == -1),
            )
        if self._limit is not None:
            items = items[: self._limit]
        return items

    def __aiter__(self) -> "InMemoryAsyncCursor":
        self._iter_items = self._materialized()
        self._idx = 0
        return self

    async def __anext__(self) -> dict[str, Any]:
        if self._idx >= len(self._iter_items):
            raise StopAsyncIteration
        item = self._iter_items[self._idx]
        self._idx += 1
        return item


class InMemoryAsyncCollection:
    """Async collection subset mimicking pymongo AsyncCollection."""

    def __init__(self, name: str, db: "InMemoryAsyncDatabase") -> None:
        self.name = name
        self._db = db
        self.docs: list[dict[str, Any]] = []
        self.indexes: list[dict[str, Any]] = []

    async def create_index(self, keys: list[tuple[str, int]], **kwargs: Any) -> str:
        name = str(kwargs.get("name") or f"idx_{len(self.indexes)}")
        self.indexes.append({"keys": keys, "name": name, "unique": bool(kwargs.get("unique"))})
        return name

    async def count_documents(self, filt: dict[str, Any], limit: int | None = None) -> int:
        count = sum(1 for d in self.docs if _matches(d, filt))
        return min(count, limit) if limit is not None else count

    async def insert_one(self, doc: dict[str, Any]) -> str:
        stored = deepcopy(doc)
        stored.setdefault("_id", uuid4().hex)
        self.docs.append(stored)
        return str(stored["_id"])

    async def find_one(self, filt: dict[str, Any]) -> dict[str, Any] | None:
        for d in self.docs:
            if _matches(d, filt):
                return deepcopy(d)
        return None

    def find(self, filt: dict[str, Any]) -> InMemoryAsyncCursor:
        matched = [d for d in self.docs if _matches(d, filt)]
        return InMemoryAsyncCursor(matched)

    async def update_one(
        self, filt: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> _UpdateResult:
        for d in self.docs:
            if _matches(d, filt):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        d[k] = deepcopy(v)
                return _UpdateResult(matched_count=1, modified_count=1)
        if upsert:
            new_doc = {k: deepcopy(v) for k, v in filt.items() if not k.startswith("$")}
            if "$set" in update:
                for k, v in update["$set"].items():
                    new_doc[k] = deepcopy(v)
            new_doc.setdefault("_id", uuid4().hex)
            self.docs.append(new_doc)
            return _UpdateResult(matched_count=0, modified_count=1)
        return _UpdateResult(matched_count=0, modified_count=0)

    async def delete_one(self, filt: dict[str, Any]) -> _DeleteResult:
        for idx, d in enumerate(self.docs):
            if _matches(d, filt):
                self.docs.pop(idx)
                return _DeleteResult(deleted_count=1)
        return _DeleteResult(deleted_count=0)

    async def delete_many(self, filt: dict[str, Any]) -> _DeleteResult:
        before = len(self.docs)
        self.docs = [d for d in self.docs if not _matches(d, filt)]
        return _DeleteResult(deleted_count=before - len(self.docs))

    async def find_one_and_update(
        self,
        filt: dict[str, Any],
        update: dict[str, Any],
        return_document: Any = ReturnDocument.AFTER,
    ) -> dict[str, Any] | None:
        for d in self.docs:
            if _matches(d, filt):
                before = deepcopy(d)
                if "$set" in update:
                    for k, v in update["$set"].items():
                        d[k] = deepcopy(v)
                return deepcopy(d) if return_document == ReturnDocument.AFTER else before
        return None

    async def find_one_and_delete(self, filt: dict[str, Any]) -> dict[str, Any] | None:
        for idx, d in enumerate(self.docs):
            if _matches(d, filt):
                removed = self.docs.pop(idx)
                return deepcopy(removed)
        return None

    async def aggregate(self, pipeline: list[dict[str, Any]]) -> InMemoryAsyncCursor:
        if pipeline and "$vectorSearch" in pipeline[0]:
            if not self._db.simulate_atlas_vector_search:
                raise OperationFailure(
                    "Atlas Vector Search index not found (simulated missing index)."
                )
            vs = pipeline[0]["$vectorSearch"]
            query_vec = vs["queryVector"]
            filt = vs.get("filter", {})
            limit = int(vs.get("limit", 5))
            scored: list[tuple[float, dict[str, Any]]] = []
            for d in self.docs:
                if not _matches(d, filt):
                    continue
                sim = cosine_similarity(query_vec, d.get("embedding", []))
                item = {
                    "memory_id": d["memory_id"],
                    "fact": d["fact"],
                    "category": d["category"],
                    "created_at": d["created_at"],
                    "score": round(sim, 6),
                }
                scored.append((sim, item))
            scored.sort(key=lambda pair: pair[0], reverse=True)
            return InMemoryAsyncCursor([item for _, item in scored[:limit]])
        return InMemoryAsyncCursor([])


class InMemoryAsyncDatabase:
    """Dictionary-backed async MongoDB database test double."""

    def __init__(self) -> None:
        self.simulate_atlas_vector_search = False
        self._collections: dict[str, InMemoryAsyncCollection] = {}

    def __getitem__(self, name: str) -> InMemoryAsyncCollection:
        if name not in self._collections:
            self._collections[name] = InMemoryAsyncCollection(name, self)
        return self._collections[name]


class InMemoryDatabaseManager:
    """Drop-in test replacement for MongoDatabaseManager."""

    def __init__(self) -> None:
        self.db = InMemoryAsyncDatabase()

    async def connect(self) -> None:
        await ensure_indexes(self.db)

    async def close(self) -> None:
        return None

    async def ping(self) -> bool:
        return True

    @property
    def users(self) -> InMemoryAsyncCollection:
        return self.db["users"]

    @property
    def sessions(self) -> InMemoryAsyncCollection:
        return self.db["sessions"]

    @property
    def messages(self) -> InMemoryAsyncCollection:
        return self.db["messages"]

    @property
    def memories(self) -> InMemoryAsyncCollection:
        return self.db["memories"]

    @property
    def approvals(self) -> InMemoryAsyncCollection:
        return self.db["approvals"]

    @property
    def agent_activities(self) -> InMemoryAsyncCollection:
        return self.db["agent_activities"]

    @property
    def devices(self) -> InMemoryAsyncCollection:
        return self.db["devices"]

    @property
    def bridges(self) -> InMemoryAsyncCollection:
        return self.db["bridges"]

    @property
    def oauth_tokens(self) -> InMemoryAsyncCollection:
        return self.db["oauth_tokens"]


class FakeGeminiService:
    """Deterministic fake Gemini 4 Hydrogen + Embedding + Audio Transcription client."""

    def __init__(self) -> None:
        self.scripted_responses: list[types.GenerateContentResponse] = []
        self.recorded_contents: list[list[types.Content]] = []
        self.recorded_thinking_levels: list[str | None] = []
        self.transcribe_result: tuple[str, str, str] = (
            "Hello Jarvis, check my notes.",
            "en",
            "gemini-4-hydrogen",
        )

    def queue_text_response(self, text: str) -> None:
        self.scripted_responses.append(
            types.GenerateContentResponse(
                candidates=[
                    types.Candidate(
                        content=types.Content(
                            role="model",
                            parts=[types.Part.from_text(text=text)],
                        )
                    )
                ]
            )
        )

    def queue_function_call_response(
        self,
        calls: list[tuple[str, dict[str, Any]]],
        *,
        thought_signature: bytes = b"sig_gemini4_hydrogen_test",
    ) -> None:
        parts = [
            types.Part(
                function_call=types.FunctionCall(name=name, args=args),
                thought_signature=thought_signature,
            )
            for name, args in calls
        ]
        self.scripted_responses.append(
            types.GenerateContentResponse(
                candidates=[
                    types.Candidate(
                        content=types.Content(role="model", parts=parts)
                    )
                ]
            )
        )

    async def generate_with_tools(
        self,
        *,
        contents: list[types.Content],
        tools: list[types.Tool],
        system_instruction: str,
        thinking_level: str | None = None,
    ) -> types.GenerateContentResponse:
        self.recorded_contents.append(list(contents))
        self.recorded_thinking_levels.append(thinking_level)
        if not self.scripted_responses:
            return types.GenerateContentResponse(
                candidates=[
                    types.Candidate(
                        content=types.Content(
                            role="model",
                            parts=[types.Part.from_text(text="Default Jarvis test reply.")],
                        )
                    )
                ]
            )
        return self.scripted_responses.pop(0)

    async def embed_text(self, text: str) -> list[float]:
        """Deterministic topic-based 8-D vector so semantic tests are exact."""
        lower = text.lower()
        vec = [0.05] * 8
        if any(k in lower for k in ("coffee", "espresso", "latte", "drink")):
            vec[0] = 1.0
        if any(k in lower for k in ("bengali", "bangla", "dhaka", "kolkata")):
            vec[1] = 1.0
        if any(k in lower for k in ("python", "fastapi", "code", "project")):
            vec[2] = 1.0
        if any(k in lower for k in ("gym", "workout", "run", "health")):
            vec[3] = 1.0
        return vec

    async def transcribe_audio(
        self, audio_bytes: bytes, mime_type: str
    ) -> tuple[str, str, str]:
        return self.transcribe_result


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        jwt_secret="test-only-ephemeral-secret-key-at-least-32-bytes-long",
        gemini_api_key="test-only-dummy-gemini-key",
        gemini_thinking_level="low",
        gemini_voice_thinking_level="low",
        groq_api_key=None,
        llama_cloud_api_key=None,
        mongodb_uri="mongodb://localhost:27017",
        mongodb_db_name="jarvis_test",
        elevenlabs_api_key=None,
        default_tts_provider="auto",
        google_oauth_credentials_path=None,
        google_client_id=None,
        google_client_secret=None,
        bridge_secret=None,
    )


@pytest.fixture
async def db_manager() -> InMemoryDatabaseManager:
    manager = InMemoryDatabaseManager()
    await manager.connect()
    return manager


@pytest.fixture
def fake_gemini() -> FakeGeminiService:
    return FakeGeminiService()


@pytest.fixture
def test_app(
    test_settings: Settings,
    db_manager: InMemoryDatabaseManager,
    fake_gemini: FakeGeminiService,
) -> FastAPI:
    return create_app(
        settings_override=test_settings,
        db_manager_override=db_manager,
        gemini_service_override=fake_gemini,
    )


@pytest.fixture
async def client(test_app: FastAPI) -> AsyncClient:
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


@pytest.fixture
async def auth_headers(client: AsyncClient) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/setup",
        json={
            "username": "jarvis_owner",
            "password": "StrongMasterPassword123!",
            "pin": "4829",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
