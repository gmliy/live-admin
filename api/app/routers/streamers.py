from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import ExternalProcessAdapter
from app.adapters.external import normalize_live_url, parse_url_config_entries, platform_from_url
from app.config import get_settings
from app.db import get_db
from app.models import Streamer, User
from app.models.entities import Platform, StreamerStatus
from app.schemas import StopDetail, StreamerCreate, StreamerOut, StreamerStopOut, StreamerUpdate
from app.services.host_agent import request_stop_recording
from app.services.recorder_config_sync import sync_recorder_cookies
from app.services.scanner import ingest_paths, ingest_sealed_files
from app.security import get_current_user

router = APIRouter(prefix="/streamers", tags=["streamers"])


def get_adapter() -> ExternalProcessAdapter:
    s = get_settings()
    return ExternalProcessAdapter(config_path=s.recorder_config_path, downloads_dir=s.recordings_dir)


@router.get("", response_model=list[StreamerOut])
async def list_streamers(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = await db.execute(select(Streamer).order_by(Streamer.id))
    return list(result.scalars().all())


@router.post("", response_model=StreamerOut, status_code=status.HTTP_201_CREATED)
async def create_streamer(
    body: StreamerCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    adapter: ExternalProcessAdapter = Depends(get_adapter),
):
    data = body.model_dump()
    plat = body.platform
    if plat == Platform.douyin and "douyin" not in body.url and "kuaishou" in body.url:
        plat = Platform.kuaishou
        data["platform"] = plat
    data["url"] = normalize_live_url(plat, body.url)
    streamer = Streamer(**data)
    db.add(streamer)
    await db.flush()
    await sync_recorder_cookies(db)
    if streamer.enabled:
        await adapter.add(streamer)
    await db.commit()
    await db.refresh(streamer)
    return streamer


@router.get("/{streamer_id}", response_model=StreamerOut)
async def get_streamer(
    streamer_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    streamer = await db.get(Streamer, streamer_id)
    if not streamer:
        raise HTTPException(status_code=404, detail="Not found")
    return streamer


@router.patch("/{streamer_id}", response_model=StreamerOut)
async def update_streamer(
    streamer_id: int,
    body: StreamerUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    adapter: ExternalProcessAdapter = Depends(get_adapter),
):
    streamer = await db.get(Streamer, streamer_id)
    if not streamer:
        raise HTTPException(status_code=404, detail="Not found")
    old_name = streamer.name
    updates = body.model_dump(exclude_unset=True)
    if "url" in updates:
        plat = updates.get("platform", streamer.platform)
        if isinstance(plat, str):
            from app.models.entities import Platform

            plat = Platform(plat)
        updates["url"] = normalize_live_url(plat, updates["url"])
    for k, v in updates.items():
        setattr(streamer, k, v)
    await sync_recorder_cookies(db)
    await adapter.remove(streamer.id, old_name)
    if streamer.enabled and streamer.url.strip():
        await adapter.add(streamer)
    await db.commit()
    await db.refresh(streamer)
    return streamer


@router.post("/import-config", response_model=list[StreamerOut])
async def import_streamers_from_config(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    adapter: ExternalProcessAdapter = Depends(get_adapter),
):
    """Upsert streamers from URL_config.ini (recover after DB loss)."""
    entries = parse_url_config_entries(adapter._read_config())
    result = await db.execute(select(Streamer))
    by_name = {s.name: s for s in result.scalars().all()}
    created = 0
    updated = 0
    for e in entries:
        existing = by_name.get(e["name"])
        if existing:
            changed = False
            if existing.url != e["url"]:
                existing.url = e["url"]
                changed = True
            if existing.platform != e["platform"]:
                existing.platform = e["platform"]
                changed = True
            if existing.enabled != e["enabled"]:
                existing.enabled = e["enabled"]
                changed = True
            if changed:
                updated += 1
        else:
            streamer = Streamer(
                name=e["name"],
                platform=e["platform"],
                url=e["url"],
                quality="origin",
                enabled=e["enabled"],
                status=StreamerStatus.idle,
            )
            db.add(streamer)
            by_name[e["name"]] = streamer
            created += 1
    await db.commit()
    result = await db.execute(select(Streamer))
    for s in result.scalars():
        if s.enabled and s.url.strip():
            await adapter.add(s)
    result = await db.execute(select(Streamer).order_by(Streamer.id))
    rows = list(result.scalars().all())
    logger = __import__("logging").getLogger("live_admin.streamers")
    logger.info("import-config created=%s updated=%s total_entries=%s", created, updated, len(entries))
    return rows


@router.post("/{streamer_id}/remove-url", response_model=StreamerOut)
async def remove_streamer_url(
    streamer_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    adapter: ExternalProcessAdapter = Depends(get_adapter),
):
    """Comment out URL in recorder config; keep row for later edit."""
    streamer = await db.get(Streamer, streamer_id)
    if not streamer:
        raise HTTPException(status_code=404, detail="Not found")
    await adapter.remove(streamer_id, streamer.name)
    streamer.enabled = False
    streamer.status = StreamerStatus.idle
    await db.commit()
    await db.refresh(streamer)
    return streamer


@router.delete("/{streamer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_streamer(
    streamer_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    adapter: ExternalProcessAdapter = Depends(get_adapter),
):
    streamer = await db.get(Streamer, streamer_id)
    if not streamer:
        raise HTTPException(status_code=404, detail="Not found")
    await adapter.remove(streamer_id, streamer.name, purge=True)
    await db.delete(streamer)
    await db.commit()


@router.post("/{streamer_id}/start", response_model=StreamerOut)
async def start_streamer(
    streamer_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    adapter: ExternalProcessAdapter = Depends(get_adapter),
):
    streamer = await db.get(Streamer, streamer_id)
    if not streamer:
        raise HTTPException(status_code=404, detail="Not found")
    streamer.enabled = True
    streamer.status = StreamerStatus.recording
    await sync_recorder_cookies(db)
    await adapter.start(streamer)
    await db.commit()
    await db.refresh(streamer)
    return streamer


@router.post("/{streamer_id}/stop", response_model=StreamerStopOut)
async def stop_streamer(
    streamer_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    adapter: ExternalProcessAdapter = Depends(get_adapter),
):
    streamer = await db.get(Streamer, streamer_id)
    if not streamer:
        raise HTTPException(status_code=404, detail="Not found")

    await adapter.stop(streamer_id, streamer.name)
    agent = await request_stop_recording(streamer.name)

    agent_configured = not bool(agent.get("skipped"))
    ingested = 0
    message = "已在 URL_config.ini 注释该主播"
    ok = True
    if agent.get("skipped"):
        message = "仅已暂停监测，正在录制的分段会录完为止"
        ingested += await ingest_sealed_files(db)
    elif not agent.get("ok"):
        ok = False
        message = agent.get("detail") or "host agent 调用失败"
    else:
        agent_body = agent.get("agent") or {}
        paths = agent_body.get("finalized_paths") or []
        if paths:
            ingested = await ingest_paths(db, paths)
        ingested += await ingest_sealed_files(db)
        if ingested > 0:
            message = f"录制已结束，入库 {ingested} 个文件"
        else:
            message = "录制已结束，暂无新文件入库"

    streamer.status = StreamerStatus.idle
    await db.commit()
    await db.refresh(streamer)

    phase = "ingested" if ok and ingested > 0 else ("done" if ok else "error")
    stop = StopDetail(
        ok=ok,
        phase=phase,
        message=message,
        ingested_files=ingested,
        agent_configured=agent_configured,
    )
    base = StreamerOut.model_validate(streamer)
    return StreamerStopOut(**base.model_dump(), stop=stop)
