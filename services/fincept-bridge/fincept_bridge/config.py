from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HARMONY_")

    redis_url: str = "redis://redis:6379/0"
    provider: str = "synthetic"
    # NoDecode: keep pydantic-settings from JSON-parsing the env value so the
    # validator below can accept a plain comma-separated list.
    watchlist: Annotated[list[str], NoDecode] = ["BTC-USD", "AAPL"]
    poll_interval_s: int = 30
    heartbeat_file: Path = Path("/tmp/fincept-bridge-alive")

    @field_validator("watchlist", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [s.strip() for s in value.split(",") if s.strip()]
        return value


def load_settings() -> Settings:
    return Settings()
