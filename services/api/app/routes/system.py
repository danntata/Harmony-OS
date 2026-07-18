"""System / Update Orchestrator routes (spec §6). Owner only.

Uses a SimulatedDeployer by default (safe for demo/CI). A real DockerDeployer
runs with docker-socket access to build/swap/rollback images in production;
because repos talk only via versioned events, an upstream update can't break the
others, and a breaking event-schema change is flagged before deploy.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.audit import audit
from app.deps import SessionDep, UserDep, client_ip, require_role
from app.models import Role, UpdateHistory, UpstreamPin
from app.release_check import GitHubReleaseChecker
from app.updater import (
    REPOS,
    Deployer,
    PinState,
    ReleaseChecker,
    Upstream,
    UpdateOutcome,
    apply_update,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/system", tags=["system"])


class SimulatedDeployer:
    """Safe default: pretends every step succeeds. Real deploys use DockerDeployer."""

    async def build(self, repo: Upstream, version: str) -> str:
        return f"harmony/{repo}:{version}"

    async def smoke_test(self, image_tag: str) -> bool:
        return True

    async def deploy(self, repo: Upstream, image_tag: str) -> None:
        return None

    async def healthcheck(self, repo: Upstream) -> bool:
        return True

    async def rollback(self, repo: Upstream, image_tag: str) -> None:
        return None


def _release_checker(request: Request) -> ReleaseChecker:
    checker = getattr(request.app.state, "release_checker", None)
    return checker if checker is not None else GitHubReleaseChecker()


def _deployer(request: Request) -> Deployer:
    deployer = getattr(request.app.state, "deployer", None)
    return deployer if deployer is not None else SimulatedDeployer()


class UpdateInfo(BaseModel):
    repo: str
    github_repo: str
    version_line: str
    current_version: str | None
    latest_version: str | None
    changelog: str | None
    changelog_url: str | None


async def _load_pin(session: SessionDep, repo: Upstream) -> UpstreamPin:
    pin = (
        await session.execute(select(UpstreamPin).where(UpstreamPin.repo == repo.value))
    ).scalar_one_or_none()
    if pin is None:
        pin = UpstreamPin(repo=repo.value, known_good=[])
        session.add(pin)
        await session.flush()
    return pin


@router.get("/updates", dependencies=[require_role(Role.OWNER)])
async def list_updates(request: Request, session: SessionDep) -> list[UpdateInfo]:
    checker = _release_checker(request)
    out: list[UpdateInfo] = []
    for repo, spec in REPOS.items():
        pin = await _load_pin(session, repo)
        release = await checker.latest_release(spec.github_repo)
        out.append(
            UpdateInfo(
                repo=repo.value,
                github_repo=spec.github_repo,
                version_line=spec.version_line,
                current_version=pin.version,
                latest_version=release.version if release else None,
                changelog=release.notes if release else None,
                changelog_url=release.url if release else None,
            )
        )
    await session.commit()
    return out


class ApplyRequest(BaseModel):
    version: str


class ApplyResult(BaseModel):
    repo: str
    from_version: str | None
    to_version: str
    outcome: str
    detail: str


@router.post("/updates/{repo}/apply", dependencies=[require_role(Role.OWNER)])
async def apply(
    repo: str, body: ApplyRequest, request: Request, user: UserDep, session: SessionDep
) -> ApplyResult:
    try:
        upstream = Upstream(repo)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="unknown upstream repo") from exc

    pin_row = await _load_pin(session, upstream)
    pin = PinState(
        version=pin_row.version, image_tag=pin_row.image_tag, known_good=list(pin_row.known_good)
    )
    result = await apply_update(upstream, body.version, deployer=_deployer(request), pin=pin)

    if result.outcome is UpdateOutcome.DEPLOYED:
        pin_row.version = pin.version
        pin_row.image_tag = pin.image_tag
        pin_row.known_good = pin.known_good

    session.add(
        UpdateHistory(
            repo=upstream.value, from_version=result.from_version, to_version=result.to_version,
            outcome=result.outcome.value, actor=user.sub,
        )
    )
    await audit(
        session, actor=user.sub, action="system.update.apply",
        detail={"repo": upstream.value, "to": body.version, "outcome": result.outcome.value},
        ip=client_ip(request),
    )
    await session.commit()
    return ApplyResult(
        repo=upstream.value, from_version=result.from_version, to_version=result.to_version,
        outcome=result.outcome.value, detail=result.detail,
    )


class HistoryRow(BaseModel):
    repo: str
    from_version: str | None
    to_version: str
    outcome: str
    actor: str


@router.get("/updates/history", dependencies=[require_role(Role.OWNER)])
async def update_history(session: SessionDep, limit: int = 50) -> list[HistoryRow]:
    rows = (
        await session.execute(
            select(UpdateHistory).order_by(UpdateHistory.at.desc()).limit(min(limit, 200))
        )
    ).scalars()
    return [
        HistoryRow(
            repo=r.repo, from_version=r.from_version, to_version=r.to_version,
            outcome=r.outcome, actor=r.actor,
        )
        for r in rows
    ]
