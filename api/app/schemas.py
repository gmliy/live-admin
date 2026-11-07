from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, HttpUrl

from app.models.entities import Platform, StreamerStatus


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class StreamerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    platform: Platform
    url: str = Field(min_length=1, max_length=512)
    quality: str = "origin"
    enabled: bool = True


class StreamerUpdate(BaseModel):
    name: Optional[str] = None
    platform: Optional[Platform] = None
    url: Optional[str] = None
    quality: Optional[str] = None
    enabled: Optional[bool] = None


class StreamerOut(BaseModel):
    id: int
    name: str
    platform: Platform
    url: str
    quality: str
    enabled: bool
    status: StreamerStatus
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class StopDetail(BaseModel):
    ok: bool
    phase: str
    message: str
    ingested_files: int = 0
    agent_configured: bool = True


class StreamerStopOut(StreamerOut):
    stop: StopDetail
