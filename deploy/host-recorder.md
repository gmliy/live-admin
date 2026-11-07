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
原画,https://v.douyin.com/xxxx/,主播: 主播名称
原画,https://live.kuaishou.com/u/用户名,主播: 快手主播
```

- **一行一个链接**；逗号可为半角或全角；**勿**在 URL 后拼接 `0@3.com` 等（会导致快手/抖音请求失败）。
- 快手必须使用 **PC 端** `https://live.kuaishou.com/u/...`，不要用短视频分享链接。
- **暂停监测/录制**：在行首加 `#`（DouyinLiveRecorder 每轮循环会跳过以 `#` 开头的行）。
- 本后台「停止」主播时，适配器会在对应行前加 `#`，而不是删行。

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

## 快手 Cookie（必配）

宿主机 `config/config.ini` 里 **`快手cookie` 为空时**，`live.kuaishou.com` 页面不会返回流地址，录制会出现 `Expecting value` / `anchor_name` 等错误。

1. 浏览器登录 [live.kuaishou.com](https://live.kuaishou.com)，F12 复制站点 Cookie。
2. Web 后台「设置」→ **快手 Cookie**（`kuaishou_cookie`）保存 → 会自动写入 `DouyinLiveRecorder/config/config.ini`。
3. 重启 tmux 中的 `python main.py`。

直播间地址：`https://live.kuaishou.com/u/5434722900`（或短链，后台会自动解析）。

## 自检

```bash
# 容器健康
curl -sS http://127.0.0.1:8000/health

# 添加主播后查看 ini 是否更新
cat /root/live-admin/DouyinLiveRecorder/config/URL_config.ini
grep 快手cookie /root/live-admin/DouyinLiveRecorder/config/config.ini | head -c 40
```
