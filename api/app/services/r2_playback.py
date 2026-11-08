import re
from pathlib import Path
from urllib.parse import quote

from botocore.exceptions import ClientError
from fastapi import HTTPException, Request, status

from app.models import RecordingFile, Streamer
from app.services.file_serve import content_disposition, content_type_for
from app.services.r2 import client_for_config, object_key_for_file
from app.services.r2_config import load_r2_settings
from sqlalchemy.ext.asyncio import AsyncSession


async def recording_object_key(db: AsyncSession, rec: RecordingFile) -> str:
    streamer_name: str | None = None
    if rec.streamer_id:
        streamer = await db.get(Streamer, rec.streamer_id)
        streamer_name = streamer.name if streamer else None
    return object_key_for_file(
        Path(rec.path).name,
        streamer_name=streamer_name,
        db_path=rec.path,
    )


def r2_object_exists(client, bucket: str, key: str) -> bool:
    try:
        client.head_object(Bucket=bucket, Key=key)
        return True
    except ClientError:
        return False


def presign_r2_get(
    client,
    bucket: str,
    key: str,
    *,
    filename: str,
    expires_in: int,
    inline: bool = False,
) -> str:
    name = Path(filename).name or "recording.mp4"
    disp = "inline" if inline else "attachment"
    params = {
        "Bucket": bucket,
        "Key": key,
        "ResponseContentDisposition": f"{disp}; filename*=UTF-8''{quote(name)}",
        "ResponseContentType": content_type_for(Path(name)),
    }
    return client.generate_presigned_url("get_object", Params=params, ExpiresIn=expires_in)


async def try_presign_recording(
    db: AsyncSession,
    rec: RecordingFile,
    *,
    expires_in: int,
    inline: bool,
) -> str | None:
    cfg = await load_r2_settings(db)
    client, bucket = client_for_config(cfg)
    if not client or not bucket:
        return None
    key = await recording_object_key(db, rec)
    if not r2_object_exists(client, bucket, key):
        return None
    return presign_r2_get(
        client,
        bucket,
        key,
        filename=Path(rec.path).name,
        expires_in=expires_in,
        inline=inline,
    )


_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


def r2_download_response(
    client,
    bucket: str,
    key: str,
    request: Request,
    *,
    filename: str,
    inline: bool = False,
):
    """Stream object from R2 through our API (same-origin for <video>)."""
    from starlette.responses import StreamingResponse

    name = Path(filename).name or "recording.mp4"
    media = content_type_for(Path(name))
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Disposition": content_disposition(Path(name), inline=inline),
    }
    range_header = request.headers.get("range")
    params: dict = {"Bucket": bucket, "Key": key}
    if range_header and _RANGE_RE.match(range_header.strip()):
        params["Range"] = range_header.strip()
    try:
        obj = client.get_object(**params)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in ("NoSuchKey", "404"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="R2 object missing") from exc
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="R2 read failed") from exc

    status_code = status.HTTP_206_PARTIAL_CONTENT if range_header else status.HTTP_200_OK
    if obj.get("ContentRange"):
        headers["Content-Range"] = obj["ContentRange"]
        status_code = status.HTTP_206_PARTIAL_CONTENT
    if obj.get("ContentLength") is not None:
        headers["Content-Length"] = str(obj["ContentLength"])

    body = obj["Body"]

    def iter_chunks():
        try:
            while True:
                chunk = body.read(1024 * 512)
                if not chunk:
                    break
                yield chunk
        finally:
            body.close()

    return StreamingResponse(iter_chunks(), status_code=status_code, media_type=media, headers=headers)
