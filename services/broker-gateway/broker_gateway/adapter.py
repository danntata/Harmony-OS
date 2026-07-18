"""The BrokerAdapter plugin interface + a paper (demo) implementation.

New brokers (MT5, IBKR, Binance, Bybit, Kraken, Alpaca, …) implement this
interface and drop in without touching core code (spec §12). Live adapters are
the only services allowed outbound to broker APIs (spec §7 egress rules).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol, runtime_checkable

Direction = Literal["LONG", "SHORT"]
TradeMode = Literal["demo", "live"]
OrderStatus = Literal["filled", "partial", "rejected"]


@dataclass(frozen=True)
class Order:
    symbol: str
    direction: Direction
    quantity: Decimal
    price: Decimal  # requested/limit price
    mode: TradeMode


@dataclass(frozen=True)
class Fill:
    order_id: str
    status: OrderStatus
    fill_price: Decimal | None


@dataclass(frozen=True)
class Account:
    broker: str
    mode: TradeMode
    balance: Decimal
    currency: str = "USD"


@dataclass(frozen=True)
class Position:
    symbol: str
    direction: Direction
    quantity: Decimal
    entry_price: Decimal


@runtime_checkable
class BrokerAdapter(Protocol):
    name: str
    mode: TradeMode

    async def connect(self) -> None: ...
    async def get_account(self) -> Account: ...
    async def place_order(self, order: Order) -> Fill: ...
    async def positions(self) -> list[Position]: ...
    async def close_all(self) -> int: ...


class PaperBrokerAdapter:
    """In-memory paper broker: fills at the requested price, tracks positions."""

    name = "paper"
    mode: TradeMode = "demo"

    def __init__(self, *, starting_balance: Decimal = Decimal("100000")) -> None:
        self._balance = starting_balance
        self._positions: dict[str, Position] = {}
        self._counter = 0

    async def connect(self) -> None:
        return None

    async def get_account(self) -> Account:
        return Account(broker=self.name, mode=self.mode, balance=self._balance)

    async def place_order(self, order: Order) -> Fill:
        self._counter += 1
        order_id = f"paper-{self._counter:06d}"
        if order.quantity <= 0:
            return Fill(order_id=order_id, status="rejected", fill_price=None)
        # One position per symbol in the paper book; a new order replaces it.
        self._positions[order.symbol] = Position(
            symbol=order.symbol,
            direction=order.direction,
            quantity=order.quantity,
            entry_price=order.price,
        )
        return Fill(order_id=order_id, status="filled", fill_price=order.price)

    async def positions(self) -> list[Position]:
        return list(self._positions.values())

    async def close_all(self) -> int:
        count = len(self._positions)
        self._positions.clear()
        return count


def get_adapter(name: str, *, mode: TradeMode = "demo") -> BrokerAdapter:
    if name == "paper":
        return PaperBrokerAdapter()
    raise ValueError(
        f"unknown broker adapter: {name!r} "
        "(live adapters MT5/IBKR/Binance/etc. install as plugins — see spec §12)"
    )
