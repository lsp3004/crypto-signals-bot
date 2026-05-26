from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Subscriber:
    chat_id: int
    username: Optional[str] = None
    subscribed: int = 1
    created_at: Optional[datetime] = None


@dataclass
class RawEvent:
    source: str
    event_hash: str
    content: str
    id: Optional[int] = None
    fetched_at: Optional[datetime] = None


@dataclass
class Signal:
    action: str
    coin: str
    entry_price: float
    stop_loss: float
    take_profit: float
    confidence: int
    reason: str
    formatted: str = ""
    sent: int = 0
    id: Optional[int] = None
    created_at: Optional[datetime] = None
