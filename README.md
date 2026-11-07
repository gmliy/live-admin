# Live Admin

基于 [DouyinLiveRecorder](DouyinLiveRecorder/) 外挂进程的单管理员直播录制管理后台：主播配置、本地分段入库、Cloudflare R2 上传、Web 管理界面。

生产域名：**https://s.gitxx.xyz**

## 架构

- **api**：FastAPI + PostgreSQL
- **worker**：文件扫描 + 上传队列 + 磁盘水位清理
- **recorder**：生产环境运行 DouyinLiveRecorder；测试/开发使用 `tools/fake_recorder.py`
- **web**：Vite + React + Tailwind
- **caddy**：TLS 与反代（`/api` → api，`/events` → api SSE，其余 → web）

## 部署

### 1. 环境变量

```bash
cp .env.example .env
# 编辑 .env：POSTGRES_PASSWORD、JWT_SECRET、ADMIN_PASSWORD、R2、SECRETS_ENCRYPTION_KEY（Fernet）等
```

`SECRETS_ENCRYPTION_KEY` 可用下列命令生成：

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2. 启动（完整栈）

```bash
docker compose --profile full up -d --build
```

核心服务（无 Caddy/录制器）：

```bash
docker compose up -d --build postgres api worker web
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
2. `Caddyfile` 已配置 `s.gitxx.xyz`，`handle_path /api/*` 剥离前缀后反代 API，`/events` 反代 SSE（`flush_interval -1`）。
3. 确保 `.env` 中 `CORS_ORIGINS=https://s.gitxx.xyz`。
4. Caddy 自动申请 HTTPS 证书（需 80/443 可达）。

### 5. 真实录制（非假录制器）

```bash
# .env
FAKE_RECORDER=0
RECORDINGS_DIR=/data/recordings
```

挂载 DouyinLiveRecorder，由 `recorder` 服务或宿主机运行 `DouyinLiveRecorder/main.py`；API 通过 `ExternalProcessAdapter` 维护 `config/URL_config.ini`。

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
cd web && npm run build
docker compose config
```

集成测试使用假录制器逻辑（向 `RECORDINGS_DIR` 写 `.ts`），不访问抖音/快手。

## 常见问题

**登录 401**  
检查 `ADMIN_USERNAME` / `ADMIN_PASSWORD`；容器首次启动会自动创建首个管理员。

**上传一直 pending**  
确认 R2 相关环境变量已设置；worker 容器需与 api 相同 `.env`。

**SSE 不刷新**  
浏览器需已登录；EventSource 使用 `/events?token=<JWT>`。Caddy 需保持 `flush_interval -1`。

**Cookie / R2 密钥**  
通过「设置」页写入数据库，值为 Fernet 加密；接口与日志返回 `***`，不会进入前端明文展示。

**磁盘占满**  
配置 `storage_policies` 水位（默认 50GB/40GB），worker 在已上传 R2 的封口文件上优先删除本地副本。

## 文档

- [docs/SPEC.md](docs/SPEC.md)
- [docs/PROGRESS.md](docs/PROGRESS.md)
- [docs/DECISIONS.md](docs/DECISIONS.md)
- [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)
