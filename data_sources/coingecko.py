import aiohttp
from typing import List
from .base import BaseDataSource, DataEvent
from utils.logger import get_logger

logger = get_logger(__name__)

COINGECKO_URL = "https://api.coingecko.com/api/v3/search/trending"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; CryptoSignalsBot/1.0)",
    "Accept": "application/json",
}


class CoinGeckoSource(BaseDataSource):
    @property
    def name(self) -> str:
        return "coingecko"

    async def fetch(self) -> List[DataEvent]:
        events: List[DataEvent] = []
        try:
            async with aiohttp.ClientSession(headers=HEADERS) as session:
                async with session.get(COINGECKO_URL, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    resp.raise_for_status()
                    data = await resp.json()

            coins = data.get("coins", [])
            for item in coins:
                coin_data = item.get("item", {})
                symbol = coin_data.get("symbol", "").upper()
                name = coin_data.get("name", "")
                market_cap_rank = coin_data.get("market_cap_rank", "N/A")
                score = coin_data.get("score", 0)
                price_btc = coin_data.get("price_btc", 0)

                if not symbol:
                    continue

                description = (
                    f"Trending coin: {name} ({symbol}). "
                    f"Market cap rank: {market_cap_rank}. "
                    f"Trending score: {score}. "
                    f"Price in BTC: {price_btc}."
                )

                events.append(
                    DataEvent(
                        source=self.name,
                        title=f"Trending: {name} ({symbol})",
                        description=description,
                        raw={
                            "id": coin_data.get("id", ""),
                            "symbol": symbol,
                            "name": name,
                            "market_cap_rank": market_cap_rank,
                            "score": score,
                        },
                    )
                )

            logger.info("CoinGecko: fetched %d trending coins", len(events))

        except aiohttp.ClientError as exc:
            logger.error("CoinGecko fetch failed: %s", exc)
        except Exception as exc:
            logger.error("CoinGecko unexpected error: %s", exc)

        return events
