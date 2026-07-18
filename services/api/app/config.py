from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HARMONY_")

    redis_url: str = "redis://redis:6379/0"
    database_url: str = "postgresql+asyncpg://harmony:harmony@postgres:5432/harmony"
    secrets_dir: Path = Path("/secrets")
    # Dev-only ingestion endpoint; must stay disabled outside local development.
    dev_ingest: bool = False
    # Set behind TLS (default). Tests/local-http may disable.
    secure_cookies: bool = True


def load_settings() -> Settings:
    return Settings()
