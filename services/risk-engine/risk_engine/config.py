from decimal import Decimal
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from risk_engine.checks import RiskLimits


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HARMONY_")

    redis_url: str = "redis://redis:6379/0"
    account_equity: Decimal = Decimal("100000")
    max_risk_pct_per_trade: float = 2.0
    max_open_positions: int = 10
    max_portfolio_heat_pct: float = 6.0
    max_daily_loss_pct: float = 5.0
    max_gross_exposure_mult: float = 3.0
    heartbeat_file: Path = Path("/tmp/risk-engine-alive")

    def limits(self) -> RiskLimits:
        return RiskLimits(
            max_risk_pct_per_trade=self.max_risk_pct_per_trade,
            max_open_positions=self.max_open_positions,
            max_portfolio_heat_pct=self.max_portfolio_heat_pct,
            max_daily_loss_pct=self.max_daily_loss_pct,
            max_gross_exposure_mult=self.max_gross_exposure_mult,
        )


def load_settings() -> Settings:
    return Settings()
