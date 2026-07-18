import warnings
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from harmony_core.events import EventEnvelope, TradeRecommendationV1
from harmony_core.registry import PAYLOAD_MODELS, UnknownEventWarning, validate_envelope


def make_recommendation_payload() -> dict[str, object]:
    return {
        "symbol": "XAUUSD",
        "direction": "LONG",
        "confidence": 0.92,
        "entry": "3345.20",
        "stop_loss": "3336.10",
        "take_profit": "3368.50",
        "reasoning": ["EMA crossover", "Dollar weakness"],
    }


def test_envelope_round_trip() -> None:
    env = EventEnvelope(
        event="trade.recommendation.v1",
        source="tradingagents",
        payload=make_recommendation_payload(),
    )
    restored = EventEnvelope.model_validate_json(env.model_dump_json())
    assert restored.event == "trade.recommendation.v1"
    assert restored.event_id == env.event_id
    assert restored.timestamp.tzinfo is not None


def test_bad_event_name_rejected() -> None:
    with pytest.raises(ValidationError):
        EventEnvelope(event="TradeRecommendation", source="x", payload={})


def test_confidence_out_of_range_rejected() -> None:
    payload = make_recommendation_payload()
    payload["confidence"] = 1.5
    with pytest.raises(ValidationError):
        TradeRecommendationV1.model_validate(payload)


def test_validate_envelope_returns_typed_payload() -> None:
    data = {
        "event": "trade.recommendation.v1",
        "source": "tradingagents",
        "payload": make_recommendation_payload(),
    }
    env = validate_envelope(data)
    rec = TradeRecommendationV1.model_validate(env.payload)
    assert rec.direction == "LONG"
    assert rec.entry == Decimal("3345.20")


def test_validate_envelope_rejects_bad_payload() -> None:
    data = {
        "event": "trade.recommendation.v1",
        "source": "tradingagents",
        "payload": {"symbol": "XAUUSD"},
    }
    with pytest.raises(ValidationError):
        validate_envelope(data)


def test_unknown_event_warns_but_passes() -> None:
    data = {
        "event": "custom.thing.v1",
        "source": "plugin",
        "correlation_id": str(uuid4()),
        "payload": {"anything": True},
    }
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        env = validate_envelope(data)
    assert env.event == "custom.thing.v1"
    assert any(issubclass(w.category, UnknownEventWarning) for w in caught)


def test_market_snapshot_carries_optional_data_source() -> None:
    from harmony_core.events import MarketSnapshotV1

    with_source = MarketSnapshotV1.model_validate(
        {
            "symbol": "BTC-USD",
            "price": "65000.00",
            "indicators": {"ema20": 64000.0},
            "as_of": "2026-07-18T12:00:00Z",
            "data_source": "yahoo",
        }
    )
    assert with_source.data_source == "yahoo"

    without_source = MarketSnapshotV1.model_validate(
        {"symbol": "BTC-USD", "price": "65000.00", "as_of": "2026-07-18T12:00:00Z"}
    )
    assert without_source.data_source is None


def test_all_pipeline_events_registered() -> None:
    expected = {
        "market.snapshot.v1",
        "trade.recommendation.v1",
        "trade.plan.v1",
        "trade.approved.v1",
        "trade.rejected.v1",
        "trade.executed.v1",
        "pipeline.status.v1",
    }
    assert expected <= set(PAYLOAD_MODELS)
