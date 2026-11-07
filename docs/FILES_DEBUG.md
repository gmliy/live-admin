# 文件库不显示 — 排查记录（2026-11-07）

## a. docker-compose 挂载

`api` / `worker` 均为：

`./DouyinLiveRecorder/downloads:/data/recordings`

无 `recordings` 命名卷。结论：**挂载正确**。

## b. 容器内文件

`docker compose exec worker ls -lhR /data/recordings` 可见：

`抖音直播/美女/*.mp4` 与部分 `.ts`（约 623MB+）。结论：**卷同步正常**。

## c. 扫描器逻辑（修复前）

| 项 | 结论 |
|----|------|
| 扩展名 | **仅 `rglob("*.ts")`**，成品 **`.mp4`  never 扫描** → **主因** |
| 封口 | `.ts` 依赖 60s 无增长；`.mp4` 未走扫描 |
| 目录结构 | `_match_streamer` 可匹配 `parent.name == 主播名` |
| 中文路径 | Python `pathlib` UTF-8，无额外问题 |
| 关联 streamer | **无匹配则 `continue` 丢弃** → 次要原因 |

## d. worker 调度

`worker/main.py` 每 `SCAN_INTERVAL_SECONDS`（默认 10s）调用 `ingest_sealed_files`。
修复前异常会 `raise` 但**无日志**；现已 `logging.exception`。

## e. GET /files 过滤

无默认 `streamer_id` / 状态过滤，仅 `limit=50` 分页。结论：**非根因**。

## f. 前端

`api()` 使用前缀 `/api`，与 nginx `handle_path` 一致。字段 `id/path/size_bytes/sealed` 与前端 `FileRow` 一致；列表为数组非分页对象。结论：**非根因**。

## 根因（总结）

1. **扫描器只入库 `.ts`，DouyinLiveRecorder 自动转封装后的 `.mp4` 被忽略。**
2. 无对应主播记录时文件被丢弃（已改为 `streamer_id` 可空仍入库）。

## 修复

- 扫描 `.ts/.mp4/.mkv/.flv/.m4a`；成品扩展名直接视为可入库；同名 `.mp4` 存在时跳过 `.ts`。
- `POST /files/rescan`、worker 日志、仪表盘扫描状态。
- 迁移 `002`：`recording_files.streamer_id` 可空。
