# 新服务器完整安装指南

面向 **Ubuntu / Debian 等 Linux amd64**。按章节顺序执行；路径默认 **`/opt/live-admin`**，可按习惯改成 `/root/live-admin` 等，但全文请保持一致。

**仓库（公开）**：`https://github.com/gmliy/live-admin.git`

**读完本文你将得到**：

| 组件 | 运行方式 | 作用 |
|------|----------|------|
| **postgres** | Docker | 数据库 |
| **api** | Docker | 后台 API、Cookie 浏览器登录（Playwright） |
| **worker** | Docker | 扫描录制目录、R2 上传队列 |
| **web** | Docker | React 管理界面 |
| **DouyinLiveRecorder** | **宿主机 tmux** | 真正拉流、ffmpeg 录制 |

录制文件默认 **不入 R2**；在网页「文件库」勾选后 **手动上传**。桶内路径：`recordings/<主播名>/<文件名>.mp4`。

---

## 目录

1. [架构与端口](#1-架构与端口)
2. [准备服务器](#2-准备服务器)
3. [拉取代码](#3-拉取代码)
4. [配置 .env](#4-配置-env)
5. [录制器本地配置](#5-录制器本地配置)
6. [构建并启动 Docker](#6-构建并启动-docker)
7. [本机自检（未绑域名）](#7-本机自检未绑域名)
8. [域名与 HTTPS](#8-域名与-https)
9. [网页首次配置](#9-网页首次配置)
10. [宿主机启动录制 main.py](#10-宿主机启动录制-mainpy)
11. [添加主播与验证录制](#11-添加主播与验证录制)
12. [文件库与 R2](#12-文件库与-r2)
13. [日常更新与运维](#13-日常更新与运维)
14. [海外机房录快手（可选）](#14-海外机房录快手可选)
15. [故障排查](#15-故障排查)
16. [相关文档](#16-相关文档)

---

## 1. 架构与端口

```mermaid
flowchart LR
  subgraph internet [公网]
    User[浏览器]
  end
  subgraph host [Linux 宿主机]
    Nginx[nginx 443]
    Tmux[tmux: python main.py]
    Downloads[DouyinLiveRecorder/downloads]
  end
  subgraph docker [Docker Compose]
    Web[web :8081]
    API[api :8000]
    Worker[worker]
    PG[(postgres)]
  end
  User --> Nginx
  Nginx --> Web
  Nginx --> API
  Tmux --> Downloads
  Worker --> Downloads
  API --> PG
  Worker --> PG
  API --> Config[DouyinLiveRecorder/config]
  Tmux --> Config
```

| 服务 | 默认监听 | 是否应对公网开放 |
|------|----------|------------------|
| API | `127.0.0.1:8000` | **否**（由 nginx 反代 `/api`） |
| Web | `127.0.0.1:8081` | **否** |
| postgres | 仅 Docker 内网 | **否** |
| nginx | `0.0.0.0:80/443` | **是** |

宿主机 **不要把 8000、8081** 绑到 `0.0.0.0`。仓库自带 `docker-compose.override.yml` 时仅绑回环地址，与宿主机 nginx 共存。

---

## 2. 准备服务器

### 2.1 建议配置

- CPU ≥ 2 核，内存 ≥ 4GB（API 含 Chromium，建议 ≥ 4GB）
- 磁盘：系统盘 + **足够大的录制盘**（按主播数量与码率预留，常见几十 GB～TB）
- 系统：`sudo apt update && sudo apt upgrade -y`（按需）

### 2.2 安装软件包

```bash
sudo apt install -y \
  git curl ca-certificates \
  python3 python3-venv python3-pip \
  tmux ffmpeg \
  nginx certbot python3-certbot-nginx
```

`nginx` / `certbot` 若暂不用域名，可先不装，第 8 步再装。

### 2.3 安装 Docker

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
```

**重新登录 SSH** 后验证：

```bash
docker --version
docker compose version
```

### 2.4 防火墙 / 云安全组

放行：**80、443**（HTTP/HTTPS）。  
拒绝或未开放：**8000、8081、5432** 对公网。

---

## 3. 拉取代码

### 3.1 创建目录并克隆（HTTPS，推荐新手）

```bash
sudo mkdir -p /opt/live-admin
sudo chown "$USER:$USER" /opt/live-admin
cd /opt/live-admin

git clone https://github.com/gmliy/live-admin.git .
```

### 3.2 使用 SSH（已配置 GitHub SSH key 时）

```bash
cd /opt/live-admin
git clone git@github.com:gmliy/live-admin.git .
```

### 3.3 已在其他机器部署过、只迁移数据时

在新机上同样 `git clone`，再把旧机的下列内容**按需拷贝**过来（不要提交进 Git）：

- `.env`（含密码与密钥）
- `DouyinLiveRecorder/config/config.ini`（含 Cookie）
- `DouyinLiveRecorder/config/URL_config.ini`（主播列表）
- `DouyinLiveRecorder/downloads/`（历史录制，可选）

### 3.4 确认克隆结果

```bash
cd /opt/live-admin
git rev-parse --short HEAD
ls -la
```

应至少包含：

```text
docker-compose.yml
docker-compose.override.yml   # 可能存在
.env.example
api/  web/  worker/
DouyinLiveRecorder/
deploy/
```

### 3.5 以后更新代码

```bash
cd /opt/live-admin
git fetch origin
git pull origin main
```

若本地改过文件，`git pull` 可能冲突；先用 `git status` 查看，必要时备份 `DouyinLiveRecorder/config/` 再处理冲突。

---

## 4. 配置 .env

```bash
cd /opt/live-admin
cp .env.example .env
nano .env
```

### 4.1 必须修改（生产）

| 变量 | 说明 |
|------|------|
| `POSTGRES_PASSWORD` | 数据库密码，随机强密码 |
| `DATABASE_URL` | **Compose 内必须用主机名 `postgres`**，例如：<br>`postgresql+asyncpg://liveadmin:你的密码@postgres:5432/liveadmin` |
| `JWT_SECRET` | `openssl rand -hex 32` |
| `ADMIN_USERNAME` | 首次登录用户名（默认 `admin`） |
| `ADMIN_PASSWORD` | 首次登录密码 |
| `SECRETS_ENCRYPTION_KEY` | Fernet 密钥，见下方命令 |
| `DOWNLOAD_SIGNING_KEY` | `openssl rand -hex 32` |
| `PUBLIC_DOWNLOAD_BASE_URL` | 对外 HTTPS 根 URL，如 `https://s.example.com` |
| `CORS_ORIGINS` | 与浏览器地址栏一致，多个用英文逗号分隔 |

生成 Fernet：

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

将**整行输出**填入 `SECRETS_ENCRYPTION_KEY=`（勿泄露、勿提交 Git）。

### 4.2 录制相关（一般保持示例）

```ini
RECORDER_CONFIG_PATH=/recorder/config/URL_config.ini
RECORDINGS_DIR=/data/recordings
FAKE_RECORDER=0
DEFAULT_STORAGE_POLICY=local
AUTO_UPLOAD_ON_SEAL=false
```

### 4.3 R2

可留空，登录后在 **设置 → Cloudflare R2** 填写（会加密存库）。  
也可直接在 `.env` 写 `R2_ENDPOINT_URL`、`R2_ACCESS_KEY_ID` 等。

### 4.4 Host Agent（可选）

若安装 [host-agent](host-agent/README.md)，设置 `HOST_AGENT_TOKEN` 与 `HOST_AGENT_URL`，便于网页「停止」时对本机 ffmpeg 发 SIGINT。

---

## 5. 录制器本地配置

仓库**不含**你的 Cookie 与主播列表，需从示例复制：

```bash
cd /opt/live-admin
mkdir -p DouyinLiveRecorder/config DouyinLiveRecorder/downloads
chmod -R u+rwX DouyinLiveRecorder/config DouyinLiveRecorder/downloads

cp deploy/recorder-config/URL_config.ini.example DouyinLiveRecorder/config/URL_config.ini
cp deploy/recorder-config/config.ini.example DouyinLiveRecorder/config/config.ini
```

- `URL_config.ini`：可由网页「主播管理」自动维护；也可手写，格式见 [host-recorder.md](host-recorder.md)。
- `config.ini`：循环间隔、分段、转 mp4 等；**Cookie 建议在网页设置里保存后点「同步到 config.ini」**。

---

## 6. 构建并启动 Docker

```bash
cd /opt/live-admin
docker compose config    # 应无 error
docker compose up -d --build postgres api worker web
```

首次构建 **api** 较慢（含 Playwright + Chromium，用于后台扫码登录）。

查看状态：

```bash
docker compose ps
docker compose logs api --tail 50
```

期望：`postgres` 为 `healthy`，`api`、`worker`、`web` 为 `running`。

数据库迁移：入口脚本会自动 `alembic upgrade head`。手动执行：

```bash
docker compose exec api alembic upgrade head
```

**不要**在生产启用 `docker compose --profile recorder` 里的假录制器（仅测试用）。

---

## 7. 本机自检（未绑域名）

```bash
curl -sS http://127.0.0.1:8000/health
# {"status":"ok"}

curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8081/
# 200
```

登录 API 试一次（把密码换成 `.env` 里的 `ADMIN_PASSWORD`）：

```bash
curl -sS -X POST http://127.0.0.1:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"你的ADMIN_PASSWORD"}'
```

应返回含 `access_token` 的 JSON。

Worker 日志：

```bash
docker compose logs worker --tail 30
```

---

## 8. 域名与 HTTPS

### 方案 A：宿主机 nginx（与同机其他站共存，**推荐**）

1. DNS：子域名 **A 记录** → 服务器公网 IP  
2. 复制并改域名：

```bash
cd /opt/live-admin
sudo cp deploy/nginx/s.gitxx.xyz.conf /etc/nginx/sites-available/live-admin.conf
sudo nano /etc/nginx/sites-available/live-admin.conf
# 将所有 s.gitxx.xyz 改为你的域名，如 s.example.com

sudo ln -sf /etc/nginx/sites-available/live-admin.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

3. HTTPS：

```bash
sudo certbot --nginx -d s.example.com
```

4. 同步 `.env` 后重启 API：

```bash
nano /opt/live-admin/.env
# PUBLIC_DOWNLOAD_BASE_URL=https://s.example.com
# CORS_ORIGINS=https://s.example.com

cd /opt/live-admin && docker compose up -d api web
```

5. 浏览器打开 `https://s.example.com`，用 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 登录。

| 浏览器路径 | 反代目标 |
|-----------|----------|
| `https://域名/api/...` | `127.0.0.1:8000`（去掉 `/api` 前缀） |
| `https://域名/events` | `127.0.0.1:8000`（须关闭缓冲，示例配置已含） |
| 其它路径 | `127.0.0.1:8081` 前端 |

### 方案 B：Compose 内 Caddy（独占 80/443）

适合机器上**没有**宿主机 nginx：

```bash
cd /opt/live-admin
nano Caddyfile   # 第一行改为你的域名
docker compose --profile caddy up -d --build caddy
```

**勿与方案 A 同时占用 80/443。**

---

## 9. 网页首次配置

登录后建议顺序：

### 9.1 Cloudflare R2（需要上传时）

**设置 → Cloudflare R2** → Endpoint、Access Key、Secret、桶名 → 保存。

### 9.2 抖音 / 快手 Cookie

**方式一（推荐）**：**设置 → 浏览器登录获取 Cookie**

- 点 **「打开快手登录」** / **「打开抖音登录」**  
- 看截图二维码，手机 App 扫码  
- 出现「已检测到登录」后点 **「保存并同步」**  
- 再 **重启宿主机 tmux 里的 `python main.py`**（见第 10 步）

**方式二**：浏览器 F12 复制整段 Cookie → **设置** 里对应项粘贴 → 保存 → **同步到 config.ini** → 重启 `main.py`。

快手录制需 **登录级 Cookie**（含 `userId` 等），仅访客 Cookie 不能拉流。

### 9.3 存储策略

**设置 → 存储策略** → 「初始化默认策略」→ 选 **上传后保留本地**（`local`）→ 保存。

### 9.4 录制转 MP4（建议）

编辑 `DouyinLiveRecorder/config/config.ini`：

```ini
视频保存格式ts|mkv|flv|mp4|mp3音频|m4a音频 = ts
录制完成后自动转为mp4格式 = 是
追加格式后删除原文件 = 是
```

需已安装 `ffmpeg`（`which ffmpeg`）。改完后重启 `main.py`。

---

## 10. 宿主机启动录制 main.py

Docker 与宿主机共享目录（`docker-compose.yml` 已挂载）：

| 宿主机 | 容器内 |
|--------|--------|
| `./DouyinLiveRecorder/config` | `/recorder/config` |
| `./DouyinLiveRecorder/downloads` | `/data/recordings` |

### 10.1 Python 虚拟环境与依赖

```bash
cd /opt/live-admin/DouyinLiveRecorder
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

可选（快手个别房间需本机 Chromium 过滑块时）：

```bash
playwright install --with-deps chromium
```

### 10.2 tmux 常驻

```bash
tmux new -s recorder
cd /opt/live-admin/DouyinLiveRecorder
source .venv/bin/activate
python main.py
```

- 分离会话：`Ctrl+b` 再按 `d`  
- 回到会话：`tmux attach -t recorder`  
- **Cookie 或 config.ini 变更后**：会话内 `Ctrl+C`，再执行 `python main.py`

### 10.3 开机自启（可选）

可用 `crontab -e` 或 systemd 用户服务包装上述 `tmux` 命令；务必保证工作目录与 `venv` 路径正确。简单做法：重启服务器后手动 `tmux attach` 检查。

---

## 11. 添加主播与验证录制

1. 网页 **主播管理** → 添加 URL（抖音分享链、快手 `https://live.kuaishou.com/u/...` 或短链）  
2. API 会写入 `DouyinLiveRecorder/config/URL_config.ini`  
3. `main.py` 每轮循环会重读该文件，一般 **数十秒内** 开始监测（受 `config.ini` 里「循环时间(秒)」影响，默认 120）

验证：

```bash
cat /opt/live-admin/DouyinLiveRecorder/config/URL_config.ini
ls -la /opt/live-admin/DouyinLiveRecorder/downloads/
```

开播后应出现平台子目录（如 `快手直播/`、`抖音直播/`）及 `.ts` / `.mp4` 文件。

---

## 12. 文件库与 R2

1. 录制分段结束后，**worker** 按 `SEAL_IDLE_SECONDS` 等规则扫描入库  
2. 也可 **文件库 → 立即扫描**  
3. 勾选文件 → **上传到 R2**  
4. **上传到 R2** 页看进度；失败可看 `last_error` 并重试  

R2 对象键：`recordings/<主播名称>/<文件名>`。

预览：小带宽 VPS 上「本机播放」可能卡顿；上传完成后用 **R2 播放** 通常更稳。

---

## 13. 日常更新与运维

```bash
cd /opt/live-admin

# 拉代码 + 重建容器
git pull
docker compose up -d --build postgres api worker web

# 若只改了 DouyinLiveRecorder/main.py（宿主机），无需重建 Docker，只需 tmux 里重启 main.py

docker compose ps
docker compose logs -f worker
docker compose logs -f api
```

磁盘：关注 `DouyinLiveRecorder/downloads` 与数据库体积；按存储策略清理或上传后删本地。

备份建议：`.env`、`DouyinLiveRecorder/config/`、postgres 卷（`docker volume` 内 `pgdata`）。

---

## 14. 海外机房录快手（可选）

服务器在 **新加坡、美国** 等非中国大陆时，快手分享接口易 **限流**，`live_api` 可能返回 **人机验证（400002）**。

建议（任选或组合）：

1. **国内 HTTP 代理**：编辑 `DouyinLiveRecorder/config/config.ini`  

```ini
是否使用代理ip(是/否) = 是
代理地址 = http://用户:密码@国内代理IP:端口
额外使用代理录制的平台(逗号分隔) = 快手
```

2. **录制进程部署在国内 VPS**，管理后台仍在海外（挂载同步或仅同步配置）  
3. 后台 **浏览器登录** 拿到 Cookie 后，仍可能需要代理才能稳定拉流  

修改 `config.ini` 后 **重启 `main.py`**。

---

## 15. 故障排查

| 现象 | 处理 |
|------|------|
| 无法登录 | 核对 `.env` 的 `ADMIN_PASSWORD`；`docker compose logs api` |
| 502 Bad Gateway | `docker compose ps`；`curl 127.0.0.1:8081`；检查 nginx `proxy_pass` |
| CORS 报错 | `CORS_ORIGINS` 必须与浏览器 URL 完全一致（含 `https://`） |
| 文件库为空 | worker 是否 running；`downloads` 是否有文件；点「立即扫描」 |
| 上传 R2 不动 | 设置里 R2 是否保存；`docker compose logs worker` |
| 快手一直等待 / 限流 | 登录 Cookie + 同步 ini + 重启 `main.py`；海外见 [第 14 节](#14-海外机房录快手可选) |
| 打开快手登录一直「正在打开」 | 点「关闭浏览器」再开；`docker compose up -d --build api` 确保 Playwright 镜像完整 |
| 添加主播不录 | `URL_config.ini` 是否新增行；tmux 里 `main.py` 是否在跑 |

更多：项目根目录 [docs/FILES_DEBUG.md](../docs/FILES_DEBUG.md)。

---

## 16. 相关文档

| 文档 | 内容 |
|------|------|
| [QUICKSTART.md](QUICKSTART.md) | 熟练后的命令速查 |
| [README.md](README.md) | 架构摘要、与 nginx 共存 |
| [host-recorder.md](host-recorder.md) | URL 格式、Cookie、循环监测 |
| [host-agent/README.md](host-agent/README.md) | 停止 ffmpeg 的宿主机 Agent |

---

## 安装完成检查清单

- [ ] `git clone` 成功，`docker compose ps` 四个服务正常  
- [ ] `.env` 密钥与域名已改，非默认值  
- [ ] `curl 127.0.0.1:8000/health` 为 ok  
- [ ] HTTPS 能打开网页并登录  
- [ ] 快手/抖音 Cookie 已保存并 **同步到 config.ini**  
- [ ] tmux 中 `python main.py` 在运行  
- [ ] 添加测试主播后 `URL_config.ini` 有对应行  
- [ ] 开播后 `downloads/` 有新文件，文件库能扫到  

全部打勾后，安装即完成。
