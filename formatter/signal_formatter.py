from analyzer.claude_analyzer import AnalysisResult


def _confidence_label(confidence: int) -> str:
    if confidence >= 80:
        return "очень высокая!"
    if confidence >= 70:
        return "высокая!"
    if confidence >= 60:
        return "средняя"
    return "низкая"


def _action_emoji(action: str) -> str:
    mapping = {"BUY": "🚀", "SELL": "📉", "HOLD": "⏸"}
    return mapping.get(action.upper(), "📊")


def _coin_tag(coin: str) -> str:
    """Extract the base symbol for hashtag, e.g. BTC/USDT → #BTC."""
    base = coin.split("/")[0].upper()
    return f"#{base}"


def _direction_tag(action: str) -> str:
    mapping = {"BUY": "#LONG", "SELL": "#SHORT", "HOLD": "#HOLD"}
    return mapping.get(action.upper(), "#CRYPTO")


def format_signal(result: AnalysisResult) -> str:
    """
    Format an AnalysisResult into an emotional Telegram-ready message (variant 3).
    Uses Telegram MarkdownV2-compatible formatting.
    """
    emoji = _action_emoji(result.action)
    action_ru = {"BUY": "BUY", "SELL": "SELL", "HOLD": "HOLD"}.get(result.action.upper(), result.action.upper())

    # Format price values with thousand separators
    entry_fmt = _fmt_price(result.entry_price)
    stop_fmt = _fmt_price(result.stop_loss)

    # Calculate take_profit as a range: TP1 = entry + (tp-entry)*0.4, TP2 = take_profit
    tp1 = result.entry_price + (result.take_profit - result.entry_price) * 0.4
    tp1_fmt = _fmt_price(tp1)
    tp2_fmt = _fmt_price(result.take_profit)

    conf_label = _confidence_label(result.confidence)
    coin_tag = _coin_tag(result.coin)
    dir_tag = _direction_tag(result.action)

    lines = [
        f"{emoji} *СИГНАЛ: {action_ru} {result.coin}* {emoji}",
        "",
        f"💰 *Вход:* `{entry_fmt}`",
        f"🛑 *Стоп:* `{stop_fmt}`",
        f"🎯 *Тейк 1:* `{tp1_fmt}`",
        f"🎯 *Тейк 2:* `{tp2_fmt}`",
        "",
        "🔥 *Почему?*",
        f"_{result.reason}_",
        "",
        f"⚡ *Уверенность: {result.confidence}%* — {conf_label}",
        "",
        "⚠️ _Это не финансовый совет. Торгуй на свой риск._",
        "",
        f"{coin_tag} {dir_tag} #crypto",
    ]

    return "\n".join(lines)


def _fmt_price(price: float) -> str:
    """Format a price with up to 6 decimal places, stripping trailing zeros."""
    if price >= 1000:
        return f"{price:,.0f}"
    if price >= 1:
        return f"{price:,.2f}"
    # Small-cap coins
    return f"{price:.6f}".rstrip("0").rstrip(".")
