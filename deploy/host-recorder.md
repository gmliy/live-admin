# 宿主机运行 DouyinLiveRecorder

管理后台（api/worker 容器）只负责改写 `URL_config.ini`、扫描 `downloads/` 入库与上传；**录制进程在宿主机运行** `DouyinLiveRecorder/main.py`，与 Drupal / nginx 互不影响。

## 目录与挂载

| 宿主机路径 | 容器路径 | 说明 |
|------------|----------|------|
| `./DouyinLiveRecorder/config/` | `/recorder/config/` | api **可写** `URL_config.ini` |
| `./DouyinLiveRecorder/downloads/` | `/data/recordings` | 分段 `.ts`，worker 扫描入库 |

录制文件典型路径：

`DouyinLiveRecorder/downloads/抖音直播/<主播名>/<主播名>_日期_序号.ts`

## 用 tmux 启动录制

```bash
cd /root/live-admin/DouyinLiveRecorder

# 建议使用项目自带 venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

tmux new -s douyin-recorder
source .venv/bin/activate
cd /root/live-admin/DouyinLiveRecorder
python main.py
```

分离会话：`Ctrl+b` 再按 `d`；恢复：`tmux attach -t douyin-recorder`。

停止录制：在 tmux 内 `Ctrl+C`，或使用项目 README 中的 `StopRecording.vbs`（Windows）；Linux 下以中断 `main.py` 为准。

## URL_config.ini 格式（与 DouyinLiveRecorder 一致）

每行一条直播间，示例：

```ini
https://v.douyin.com/xxxx/ 0@3.com :origin,主播: 主播名称
```

- **一行一个链接**；空行忽略。
- **暂停监测/录制**：在行首加 `#`（DouyinLiveRecorder 每轮循环会跳过以 `#` 开头的行）。
- 本后台「停止」主播时，适配器会在对应行前加 `#`，而不是删行。

后台写入格式与仓库内现有 `config/URL_config.ini` 相同（URL + `0@3.com`/`0@4.com` + 清晰度 + `,主播: 名称`）。

## 后台添加/停止主播后如何生效

`main.py` 外层为 **`while True` 循环**，每轮会**重新读取** `config/URL_config.ini`（见 `DouyinLiveRecorder/main.py` 约 1791–1793、1948–1950 行），循环末尾 `time.sleep(3)`，并受 `config.ini` 里 **循环时间(秒)**（默认 120）控制监测频率。

因此：

1. 在 Web「主播管理」添加或启用 → api 向 `URL_config.ini` **追加或取消注释**对应行。
2. **无需重启** `main.py`；通常 **数秒内到下一轮循环**（最多约一个「循环时间」间隔）会开始监测新链接。
3. 点击「停止」→ 对应行被 **`#` 注释**，并调用宿主机 **host agent** 对该主播目录下的 `ffmpeg` 发 SIGINT（见 [host-agent/README.md](host-agent/README.md)），随后尝试入库。

请保证宿主机 `main.py` 与容器挂载的是**同一** `DouyinLiveRecorder` 目录（`/root/live-admin/DouyinLiveRecorder`）。

## 容器侧

```bash
cd /root/live-admin
docker compose up -d postgres api worker web
# 不要启动 compose 的 recorder 服务（假录制器仅用于 pytest）
```

`.env` 中建议：

- `RECORDINGS_DIR=/data/recordings`
- `RECORDER_CONFIG_PATH=/recorder/config/URL_config.ini`
- `FAKE_RECORDER=0`

## 自检

```bash
# 容器健康
curl -sS http://127.0.0.1:8000/health

# 添加主播后查看 ini 是否更新
cat /root/live-admin/DouyinLiveRecorder/config/URL_config.ini
```
