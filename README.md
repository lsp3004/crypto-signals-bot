# Crypto Signals Bot

Telegram-бот с AI-анализом крипторынка. Собирает данные с Binance и CoinGecko, анализирует через Claude API (двухэтапно: haiku фильтр → sonnet анализ) и рассылает торговые сигналы подписчикам.

## Быстрый старт

```bash
# 1. Создать виртуальное окружение
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate  # Linux/Mac

# 2. Установить зависимости
pip install -r requirements.txt

# 3. Создать .env
cp .env.example .env
# Заполнить TELEGRAM_BOT_TOKEN, ANTHROPIC_API_KEY, TELEGRAM_ADMIN_IDS

# 4. Запустить
python main.py
```

## Переменные окружения

| Переменная | Обязательна | Описание |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | да | Токен от @BotFather |
| `ANTHROPIC_API_KEY` | да | Ключ Claude API |
| `TELEGRAM_ADMIN_IDS` | нет | chat_id через запятую |
| `MIN_CONFIDENCE` | нет (65) | Порог уверенности сигнала, % |
| `MAX_SIGNALS_PER_HOUR` | нет (5) | Лимит сигналов в час |
| `DATABASE_PATH` | нет (data/signals.db) | Путь к SQLite |

## Архитектура

```
main.py                — точка входа, сборка зависимостей
core/config.py         — pydantic-settings, читает .env
core/pipeline.py       — оркестратор: fetch→dedup→analyse→format→store→broadcast
core/scheduler.py      — APScheduler (binance 10 мин, coingecko 30 мин)
data_sources/          — Binance (листинги) + CoinGecko (trending)
analyzer/              — ClaudeAnalyzer: haiku фильтр → sonnet анализ
formatter/             — эмоциональный формат сигнала для Telegram
storage/               — SQLite через aiosqlite: subscribers, raw_events, signals
utils/                 — логгер, SHA-256 дедупликация
bot/                   — aiogram 3.x: /start /subscribe /unsubscribe /status
```

## Команды бота

- `/start` — приветствие и автоподписка
- `/subscribe` — подписаться на сигналы
- `/unsubscribe` — отписаться
- `/status` — статус + последние 3 сигнала

## Логика сигналов

1. Каждые 10 мин — Binance (новые листинги)
2. Каждые 30 мин — CoinGecko (trending coins)
3. SHA-256 хэш каждого события → пропуск дублей
4. claude-haiku-4-5: быстрый фильтр "торгуемое / нет"
5. claude-sonnet-4-6: полный анализ → JSON с action/entry/stop/tp/confidence/reason
6. confidence < MIN_CONFIDENCE → сигнал отброшен
7. MAX_SIGNALS_PER_HOUR: защита от спама
8. Рассылка всем активным подписчикам
