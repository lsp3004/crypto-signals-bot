from typing import List, Optional
import aiosqlite
from .models import Subscriber
from utils.logger import get_logger

logger = get_logger(__name__)


class SubscribersRepo:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    async def upsert(self, chat_id: int, username: Optional[str] = None) -> None:
        """Insert a new subscriber or mark existing one as subscribed."""
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                """
                INSERT INTO subscribers (chat_id, username, subscribed)
                VALUES (?, ?, 1)
                ON CONFLICT(chat_id) DO UPDATE SET
                    subscribed = 1,
                    username   = excluded.username
                """,
                (chat_id, username),
            )
            await db.commit()
        # Username is PII — keep at DEBUG to avoid leaking it into INFO-level logs
        logger.debug("Subscriber upserted: chat_id=%s username=%s", chat_id, username)
        logger.info("Subscriber upserted: chat_id=%s", chat_id)

    async def unsubscribe(self, chat_id: int) -> None:
        """Mark a subscriber as unsubscribed (soft delete)."""
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                "UPDATE subscribers SET subscribed = 0 WHERE chat_id = ?",
                (chat_id,),
            )
            await db.commit()
        logger.info("Subscriber unsubscribed: chat_id=%s", chat_id)

    async def is_subscribed(self, chat_id: int) -> bool:
        """Return True if the chat is actively subscribed."""
        async with aiosqlite.connect(self._db_path) as db:
            async with db.execute(
                "SELECT subscribed FROM subscribers WHERE chat_id = ?",
                (chat_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return bool(row and row[0] == 1)

    async def get_all_active(self) -> List[Subscriber]:
        """Return all subscribers with subscribed=1."""
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT chat_id, username, subscribed, created_at FROM subscribers WHERE subscribed = 1"
            ) as cursor:
                rows = await cursor.fetchall()
                return [
                    Subscriber(
                        chat_id=row["chat_id"],
                        username=row["username"],
                        subscribed=row["subscribed"],
                        created_at=row["created_at"],
                    )
                    for row in rows
                ]

    async def get(self, chat_id: int) -> Optional[Subscriber]:
        """Return a single subscriber or None."""
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT chat_id, username, subscribed, created_at FROM subscribers WHERE chat_id = ?",
                (chat_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                return Subscriber(
                    chat_id=row["chat_id"],
                    username=row["username"],
                    subscribed=row["subscribed"],
                    created_at=row["created_at"],
                )
