# 新服务器安装部署（逐步操作）

适用于 **Ubuntu / Debian 等 Linux 64 位服务器**。按章节顺序做，不要跳步。

**仓库地址**：`https://github.com/gmliy/live-admin.git`

**部署结果**：

- Docker 运行：PostgreSQL、API、Worker、Web 前端  
- 宿主机 tmux 运行：DouyinLiveRecorder 录制  
- 录制文件**默认不上传 R2**，在网页「文件库」勾选后手动上传  
- R2 对象路径：`recordings/<主播名>/<文件名>.mp4`

---

## 第 0 步：准备服务器

### 0.1 硬件与系统

- 建议 ≥ 2 核 CPU、≥ 4GB 内存、磁盘留足录制空间（几十 GB 起）  
- 系统已更新：`sudo apt update && sudo apt upgrade -y`（按需）

### 0.2 安装 Docker（若未安装）

```bash
# 官方脚本（或按你司规范安装）
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
# 重新登录 SSH 使 docker 组生效
docker --version
docker compose version
```

### 0.3 安装 Git 与 Python（录制用）

```bash
sudo apt install -y git python3 python3-venv python3-pip tmux ffmpeg
```

### 0.4 防火墙 / 安全组

- 对外只需 **80、443**（由 nginx 或 Caddy 提供 HTTPS）  
- **不要**把 `8000`、`8081` 暴露到公网（默认只绑定 `127.0.0.1`）

---

## 第 1 步：克隆代码

```bash
sudo mkdir -p /opt/live-admin
sudo chown "$USER:$USER" /opt/live-admin
cd /opt/live-admin

git clone https://github.com/gmliy/live-admin.git .
git pull   # 已在该目录时用于更新
```

确认目录包含 `docker-compose.yml`、`api/`、`web/`、`DouyinLiveRecorder/`。

---

## 第 2 步：配置环境变量 `.env`

```bash
cd /opt/live-admin
cp .env.example .env
nano .env   # 或 vim
```

### 2.1 必须修改的项

逐项改掉示例值：

| 变量 | 怎么填 |
|------|--------|
| `POSTGRES_PASSWORD` | 随机强密码，与下面 `DATABASE_URL` 里密码一致 |
| `DATABASE_URL` | 保持 `...@postgres:5432/...` **主机名用 postgres**（容器内），密码同上 |
| `JWT_SECRET` | `openssl rand -hex 32` 生成 |
| `ADMIN_USERNAME` | 登录用户名，默认 `admin` 可改 |
| `ADMIN_PASSWORD` | 网页登录密码 |
| `SECRETS_ENCRYPTION_KEY` | 见下方 Fernet 命令 |
| `DOWNLOAD_SIGNING_KEY` | `openssl rand -hex 32` |
| `PUBLIC_DOWNLOAD_BASE_URL` | 浏览器访问的完整根地址，如 `https://s.yourdomain.com` |
| `CORS_ORIGINS` | 与上面域名一致，多个用英文逗号分隔 |

生成 Fernet 密钥：

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

将输出整行填入 `SECRETS_ENCRYPTION_KEY=`。

### 2.2 建议保持默认

```ini
DEFAULT_STORAGE_POLICY=local
AUTO_UPLOAD_ON_SEAL=false
FAKE_RECORDER=0
RECORDER_CONFIG_PATH=/recorder/config/URL_config.ini
RECORDINGS_DIR=/data/recordings
```

### 2.3 R2（可稍后在网页填）

可在 `.env` 留空，上线后：**设置 → Cloudflare R2** 填写并保存（推荐）。

若写 `.env`，需填：`R2_ENDPOINT_URL`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`、`R2_BUCKET_NAME`、`R2_REGION=auto`。

---

## 第 3 步：录制器本地配置（无 Cookie 模板）

仓库**不包含**你的 Cookie，需从示例复制：

```bash
cd /opt/live-admin
mkdir -p DouyinLiveRecorder/config DouyinLiveRecorder/downloads
chmod -R u+rwX DouyinLiveRecorder/config DouyinLiveRecorder/downloads

