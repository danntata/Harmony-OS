from decimal import Decimal

import pytest

from broker_gateway.adapter import Order, PaperBrokerAdapter, get_adapter


def order(symbol: str = "AAPL", qty: str = "100") -> Order:
    return Order(
        symbol=symbol,
        direction="LONG",
        quantity=Decimal(qty),
        price=Decimal("100"),
        mode="demo",
    )


async def test_paper_fills_at_requested_price() -> None:
    adapter = PaperBrokerAdapter()
    fill = await adapter.place_order(order())
    assert fill.status == "filled"
    assert fill.fill_price == Decimal("100")
    assert fill.order_id.startswith("paper-")


async def test_paper_rejects_zero_quantity() -> None:
    fill = await PaperBrokerAdapter().place_order(order(qty="0"))
    assert fill.status == "rejected"
    assert fill.fill_price is None


async def test_paper_tracks_and_closes_positions() -> None:
    adapter = PaperBrokerAdapter()
    await adapter.place_order(order("AAPL"))
    await adapter.place_order(order("BTC-USD"))
    assert len(await adapter.positions()) == 2

    closed = await adapter.close_all()
    assert closed == 2
    assert await adapter.positions() == []


async def test_get_adapter_factory() -> None:
    assert get_adapter("paper").name == "paper"
    with pytest.raises(ValueError):
        get_adapter("mt5")  # live adapters install as plugins
