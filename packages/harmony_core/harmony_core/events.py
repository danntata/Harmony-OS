"""Versioned event envelope and payload schemas for the Harmony pipeline.

Human-readable registry: docs/events/README.md. Existing versions are
immutable — breaking changes require a new ``.vN`` payload model.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

EVENT_NAME_PATTERN = r"^[a-z_]+\.[a-z_]+\.v\d+$"

Direction = Literal["LONG", "SHORT"]
TradeMode = Literal["demo", "live"]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class EventEnvelope(BaseModel):
    model_config = ConfigDict(frozen=True)

    event: str = Field(pattern=EVENT_NAME_PATTERN)
    source: str = Field(min_length=1)
    timestamp: datetime = Field(default_factory=_utc_now)
    event_id: UUID = Field(default_factory=uuid4)
    correlation_id: UUID | None = None
    payload: dict[str, Any]


class NewsItem(BaseModel):
    headline: str
    sentiment: float = Field(ge=-1, le=1)


class MarketSnapshotV1(BaseModel):
    symbol: str
    price: Decimal
    indicators: dict[str, float] = Field(default_factory=dict)
    news: list[NewsItem] = Field(default_factory=list)
    regime: str | None = None
    as_of: datetime
    # Which upstream actually supplied this data (e.g. "yahoo", "synthetic").
    # Additive optional field — surfaced in the UI for honest source labeling.
    data_source: str | None = None


class TradeRecommendationV1(BaseModel):
    symbol: str
    direction: Direction
    confidence: float = Field(ge=0, le=1)
    entry: Decimal
    stop_loss: Decimal
    take_profit: Decimal
    reasoning: list[str] = Field(default_factory=list)


class TradePlanV1(BaseModel):
    symbol: str
    direction: Direction
    entry: Decimal
    stop_loss: Decimal
    take_profit: Decimal
    position_size: Decimal
    risk_pct: float = Field(ge=0, le=100)
    strategy: str
    mode: TradeMode
    recommendation_event_id: UUID


class TradeApprovedV1(BaseModel):
    plan_event_id: UUID
    checks: dict[str, Literal["pass", "fail"]]
    # Executable order snapshot (additive, optional) so the Broker Gateway can
    # act on the approval without re-reading the plan.
    symbol: str | None = None
    direction: Direction | None = None
    position_size: Decimal | None = None
    entry: Decimal | None = None
    mode: TradeMode | None = None


class TradeRejectedV1(BaseModel):
    plan_event_id: UUID
    checks: dict[str, Literal["pass", "fail"]]
    reason: str


class TradeExecutedV1(BaseModel):
    plan_event_id: UUID
    broker: str
    order_id: str
    status: Literal["filled", "partial", "rejected"]
    fill_price: Decimal | None = None
    mode: TradeMode
    # Symbol/direction carried through (additive, optional) for the journal.
    symbol: str | None = None
    direction: Direction | None = None


PipelineStage = Literal["fincept", "tradingagents", "vibetrading", "risk", "broker"]


class PipelineStatusV1(BaseModel):
    stage: PipelineStage
    status: Literal["received"]
    ref_event_id: UUID
