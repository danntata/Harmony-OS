"""Redis-backed portfolio state + kill switch for the Risk Engine.

Positions are keyed by symbol so re-approving an open symbol replaces its risk
rather than stacking (demo has no exit events). Daily loss is plumbed for when
broker fills feed realized P&L back in.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import cast

import redis.asyncio as aioredis

from risk_engine.checks import PortfolioState

POSITIONS_KEY = "harmony:portfolio:positions"  # hash: symbol -> {risk_pct, notional}
DAILY_LOSS_KEY = "harmony:portfolio:daily_loss_pct"
KILL_KEY = "harmony:automation:kill"


class PortfolioStore:
    def __init__(self, redis: aioredis.Redis, *, equity: Decimal) -> None:
        self._redis = redis
        self._equity = equity

    async def load(self) -> PortfolioState:
        raw = cast(dict[str, str], await self._redis.hgetall(POSITIONS_KEY))
        open_risk = 0.0
        gross = Decimal("0")
        for value in raw.values():
            entry = json.loads(value)
            open_risk += float(entry["risk_pct"])
            gross += Decimal(str(entry["notional"]))
        daily_loss = await self._redis.get(DAILY_LOSS_KEY)
        return PortfolioState(
            equity=self._equity,
            open_positions=len(raw),
            open_risk_pct=open_risk,
            gross_exposure=gross,
            daily_loss_pct=float(daily_loss) if daily_loss else 0.0,
            open_symbols=frozenset(raw.keys()),
        )

    async def record_open(self, symbol: str, risk_pct: float, notional: Decimal) -> None:
        await self._redis.hset(
            POSITIONS_KEY,
            symbol,
            json.dumps({"risk_pct": risk_pct, "notional": str(notional)}),
        )

    async def is_kill_engaged(self) -> bool:
        return bool(await self._redis.get(KILL_KEY))

    async def engage_kill(self) -> None:
        await self._redis.set(KILL_KEY, "1")

    async def clear_kill(self) -> None:
        await self._redis.delete(KILL_KEY)

    async def flatten(self) -> None:
        """Clear all tracked open risk (paired with broker close-all)."""
        await self._redis.delete(POSITIONS_KEY)
