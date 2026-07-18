"""Update Orchestrator core (spec §6): pinned upstream tracking, GitHub release
checks, and a health-gated deploy state machine with automatic rollback.

The Deployer is abstracted so the control logic is fully testable: the default
SimulatedDeployer is safe for demo/CI, while a real DockerDeployer (documented,
runs with docker-socket access) performs actual build/swap/rollback in
production. Upstreams are always pinned — never a blind `latest`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable

logger = logging.getLogger(__name__)


class Upstream(StrEnum):
    FINCEPT = "fincept"
    TRADINGAGENTS = "tradingagents"
    VIBETRADING = "vibetrading"


@dataclass(frozen=True)
class RepoSpec:
    key: Upstream
    github_repo: str  # owner/name
    version_line: str  # human note on the pinned line


REPOS: dict[Upstream, RepoSpec] = {
    Upstream.FINCEPT: RepoSpec(
        Upstream.FINCEPT, "Fincept-Corporation/FinceptTerminal", "v4.x"
    ),
    Upstream.TRADINGAGENTS: RepoSpec(
        Upstream.TRADINGAGENTS, "TauricResearch/TradingAgents", "v0.2.x"
    ),
    Upstream.VIBETRADING: RepoSpec(Upstream.VIBETRADING, "HKUDS/Vibe-Trading", "v0.1.x"),
}


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    url: str


@runtime_checkable
class ReleaseChecker(Protocol):
    async def latest_release(self, github_repo: str) -> Release | None: ...


@runtime_checkable
class Deployer(Protocol):
    async def build(self, repo: Upstream, version: str) -> str: ...
    async def smoke_test(self, image_tag: str) -> bool: ...
    async def deploy(self, repo: Upstream, image_tag: str) -> None: ...
    async def healthcheck(self, repo: Upstream) -> bool: ...
    async def rollback(self, repo: Upstream, image_tag: str) -> None: ...


class UpdateOutcome(StrEnum):
    DEPLOYED = "deployed"
    SMOKE_FAILED = "smoke_failed"
    ROLLED_BACK = "rolled_back"


@dataclass
class UpdateResult:
    repo: Upstream
    from_version: str | None
    to_version: str
    outcome: UpdateOutcome
    image_tag: str | None = None
    detail: str = ""


@dataclass
class PinState:
    """In-memory view of a repo's pin; persisted by the caller."""

    version: str | None = None
    image_tag: str | None = None
    # Last-2 known-good images for instant rollback (newest last).
    known_good: list[str] = field(default_factory=list)


async def apply_update(
    repo: Upstream,
    version: str,
    *,
    deployer: Deployer,
    pin: PinState,
) -> UpdateResult:
    """Build → smoke test → swap → healthcheck, rolling back on any failure.

    On success the pin advances and the known-good image list keeps the last 2.
    """
    from_version = pin.version
    image_tag = await deployer.build(repo, version)

    if not await deployer.smoke_test(image_tag):
        logger.warning("update %s→%s failed smoke test; not deploying", repo, version)
        return UpdateResult(
            repo, from_version, version, UpdateOutcome.SMOKE_FAILED, detail="smoke test failed"
        )

    await deployer.deploy(repo, image_tag)
    if not await deployer.healthcheck(repo):
        previous = pin.known_good[-1] if pin.known_good else None
        if previous is not None:
            await deployer.rollback(repo, previous)
        logger.warning("update %s→%s failed healthcheck; rolled back to %s", repo, version, previous)
        return UpdateResult(
            repo, from_version, version, UpdateOutcome.ROLLED_BACK,
            image_tag=previous, detail="healthcheck failed after deploy",
        )

    # Success: advance the pin, keep the last 2 known-good images.
    pin.version = version
    pin.image_tag = image_tag
    pin.known_good = [*pin.known_good, image_tag][-2:]
    logger.info("update %s→%s deployed (%s)", repo, version, image_tag)
    return UpdateResult(
        repo, from_version, version, UpdateOutcome.DEPLOYED, image_tag=image_tag
    )
