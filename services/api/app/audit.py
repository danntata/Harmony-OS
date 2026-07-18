"""Structured audit trail. Never log secrets — names and outcomes only."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditEvent


async def audit(
    session: AsyncSession,
    *,
    actor: str,
    action: str,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
) -> None:
    session.add(AuditEvent(actor=actor, action=action, detail=detail or {}, ip=ip))
