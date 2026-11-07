import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import RecordingFile, User
from app.security import get_current_user
from app.services.r2 import get_s3_client, object_key_for_file

router = APIRouter(prefix="/files", tags=["files"])


@router.get("")
async def list_files(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    streamer_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    q = select(RecordingFile).order_by(RecordingFile.id.desc())
    if streamer_id is not None:
        q = q.where(RecordingFile.streamer_id == streamer_id)
    q = q.offset(offset).limit(limit)
    result = await db.execute(q)
    files = result.scalars().all()
    return [
        {
            "id": f.id,
            "streamer_id": f.streamer_id,
            "path": f.path,
            "size_bytes": f.size_bytes,
            "storage_location": f.storage_location.value,
            "checksum_sha256": f.checksum_sha256,
            "sealed": f.sealed,
            "sealed_at": f.sealed_at,
            "created_at": f.created_at,
        }
        for f in files
    ]


@router.get("/{file_id}/download")
async def download_file(
    file_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rec = await db.get(RecordingFile, file_id)
    if not rec or not rec.sealed:
        raise HTTPException(status_code=404, detail="File not available")
    path = Path(rec.path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(
        path,
        media_type="video/mp2t",
        filename=path.name,
    )


@router.get("/{file_id}/stream")
async def stream_file(
    file_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rec = await db.get(RecordingFile, file_id)
    if not rec or not rec.sealed:
        raise HTTPException(status_code=404, detail="File not available")
    path = Path(rec.path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing on disk")

    def iterfile():
        with path.open("rb") as f:
            while chunk := f.read(1024 * 512):
                yield chunk

    return StreamingResponse(iterfile(), media_type="video/mp2t")


@router.get("/{file_id}/presign")
async def presign_r2(
    file_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
    expires_in: int = Query(3600, ge=60, le=86400),
):
    rec = await db.get(RecordingFile, file_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Not found")
    client, bucket = get_s3_client()
    if not client or not bucket:
        raise HTTPException(status_code=503, detail="R2 not configured")
    key = object_key_for_file(rec.id, Path(rec.path).name)
    url = client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expires_in,
    )
    return {"url": url, "expires_in": expires_in}