cp deploy/recorder-config/URL_config.ini.example DouyinLiveRecorder/config/URL_config.ini
cp deploy/recorder-config/config.ini.example DouyinLiveRecorder/config/config.ini
```

此时 `URL_config.ini` 可为空或注释行；**主播**主要在网页「主播管理」里添加，会自动写入该文件。

---

## 第 4 步：构建并启动 Docker

```bash
cd /opt/live-admin
docker compose config          # 无报错再继续
docker compose up -d --build postgres api worker web
```

等待构建完成（首次较慢）：

```bash
docker compose ps
```

应看到 `postgres`、`api`、`worker`、`web` 为 `running`。

数据库迁移：API 容器启动时会自动 `alembic upgrade head`。如需手动：

```bash
docker compose exec api alembic upgrade head
```

---

## 第 5 步：本机验证（不接域名）

```bash
curl -sS http://127.0.0.1:8000/health
# 期望：{"status":"ok"}

curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8081/
# 期望：200
```

查看 worker 是否在扫盘：

```bash
docker compose logs worker --tail 30
```

---

## 第 6 步：配置域名与 HTTPS（二选一）

### 方案 A：宿主机 nginx（与同机其它网站共存，推荐）

#### 6A.1 DNS

将你的子域名（如 `s.example.com`）**A 记录**指到服务器公网 IP。

#### 6A.2 安装 nginx（若无）

```bash
sudo apt install -y nginx
```

#### 6A.3 安装站点配置

```bash
cd /opt/live-admin
sudo cp deploy/nginx/s.gitxx.xyz.conf /etc/nginx/sites-available/live-admin.conf
sudo nano /etc/nginx/sites-available/live-admin.conf
# 将全部 s.gitxx.xyz 改为你的域名，如 s.example.com
sudo ln -sf /etc/nginx/sites-available/live-admin.conf /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

#### 6A.4 HTTPS 证书

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d s.example.com
```

#### 6A.5 同步 `.env` 域名

修改 `.env` 后重启 API：

```bash
nano /opt/live-admin/.env
# PUBLIC_DOWNLOAD_BASE_URL=https://s.example.com
# CORS_ORIGINS=https://s.example.com

docker compose up -d api web
```

#### 6A.6 浏览器首次登录

1. 打开 `https://s.example.com`  
2. 用户 / 密码：`.env` 里 `ADMIN_USERNAME` / `ADMIN_PASSWORD`  
3. 若 502：检查 `docker compose ps` 与 `curl 127.0.0.1:8081`

路由说明：

| 浏览器路径 | 反代到 |
|-----------|--------|
| `https://域名/api/...` | `127.0.0.1:8000`（去掉 `/api` 前缀） |
| `https://域名/events` | `127.0.0.1:8000`（必须关闭缓冲，配置文件已含） |
| 其它 | `127.0.0.1:8081`（前端） |

### 方案 B：独立机器只用 Caddy（独占 80/443）

适合**没有**宿主机 nginx 的机器：

```bash
cd /opt/live-admin
nano Caddyfile   # 第一行改成你的域名
docker compose --profile caddy up -d --build caddy
```

**禁止**与方案 A 同时占用 80/443。

---

## 第 7 步：网页初始设置

登录后按顺序：

