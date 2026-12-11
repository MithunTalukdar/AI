"""Tests for Two-Tier MongoDB Memory, Atlas $vectorSearch, and local cosine fallback."""

import pytest
from httpx import AsyncClient

from tests.conftest import InMemoryDatabaseManager


@pytest.mark.asyncio
async def test_indexes_created_for_messages_and_memories(
    db_manager: InMemoryDatabaseManager,
) -> None:
    message_index_names = {idx["name"] for idx in db_manager.messages.indexes}
    assert "idx_messages_session_created" in message_index_names

    memory_index_names = {idx["name"] for idx in db_manager.memories.indexes}
    assert "idx_memories_user_category" in memory_index_names


@pytest.mark.asyncio
async def test_memory_local_cosine_fallback_and_atlas_vector_search(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_manager: InMemoryDatabaseManager,
) -> None:
    # Store 3 distinct facts
    for fact, cat in [
        ("I always drink black espresso before coding.", "preference"),
        ("I prefer speaking Bengali with family.", "personal"),
        ("My backend stack uses Python and FastAPI.", "work"),
    ]:
        res = await client.post(
            "/api/v1/memories",
            headers=auth_headers,
            json={"fact": fact, "category": cat},
        )
        assert res.status_code == 201

    # 1. With Atlas index missing (default), search_memory falls back cleanly to local cosine
    assert db_manager.db.simulate_atlas_vector_search is False
    fallback_search = await client.post(
        "/api/v1/memories/search",
        headers=auth_headers,
        json={"query": "What coffee drink do I like?", "limit": 2},
    )
    assert fallback_search.status_code == 200
    payload = fallback_search.json()
    assert payload["search_mode"] == "local_cosine_fallback"
    assert len(payload["items"]) == 2
    assert "espresso" in payload["items"][0]["fact"].lower()

    # 2. When Atlas Vector Search index exists, search_memory uses $vectorSearch natively
    db_manager.db.simulate_atlas_vector_search = True
    atlas_search = await client.post(
        "/api/v1/memories/search",
        headers=auth_headers,
        json={"query": "Tell me about my Python code stack", "limit": 1},
    )
    assert atlas_search.status_code == 200
    atlas_payload = atlas_search.json()
    assert atlas_payload["search_mode"] == "atlas_vector_search"
    assert len(atlas_payload["items"]) == 1
    assert "fastapi" in atlas_payload["items"][0]["fact"].lower()


@pytest.mark.asyncio
async def test_memory_silent_empty_atlas_vector_search_falls_back(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_manager: InMemoryDatabaseManager,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When Atlas returns [] silently because index is missing/building, fall back cleanly."""
    from tests.conftest import InMemoryAsyncCursor

    res = await client.post(
        "/api/v1/memories",
        headers=auth_headers,
        json={"fact": "I drink black espresso every morning.", "category": "preference"},
    )
    assert res.status_code == 201

    async def empty_aggregate(pipeline: list[object]) -> InMemoryAsyncCursor:
        return InMemoryAsyncCursor([])

    monkeypatch.setattr(db_manager.memories, "aggregate", empty_aggregate)

    search_resp = await client.post(
        "/api/v1/memories/search",
        headers=auth_headers,
        json={"query": "coffee drink preference", "limit": 1},
    )
    assert search_resp.status_code == 200
    body = search_resp.json()
    assert body["search_mode"] == "local_cosine_fallback"
    assert len(body["items"]) == 1
    assert "espresso" in body["items"][0]["fact"].lower()
