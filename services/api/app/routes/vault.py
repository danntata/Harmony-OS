"""Encrypted API-key vault + audit read. Owner only. Secrets are write-only."""

from __future__ import annotations

from datetime import datetime
from typing import Any, cast

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import CursorResult, delete, select

from app.audit import audit
from app.deps import SessionDep, UserDep, client_ip, require_role
from app.models import AuditEvent, Role, VaultSecret
from app.vault import encrypt

router = APIRouter(prefix="/v1", tags=["vault"])


class StoreKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    secret: str = Field(min_length=1)


class KeyInfo(BaseModel):
    id: str
    name: str
    created_at: datetime | None = None


@router.post("/vault/keys", status_code=201, dependencies=[require_role(Role.OWNER)])
async def store_key(
    body: StoreKeyRequest, user: UserDep, session: SessionDep, request: Request
) -> KeyInfo:
    existing = (
        await session.execute(select(VaultSecret).where(VaultSecret.name == body.name))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="key name already exists")
    nonce, ciphertext = encrypt(request.app.state.secrets.vault_key, body.secret)
    row = VaultSecret(name=body.name, nonce=nonce, ciphertext=ciphertext)
    session.add(row)
    await session.flush()
    await audit(
        session,
        actor=user.sub,
        action="vault.store",
        detail={"name": body.name},
        ip=client_ip(request),
    )
    await session.commit()
    return KeyInfo(id=row.id, name=row.name)


@router.get("/vault/keys", dependencies=[require_role(Role.OWNER)])
async def list_keys(session: SessionDep) -> list[KeyInfo]:
    rows = (
        await session.execute(select(VaultSecret).order_by(VaultSecret.created_at.desc()))
    ).scalars()
    # Ciphertext is never serialized — names and metadata only.
    return [KeyInfo(id=r.id, name=r.name, created_at=r.created_at) for r in rows]


@router.delete("/vault/keys/{key_id}", status_code=204, dependencies=[require_role(Role.OWNER)])
async def delete_key(
    key_id: str, user: UserDep, session: SessionDep, request: Request
) -> None:
    result = cast(
        "CursorResult[Any]",
        await session.execute(delete(VaultSecret).where(VaultSecret.id == key_id)),
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="not found")
    await audit(
        session, actor=user.sub, action="vault.delete", detail={"id": key_id}, ip=client_ip(request)
    )
    await session.commit()


class AuditRow(BaseModel):
    at: datetime | None
    actor: str
    action: str
    detail: dict[str, object]
    ip: str | None


@router.get("/audit", dependencies=[require_role(Role.OWNER)])
async def read_audit(session: SessionDep, limit: int = 100) -> list[AuditRow]:
    rows = (
        await session.execute(
            select(AuditEvent).order_by(AuditEvent.at.desc()).limit(min(limit, 500))
        )
    ).scalars()
    return [
        AuditRow(at=r.at, actor=r.actor, action=r.action, detail=r.detail, ip=r.ip) for r in rows
    ]
