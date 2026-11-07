from app.models.entities import UploadStatus

UPLOAD_STATUS_ZH: dict[UploadStatus, str] = {
    UploadStatus.pending: "排队中",
    UploadStatus.uploading: "上传中",
    UploadStatus.done: "已成功",
    UploadStatus.failed: "失败",
}


def upload_status_zh(status: UploadStatus) -> str:
    return UPLOAD_STATUS_ZH.get(status, status.value)


def progress_percent(bytes_uploaded: int | None, bytes_total: int | None, status: UploadStatus) -> int:
    if status == UploadStatus.done:
        return 100
    if status == UploadStatus.failed:
        if bytes_total and bytes_total > 0 and bytes_uploaded is not None:
            return int((bytes_uploaded / bytes_total) * 100)
        return 0
    if bytes_total and bytes_total > 0 and bytes_uploaded is not None:
        return min(99, int((bytes_uploaded / bytes_total) * 100))
    if status == UploadStatus.uploading:
        return 0
    return 0
