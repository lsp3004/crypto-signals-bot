from typing import List, Optional
from datetime import datetime, timezone, timedelta
import aiosqlite
from .models import Signal, RawEvent
from utils.logger import get_logger

logger = get_logger(__name__)


class SignalsRepo:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    # ------------------------------------------------------------------ signals

    async def save_signal(self, signal: Signal) -> int:
        """Persist a signal and return its new id."""
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO signals
                    (action, coin, entry_price, stop_loss, take_profit,
                     confidence, reason, formatted, sent)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal.action,
                    signal.coin,
                    signal.entry_price,
                    signal.stop_loss,
                    signal.take_profit,
                    signal.confidence,
                    signal.reason,
                    signal.formatted,
                    signal.sent,
                ),
            )
            await db.commit()
            signal_id: int = cursor.lastrowid  # type: ignore[assignment]
        logger.info("Signal saved: id=%s coin=%s action=%s", signal_id, signal.coin, signal.action)
        return signal_id

    async def mark_sent(self, signal_id: int) -> None:
        """Mark a signal as delivered to subscribers."""
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                "UPDATE signals SET sent = 1 WHERE id = ?",
                (signal_id,),
            )
            await db.commit()

    async def count_signals_in_last_hour(self) -> int:
        """Count signals created within the last 60 minutes."""
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
        async with aiosqlite.connect(self._db_path) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM signals WHERE created_at >= ?",
                (cutoff,),
            ) as cursor:
                row = await cursor.fetchone()
                return int(row[0]) if row else 0

    _MAX_LATEST = 50  # hard cap to prevent unbounded queries

    async def get_latest(self, limit: int = 3) -> List[Signal]:
        """Return the most recent signals. limit is capped at _MAX_LATEST."""
        limit = max(1, min(int(limit), self._MAX_LATEST))
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT id, action, coin, entry_price, stop_loss, take_profit,
                       confidence, reason, formatted, sent, created_at
                FROM signals
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ) as cursor:
                rows = await cursor.fetchall()
                return [_row_to_signal(row) for row in rows]

    # --------------------------------------------------------------- raw events

    async def save_raw_event(self, event: RawEvent) -> bool:
        """
        Try to insert a raw event.
        Returns True if inserted, False if it was a duplicate (UNIQUE constraint).
        """
        try:
            async with aiosqlite.connect(self._db_path) as db:
                await db.execute(
                    """
                    INSERT INTO raw_events (source, event_hash, content)
                    VALUES (?, ?, ?)
                    """,
                    (event.source, event.event_hash, event.content),
                )
                await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False  # duplicate hash — already processed

    async def get_known_hashes(self, source: str, lookback_hours: int = 24) -> set[str]:
        """Return event hashes for a given source within the lookback window.

        Bounded to avoid loading unbounded history into memory as the table grows.
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=lookback_hours)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        async with aiosqlite.connect(self._db_path) as db:
            async with db.execute(
                "SELECT event_hash FROM raw_events WHERE source = ? AND fetched_at >= ?",
                (source, cutoff),
            ) as cursor:
                rows = await cursor.fetchall()
                return {row[0] for row in rows}


def _row_to_signal(row: aiosqlite.Row) -> Signal:
    return Signal(
        id=row["id"],
        action=row["action"],
        coin=row["coin"],
        entry_price=row["entry_price"],
        stop_loss=row["stop_loss"],
        take_profit=row["take_profit"],
        confidence=row["confidence"],
        reason=row["reason"],
        formatted=row["formatted"],
        sent=row["sent"],
        created_at=row["created_at"],
    )
