# 新服务器一键部署（克隆 → 上线）

在**任意 Linux 服务器**上按顺序执行即可。默认：**Docker 跑 api / worker / web / 数据库**，**宿主机 tmux 跑 DouyinLiveRecorder**；录制文件**不会自动上传 R2**，需在 Web「文件库」勾选后手动上传。

## 前置条件

- Docker Engine + Docker Compose v2
- Git
- 开放出站网络（拉镜像、R2、直播平台）
- 磁盘空间存放 `downloads/`（与 `DouyinLiveRecorder` 同级挂载）
- 可选：nginx + certbot（对外 HTTPS）；或仅用 `docker compose --profile caddy`（独占 80/443 的独立机器）

## 1. 克隆

```bash
git clone https://github.com/gmliy/live-admin.git
cd live-admin
```

## 2. 环境变量

```bash
cp .env.example .env
```

**必须修改**（用 `openssl rand -hex 32` 或编辑器生成随机串）：

| 变量 | 说明 |
|------|------|
| `POSTGRES_PASSWORD` | 数据库密码 |
| `JWT_SECRET` | 登录令牌签名 |
| `ADMIN_PASSWORD` | 首个管理员密码 |
| `SECRETS_ENCRYPTION_KEY` | Fernet 密钥，见下方命令 |
| `DOWNLOAD_SIGNING_KEY` | 文件下载链接签名 |
| `PUBLIC_DOWNLOAD_BASE_URL` | 对外访问的根 URL，如 `https://admin.example.com` |
| `CORS_ORIGINS` | 与浏览器访问源一致，如 `https://admin.example.com` |

生成 Fernet 密钥：

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

R2 可在 `.env` 填写，也可上线后在 **设置 → Cloudflare R2** 保存（推荐，加密存库）。

建议保持：

```bash
DEFAULT_STORAGE_POLICY=local
AUTO_UPLOAD_ON_SEAL=false
```

## 3. 录制器配置（仓库内不含真实 Cookie）

```bash
mkdir -p DouyinLiveRecorder/config DouyinLiveRecorder/downloads
cp deploy/recorder-config/URL_config.ini.example DouyinLiveRecorder/config/URL_config.ini
cp deploy/recorder-config/config.ini.example DouyinLiveRecorder/config/config.ini
```

在 Web **设置**中粘贴抖音/快手 Cookie → **保存** → **同步到 config.ini**；快手须为登录后整段 Cookie。

`URL_config.ini` 也可在 **主播管理** 中维护，格式与 DouyinLiveRecorder 一致（详见 [host-recorder.md](host-recorder.md)）。

## 4. 启动 Docker

```bash
docker compose config   # 应无报错
docker compose up -d --build postgres api worker web
```

API 启动时会执行 `alembic upgrade head`。自检：

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8081/
```

浏览器本机可访问：`http://127.0.0.1:8081`（需先配置 `VITE_API_BASE` 由 nginx 反代 `/api` 时走相对路径，生产见下节）。

默认管理员：`ADMIN_USERNAME` / `ADMIN_PASSWORD`（`.env`）。

## 5. 对外域名（二选一）

### A) 宿主机 nginx（与其它站共存）

见 [README.md](README.md) 第 5 节：复制 `deploy/nginx/s.gitxx.xyz.conf`，改 `server_name` 与证书域名，反代：

| 路径 | 后端 |
|------|------|
| `/api/*` | `127.0.0.1:8000`（去掉 `/api` 前缀） |
| `/events` | `127.0.0.1:8000`（关闭 proxy_buffering，SSE） |
| 其它 | `127.0.0.1:8081` |

将 `.env` 中 `CORS_ORIGINS`、`PUBLIC_DOWNLOAD_BASE_URL` 改为你的 HTTPS 域名。

### B) 独立机器只用 Caddy

```bash
# 编辑 Caddyfile 中的域名
docker compose --profile caddy up -d --build caddy
```

**不要**与宿主机 nginx 同时占用 80/443。

## 6. 宿主机启动录制

```bash
cd DouyinLiveRecorder
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
tmux new -s recorder
source .venv/bin/activate && python main.py
```

路径必须与 compose 挂载一致：`./DouyinLiveRecorder/downloads` ↔ 容器 `/data/recordings`。

详细说明：[host-recorder.md](host-recorder.md)  
可选停止 ffmpeg：[host-agent/README.md](host-agent/README.md)

## 7. 日常使用

1. **主播管理** — 添加直播间 URL（快手短链会自动解析）。
2. **文件库** — 录制封口后点「立即扫描」；勾选文件 → **上传到 R2**。
3. **上传到 R2** — 看进度、删除任务、失败重试。
4. **设置** — R2、Cookie、存储策略（上传后是否删本地）。

## 8. 升级

```bash
cd live-admin
git pull
docker compose up -d --build postgres api worker web
# 若数据库有新迁移，api 容器 entrypoint 会自动 alembic upgrade
# 改动了录制器代码后，在 tmux 中重启 main.py
```

## 故障速查

| 现象 | 处理 |
|------|------|
| 登录 401 | 检查 `ADMIN_PASSWORD`；删库卷重建会再创建首个管理员 |
| 文件库为空 | 确认 worker 在跑；点「立即扫描」；看仪表盘扫描目录 |
| 上传一直排队 | worker 日志；设置里配 R2；仅手动上传会入队 |
| 502 | 检查 `127.0.0.1:8081` / `8000` 与 nginx 配置 |
| 快手不录 | 登录级 Cookie + 同步 ini + 重启 `main.py` |

更多：[../docs/FILES_DEBUG.md](../docs/FILES_DEBUG.md)、[../README.md](../README.md)
