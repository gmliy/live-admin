import mimetypes
import re
from pathlib import Path

from fastapi import HTTPException, Request, status
from fastapi.responses import FileResponse, Response

from app.config import get_settings

_MEDIA = {
    ".ts": "video/mp2t",
    ".mp4": "video/mp4",
    ".mkv": "video/x-matroska",
    ".flv": "video/x-flv",
}

_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


def resolve_recording_path(db_path: str) -> Path:
    """Resolve DB path to a file under RECORDINGS_DIR; 404 on traversal or missing."""
    root = Path(get_settings().recordings_dir).resolve()
    candidate = Path(db_path)
    if not candidate.is_absolute():
        candidate = (root / candidate).resolve()
    else:
        candidate = candidate.resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not available")
    if not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not available")
    return candidate


def content_type_for(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in _MEDIA:
        return _MEDIA[ext]
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def content_disposition(path: Path, *, inline: bool) -> str:
    from urllib.parse import quote

    name = path.name
    disp = "inline" if inline else "attachment"
    return f"{disp}; filename*=UTF-8''{quote(name)}"


def file_download_response(path: Path, request: Request, *, inline: bool = False) -> Response:
    media = content_type_for(path)
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Disposition": content_disposition(path, inline=inline),
    }
    size = path.stat().st_size
    range_header = request.headers.get("range")
    if range_header:
        m = _RANGE_RE.match(range_header.strip())
        if not m:
            return FileResponse(path, media_type=media, headers=headers)
        start_s, end_s = m.groups()
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else size - 1
        if start >= size or start < 0:
            raise HTTPException(status_code=416, detail="Range not satisfiable")
        end = min(end, size - 1)
        length = end - start + 1

        def iter_range():
            with path.open("rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(1024 * 512, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        from starlette.responses import StreamingResponse

        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        headers["Content-Length"] = str(length)
        return StreamingResponse(
            iter_range(),
            status_code=206,
            media_type=media,
            headers=headers,
        )

    return FileResponse(path, media_type=media, headers=headers)
