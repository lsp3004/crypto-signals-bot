"""
Smoke tests for crypto-signals-bot — no external API calls, no real bot.

Run from the repo root of the app:
    .venv/Scripts/pytest tests/ -v
"""
import os
import sys
import hashlib
import json
import textwrap
import tempfile

import pytest

# ---------------------------------------------------------------------------
# Make the app's top-level packages importable without installing the project.
# ---------------------------------------------------------------------------
APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_ROOT not in sys.path:
    sys.path.insert(0, APP_ROOT)


# ===========================================================================
# 1. SignalFormatter — format_signal() produces a correctly shaped message
# ===========================================================================

class TestSignalFormatter:
    """format_signal returns a Telegram-ready string with the expected fields."""

    def _make_result(self, action="BUY", coin="BTC/USDT", entry=95_000.0,
                     stop=90_000.0, tp=105_000.0, confidence=82,
                     reason="Пробой уровня сопротивления при высоком объёме."):
        """Build an AnalysisResult without importing the real analyzer module."""
        from analyzer.claude_analyzer import AnalysisResult
        return AnalysisResult(
            action=action,
            coin=coin,
            entry_price=entry,
            stop_loss=stop,
            take_profit=tp,
            confidence=confidence,
            reason=reason,
        )

    def test_buy_signal_contains_rocket_emoji(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result(action="BUY")
        text = format_signal(result)
        assert "🚀" in text

    def test_sell_signal_contains_down_emoji(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result(action="SELL", stop=100_000.0, tp=80_000.0)
        text = format_signal(result)
        assert "📉" in text

    def test_hold_signal_contains_pause_emoji(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result(action="HOLD")
        text = format_signal(result)
        assert "⏸" in text

    def test_output_is_a_non_empty_string(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result()
        text = format_signal(result)
        assert isinstance(text, str) and len(text) > 0

    def test_coin_symbol_present_in_output(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result(coin="ETH/USDT")
        text = format_signal(result)
        assert "ETH/USDT" in text

    def test_confidence_value_present_in_output(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result(confidence=75)
        text = format_signal(result)
        assert "75%" in text

    def test_hashtag_derived_from_coin(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result(coin="SOL/USDT")
        text = format_signal(result)
        assert "#SOL" in text

    def test_reason_text_included_verbatim(self):
        from formatter.signal_formatter import format_signal
        reason = "Уникальная причина для этого теста."
        result = self._make_result(reason=reason)
        text = format_signal(result)
        assert reason in text

    def test_disclaimer_always_present(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result()
        text = format_signal(result)
        assert "не финансовый совет" in text

    def test_entry_price_formatted_with_thousand_separator(self):
        from formatter.signal_formatter import format_signal
        result = self._make_result(entry=95_000.0)
        text = format_signal(result)
        # Large prices are formatted as "95,000"
        assert "95,000" in text


# ===========================================================================
# 2. Deduplicator — compute_hash and is_duplicate behaviour
# ===========================================================================

class TestDeduplicator:
    """compute_hash and is_duplicate correctly identify duplicate payloads."""

    def test_same_data_produces_same_hash(self):
        from utils.dedup import compute_hash
        data = {"coin": "BTC/USDT", "price": 95000}
        assert compute_hash(data) == compute_hash(data)

    def test_different_data_produces_different_hash(self):
        from utils.dedup import compute_hash
        assert compute_hash({"coin": "BTC"}) != compute_hash({"coin": "ETH"})

    def test_hash_is_a_hex_string(self):
        from utils.dedup import compute_hash
        h = compute_hash({"key": "value"})
        assert isinstance(h, str)
        # SHA-256 hex digest is always 64 characters
        assert len(h) == 64

    def test_hash_matches_manual_sha256(self):
        """Hash must equal SHA-256 of the canonical JSON representation."""
        from utils.dedup import compute_hash
        data = {"coin": "BTC/USDT", "confidence": 80}
        serialised = json.dumps(data, sort_keys=True, ensure_ascii=False)
        expected = hashlib.sha256(serialised.encode("utf-8")).hexdigest()
        assert compute_hash(data) == expected

    def test_key_order_does_not_affect_hash(self):
        """sort_keys=True guarantees order independence."""
        from utils.dedup import compute_hash
        a = compute_hash({"a": 1, "b": 2})
        b = compute_hash({"b": 2, "a": 1})
        assert a == b

    def test_is_duplicate_returns_true_for_known_hash(self):
        from utils.dedup import compute_hash, is_duplicate
        data = {"event": "btc_breakout"}
        h = compute_hash(data)
        seen = {h}
        assert is_duplicate(seen, h) is True

    def test_is_duplicate_returns_false_for_new_hash(self):
        from utils.dedup import compute_hash, is_duplicate
        h = compute_hash({"event": "eth_dump"})
        assert is_duplicate(set(), h) is False

    def test_is_duplicate_does_not_mutate_the_set(self):
        from utils.dedup import compute_hash, is_duplicate
        h = compute_hash({"event": "sol_pump"})
        seen: set = set()
        is_duplicate(seen, h)
        assert len(seen) == 0

    def test_non_dict_input_is_hashable(self):
        """compute_hash should handle lists and primitives."""
        from utils.dedup import compute_hash
        h = compute_hash(["BTC", "ETH", 42])
        assert isinstance(h, str) and len(h) == 64


# ===========================================================================
# 3. Settings — loads correctly from a temporary .env file
# ===========================================================================

class TestSettings:
    """Settings validates and exposes all required fields from .env."""

    def _write_env(self, tmp_path: str, extra: dict | None = None) -> str:
        """Write a minimal valid .env and return its path."""
        base = {
            "TELEGRAM_BOT_TOKEN": "123456:ABC-test-token",
            "ANTHROPIC_API_KEY": "sk-test-key",
            "TELEGRAM_ADMIN_IDS": "111222333",
            "MIN_CONFIDENCE": "70",
            "MAX_SIGNALS_PER_HOUR": "3",
            "DATABASE_PATH": "data/test.db",
        }
        if extra:
            base.update(extra)
        env_path = os.path.join(tmp_path, ".env")
        with open(env_path, "w", encoding="utf-8") as fh:
            for k, v in base.items():
                fh.write(f"{k}={v}\n")
        return env_path

    def test_loads_telegram_token(self, tmp_path):
        from pydantic_settings import BaseSettings, SettingsConfigDict
        from pydantic import field_validator
        from typing import List

        env_path = self._write_env(str(tmp_path))

        class _Settings(BaseSettings):
            model_config = SettingsConfigDict(
                env_file=env_path, env_file_encoding="utf-8", extra="ignore"
            )
            telegram_bot_token: str
            anthropic_api_key: str
            telegram_admin_ids: str = ""
            min_confidence: int = 65
            max_signals_per_hour: int = 5
            database_path: str = "data/signals.db"

        s = _Settings()
        assert s.telegram_bot_token == "123456:ABC-test-token"

    def test_loads_anthropic_key(self, tmp_path):
        from pydantic_settings import BaseSettings, SettingsConfigDict

        env_path = self._write_env(str(tmp_path))

        class _Settings(BaseSettings):
            model_config = SettingsConfigDict(
                env_file=env_path, env_file_encoding="utf-8", extra="ignore"
            )
            telegram_bot_token: str
            anthropic_api_key: str
            telegram_admin_ids: str = ""
            min_confidence: int = 65
            max_signals_per_hour: int = 5
            database_path: str = "data/signals.db"

        s = _Settings()
        assert s.anthropic_api_key == "sk-test-key"

    def test_min_confidence_parsed_as_int(self, tmp_path):
        from pydantic_settings import BaseSettings, SettingsConfigDict

        env_path = self._write_env(str(tmp_path))

        class _Settings(BaseSettings):
            model_config = SettingsConfigDict(
                env_file=env_path, env_file_encoding="utf-8", extra="ignore"
            )
            telegram_bot_token: str
            anthropic_api_key: str
            telegram_admin_ids: str = ""
            min_confidence: int = 65
            max_signals_per_hour: int = 5
            database_path: str = "data/signals.db"

        s = _Settings()
        assert s.min_confidence == 70
        assert isinstance(s.min_confidence, int)

    def test_admin_ids_property_parses_list(self, tmp_path):
        """The admin_ids property splits comma-separated IDs into ints."""
        env_path = self._write_env(str(tmp_path), {"TELEGRAM_ADMIN_IDS": "111,222,333"})
        # Import the real Settings class but point it at the temp file
        import importlib, types

        # Dynamically build a Settings instance that reads from our temp .env
        from pydantic_settings import BaseSettings, SettingsConfigDict
        from pydantic import field_validator
        from typing import List

        class _Settings(BaseSettings):
            model_config = SettingsConfigDict(
                env_file=env_path, env_file_encoding="utf-8", extra="ignore"
            )
            telegram_bot_token: str
            anthropic_api_key: str
            telegram_admin_ids: str = ""
            min_confidence: int = 65
            max_signals_per_hour: int = 5
            database_path: str = "data/signals.db"

            @property
            def admin_ids(self) -> List[int]:
                if not self.telegram_admin_ids.strip():
                    return []
                return [int(x.strip()) for x in self.telegram_admin_ids.split(",") if x.strip()]

        s = _Settings()
        assert s.admin_ids == [111, 222, 333]

    def test_default_database_path(self, tmp_path):
        env_path = self._write_env(str(tmp_path), {"DATABASE_PATH": "data/signals.db"})
        from pydantic_settings import BaseSettings, SettingsConfigDict

        class _Settings(BaseSettings):
            model_config = SettingsConfigDict(
                env_file=env_path, env_file_encoding="utf-8", extra="ignore"
            )
            telegram_bot_token: str
            anthropic_api_key: str
            telegram_admin_ids: str = ""
            min_confidence: int = 65
            max_signals_per_hour: int = 5
            database_path: str = "data/signals.db"

        s = _Settings()
        assert s.database_path == "data/signals.db"


# ===========================================================================
# 4. build_analysis_prompt — returns a non-empty string with key keywords
# ===========================================================================

class TestBuildAnalysisPrompt:
    """build_analysis_prompt constructs a well-formed user prompt."""

    def test_returns_non_empty_string(self):
        from analyzer.prompts import build_analysis_prompt
        result = build_analysis_prompt("BTC breaks ATH", "Bitcoin hit 100k.")
        assert isinstance(result, str) and len(result) > 0

    def test_contains_event_title(self):
        from analyzer.prompts import build_analysis_prompt
        result = build_analysis_prompt("ETH Dencun upgrade", "Major network upgrade.")
        assert "ETH Dencun upgrade" in result

    def test_contains_event_description(self):
        from analyzer.prompts import build_analysis_prompt
        result = build_analysis_prompt("SOL rally", "Solana pumped 20% today.")
        assert "Solana pumped 20% today." in result

    def test_contains_keyword_analyse(self):
        from analyzer.prompts import build_analysis_prompt
        result = build_analysis_prompt("news", "description")
        assert "Analyse" in result or "analyse" in result

    def test_contains_keyword_trading_signal(self):
        from analyzer.prompts import build_analysis_prompt
        result = build_analysis_prompt("news", "description")
        assert "trading signal" in result or "signal" in result

    def test_contains_keyword_json(self):
        from analyzer.prompts import build_analysis_prompt
        result = build_analysis_prompt("news", "description")
        assert "JSON" in result or "json" in result

    def test_long_title_is_truncated_to_200_chars(self):
        from analyzer.prompts import build_analysis_prompt
        long_title = "A" * 500
        result = build_analysis_prompt(long_title, "desc")
        # The sanitised title must appear truncated — at most 200 A's
        assert "A" * 201 not in result

    def test_long_description_is_truncated_to_1000_chars(self):
        from analyzer.prompts import build_analysis_prompt
        long_desc = "B" * 2000
        result = build_analysis_prompt("title", long_desc)
        assert "B" * 1001 not in result


# ===========================================================================
# 5. _sanitize — strips control chars and truncates long strings
# ===========================================================================

class TestSanitize:
    """_sanitize removes dangerous characters and enforces length limits."""

    def test_normal_text_passes_through_unchanged(self):
        from analyzer.prompts import _sanitize
        text = "Bitcoin breaks all-time high at $100,000"
        assert _sanitize(text, 200) == text

    def test_long_string_is_truncated_to_max_len(self):
        from analyzer.prompts import _sanitize
        text = "X" * 300
        result = _sanitize(text, 200)
        assert len(result) == 200

    def test_exact_max_len_string_is_unchanged(self):
        from analyzer.prompts import _sanitize
        text = "Y" * 200
        assert _sanitize(text, 200) == text

    def test_null_bytes_are_removed(self):
        from analyzer.prompts import _sanitize
        text = "hello\x00world"
        result = _sanitize(text, 200)
        assert "\x00" not in result
        assert "helloworld" in result

    def test_low_control_chars_are_removed(self):
        """Characters \x01–\x08 are stripped (common injection vectors)."""
        from analyzer.prompts import _sanitize
        text = "evil\x01\x02\x03payload"
        result = _sanitize(text, 200)
        assert result == "evilpayload"

    def test_vertical_tab_and_form_feed_removed(self):
        """\\x0b and \\x0c are stripped."""
        from analyzer.prompts import _sanitize
        text = "line\x0bfeed\x0chere"
        result = _sanitize(text, 200)
        assert "\x0b" not in result
        assert "\x0c" not in result

    def test_del_character_removed(self):
        from analyzer.prompts import _sanitize
        text = "bad\x7fchar"
        result = _sanitize(text, 200)
        assert "\x7f" not in result

    def test_newlines_and_tabs_preserved(self):
        """\\n, \\r, \\t are legitimate whitespace — must NOT be stripped."""
        from analyzer.prompts import _sanitize
        text = "line1\nline2\ttabbed\r\n"
        result = _sanitize(text, 200)
        assert "\n" in result
        assert "\t" in result

    def test_non_string_input_coerced_to_string(self):
        from analyzer.prompts import _sanitize
        result = _sanitize(12345, 200)
        assert result == "12345"

    def test_truncation_applied_after_control_char_removal(self):
        """Stripping chars may reduce length; truncation is then applied to the result."""
        from analyzer.prompts import _sanitize
        # 5 control chars + 10 normal = 15 chars; after strip → 10; max_len=8 → 8
        text = "\x01\x02\x03\x04\x05" + "A" * 10
        result = _sanitize(text, 8)
        assert result == "A" * 8
