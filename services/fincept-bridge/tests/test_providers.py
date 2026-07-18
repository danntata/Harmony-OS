import pytest

from fincept_bridge.providers import SyntheticProvider, get_provider


async def test_synthetic_is_deterministic_for_seed() -> None:
    a = await SyntheticProvider(seed=42).fetch("BTC-USD")
    b = await SyntheticProvider(seed=42).fetch("BTC-USD")
    assert a.price == b.price
    assert a.history == b.history


async def test_synthetic_differs_by_symbol() -> None:
    provider = SyntheticProvider(seed=42)
    btc = await provider.fetch("BTC-USD")
    aapl = await provider.fetch("AAPL")
    assert btc.history != aapl.history


async def test_synthetic_shape() -> None:
    quote = await SyntheticProvider(seed=1).fetch("AAPL")
    assert quote.symbol == "AAPL"
    assert quote.source == "synthetic"
    assert len(quote.history) >= 50
    assert quote.price == quote.history[-1]
    assert all(p > 0 for p in quote.history)


def test_get_provider_factory() -> None:
    assert get_provider("synthetic").name == "synthetic"
    assert get_provider("yahoo").name == "yahoo"


def test_get_provider_unknown_raises() -> None:
    with pytest.raises(ValueError):
        get_provider("nope")
