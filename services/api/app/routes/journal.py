"""Trading journal read API + performance summary (spec §11)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from app.deps import SessionDep, require_role
from app.models import JournalEntry, Role

router = APIRouter(prefix="/v1/journal", tags=["journal"])


class JournalRow(BaseModel):
    at: datetime | None
    symbol: str | None
    direction: str | None
    broker: str
    order_id: str
    status: str
    fill_price: str | None
    mode: str
    correlation_id: str | None


@router.get("", dependencies=[require_role(Role.VIEWER)])
async def list_journal(session: SessionDep, limit: int = 100) -> list[JournalRow]:
    rows = (
        await session.execute(
            select(JournalEntry).order_by(JournalEntry.at.desc()).limit(min(limit, 500))
        )
    ).scalars()
    return [
        JournalRow(
            at=r.at, symbol=r.symbol, direction=r.direction, broker=r.broker,
            order_id=r.order_id, status=r.status, fill_price=r.fill_price, mode=r.mode,
            correlation_id=r.correlation_id,
        )
        for r in rows
    ]


class JournalSummary(BaseModel):
    total: int
    filled: int
    rejected: int
    by_symbol: dict[str, int]


@router.get("/summary", dependencies=[require_role(Role.VIEWER)])
async def journal_summary(session: SessionDep) -> JournalSummary:
    total = (await session.execute(select(func.count()).select_from(JournalEntry))).scalar_one()
    filled = (
        await session.execute(
            select(func.count()).select_from(JournalEntry).where(JournalEntry.status == "filled")
        )
    ).scalar_one()
    rejected = (
        await session.execute(
            select(func.count()).select_from(JournalEntry).where(JournalEntry.status == "rejected")
        )
    ).scalar_one()
    by_symbol_rows = await session.execute(
        select(JournalEntry.symbol, func.count())
        .where(JournalEntry.symbol.is_not(None))
        .group_by(JournalEntry.symbol)
    )
    by_symbol = {sym: count for sym, count in by_symbol_rows.all() if sym}
    return JournalSummary(total=total, filled=filled, rejected=rejected, by_symbol=by_symbol)
