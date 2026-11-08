from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://liveadmin:liveadmin@localhost:5432/liveadmin"
    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    admin_username: str = "admin"
    admin_password: str = "admin"

    secrets_encryption_key: str = ""

    cors_origins: str = "https://s.gitxx.xyz"

    recorder_config_path: str = "./DouyinLiveRecorder/config/URL_config.ini"
    recordings_dir: str = "./DouyinLiveRecorder/downloads"

    login_rate_limit_per_minute: int = 10

    seal_idle_seconds: int = 60
    scan_interval_seconds: int = 10
    worker_ts_to_mp4: bool = True
    worker_mp4_faststart: bool = True

    upload_concurrency: int = 2
    upload_rate_limit_mbps: float = 10.0
    upload_max_retries: int = 5
    auto_upload_on_seal: bool = False

    r2_endpoint_url: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""
    r2_region: str = "auto"

    default_storage_policy: str = "local"
    disk_high_watermark_gb: float = 50.0
    disk_low_watermark_gb: float = 40.0

    download_signing_key: str = ""
    public_download_base_url: str = "https://s.gitxx.xyz"
    download_link_ttl_hours: int = 24

    douyin_cookie: str = ""
    kuaishou_cookie: str = ""

    host_agent_url: str = ""
    host_agent_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
