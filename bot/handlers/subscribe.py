from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from storage.subscribers_repo import SubscribersRepo
from storage.signals_repo import SignalsRepo
from utils.logger import get_logger

logger = get_logger(__name__)
router = Router(name="subscribe")


def _get_subscribers_repo(message: Message) -> SubscribersRepo:
    return message.bot.subscribers_repo  # type: ignore[attr-defined]


def _get_signals_repo(message: Message) -> SignalsRepo:
    return message.bot.signals_repo  # type: ignore[attr-defined]


@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message) -> None:
    """Handle /subscribe — enable signal delivery for this chat."""
    repo = _get_subscribers_repo(message)
    chat_id = message.chat.id
    username = message.from_user.username if message.from_user else None

    already_subscribed = await repo.is_subscribed(chat_id)
    await repo.upsert(chat_id, username)

    if already_subscribed:
        await message.answer(
            "✅ Ты уже подписан на сигналы!\n\n"
            "Ожидай — сигналы приходят автоматически по мере анализа рынка."
        )
    else:
        await message.answer(
            "🔔 *Подписка активирована!*\n\n"
            "Теперь ты будешь получать торговые сигналы по крипте.\n"
            "Сигналы формируются AI на основе новых листингов и трендов.\n\n"
            "⚠️ _Это не финансовый совет. Торгуй на свой риск._"
        )

    logger.info("User subscribed: chat_id=%s", chat_id)


@router.message(Command("unsubscribe"))
async def cmd_unsubscribe(message: Message) -> None:
    """Handle /unsubscribe — disable signal delivery for this chat."""
    repo = _get_subscribers_repo(message)
    chat_id = message.chat.id

    was_subscribed = await repo.is_subscribed(chat_id)
    await repo.unsubscribe(chat_id)

    if was_subscribed:
        await message.answer(
            "🔕 *Подписка отключена.*\n\n"
            "Ты больше не будешь получать сигналы.\n"
            "Чтобы снова подписаться — /subscribe"
        )
    else:
        await message.answer(
            "ℹ️ Ты и так не был подписан.\n"
            "Чтобы подписаться — /subscribe"
        )

    logger.info("User unsubscribed: chat_id=%s", chat_id)


@router.message(Command("status"))
async def cmd_status(message: Message) -> None:
    """Handle /status — show subscription status and last 3 signals."""
    subscribers_repo = _get_subscribers_repo(message)
    signals_repo = _get_signals_repo(message)

    chat_id = message.chat.id
    is_sub = await subscribers_repo.is_subscribed(chat_id)
    latest_signals = await signals_repo.get_latest(3)

    status_icon = "🟢" if is_sub else "🔴"
    status_text = "активна" if is_sub else "отключена"

    lines = [
        f"📊 *Твой статус*",
        "",
        f"{status_icon} Подписка: *{status_text}*",
        "",
    ]

    if latest_signals:
        lines.append("📈 *Последние сигналы:*")
        for sig in latest_signals:
            action_emoji = {"BUY": "🚀", "SELL": "📉", "HOLD": "⏸"}.get(sig.action, "📊")
            lines.append(
                f"{action_emoji} {sig.action} {sig.coin} — {sig.confidence}% уверенности"
            )
            if sig.created_at:
                lines.append(f"   🕐 _{sig.created_at}_")
    else:
        lines.append("📭 Сигналов пока не было.")

    if not is_sub:
        lines.extend(["", "Чтобы получать сигналы — /subscribe"])

    await message.answer("\n".join(lines))
    logger.info("User checked status: chat_id=%s is_subscribed=%s", chat_id, is_sub)
