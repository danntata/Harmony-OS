from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HARMONY_")

    redis_url: str = "redis://redis:6379/0"
    # Dev-only ingestion endpoint; must stay disabled outside local development.
    dev_ingest: bool = False


def load_settings() -> Settings:
    return Settings()
