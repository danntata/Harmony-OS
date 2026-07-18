from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import init_db, make_engine, make_session_factory
from app.models import RefreshToken, Role, User


@pytest.fixture
async def session_factory() -> async_sessionmaker[AsyncSession]:
    engine = make_engine("sqlite+aiosqlite://")
    await init_db(engine)
    return make_session_factory(engine)


async def test_create_user(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as session:
        user = User(email="dan@example.com", password_hash="x", role=Role.OWNER)
        session.add(user)
        await session.commit()

        found = (await session.execute(select(User))).scalar_one()
        assert found.email == "dan@example.com"
        assert found.role is Role.OWNER
        assert found.mfa_enabled is False
        assert found.failed_logins == 0


async def test_email_unique(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as session:
        session.add(User(email="dan@example.com", password_hash="x", role=Role.OWNER))
        await session.commit()
        session.add(User(email="dan@example.com", password_hash="y", role=Role.VIEWER))
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_refresh_token_round_trip(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = User(email="dan@example.com", password_hash="x", role=Role.OWNER)
        session.add(user)
        await session.flush()
        token = RefreshToken(
            user_id=user.id,
            token_hash="a" * 64,
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
        session.add(token)
        await session.commit()

        found = (await session.execute(select(RefreshToken))).scalar_one()
        assert found.user_id == user.id
        assert found.revoked_at is None