1. **设置 → Cloudflare R2**（Endpoint、AK/SK、桶名）→ 保存  
2. **设置 → 抖音 / 快手 Cookie** → 粘贴 → 保存 → **同步到 config.ini**  
   - 快手须浏览器登录 [live.kuaishou.com](https://live.kuaishou.com) 后 F12 复制**整段** Cookie  
3. **设置 → 存储策略** → 点「初始化默认策略」→ 选「上传后保留本地」（`local`）→ 保存  

---

### 录制完成自动 MP4

宿主机 `DouyinLiveRecorder/config/config.ini` 中建议：

```ini
视频保存格式ts|mkv|flv|mp4|mp3音频|m4a音频 = ts
录制完成后自动转为mp4格式 = 是
追加格式后删除原文件 = 是
```

需已安装 **ffmpeg**（`which ffmpeg`）。直播正常结束时 ffmpeg 有时以非 0 退出，本仓库已修补 `main.py` 仍会转码；若仍剩 `.ts`，**worker** 会在扫描时对已封口片段自动 remux 为 `.mp4`（`.env` 中 `WORKER_TS_TO_MP4=true`）。

修改 `config.ini` 后请在 tmux 中 **重启** `python main.py`。

## 第 8 步：宿主机启动录制程序

容器与宿主机**共用目录**：

- 宿主机：`/opt/live-admin/DouyinLiveRecorder/downloads`  
- 容器：`/data/recordings`

### 8.1 安装 Python 依赖

```bash
cd /opt/live-admin/DouyinLiveRecorder
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

### 8.2 用 tmux 常驻运行

```bash
tmux new -s recorder
cd /opt/live-admin/DouyinLiveRecorder
source .venv/bin/activate
python main.py
```

- 退出会话但保持录制：`Ctrl+b` 再按 `d`  
- 回到会话：`tmux attach -t recorder`  
- **修改 Cookie 或同步 config.ini 后**：在 tmux 里 `Ctrl+C` 停掉再重新 `python main.py`

### 8.3 在网页添加主播

**主播管理** → 添加直播间 URL → 等 DouyinLiveRecorder 下一轮循环（约数十秒～120 秒）开始监测。

格式说明见 [host-recorder.md](host-recorder.md)。

---

## 第 9 步：文件入库与上传 R2

1. 录制结束后，worker 自动扫描；也可在 **文件库 → 立即扫描**  
2. **文件库** 勾选已封口文件 → **上传到 R2**  
3. **上传到 R2** 页查看进度；失败可重试或 **删除任务**（不删本地文件）  
4. R2 桶内目录：`recordings/<主播名称>/<录制文件名>`  
5. **设置 → R2** 填 Endpoint / AK / SK / 桶名；**不要求**绑定公网自定义域名即可预览（使用预签名直连）

### 9.1 预览与带宽

- **本机播放**：流量走 **服务器出口**，小带宽 VPS 会慢或一直缓冲。  
- **R2 播放**（上传成功后）：浏览器 **直连 Cloudflare**，一般比本机线路更稳，**不占 VPS 上行**。  
- 600MB 级文件在网页里请 **等待元数据加载** 再点播放，或 **下载后用 VLC**。  
- `.env` 中 `UPLOAD_RATE_LIMIT_MBPS=0` 表示上传不限速；该值**不限制**网页下载。

---

## 第 10 步：日常运维命令

```bash
cd /opt/live-admin

# 查看状态
docker compose ps
docker compose logs -f worker
docker compose logs -f api

# 更新版本
git pull
docker compose up -d --build postgres api worker web

# 仅重启服务
docker compose restart worker api
```

---

## 可选：宿主机 Host Agent（停止 ffmpeg）

主播「停止」时向本机 ffmpeg 发信号，见 [host-agent/README.md](host-agent/README.md)。不装也能用，只是停播可能多等一会儿。

---

## 故障排查

| 现象 | 检查 |
|------|------|
| 无法登录 | `.env` 中 `ADMIN_PASSWORD`；`docker compose logs api` |
| 文件库为空 | `docker compose ps` 含 worker；录制目录是否有 mp4；点「立即扫描」 |
| 上传排队不动 / 一直 0% | `docker compose logs worker`；R2 设置；上传页 `last_error`；完成后重试 |
| 预览不能播 / 下载很慢 | 多为 **VPS 出口带宽**；改用 **R2 播放**；强刷页面；微信内置浏览器请换 Chrome |
| 502 | `curl 127.0.0.1:8081`；nginx `proxy_pass` 端口 |
| 快手不录 | 登录级 Cookie；同步 ini；重启 `main.py` |
| CORS 错误 | `CORS_ORIGINS` 必须与浏览器地址栏完全一致（含 https） |

更多：[../docs/FILES_DEBUG.md](../docs/FILES_DEBUG.md)

---

## 相关文档

| 文档 | 内容 |
|------|------|
| [QUICKSTART.md](QUICKSTART.md) | 命令清单（熟练后速查） |
| [README.md](README.md) | 与 nginx 共存细节 |
| [host-recorder.md](host-recorder.md) | URL_config、Cookie、tmux |
