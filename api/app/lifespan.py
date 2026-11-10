from contextlib import asynccontextmanager

from sqlalchemy import select, update

from app import models  # noqa: F401 — register ORM metadata
from app.config import get_settings
from app.db import Base, async_session, engine
from app.models import StoragePolicy, UploadJob, User
from app.models.entities import StorageLocation, UploadStatus
from app.security import hash_password
from app.services.recorder_config_sync import sync_recorder_cookies


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def cancel_legacy_auto_upload_jobs() -> None:
    """Drop pending jobs from old auto-upload-on-seal behavior."""
    async with async_session() as db:
        await db.execute(
            update(UploadJob)
            .where(
                UploadJob.status == UploadStatus.pending,
                UploadJob.user_initiated.is_(False),
            )
            .values(
                status=UploadStatus.failed,
                last_error="已关闭自动上传；请在文件库手动选择上传到 R2",
            )
        )
        await db.commit()


async def ensure_default_storage_policy() -> None:
    settings = get_settings()
    async with async_session() as db:
        result = await db.execute(select(StoragePolicy).where(StoragePolicy.is_default.is_(True)))
        if result.scalar_one_or_none():
            return
        db.add(
            StoragePolicy(
                name="default",
                location=StorageLocation(settings.default_storage_policy),
                disk_high_watermark_gb=float(settings.disk_high_watermark_gb),
                disk_low_watermark_gb=float(settings.disk_low_watermark_gb),
                is_default=True,
            )
        )
        await db.commit()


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
    await ensure_default_storage_policy()
    await cancel_legacy_auto_upload_jobs()
    async with async_session() as db:
        try:
            await sync_recorder_cookies(db)
        except Exception:
            import logging

            logging.getLogger("live_admin.recorder_sync").exception("startup cookie sync failed")
    yield
    from app.services.cookie_browser import browser as cookie_browser

    await cookie_browser.stop()
    await engine.dispose()
