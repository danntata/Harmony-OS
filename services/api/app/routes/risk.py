"""Kill switch control — halts automation and flags a portfolio flatten.

The Risk Engine reads this flag and rejects every plan while engaged (the outer
gate; Vibe-Trading's own kill switch remains active as defense in depth).
Engaging/clearing requires Owner + fresh MFA (spec §5, §7 risk overrides).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.audit import audit
from app.deps import SessionDep, UserDep, client_ip
from app.models import Role

router = APIRouter(prefix="/v1/risk", tags=["risk"])

KILL_KEY = "harmony:automation:kill"


class KillStatus(BaseModel):
    engaged: bool


def _require_owner_with_fresh_mfa(user: UserDep) -> None:
    if user.role is not Role.OWNER:
        raise HTTPException(status_code=403, detail="owner only")
    if not user.mfa_fresh:
        raise HTTPException(status_code=401, detail="fresh MFA required")


@router.get("/kill-switch")
async def kill_status(request: Request, user: UserDep) -> KillStatus:
    engaged = bool(await request.app.state.bus.redis.get(KILL_KEY))
    return KillStatus(engaged=engaged)


@router.post("/kill-switch")
async def engage_kill(request: Request, user: UserDep, session: SessionDep) -> KillStatus:
    _require_owner_with_fresh_mfa(user)
    await request.app.state.bus.redis.set(KILL_KEY, "1")
    await audit(session, actor=user.sub, action="risk.kill_switch.engage", ip=client_ip(request))
    await session.commit()
    return KillStatus(engaged=True)


@router.delete("/kill-switch")
async def clear_kill(request: Request, user: UserDep, session: SessionDep) -> KillStatus:
    _require_owner_with_fresh_mfa(user)
    await request.app.state.bus.redis.delete(KILL_KEY)
    await audit(session, actor=user.sub, action="risk.kill_switch.clear", ip=client_ip(request))
    await session.commit()
    return KillStatus(engaged=False)
