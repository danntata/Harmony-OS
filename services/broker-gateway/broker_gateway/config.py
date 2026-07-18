from decimal import Decimal
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HARMONY_")

    redis_url: str = "redis://redis:6379/0"
    broker: str = "paper"
    mode: str = "demo"
    starting_balance: Decimal = Decimal("100000")
    heartbeat_file: Path = Path("/tmp/broker-gateway-alive")


def load_settings() -> Settings:
    return Settings()
