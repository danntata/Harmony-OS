from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HARMONY_")

    redis_url: str = "redis://redis:6379/0"
    provider: str = "synthetic"
    watchlist: list[str] = ["BTC-USD", "AAPL"]
    poll_interval_s: int = 30
    heartbeat_file: Path = Path("/tmp/fincept-bridge-alive")

    @field_validator("watchlist", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        # Accept a comma-separated env string as well as a real list.
        if isinstance(value, str):
            return [s.strip() for s in value.split(",") if s.strip()]
        return value


def load_settings() -> Settings:
    return Settings()
