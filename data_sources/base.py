from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List


@dataclass
class DataEvent:
    """Normalised event from any data source."""
    source: str          # e.g. "binance" / "coingecko"
    title: str           # human-readable title / name
    description: str     # raw details for the analyzer
    raw: dict            # original payload for hashing


class BaseDataSource(ABC):
    """Abstract contract for all data sources."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Source identifier used in DB and logs."""
        ...

    @abstractmethod
    async def fetch(self) -> List[DataEvent]:
        """Fetch fresh events from the source and return them."""
        ...
