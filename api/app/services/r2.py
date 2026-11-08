import re
from pathlib import Path

import boto3
from botocore.client import Config

from app.services.r2_config import R2Config

_R2_ROOT = "recordings"


def _sanitize_folder_name(name: str) -> str:
    name = (name or "").strip() or "未关联主播"
    name = re.sub(r'[/\\#%\[\]\{\}\^`"<>|]+', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name[:180] or "未关联主播"


def streamer_folder_from_path(db_path: str) -> str | None:
    """从本地相对路径推断主播目录名，如 抖音直播/主播名/xxx.mp4。"""
    parts = Path(db_path.replace("\\", "/")).parts
    if len(parts) >= 2:
        return parts[-2]
    return None


def object_key_for_file(
    filename: str,
    *,
    streamer_name: str | None = None,
    db_path: str | None = None,
) -> str:
    """
    桶内统一前缀 recordings/，每个主播一个子文件夹，文件名为录制文件名。
    """
    folder = streamer_name or (streamer_folder_from_path(db_path or "") if db_path else None)
    folder = _sanitize_folder_name(folder or "未关联主播")
    basename = Path(filename.replace("\\", "/")).name or "file.bin"
    return f"{_R2_ROOT}/{folder}/{basename}"


def client_for_config(cfg: R2Config):
    if not cfg.configured:
        return None, None
    client = boto3.client(
        "s3",
        endpoint_url=cfg.endpoint_url,
        aws_access_key_id=cfg.access_key_id,
        aws_secret_access_key=cfg.secret_access_key,
        region_name=cfg.region,
        config=Config(signature_version="s3v4"),
    )
    return client, cfg.bucket_name


def get_s3_client():
    """Legacy: env-only. Prefer client_for_config(load_r2_settings(db)) in async code."""
    from app.config import get_settings

    s = get_settings()
    cfg = R2Config(
        endpoint_url=s.r2_endpoint_url,
        access_key_id=s.r2_access_key_id,
        secret_access_key=s.r2_secret_access_key,
        bucket_name=s.r2_bucket_name,
        region=s.r2_region or "auto",
    )
    return client_for_config(cfg)


def object_key_for_file(file_id: int, filename: str) -> str:
    return f"recordings/{file_id}/{filename}"
