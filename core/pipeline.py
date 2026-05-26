import json
from typing import Optional
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from data_sources.base import DataEvent
from data_sources.binance import BinanceSource
from data_sources.coingecko import CoinGeckoSource
from analyzer.claude_analyzer import ClaudeAnalyzer
from formatter.signal_formatter import format_signal
from storage.signals_repo import SignalsRepo
from storage.subscribers_repo import SubscribersRepo
from storage.models import Signal, RawEvent
from utils.dedup import compute_hash
from utils.logger import get_logger

logger = get_logger(__name__)


class Pipeline:
    """Orchestrates: fetch → dedup → analyse → format → store → broadcast."""

    def __init__(
        self,
        analyzer: ClaudeAnalyzer,
        signals_repo: SignalsRepo,
        subscribers_repo: SubscribersRepo,
        bot,                         # aiogram Bot instance
        max_signals_per_hour: int = 5,
    ) -> None:
        self._analyzer = analyzer
        self._signals_repo = signals_repo
        self._subscribers_repo = subscribers_repo
        self._bot = bot
        self._max_per_hour = max_signals_per_hour

        self._sources = {
            "binance": BinanceSource(),
            "coingecko": CoinGeckoSource(),
        }

    async def run(self, source_name: str) -> None:
        """Entry point called by APScheduler."""
        logger.info("Pipeline started for source: %s", source_name)

        source = self._sources.get(source_name)
        if source is None:
            logger.error("Unknown source: %s", source_name)
            return

        # --- rate-limit guard ---
        signals_this_hour = await self._signals_repo.count_signals_in_last_hour()
        if signals_this_hour >= self._max_per_hour:
            logger.info(
                "Rate limit reached: %d/%d signals in the last hour. Skipping.",
                signals_this_hour,
                self._max_per_hour,
            )
            return

        # --- fetch events ---
        try:
            events = await source.fetch()
        except Exception as exc:
            logger.error("Source %s failed to fetch: %s", source_name, exc)
            return

        if not events:
            logger.info("No events from %s", source_name)
            return

        # --- load known hashes for dedup ---
        known_hashes = await self._signals_repo.get_known_hashes(source_name)

        for event in events:
            await self._process_event(event, known_hashes)
            signals_this_hour = await self._signals_repo.count_signals_in_last_hour()
            if signals_this_hour >= self._max_per_hour:
                logger.info("Rate limit hit mid-loop. Stopping.")
                break

        logger.info("Pipeline finished for source: %s", source_name)

    async def _process_event(
        self,
        event: DataEvent,
        known_hashes: set[str],
    ) -> None:
        event_hash = compute_hash(event.raw)

        # dedup check
        if event_hash in known_hashes:
            logger.debug("Duplicate event skipped: %s", event.title)
            return

        # persist raw event (also acts as atomic dedup via UNIQUE constraint)
        raw = RawEvent(source=event.source, event_hash=event_hash, content=json.dumps(event.raw))
        inserted = await self._signals_repo.save_raw_event(raw)
        if not inserted:
            logger.debug("Race condition — event already in DB: %s", event.title)
            return

        known_hashes.add(event_hash)

        # analyse
        result = await self._analyzer.analyse(event.title, event.description)
        if result is None:
            return

        # format
        formatted_text = format_signal(result)

        # save signal
        signal = Signal(
            action=result.action,
            coin=result.coin,
            entry_price=result.entry_price,
            stop_loss=result.stop_loss,
            take_profit=result.take_profit,
            confidence=result.confidence,
            reason=result.reason,
            formatted=formatted_text,
        )
        signal_id = await self._signals_repo.save_signal(signal)

        # broadcast
        await self._broadcast(signal_id, formatted_text)

    async def _broadcast(self, signal_id: int, text: str) -> None:
        """Send the signal to all active subscribers."""
        subscribers = await self._subscribers_repo.get_all_active()
        if not subscribers:
            logger.info("No active subscribers — signal %d not sent", signal_id)
            return

        sent_count = 0
        for sub in subscribers:
            try:
                await self._bot.send_message(
                    chat_id=sub.chat_id,
                    text=text,
                )
                sent_count += 1
            except (TelegramForbiddenError, TelegramBadRequest) as exc:
                # User blocked the bot or chat no longer exists — stop sending to them.
                logger.warning(
                    "Auto-unsubscribing chat_id=%s (bot blocked or chat invalid): %s",
                    sub.chat_id,
                    exc,
                )
                await self._subscribers_repo.unsubscribe(sub.chat_id)
            except Exception as exc:
                logger.warning(
                    "Failed to send signal %d to chat_id=%s: %s",
                    signal_id,
                    sub.chat_id,
                    exc,
                )

        if sent_count > 0:
            await self._signals_repo.mark_sent(signal_id)

        logger.info(
            "Signal %d broadcast: sent to %d/%d subscribers",
            signal_id,
            sent_count,
            len(subscribers),
        )
