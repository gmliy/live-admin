import boto3
from botocore.client import Config

from app.services.r2_config import R2Config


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
