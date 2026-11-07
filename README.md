# Live Admin

基于 [DouyinLiveRecorder](DouyinLiveRecorder/) 外挂进程的单管理员直播录制管理后台：主播配置、本地分段入库、Cloudflare R2 上传、Web 管理界面。

生产域名：**https://s.gitxx.xyz**

## 架构

- **api**：FastAPI + PostgreSQL
- **worker**：文件扫描 + 上传队列 + 磁盘水位清理
- **recorder**：生产在**宿主机**运行 `DouyinLiveRecorder/main.py`（见 [deploy/host-recorder.md](deploy/host-recorder.md)）；compose 内 `recorder` 服务仅测试用
- **web**：Vite + React + Tailwind
- **caddy**：可选，仅无宿主机 nginx 时（`profiles: caddy`）；与 Drupal 共存时请用 `deploy/nginx/`。

## 部署

生产环境与宿主机 **Drupal nginx 共存**时，见 **[deploy/README.md](deploy/README.md)**（回环端口 + nginx 反代 `s.gitxx.xyz`）。

### 1. 环境变量

```bash
cp .env.example .env
# 编辑 .env：POSTGRES_PASSWORD、JWT_SECRET、ADMIN_PASSWORD、R2、SECRETS_ENCRYPTION_KEY（Fernet）等
```

`SECRETS_ENCRYPTION_KEY` 可用下列命令生成：

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2. 启动（Docker，默认不占用 80/443）

`docker-compose.override.yml` 将 api/web 绑定 `127.0.0.1:8000` / `127.0.0.1:8081`：

```bash
docker compose up -d --build postgres api worker web
docker compose --profile recorder up -d --build recorder   # 可选
```

仅独立演示 TLS 时（**勿与宿主机 nginx 同开**）：

```bash
docker compose --profile caddy up -d --build caddy
```

### 3. 数据库迁移

```bash
docker compose exec api alembic upgrade head
```

本地开发（API 目录）：

```bash
cd api && alembic upgrade head
```

### 4. 域名 s.gitxx.xyz

1. DNS：`s.gitxx.xyz` A/AAAA 指向宿主机。
2. **推荐**：按 [deploy/README.md](deploy/README.md) 将 `deploy/nginx/s.gitxx.xyz.conf` 装入宿主机 nginx；路由与 `Caddyfile` 一致（`/api` 剥前缀、`/events` 无缓冲、其余 → web）。
3. 确保 `.env` 中 `CORS_ORIGINS=https://s.gitxx.xyz`。
4. HTTPS 在宿主机用 **certbot + nginx** 配置（不占用 Drupal 站点配置）。

### 5. 宿主机录制（推荐）

在宿主机用 tmux 运行 `DouyinLiveRecorder/main.py`，容器挂载同一 `downloads/` 与 `config/`。步骤见 **[deploy/host-recorder.md](deploy/host-recorder.md)**。

`.env`：`FAKE_RECORDER=0`，`RECORDINGS_DIR=/data/recordings`，`RECORDER_CONFIG_PATH=/recorder/config/URL_config.ini`。

## 本地开发

```bash
# API
cd api && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env
uvicorn app.main:app --reload --port 8000

# Web
cd web && npm install && npm run dev
```

## 测试

```bash
cd api && pytest -q
cd web && npm run build && npm test   # Vitest 视口溢出冒烟
docker compose config
```

集成测试使用假录制器逻辑（向 `RECORDINGS_DIR` 写 `.ts` / `.mp4`），不访问抖音/快手。

## 文件库与扫描

- Worker 周期性扫描 `RECORDINGS_DIR`（默认 10s），识别 `.ts/.mp4/.mkv/.flv/.m4a`；DouyinLiveRecorder 转封装后的 `.mp4` 会直接入库；同名 `.mp4` 存在时跳过 `.ts`。
- 无法关联主播时仍入库（`streamer_id` 可空）。排查记录见 [docs/FILES_DEBUG.md](docs/FILES_DEBUG.md)。
- 文件库页可「立即扫描」；仪表盘展示 `scanner_last_run` / `recordings_dir_file_count`。
- 下载使用 `POST /files/{id}/download-link` 返回短期签名 URL。

## 移动端

手机优先响应式布局（顶栏 + 底部导航、表格改卡片）。说明与验证范围见 [docs/MOBILE.md](docs/MOBILE.md)。

## 常见问题

**登录 401**  
检查 `ADMIN_USERNAME` / `ADMIN_PASSWORD`；容器首次启动会自动创建首个管理员。

**上传一直 pending**  
确认 R2 相关环境变量已设置；worker 容器需与 api 相同 `.env`。

**SSE 不刷新**  
浏览器需已登录；EventSource 使用 `/events?token=<JWT>`。nginx 需关闭 `/events` 的 `proxy_buffering`（见 `deploy/nginx/s.gitxx.xyz.conf`）。

**Cookie / R2 密钥**  
通过「设置」页写入数据库，值为 Fernet 加密；接口与日志返回 `***`，不会进入前端明文展示。

**磁盘占满**  
配置 `storage_policies` 水位（默认 50GB/40GB），worker 在已上传 R2 的封口文件上优先删除本地副本。

## 文档

- [docs/SPEC.md](docs/SPEC.md)
- [docs/PROGRESS.md](docs/PROGRESS.md)
- [docs/DECISIONS.md](docs/DECISIONS.md)
- [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)
