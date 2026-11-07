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


@lru_cache
def get_settings() -> Settings:
    return Settings()
