from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message
from storage.subscribers_repo import SubscribersRepo
from utils.logger import get_logger

logger = get_logger(__name__)
router = Router(name="start")


def _get_repo(message: Message) -> SubscribersRepo:
    return message.bot.subscribers_repo  # type: ignore[attr-defined]


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """Handle /start — greet the user and auto-subscribe them."""
    repo = _get_repo(message)
    chat_id = message.chat.id
    username = message.from_user.username if message.from_user else None

    await repo.upsert(chat_id, username)

    await message.answer(
        "👋 *Добро пожаловать в Crypto Signals Bot!*\n\n"
        "Я анализирую крипторынок с помощью AI и отправляю тебе торговые сигналы.\n\n"
        "🔔 Ты *подписан* на сигналы.\n\n"
        "📋 *Команды:*\n"
        "/subscribe — подписаться на сигналы\n"
        "/unsubscribe — отписаться\n"
        "/status — твой статус и последние сигналы\n\n"
        "⚠️ _Сигналы не являются финансовым советом. Торгуй на свой риск._"
    )
    # Username is PII — log at DEBUG only, not INFO
    logger.debug("User started bot: chat_id=%s username=%s", chat_id, username)
    logger.info("User started bot: chat_id=%s", chat_id)
