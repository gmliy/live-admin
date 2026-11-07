from functools import lru_cache

import boto3
from botocore.client import Config

from app.config import get_settings


@lru_cache
def get_s3_client():
    settings = get_settings()
    if not settings.r2_endpoint_url or not settings.r2_bucket_name:
        return None, None
    client = boto3.client(
        "s3",
        endpoint_url=settings.r2_endpoint_url,
        aws_access_key_id=settings.r2_access_key_id,
        aws_secret_access_key=settings.r2_secret_access_key,
        region_name=settings.r2_region,
        config=Config(signature_version="s3v4"),
    )
    return client, settings.r2_bucket_name


def object_key_for_file(file_id: int, filename: str) -> str:
    return f"recordings/{file_id}/{filename}"
