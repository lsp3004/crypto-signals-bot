import os
import aiosqlite
from utils.logger import get_logger

logger = get_logger(__name__)

CREATE_SUBSCRIBERS = """
CREATE TABLE IF NOT EXISTS subscribers (
    chat_id   INTEGER PRIMARY KEY,
    username  TEXT,
    subscribed INTEGER DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""

CREATE_RAW_EVENTS = """
CREATE TABLE IF NOT EXISTS raw_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT,
    event_hash  TEXT UNIQUE,
    content     TEXT,
    fetched_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""

CREATE_SIGNALS = """
CREATE TABLE IF NOT EXISTS signals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    action      TEXT,
    coin        TEXT,
    entry_price REAL,
    stop_loss   REAL,
    take_profit REAL,
    confidence  INTEGER,
    reason      TEXT,
    formatted   TEXT,
    sent        INTEGER DEFAULT 0,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""


class Database:
    def __init__(self, path: str) -> None:
        self._path = path

    async def connect(self) -> None:
        """Create the database file and all required tables."""
        db_dir = os.path.dirname(self._path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)

        async with aiosqlite.connect(self._path) as db:
            await db.execute(CREATE_SUBSCRIBERS)
            await db.execute(CREATE_RAW_EVENTS)
            await db.execute(CREATE_SIGNALS)
            await db.commit()

        logger.info("Database ready at %s", self._path)

    @property
    def path(self) -> str:
        return self._path
