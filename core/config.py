from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_bot_token: str
    telegram_admin_ids: str = ""
    anthropic_api_key: str
    min_confidence: int = 65
    max_signals_per_hour: int = 5
    database_path: str = "data/signals.db"

    @field_validator("min_confidence")
    @classmethod
    def validate_confidence(cls, v: int) -> int:
        if not (0 <= v <= 100):
            raise ValueError("MIN_CONFIDENCE must be between 0 and 100")
        return v

    @field_validator("telegram_admin_ids")
    @classmethod
    def validate_admin_ids(cls, v: str) -> str:
        """Fail fast at startup if TELEGRAM_ADMIN_IDS contains non-integer values."""
        if not v.strip():
            return v
        for part in v.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                int(part)
            except ValueError:
                raise ValueError(
                    f"TELEGRAM_ADMIN_IDS contains a non-integer value: {part!r}. "
                    "Expected comma-separated chat IDs, e.g. 123456789,987654321"
                )
        return v

    @property
    def admin_ids(self) -> List[int]:
        """Parse comma-separated admin IDs into a list of integers."""
        if not self.telegram_admin_ids.strip():
            return []
        return [int(x.strip()) for x in self.telegram_admin_ids.split(",") if x.strip()]


settings = Settings()
