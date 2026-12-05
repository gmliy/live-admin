# Live Admin

基于 [DouyinLiveRecorder](DouyinLiveRecorder/) 的单管理员直播录制后台，提供 **抖音 / 快手主播配置同步、网页扫码获取 Cookie、录制文件自动转码入库、在线预览/签名下载与 Cloudflare R2 分片上传管理**。

---

## 目录

- [项目简介与核心功能](#项目简介与核心功能)
- [系统架构](#系统架构)
- [一键拉取与快速安装部署](#一键拉取与快速安装部署)
- [启动、停止与日常使用说明](#启动停止与日常使用说明)
- [快速配置域名与 HTTPS 反向代理](#快速配置域名与-https-反向代理)
- [关键环境变量说明](#关键环境变量说明)
- [本地开发与测试](#本地开发与测试)
- [相关文档与故障排查](#相关文档与故障排查)

---

## 项目简介与核心功能

Live Admin 采用「**管理后台容器化 + 录制进程宿主机常驻**」的混合部署架构：Docker 容器负责 Web 控制台、API、扫描转码入库与 R2 上传，宿主机通过 `tmux` 运行 `DouyinLiveRecorder/main.py` 执行真实拉流与 `ffmpeg` 录制，两者通过共享目录实时联动。

### 核心功能

1. **主播直播监控管理**：
   - 支持抖音、快手直播间链接添加与启用/停用（自动解析快手短链）。
   - 与 `DouyinLiveRecorder/config/URL_config.ini` 双向同步：支持从现有 `URL_config.ini` 一键导入主播，添加/启停实时写入或注释对应行。
   - 可选搭配宿主机 `host-agent`，在网页点击「停止」时安全向对应主播的 `ffmpeg` 进程发送 `SIGINT` 并立即封装入库。
2. **Cookie 可视化获取与加密存储**：
   - API 容器内置 Playwright Chromium，可在网页 **设置 → 浏览器登录获取 Cookie** 中直接打开抖音/快手登录页扫码获取 Cookie，或手动粘贴 Cookie。
   - 敏感凭据（Cookie、Cloudflare R2 密钥）使用 `Fernet` 对称加密存储于 PostgreSQL，并支持一键同步至 `DouyinLiveRecorder/config/config.ini`。
3. **自动封口扫描、无损转封装与入库**：
   - `worker` 定时扫描录制目录（默认每 `10s`），对已封口（默认 `60s` 无写入增长）的 `.ts` 分段自动执行 `ffmpeg -c copy -movflags +faststart` 无损转封装为 `.mp4`（含已有 `.mp4` 的 `faststart` 优化），随后入库并去重。
   - 支持在文件库手动点击 **立即扫描**。
4. **Cloudflare R2 手动上传与磁盘策略**：
   - 默认策略 `DEFAULT_STORAGE_POLICY=local` 且 `AUTO_UPLOAD_ON_SEAL=false`，录制完成不会自动上传；在 **文件库** 勾选已封口文件即可提交至上传队列。
   - `worker` 支持大文件 S3 Multipart 分片上传、并发控制（`UPLOAD_CONCURRENCY`）、上传限速（`UPLOAD_RATE_LIMIT_MBPS`）与指数退避重试；R2 对象路径统一为 `recordings/<主播名>/<文件名>`。
   - 支持设置上传后保留本地（`both`）或校验后删除本地（`r2`），以及按磁盘高低水位自动清理已上传本地副本。
5. **双线路播放预览与签名下载**：
   - 支持生成带 HMAC 签名的限时下载/播放链接（默认 24 小时有效）。
   - 已上传 R2 的文件默认优先走 **Cloudflare R2 预签名直连播放**（不占用 VPS 上行带宽），若浏览器直连失败自动回退至同源 API 代理流式传输，也可手动切换「本机播放 / R2 播放」。
6. **实时推送与多端适配**：
   - 通过 `/events`（SSE）实时推送文件封口、任务状态与上传进度；前端支持浅色/深色主题与移动端响应式布局。

---

## 系统架构

| 组件 | 运行方式 | 默认监听 / 路径 | 职责说明 |
|------|----------|-----------------|----------|
| **postgres** | Docker (`postgres:16-alpine`) | 仅 Docker 内网 `5432` | 存储主播、文件、上传任务、策略与加密设置 |
| **api** | Docker (`FastAPI` + `Playwright`) | `127.0.0.1:8000` | REST API、JWT 认证、Alembic 迁移、扫码获取 Cookie、SSE 推送 |
| **worker** | Docker (`Python 3.12` + `ffmpeg`) | 无端口 | 定时扫描 `downloads/`、`.ts` 转 `.mp4`、入库、R2 分片上传与磁盘清理 |
| **web** | Docker (`React` + `Nginx`) | `127.0.0.1:8081` | 前端静态资源托管，容器内转发 `/api/*` 与 `/events` |
| **DouyinLiveRecorder** | **宿主机 `tmux`** | `./DouyinLiveRecorder` | 读取 `config/URL_config.ini` 与 `config.ini`，执行拉流录制 |
| **host-agent**（可选） | 宿主机 `systemd` | `127.0.0.1:18765` | 接收 `api` 请求，向宿主机对应 `ffmpeg` 发送 `SIGINT` 停止录制 |
| **caddy**（可选） | Docker (`--profile caddy`) | `0.0.0.0:80/443` | 仅在宿主机无 Nginx 时启用，自动签发 HTTPS 证书 |

宿主机与容器共享目录映射（见 [docker-compose.yml](docker-compose.yml)）：
- `./DouyinLiveRecorder/downloads` → `/data/recordings`
- `./DouyinLiveRecorder` → `/recorder`（`worker` 为只读 `:ro`）

> **注意**：`docker-compose.yml` 中的 `recorder` 服务（`--profile recorder`）是集成测试用的假录制器（`tools/fake_recorder.py`），**生产环境请勿启用**。

---

## 一键拉取与快速安装部署

以下指令适用于 **Ubuntu / Debian (Linux amd64)**，默认部署路径为 `/opt/live-admin`（建议服务器内存 ≥ 4GB）。

### 1. 安装系统依赖与 Docker

```bash
sudo apt update && sudo apt install -y \
  git curl ca-certificates openssl \
  python3 python3-venv python3-pip \
  tmux ffmpeg

# 若尚未安装 Docker 与 Docker Compose 插件：
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
# 如非 root 用户，请重新登录 SSH 使 docker 组权限生效
```

### 2. 一键拉取代码并初始化配置与密钥

```bash
sudo mkdir -p /opt/live-admin
sudo chown "$USER:$USER" /opt/live-admin
git clone https://github.com/gmliy/live-admin.git /opt/live-admin
cd /opt/live-admin

# 初始化录制器本地配置目录（包含示例 config.ini 与 URL_config.ini）
mkdir -p DouyinLiveRecorder/config DouyinLiveRecorder/downloads
cp -n deploy/recorder-config/URL_config.ini.example DouyinLiveRecorder/config/URL_config.ini
cp -n deploy/recorder-config/config.ini.example DouyinLiveRecorder/config/config.ini

# 生成 .env 并自动填充随机数据库密码、JWT 密钥、签名密钥与加密密钥
cp .env.example .env
python3 - <<'PY'
import secrets
from pathlib import Path
from cryptography.fernet import Fernet

# 如宿主机未装 cryptography，可用：pip install cryptography 或改由容器生成
env_path = Path(".env")
text = env_path.read_text(encoding="utf-8")
replacements = {
    "change-me-db-password": secrets.token_urlsafe(18),
    "change-me-long-random-jwt-secret": secrets.token_hex(32),
    "change-me-download-signing-secret": secrets.token_hex(32),
    "change-me-host-agent-token": secrets.token_hex(24),
    "SECRETS_ENCRYPTION_KEY=": f"SECRETS_ENCRYPTION_KEY={Fernet.generate_key().decode()}",
}
for old, new in replacements.items():
    text = text.replace(old, new)
env_path.write_text(text, encoding="utf-8")
print("已生成基础 .env 密钥，请按需修改 ADMIN_PASSWORD 与域名！")
PY
```

> 若系统 Python 未安装 `cryptography`，可直接执行下方命令生成 Fernet 密钥并手动填入 `.env` 的 `SECRETS_ENCRYPTION_KEY=`：
> ```bash
> docker run --rm python:3.12-slim sh -c "pip install -q cryptography && python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
> ```

编辑 `.env`，**务必修改**管理员密码与对外域名（其余参数参考后文）：

```bash
nano /opt/live-admin/.env
```

重点检查这几项：
```ini
ADMIN_USERNAME=admin
ADMIN_PASSWORD=请改为强密码
CORS_ORIGINS=https://你的域名
PUBLIC_DOWNLOAD_BASE_URL=https://你的域名
```

### 3. 构建并启动 Docker 核心服务

```bash
cd /opt/live-admin
docker compose config
docker compose up -d --build postgres api worker web
```

> 首次构建 `api` 镜像会下载 Playwright 与 Chromium，耗时约 2～5 分钟。`api` 启动时会自动执行 `alembic upgrade head` 并创建 `.env` 中配置的初始管理员账号。

验证容器状态与健康检查：

```bash
docker compose ps
curl -sS http://127.0.0.1:8000/health
# 期望输出：{"status":"ok"}
curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8081/
# 期望输出：200
```

### 4. 配置并启动宿主机录制器（DouyinLiveRecorder）

```bash
cd /opt/live-admin/DouyinLiveRecorder
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt

# 在 tmux 后台启动录制主循环
tmux new -s recorder -d 'cd /opt/live-admin/DouyinLiveRecorder && source .venv/bin/activate && python main.py'
```

### 5. （可选）安装宿主机 Host Agent

用于从网页点击「停止」主播时安全中止正在录制的 `ffmpeg` 进程并立刻入库（不安装时点击停止仅会注释 `URL_config.ini`，等待当前分段自然录完）：

```bash
sudo cp /opt/live-admin/deploy/host-agent/live-admin-host-agent.service /etc/systemd/system/
sudo sed -i 's|/root/live-admin|/opt/live-admin|g' /etc/systemd/system/live-admin-host-agent.service
```

注意检查 `/etc/systemd/system/live-admin-host-agent.service`：由于 `.env` 中 `RECORDINGS_DIR=/data/recordings` 为容器内路径，建议把服务文件内的 `Environment=RECORDINGS_DIR=/opt/live-admin/DouyinLiveRecorder/downloads` 放在 `EnvironmentFile` 之后，或单独为 Host Agent 指定 Token 环境变量文件，然后启动：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now live-admin-host-agent
sudo systemctl status live-admin-host-agent
```

---

## 启动、停止与日常使用说明

### Docker 服务常用运维命令

所有命令均在 `/opt/live-admin` 目录下执行：

```bash
cd /opt/live-admin

# 查看运行状态
docker compose ps

# 启动核心服务（不含测试用 fake_recorder）
docker compose up -d postgres api worker web

# 停止服务（保留数据卷 pgdata）
docker compose stop

# 停止并移除容器（数据卷仍保留）
docker compose down

# 查看实时日志
docker compose logs -f api
docker compose logs -f worker

# 拉取最新代码并重建上线
git pull origin main
docker compose up -d --build postgres api worker web
```

### 宿主机录制器管理（tmux）

```bash
# 查看/进入录制器终端
tmux attach -t recorder

# 退出 tmux 界面但保持后台运行：先按 Ctrl+b，松手后按 d

# 重启录制器（修改 config.ini 或同步 Cookie 后需要重启 main.py 才会重新加载）
tmux send-keys -t recorder C-c
sleep 1
tmux send-keys -t recorder "python main.py" Enter

# 若会话不存在，重新创建
tmux new -s recorder -d 'cd /opt/live-admin/DouyinLiveRecorder && source .venv/bin/activate && python main.py'
```

### 网页日常使用流程

1. **登录后台**：访问 `https://你的域名`，使用 `.env` 中的 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 登录。
2. **配置 Cookie（首次必做）**：
   - 进入 **设置 → 浏览器登录获取 Cookie**：点击「打开快手登录」或「打开抖音登录」，手机 App 扫码截图二维码后点击 **保存并同步**。
   - 或者在「设置」中手动粘贴 Cookie 保存并同步到 `config.ini`。
   - **重要**：Cookie 更新并同步到 `config.ini` 后，需在 `tmux` 中重启 `python main.py` 使录制器加载新 Cookie。
3. **配置 Cloudflare R2（可选）**：
   - 在 **设置 → Cloudflare R2** 填入 `Endpoint URL`、`Access Key ID`、`Secret Access Key`、`Bucket` 保存即可（无需重启容器）。
   - 在 **设置 → 存储策略** 可设置默认策略（推荐先初始化默认策略并选择「上传后保留本地」或「仅存 R2 上传后删本地」）与磁盘高低水位。
4. **添加与控制主播**：
   - 在 **直播监控** 添加抖音/快手直播间链接；添加或启停后会自动改写 `DouyinLiveRecorder/config/URL_config.ini`，`main.py` 在下一轮循环（受 `config.ini` 的 `循环时间(秒)` 影响，默认 120s）内自动生效。
   - 若此前手动编辑过 `URL_config.ini`，可点 **从 config 导入** 同步进后台。
5. **预览、下载与上传 R2**：
   - 分段录制封口后约 1 分钟内会自动转码入库，也可在 **文件库** 点击 **立即扫描**。
   - 点击视频可在线预览（`本地+云端` 文件可切换 **本机播放 / R2 播放**）或复制限时签名链接。
   - 勾选已封口文件点击 **上传到 R2**，在 **上传** 页可查看分片进度、失败原因与重试。

---

## 快速配置域名与 HTTPS 反向代理

本项目的 `docker-compose.yml` 与 `docker-compose.override.yml` 默认将 `web` 绑定到 `127.0.0.1:8081`、将 `api` 绑定到 `127.0.0.1:8000`，**不直接对公网暴露 8000/8081/5432 端口**。

路由规则约定：
- `/api/*` → 剥离 `/api` 前缀后转发至 `127.0.0.1:8000`
- `/events` → 转发至 `127.0.0.1:8000`（**必须关闭代理缓冲**，保证 SSE 实时推送）
- 其余路径 `/` → 转发至 `127.0.0.1:8081`

请根据服务器情况二选一：

### 方案 A：宿主机 Nginx + Certbot（推荐，可与同机其他网站共存）

1. 将域名 A/AAAA 记录解析至服务器公网 IP，确保防火墙放行 `80` 和 `443` 端口。
2. 安装 Nginx 与 Certbot：

```bash
sudo apt install -y nginx certbot python3-certbot-nginx
```

3. 创建站点配置 `/etc/nginx/sites-available/live-admin.conf`（仓库内亦有模板 [deploy/nginx/s.gitxx.xyz.conf](deploy/nginx/s.gitxx.xyz.conf)）：

```nginx
upstream live_admin_api {
    server 127.0.0.1:8000;
    keepalive 32;
}

upstream live_admin_web {
    server 127.0.0.1:8081;
    keepalive 16;
}

server {
    listen 80;
    listen [::]:80;
    server_name your-domain.com;

    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/event-stream;

    client_max_body_size 0;

    # 剥离 /api 前缀转发给 FastAPI
    location /api/ {
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_pass http://live_admin_api/;
        proxy_buffering off;
        proxy_request_buffering off;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }

    # SSE 长连接，务必关闭缓冲
    location /events {
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Connection "";

        proxy_buffering off;
        proxy_cache off;
        chunked_transfer_encoding off;
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;

        proxy_pass http://live_admin_api;
    }

    # 前端 SPA
    location / {
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_pass http://live_admin_web;
    }
}
```

4. 启用配置并申请 Let's Encrypt HTTPS 证书：

```bash
sudo ln -sf /etc/nginx/sites-available/live-admin.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d your-domain.com
```

5. 确认 `.env` 中域名与协议为 `https://` 并重启 `api`：

```bash
# 确保 .env 包含：
# CORS_ORIGINS=https://your-domain.com
# PUBLIC_DOWNLOAD_BASE_URL=https://your-domain.com
cd /opt/live-admin && docker compose up -d api
```

### 方案 B：使用内置 Caddy 容器（适合全新独立服务器，自动 HTTPS）

> **注意**：宿主机没有 Nginx 占用 80/443 端口时方可使用此方案。

1. 编辑项目根目录下的 [Caddyfile](Caddyfile)，将首行域名修改为你的域名：

```caddyfile
your-domain.com {
	encode gzip

	handle_path /api/* {
		reverse_proxy api:8000 {
			flush_interval -1
		}
	}

	handle /events* {
		reverse_proxy api:8000 {
			flush_interval -1
		}
	}

	handle {
		reverse_proxy web:80
	}
}
```

2. 启动 `caddy` profile：

```bash
cd /opt/live-admin
docker compose --profile caddy up -d caddy
```

Caddy 会自动申请并续期 TLS 证书。

---

## 关键环境变量说明

完整模板见 [.env.example](.env.example)。

| 变量 | 说明 |
|------|------|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | PostgreSQL 账号配置；`docker-compose.yml` 会自动拼接容器内 `DATABASE_URL` |
| `JWT_SECRET` | 登录 Token 签名密钥，生产务必随机生成 |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | 首次启动（数据库 `users` 表为空时）自动创建的管理员账号 |
| `SECRETS_ENCRYPTION_KEY` | Fernet Base64 密钥，用于加密存储数据库中的 Cookie 与 R2 Secret |
| `DOWNLOAD_SIGNING_KEY` | 文件签名下载链接的 HMAC 密钥 |
| `PUBLIC_DOWNLOAD_BASE_URL` | 对外访问根 URL（如 `https://your-domain.com`），用于生成签名下载链接 |
| `CORS_ORIGINS` | 允许跨域来源，与浏览器地址栏完全一致（多个用英文逗号分隔） |
| `SEAL_IDLE_SECONDS` | 判定 `.ts` 分段封口的无写入静默秒数，默认 `60` |
| `SCAN_INTERVAL_SECONDS` | `worker` 扫描目录间隔秒数，默认 `10` |
| `WORKER_TS_TO_MP4` / `WORKER_MP4_FASTSTART` | 是否自动将封口 `.ts` 转封装为 `.mp4` 及优化 `moov` 前置以便网页流式预览，默认 `true` |
| `UPLOAD_CONCURRENCY` / `UPLOAD_RATE_LIMIT_MBPS` | R2 上传并发数（默认 `2`）与限速 Mbps（`0` 不限速，不影响下载与预览） |
| `DEFAULT_STORAGE_POLICY` / `AUTO_UPLOAD_ON_SEAL` | 默认 `local` 与 `false`（仅本地入库，在文件库手动提交上传） |
| `DISK_HIGH_WATERMARK_GB` / `DISK_LOW_WATERMARK_GB` | 当录制盘可用空间或占用触发水位清理阈值时自动清理已上传 R2 的本地文件 |
| `HOST_AGENT_URL` / `HOST_AGENT_TOKEN` | 宿主机 Host Agent 地址（默认 `http://host.docker.internal:18765`）与鉴权 Token |

---

## 本地开发与测试

### 本地启动后端与前端

```bash
# 1. 启动后端 API（需先准备好本地 PostgreSQL 或指向测试库）
cd /opt/live-admin/api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 2. 启动前端 Vite 开发服务器（默认代理配置见 web/vite.config.ts）
cd /opt/live-admin/web
npm install
npm run dev
```

### 运行测试与构建校验

```bash
# 后端单元测试与集成测试
cd /opt/live-admin/api && pytest -q

# 前端类型检查、构建与移动端视口测试
cd /opt/live-admin/web && npm run build && npm test

# 校验 Docker Compose 编排语法
cd /opt/live-admin && docker compose config -q
```

---

## 相关文档与故障排查

### 延伸文档

- [deploy/INSTALL.md](deploy/INSTALL.md)：新服务器分步详细安装指南（含海外服务器录制快手的代理建议、检查清单）
- [deploy/QUICKSTART.md](deploy/QUICKSTART.md)：老手部署命令速查
- [deploy/README.md](deploy/README.md)：与已有 Nginx（如 Drupal 等站点）共存指南
- [deploy/host-recorder.md](deploy/host-recorder.md)：宿主机 `DouyinLiveRecorder` 挂载、`URL_config.ini` 格式与 Cookie 同步细节
- [deploy/host-agent/README.md](deploy/host-agent/README.md)：宿主机 `ffmpeg` 停止代理说明
- [docs/FILES_DEBUG.md](docs/FILES_DEBUG.md)：文件库扫描与入库排查记录

### 常见问题

1. **登录提示 401**：核对 `.env` 中的 `ADMIN_USERNAME` / `ADMIN_PASSWORD`。若数据库已有用户，修改 `.env` 不会覆盖已有密码，需清库重建或更新 `users` 表。
2. **文件库为空或延迟出现**：确认 `worker` 容器处于运行状态（`docker compose logs worker --tail 30`）；录制中文件需等待封口（60s 无增长）后转码入库，也可在文件库点击 **立即扫描**。
3. **快手提示限流 / 无法解析直播间**：需使用**已登录状态**的快手 Cookie（仅访客 Cookie 不够），在后台扫码保存并同步到 `config.ini` 后重启 `tmux` 中的 `main.py`；若服务器位于海外，可在 `DouyinLiveRecorder/config/config.ini` 中为快手配置国内 HTTP 代理。
4. **网页预览大文件黑屏或缓冲慢**：单段录制 MP4 常见 300MB～700MB，若 VPS 出口带宽有限，建议上传至 Cloudflare R2 后切换为 **R2 播放**（直连 R2 CDN），或复制签名链接使用本地播放器（如 VLC）播放。
5. **点击「停止」提示未配置 Agent**：确认是否已安装并启动 `live-admin-host-agent` 服务，以及 `.env` 中 `HOST_AGENT_URL`、`HOST_AGENT_TOKEN` 是否与宿主机一致。

---

## License

遵循上游 [DouyinLiveRecorder](DouyinLiveRecorder/LICENSE) 及本仓库协议约定；请合法合规使用，录制第三方直播内容需遵守对应平台条款及当地法律法规。
