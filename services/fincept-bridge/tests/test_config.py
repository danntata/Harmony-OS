import pytest

from fincept_bridge.config import Settings


def test_watchlist_parses_comma_separated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARMONY_WATCHLIST", "BTC-USD,AAPL,EURUSD=X")
    settings = Settings()
    assert settings.watchlist == ["BTC-USD", "AAPL", "EURUSD=X"]


def test_watchlist_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HARMONY_WATCHLIST", raising=False)
    assert Settings().watchlist == ["BTC-USD", "AAPL"]


def test_watchlist_ignores_blank_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARMONY_WATCHLIST", "BTC-USD, ,AAPL,")
    assert Settings().watchlist == ["BTC-USD", "AAPL"]
