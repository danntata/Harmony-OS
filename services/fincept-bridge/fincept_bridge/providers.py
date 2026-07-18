"""Market-data providers. `synthetic` is offline/deterministic; `yahoo` is live.

The bridge depends only on the `MarketDataProvider` protocol, so new sources
(Fincept's own surfaces, FRED, Polygon, …) drop in without touching the loop.
"""

from __future__ import annotations

import asyncio
import math
import random
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

HISTORY_POINTS = 60


class ProviderError(RuntimeError):
    """Raised when a provider cannot supply usable data for a symbol."""


@dataclass(frozen=True)
class Quote:
    symbol: str
    price: float
    history: list[float]  # recent closes, oldest → newest
    source: str


@runtime_checkable
class MarketDataProvider(Protocol):
    name: str

    async def fetch(self, symbol: str) -> Quote: ...


class SyntheticProvider:
    """Deterministic seeded random-walk — for offline demos and tests."""

    name = "synthetic"

    def __init__(self, seed: int = 0) -> None:
        self._seed = seed

    async def fetch(self, symbol: str) -> Quote:
        # Seed per (seed, symbol) so each symbol has its own stable series.
        rng = random.Random(f"{self._seed}:{symbol}")
        base = 100.0 + rng.random() * 900.0
        history: list[float] = []
        price = base
        for _ in range(HISTORY_POINTS):
            price *= 1.0 + rng.uniform(-0.02, 0.02)
            history.append(round(price, 4))
        return Quote(symbol=symbol, price=history[-1], history=history, source=self.name)


class YahooProvider:
    """Live daily closes via yfinance. Network calls run off the event loop."""

    name = "yahoo"

    async def fetch(self, symbol: str) -> Quote:
        history = await asyncio.to_thread(self._fetch_closes, symbol)
        if not history:
            raise ProviderError(f"yahoo returned no data for {symbol!r}")
        return Quote(symbol=symbol, price=history[-1], history=history, source=self.name)

    @staticmethod
    def _fetch_closes(symbol: str) -> list[float]:
        import yfinance  # lazy: keeps import light and tests network-free

        data = yfinance.Ticker(symbol).history(period="3mo", interval="1d")
        closes = [float(c) for c in data["Close"].tolist() if not math.isnan(c)]
        return closes


def get_provider(name: str) -> MarketDataProvider:
    if name == "synthetic":
        return SyntheticProvider()
    if name == "yahoo":
        return YahooProvider()
    raise ValueError(f"unknown market data provider: {name!r}")
