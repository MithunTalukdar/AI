"""MongoDB Atlas AsyncMongoClient manager."""

import logging
from typing import Any

import certifi
from pymongo import AsyncMongoClient
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.db.indexes import ensure_indexes

logger = logging.getLogger(__name__)


class MongoDatabaseManager:
    """Manages AsyncMongoClient lifecycle and typed collection access."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: AsyncMongoClient[dict[str, Any]] | None = None
        self._db: AsyncDatabase[dict[str, Any]] | None = None
        self._indexes_ensured = False

    async def connect(self) -> None:
        """Initialize AsyncMongoClient, verify connectivity, and create indexes."""
        uri = self._settings.require_mongodb_uri()
        kwargs: dict[str, Any] = {"serverSelectionTimeoutMS": 8000}
        if uri.startswith("mongodb+srv://") or "tls=true" in uri.lower():
            kwargs["tlsCAFile"] = certifi.where()

        self._client = AsyncMongoClient(uri, **kwargs)
        self._db = self._client[self._settings.mongodb_db_name]
        try:
            await self._client.admin.command("ping")
            await ensure_indexes(self._db)
            self._indexes_ensured = True
        except PyMongoError as exc:
            logger.error(
                "MongoDB Atlas unavailable at startup (%s). "
                "Verify your current IP address is allowed in MongoDB Atlas Network Access.",
                exc,
            )

    async def close(self) -> None:
        """Close the MongoDB client cleanly."""
        if self._client is not None:
            await self._client.close()
            self._client = None
            self._db = None
            self._indexes_ensured = False

    async def ping(self) -> bool:
        """Verify database reachability and lazily ensure indexes once reachable."""
        if self._client is None:
            return False
        try:
            await self._client.admin.command("ping")
            if not self._indexes_ensured and self._db is not None:
                await ensure_indexes(self._db)
                self._indexes_ensured = True
            return True
        except Exception:
            return False

    @property
    def db(self) -> Any:
        """Return active AsyncDatabase instance (or test double)."""
        if self._db is None:
            raise RuntimeError("Database is not initialized. Call connect() first.")
        return self._db

    @property
    def users(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["users"]

    @property
    def sessions(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["sessions"]

    @property
    def messages(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["messages"]

    @property
    def memories(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["memories"]

    @property
    def approvals(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["approvals"]

    @property
    def agent_activities(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["agent_activities"]

    @property
    def devices(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["devices"]

    @property
    def bridges(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["bridges"]

    @property
    def oauth_tokens(self) -> AsyncCollection[dict[str, Any]]:
        return self.db["oauth_tokens"]
