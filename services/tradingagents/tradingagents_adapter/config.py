from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HARMONY_")

    redis_url: str = "redis://redis:6379/0"
    engine: str = "demo"
    tradingagents_url: str | None = None
    heartbeat_file: Path = Path("/tmp/tradingagents-alive")


def load_settings() -> Settings:
    return Settings()
