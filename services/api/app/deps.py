"""FastAPI dependencies: db session, current user, role checks (deny by default)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated, cast

import jwt as pyjwt
from fastapi import Depends, HTTPException, Request
from fastapi.params import Depends as DependsType
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role
from app.security import AccessClaims, decode_access_token

_bearer = HTTPBearer(auto_error=False)

ROLE_RANK = {Role.VIEWER: 0, Role.TRADER: 1, Role.OWNER: 2}


def role_at_least(role: Role, minimum: Role) -> bool:
    return ROLE_RANK[role] >= ROLE_RANK[minimum]


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def require_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AccessClaims:
    if credentials is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    try:
        return decode_access_token(credentials.credentials, request.app.state.secrets.jwt_secret)
    except pyjwt.InvalidTokenError as exc:
        raise HTTPException(status_code=401, detail="invalid token") from exc


UserDep = Annotated[AccessClaims, Depends(require_user)]


def require_role(minimum: Role) -> DependsType:
    async def check(user: UserDep) -> AccessClaims:
        if not role_at_least(user.role, minimum):
            raise HTTPException(status_code=403, detail="insufficient role")
        return user

    return cast(DependsType, Depends(check))


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
