"""AI Provider Gateway (spec §3b): provider profiles, activation + propagation,
per-role model routing, and token-usage aggregation for the cost panel.

Propagation, not proxying: activating a profile writes a sanitized descriptor
to redis (`harmony:ai:active_profile`) that each service reads to configure its
own native provider client. API keys stay in the vault, referenced by id.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.audit import audit
from app.deps import SessionDep, UserDep, client_ip, require_role
from app.models import ProviderProfile, Role, UsageRecord, VaultSecret
from app.providers_registry import SUPPORTED_PROVIDERS, get_spec

router = APIRouter(prefix="/v1/ai", tags=["ai"])

ACTIVE_PROFILE_KEY = "harmony:ai:active_profile"


class ProviderInfo(BaseModel):
    id: str
    label: str
    is_local: bool
    requires_key: bool
    requires_base_url: bool


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    provider: str
    model: str = Field(min_length=1)
    base_url: str | None = None
    api_key_ref: str | None = None
    deep_model: str | None = None
    quick_model: str | None = None


class ProfileOut(BaseModel):
    id: str
    name: str
    provider: str
    model: str
    base_url: str | None
    api_key_ref: str | None
    deep_model: str | None
    quick_model: str | None
    is_active: bool


def _to_out(p: ProviderProfile) -> ProfileOut:
    return ProfileOut(
        id=p.id, name=p.name, provider=p.provider, model=p.model, base_url=p.base_url,
        api_key_ref=p.api_key_ref, deep_model=p.deep_model, quick_model=p.quick_model,
        is_active=p.is_active,
    )


@router.get("/providers")
async def list_providers(user: UserDep) -> list[ProviderInfo]:
    return [
        ProviderInfo(
            id=s.id, label=s.label, is_local=s.is_local,
            requires_key=s.requires_key, requires_base_url=s.requires_base_url,
        )
        for s in SUPPORTED_PROVIDERS.values()
    ]


async def _validate_profile(body: ProfileIn, session: SessionDep) -> None:
    spec = get_spec(body.provider)
    if spec is None:
        raise HTTPException(status_code=422, detail=f"unsupported provider {body.provider!r}")
    if spec.requires_base_url and not body.base_url:
        raise HTTPException(status_code=422, detail=f"{body.provider} requires base_url")
    if spec.requires_key and not body.api_key_ref:
        raise HTTPException(status_code=422, detail=f"{body.provider} requires an api_key_ref")
    if body.api_key_ref is not None:
        exists = (
            await session.execute(select(VaultSecret).where(VaultSecret.id == body.api_key_ref))
        ).scalar_one_or_none()
        if exists is None:
            raise HTTPException(status_code=422, detail="api_key_ref not found in vault")


@router.post("/profiles", status_code=201, dependencies=[require_role(Role.OWNER)])
async def create_profile(
    body: ProfileIn, request: Request, user: UserDep, session: SessionDep
) -> ProfileOut:
    await _validate_profile(body, session)
    dup = (
        await session.execute(select(ProviderProfile).where(ProviderProfile.name == body.name))
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(status_code=409, detail="profile name already exists")
    profile = ProviderProfile(
        name=body.name, provider=body.provider, model=body.model, base_url=body.base_url,
        api_key_ref=body.api_key_ref, deep_model=body.deep_model, quick_model=body.quick_model,
    )
    session.add(profile)
    await session.flush()
    await audit(session, actor=user.sub, action="ai.profile.create",
                detail={"name": body.name, "provider": body.provider}, ip=client_ip(request))
    await session.commit()
    return _to_out(profile)


@router.get("/profiles", dependencies=[require_role(Role.OWNER)])
async def list_profiles(session: SessionDep) -> list[ProfileOut]:
    rows = (
        await session.execute(select(ProviderProfile).order_by(ProviderProfile.created_at))
    ).scalars()
    return [_to_out(p) for p in rows]


@router.get("/profiles/active")
async def active_profile(user: UserDep, session: SessionDep) -> ProfileOut | None:
    row = (
        await session.execute(select(ProviderProfile).where(ProviderProfile.is_active.is_(True)))
    ).scalar_one_or_none()
    return _to_out(row) if row else None


@router.post("/profiles/{profile_id}/activate", dependencies=[require_role(Role.OWNER)])
async def activate_profile(
    profile_id: str, request: Request, user: UserDep, session: SessionDep
) -> ProfileOut:
    profile = (
        await session.execute(select(ProviderProfile).where(ProviderProfile.id == profile_id))
    ).scalar_one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail="profile not found")

    # Exactly one active profile at a time.
    await session.execute(update(ProviderProfile).values(is_active=False))
    profile.is_active = True
    await session.flush()

    # Propagate a sanitized descriptor (no secret) for services to consume on
    # their next run. Hot switching: in-flight runs finish on the old profile.
    descriptor = {
        "provider": profile.provider,
        "model": profile.model,
        "base_url": profile.base_url,
        "deep_model": profile.deep_model or profile.model,
        "quick_model": profile.quick_model or profile.model,
        "api_key_ref": profile.api_key_ref,
    }
    await request.app.state.bus.redis.set(ACTIVE_PROFILE_KEY, json.dumps(descriptor))
    await audit(session, actor=user.sub, action="ai.profile.activate",
                detail={"name": profile.name, "provider": profile.provider}, ip=client_ip(request))
    await session.commit()
    return _to_out(profile)


class UsageIn(BaseModel):
    provider: str
    model: str
    role: str | None = None
    input_tokens: int = Field(ge=0, default=0)
    output_tokens: int = Field(ge=0, default=0)


@router.post("/usage", status_code=201, dependencies=[require_role(Role.TRADER)])
async def record_usage(body: UsageIn, session: SessionDep) -> dict[str, str]:
    day = datetime.now(UTC).strftime("%Y-%m-%d")
    row = UsageRecord(
        day=day, provider=body.provider, model=body.model, role=body.role,
        input_tokens=body.input_tokens, output_tokens=body.output_tokens,
    )
    session.add(row)
    await session.commit()
    return {"id": row.id, "day": day}


class UsageAggregate(BaseModel):
    day: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int


@router.get("/usage")
async def usage_summary(user: UserDep, session: SessionDep, days: int = 7) -> list[UsageAggregate]:
    result = await session.execute(
        select(
            UsageRecord.day, UsageRecord.provider, UsageRecord.model,
            func.sum(UsageRecord.input_tokens), func.sum(UsageRecord.output_tokens),
        )
        .group_by(UsageRecord.day, UsageRecord.provider, UsageRecord.model)
        .order_by(UsageRecord.day.desc())
        .limit(max(1, min(days, 90)) * 20)
    )
    return [
        UsageAggregate(
            day=day, provider=provider, model=model,
            input_tokens=int(itok or 0), output_tokens=int(otok or 0),
        )
        for day, provider, model, itok, otok in result.all()
    ]
