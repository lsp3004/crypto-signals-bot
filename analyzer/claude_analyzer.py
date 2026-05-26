import json
from typing import Optional
import anthropic
from .prompts import SYSTEM_PROMPT, build_filter_prompt, build_analysis_prompt
from utils.logger import get_logger

logger = get_logger(__name__)


class AnalysisResult:
    __slots__ = ("action", "coin", "entry_price", "stop_loss", "take_profit", "confidence", "reason")

    def __init__(
        self,
        action: str,
        coin: str,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        confidence: int,
        reason: str,
    ) -> None:
        self.action = action
        self.coin = coin
        self.entry_price = entry_price
        self.stop_loss = stop_loss
        self.take_profit = take_profit
        self.confidence = confidence
        self.reason = reason


class ClaudeAnalyzer:
    """Two-stage analysis: haiku filter → sonnet full analysis."""

    HAIKU_MODEL = "claude-haiku-4-5"
    SONNET_MODEL = "claude-sonnet-4-6"

    def __init__(self, api_key: str, min_confidence: int = 65) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._min_confidence = min_confidence

        # Pre-built cached system prompt block (reused across calls)
        self._cached_system = [
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ]

    async def analyse(self, title: str, description: str) -> Optional[AnalysisResult]:
        """
        Run two-stage analysis.
        Returns AnalysisResult if confidence >= min_confidence, else None.
        """
        # Stage 1: fast haiku filter
        tradeable = await self._filter(title, description)
        if not tradeable:
            logger.info("Haiku filtered out: %s", title)
            return None

        # Stage 2: full sonnet analysis
        result = await self._full_analysis(title, description)
        if result is None:
            return None

        if result.confidence < self._min_confidence:
            logger.info(
                "Signal confidence %d%% below threshold %d%% for %s",
                result.confidence,
                self._min_confidence,
                result.coin,
            )
            return None

        return result

    # ----------------------------------------------------------------- private

    async def _filter(self, title: str, description: str) -> bool:
        """Stage 1: ask haiku whether this event is tradeable."""
        prompt = build_filter_prompt(title, description)
        try:
            response = await self._client.messages.create(
                model=self.HAIKU_MODEL,
                max_tokens=128,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text.strip()
            data = _parse_json(text)
            return bool(data.get("tradeable", False))
        except json.JSONDecodeError:
            # Log without the raw model output to avoid echoing prompt content
            logger.error("Haiku filter: response was not valid JSON")
            return False
        except Exception as exc:
            # Log exception type only — message may contain API details
            logger.error("Haiku filter error: %s", type(exc).__name__)
            return False

    async def _full_analysis(self, title: str, description: str) -> Optional[AnalysisResult]:
        """Stage 2: full analysis with prompt caching on the system prompt."""
        prompt = build_analysis_prompt(title, description)
        try:
            response = await self._client.messages.create(
                model=self.SONNET_MODEL,
                max_tokens=512,
                system=self._cached_system,  # type: ignore[arg-type]
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text.strip()
            data = _parse_json(text)

            return AnalysisResult(
                action=str(data.get("action", "HOLD")).upper(),
                coin=str(data.get("coin", "BTC/USDT")),
                entry_price=float(data.get("entry_price", 0)),
                stop_loss=float(data.get("stop_loss", 0)),
                take_profit=float(data.get("take_profit", 0)),
                confidence=int(data.get("confidence", 0)),
                reason=str(data.get("reason", "")),
            )
        except json.JSONDecodeError:
            logger.error("Sonnet analysis: response was not valid JSON")
            return None
        except Exception as exc:
            logger.error("Sonnet analysis error: %s", type(exc).__name__)
            return None


def _parse_json(text: str) -> dict:
    """Strip code fences if present and parse JSON.

    Handles both ``` and ```json fences, and trailing whitespace/newlines
    that may appear after the closing fence.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        # Drop the opening fence line and any closing fence line(s)
        inner_lines = []
        for line in lines[1:]:
            if line.strip().startswith("```"):
                break
            inner_lines.append(line)
        stripped = "\n".join(inner_lines).strip()
    return json.loads(stripped)
