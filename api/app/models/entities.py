import enum
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Platform(str, enum.Enum):
    douyin = "douyin"
    kuaishou = "kuaishou"


class StreamerStatus(str, enum.Enum):
    idle = "idle"
    live = "live"
    recording = "recording"
    error = "error"


class TaskStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    stopped = "stopped"
    error = "error"


class StorageLocation(str, enum.Enum):
    local = "local"
    r2 = "r2"
    both = "both"


class UploadStatus(str, enum.Enum):
    pending = "pending"
    uploading = "uploading"
    done = "done"
    failed = "failed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Streamer(Base):
    __tablename__ = "streamers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    platform: Mapped[Platform] = mapped_column(Enum(Platform))
    url: Mapped[str] = mapped_column(String(512))
    quality: Mapped[str] = mapped_column(String(32), default="origin")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[StreamerStatus] = mapped_column(Enum(StreamerStatus), default=StreamerStatus.idle)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    tasks: Mapped[list["RecordingTask"]] = relationship(back_populates="streamer")


class RecordingTask(Base):
    __tablename__ = "recording_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    streamer_id: Mapped[int] = mapped_column(ForeignKey("streamers.id"), index=True)
    status: Mapped[TaskStatus] = mapped_column(Enum(TaskStatus), default=TaskStatus.pending)
    log: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    streamer: Mapped["Streamer"] = relationship(back_populates="tasks")
    files: Mapped[list["RecordingFile"]] = relationship(back_populates="task")


class RecordingFile(Base):
    __tablename__ = "recording_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("recording_tasks.id"), nullable=True, index=True)
    streamer_id: Mapped[int | None] = mapped_column(ForeignKey("streamers.id"), nullable=True, index=True)
    path: Mapped[str] = mapped_column(String(1024))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    storage_location: Mapped[StorageLocation] = mapped_column(
        Enum(StorageLocation), default=StorageLocation.local
    )
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sealed: Mapped[bool] = mapped_column(Boolean, default=False)
    sealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    task: Mapped["RecordingTask | None"] = relationship(back_populates="files")
    upload_jobs: Mapped[list["UploadJob"]] = relationship(
        back_populates="file", cascade="all, delete-orphan"
    )


class UploadJob(Base):
    __tablename__ = "upload_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_id: Mapped[int] = mapped_column(ForeignKey("recording_files.id"), index=True)
    status: Mapped[UploadStatus] = mapped_column(Enum(UploadStatus), default=UploadStatus.pending)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    user_initiated: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    bytes_total: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    bytes_uploaded: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    file: Mapped["RecordingFile"] = relationship(back_populates="upload_jobs")


class StoragePolicy(Base):
    __tablename__ = "storage_policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    location: Mapped[StorageLocation] = mapped_column(Enum(StorageLocation))
    disk_high_watermark_gb: Mapped[float] = mapped_column(Float, default=50.0)
    disk_low_watermark_gb: Mapped[float] = mapped_column(Float, default=40.0)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class SettingsRow(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    value_encrypted: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
