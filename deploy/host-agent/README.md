# Live Admin Host Agent

在**宿主机**监听 `127.0.0.1`，供 **api 容器**停止录制时结束对应 `ffmpeg` 进程。不对外网暴露。

## 能力

- `POST /stop`，body：`{"streamer_name": "主播名"}`
- Header：`Authorization: Bearer <HOST_AGENT_TOKEN>`
- 仅匹配命令行同时满足：
  - 可执行名为 ffmpeg
  - 包含 `RECORDINGS_DIR` 绝对路径
  - 包含该主播目录名（`.../主播名/`）
- 对匹配 PID 发送 **SIGINT**，等待退出
- 若同目录无对应 `.mp4`，执行 `ffmpeg -i file.ts -c copy file.mp4`（无 shell）
- 返回 `finalized_paths` 供 API 入库

## 环境变量

| 变量 | 说明 |
|------|------|
| `HOST_AGENT_TOKEN` | 与 api `.env` 相同 |
| `HOST_AGENT_BIND` | 默认 `127.0.0.1` |
| `HOST_AGENT_PORT` | 默认 `18765` |
| `RECORDINGS_DIR` | 与 DouyinLiveRecorder 下载目录一致 |

在 `.env` / `.env.example` 中同时为 api 配置：

```bash
HOST_AGENT_TOKEN=change-me-host-agent-token
HOST_AGENT_URL=http://host.docker.internal:18765
```

## 手动安装 systemd（本仓库不执行 systemctl）

```bash
sudo cp /opt/live-admin/deploy/host-agent/live-admin-host-agent.service /etc/systemd/system/
sudo sed -i 's|/root/live-admin|/opt/live-admin|g' /etc/systemd/system/live-admin-host-agent.service
# 注意：.env 中 RECORDINGS_DIR=/data/recordings 为容器路径；
# 若使用 EnvironmentFile 读取 .env，请确保 RECORDINGS_DIR 仍指向宿主机 /opt/live-admin/DouyinLiveRecorder/downloads
sudo systemctl daemon-reload
sudo systemctl enable --now live-admin-host-agent
curl -sS http://127.0.0.1:18765/health
```

## api 容器访问宿主机

`docker-compose` 已为 api 配置：

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

确保宿主机 agent 已启动且 token 一致。

## 安全

- 仅 127.0.0.1 监听
- `streamer_name` 白名单正则，拒绝 `;|$|\` 等
- 不执行用户提供的 shell 命令；ffmpeg 参数固定为列表形式 `subprocess.run([...])`
