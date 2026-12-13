"""MongoDB collection indexes for two-tier memory, auth, approvals, and devices."""

from typing import Any

from pymongo import ASCENDING, DESCENDING


async def ensure_indexes(db: Any) -> None:
    """Idempotently create required indexes across all collections."""
    # 1. Users collection (personal auth)
    await db["users"].create_index([("user_id", ASCENDING)], unique=True, name="idx_user_id_unique")
    await db["users"].create_index(
        [("username", ASCENDING)], unique=True, name="idx_username_unique"
    )

    # 2. Sessions collection
    await db["sessions"].create_index(
        [("session_id", ASCENDING)], unique=True, name="idx_session_id_unique"
    )
    await db["sessions"].create_index(
        [("user_id", ASCENDING), ("updated_at", DESCENDING)],
        name="idx_sessions_user_updated",
    )

    # 3. Short-term conversation messages (indexed by session_id and created_at)
    await db["messages"].create_index(
        [("message_id", ASCENDING)], unique=True, name="idx_message_id_unique"
    )
    await db["messages"].create_index(
        [("session_id", ASCENDING), ("created_at", ASCENDING)],
        name="idx_messages_session_created",
    )
    await db["messages"].create_index(
        [("user_id", ASCENDING), ("session_id", ASCENDING), ("created_at", ASCENDING)],
        name="idx_messages_user_session_created",
    )

    # 4. Long-term semantic memories
    await db["memories"].create_index(
        [("memory_id", ASCENDING)], unique=True, name="idx_memory_id_unique"
    )
    await db["memories"].create_index(
        [("user_id", ASCENDING), ("category", ASCENDING)],
        name="idx_memories_user_category",
    )
    await db["memories"].create_index(
        [("user_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_memories_user_created",
    )

    # 5. Human-in-the-Loop approvals
    await db["approvals"].create_index(
        [("approval_id", ASCENDING)], unique=True, name="idx_approval_id_unique"
    )
    await db["approvals"].create_index(
        [("user_id", ASCENDING), ("status", ASCENDING), ("created_at", DESCENDING)],
        name="idx_approvals_user_status_created",
    )

    # 6. Agent live activity log
    await db["agent_activities"].create_index(
        [("event_id", ASCENDING)], unique=True, name="idx_activity_event_id_unique"
    )
    await db["agent_activities"].create_index(
        [("user_id", ASCENDING), ("session_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_activity_user_session_created",
    )

    # 7. Registered mobile / companion devices (Phase 4 contract)
    await db["devices"].create_index(
        [("device_id", ASCENDING)], unique=True, name="idx_device_id_unique"
    )
    await db["devices"].create_index(
        [("user_id", ASCENDING), ("status", ASCENDING)],
        name="idx_devices_user_status",
    )

    # 8. Registered Windows Bridge agents (Phase 2)
    await db["bridges"].create_index(
        [("bridge_id", ASCENDING)], unique=True, name="idx_bridge_id_unique"
    )
    await db["bridges"].create_index(
        [("user_id", ASCENDING), ("status", ASCENDING)],
        name="idx_bridges_user_status",
    )

    # 9. Persistent OAuth tokens (Google Workspace, etc.)
    await db["oauth_tokens"].create_index(
        [("user_id", ASCENDING), ("provider", ASCENDING)],
        unique=True,
        name="idx_oauth_user_provider_unique",
    )
