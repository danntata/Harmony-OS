from decimal import Decimal
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HARMONY_")

    redis_url: str = "redis://redis:6379/0"
    engine: str = "demo"
    vibetrading_url: str | None = None
    account_equity: Decimal = Decimal("100000")
    risk_pct: float = 1.0
    strategy: str = "demo-momentum"
    mode: str = "demo"
    heartbeat_file: Path = Path("/tmp/vibetrading-alive")


def load_settings() -> Settings:
    return Settings()
