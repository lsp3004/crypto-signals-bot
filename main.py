"""
Crypto Signals Bot — entry point.

Startup sequence:
  1. Load settings from .env
  2. Initialise SQLite database
  3. Create Bot + Dispatcher, attach repos as bot attributes
  4. Register command handlers
  5. Start APScheduler jobs for Binance and CoinGecko pipelines
  6. Start aiogram polling
"""

import asyncio
import sys
import os

# Ensure the project root is on sys.path so all package imports resolve
sys.path.insert(0, os.path.dirname(__file__))

from core.config import settings
from storage.database import Database
from storage.signals_repo import SignalsRepo
from storage.subscribers_repo import SubscribersRepo
from analyzer.claude_analyzer import ClaudeAnalyzer
from core.pipeline import Pipeline
from core.scheduler import create_scheduler
from bot.instance import create_bot, create_dispatcher
from bot.handlers import start_router, subscribe_router
from utils.logger import get_logger

logger = get_logger("main")


async def main() -> None:
    logger.info("Starting Crypto Signals Bot...")

    # ---------------------------------------------------------------- database
    db = Database(settings.database_path)
    await db.connect()

    signals_repo = SignalsRepo(settings.database_path)
    subscribers_repo = SubscribersRepo(settings.database_path)

    # ---------------------------------------------------------------- analyzer
    analyzer = ClaudeAnalyzer(
        api_key=settings.anthropic_api_key,
        min_confidence=settings.min_confidence,
    )

    # -------------------------------------------------------------------- bot
    bot = create_bot(settings.telegram_bot_token)
    dp = create_dispatcher()

    # Attach repos to bot instance so handlers can access them via message.bot
    bot.subscribers_repo = subscribers_repo   # type: ignore[attr-defined]
    bot.signals_repo = signals_repo           # type: ignore[attr-defined]

    dp.include_router(start_router)
    dp.include_router(subscribe_router)

    # ---------------------------------------------------------------- pipeline
    pipeline = Pipeline(
        analyzer=analyzer,
        signals_repo=signals_repo,
        subscribers_repo=subscribers_repo,
        bot=bot,
        max_signals_per_hour=settings.max_signals_per_hour,
    )

    # -------------------------------------------------------------- scheduler
    scheduler = create_scheduler()
    scheduler.add_job(pipeline.run, "interval", minutes=10, args=["binance"])
    scheduler.add_job(pipeline.run, "interval", minutes=30, args=["coingecko"])
    scheduler.start()
    logger.info("Scheduler started: binance every 10 min, coingecko every 30 min")

    # -------------------------------------------------------- run initial pass
    # Fire one immediate pass so we have data right away.
    # Store task references to prevent silent garbage-collection of exceptions.
    _initial_tasks = [
        asyncio.create_task(pipeline.run("binance"), name="initial_binance"),
        asyncio.create_task(pipeline.run("coingecko"), name="initial_coingecko"),
    ]

    # ---------------------------------------------------------------- polling
    logger.info("Starting polling...")
    try:
        await dp.start_polling(bot, allowed_updates=["message"])
    finally:
        for task in _initial_tasks:
            task.cancel()
        scheduler.shutdown(wait=False)
        await bot.session.close()
        logger.info("Bot stopped.")


if __name__ == "__main__":
    asyncio.run(main())
