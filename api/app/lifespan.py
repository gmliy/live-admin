from contextlib import asynccontextmanager

from sqlalchemy import select

from app import models  # noqa: F401 — register ORM metadata
from app.config import get_settings
from app.db import Base, async_session, engine
from app.models import User
from app.security import hash_password


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def ensure_admin() -> None:
    settings = get_settings()
    async with async_session() as db:
        result = await db.execute(select(User).limit(1))
        if result.scalar_one_or_none():
            return
        user = User(username=settings.admin_username, password_hash=hash_password(settings.admin_password))
        db.add(user)
        await db.commit()


@asynccontextmanager
async def lifespan(app):
    await init_db()
    await ensure_admin()
    yield
    await engine.dispose()
