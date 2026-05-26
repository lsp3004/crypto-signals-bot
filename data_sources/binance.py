import aiohttp
from typing import List
from .base import BaseDataSource, DataEvent
from utils.logger import get_logger

logger = get_logger(__name__)

BINANCE_URL = (
    "https://www.binance.com/bapi/composite/v1/public/marketing/article/list"
    "?type=1&pageNo=1&pageSize=10"
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; CryptoSignalsBot/1.0)",
    "Accept": "application/json",
}


class BinanceSource(BaseDataSource):
    @property
    def name(self) -> str:
        return "binance"

    async def fetch(self) -> List[DataEvent]:
        events: List[DataEvent] = []
        try:
            async with aiohttp.ClientSession(headers=HEADERS) as session:
                async with session.get(BINANCE_URL, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    resp.raise_for_status()
                    data = await resp.json()

            articles = data.get("data", {}).get("articles", [])
            if not articles:
                # Try alternate path in response
                articles = data.get("data", [])

            for article in articles:
                title = article.get("title", "")
                body = article.get("body", "") or article.get("summary", "")
                if not title:
                    continue

                events.append(
                    DataEvent(
                        source=self.name,
                        title=title,
                        description=body[:1000] if body else title,
                        raw={"title": title, "id": article.get("id", ""), "type": article.get("type", "")},
                    )
                )

            logger.info("Binance: fetched %d events", len(events))

        except aiohttp.ClientError as exc:
            logger.error("Binance fetch failed: %s", exc)
        except Exception as exc:
            logger.error("Binance unexpected error: %s", exc)

        return events
