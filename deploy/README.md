# 在已有 nginx（Drupal）旁部署 Live Admin

> **全新服务器**：请直接跟 **[INSTALL.md](INSTALL.md)** 从「拉取代码」做到检查清单，再视需要回到本节 nginx 细节。  
> 本节侧重：**已有 nginx 占 80/443** 时与 Drupal 等站点共存。

宿主机 **80/443 已由 nginx 用于 Drupal**，不要启动本项目的 Caddy。容器只监听回环地址，由 nginx 反代 `s.gitxx.xyz`（域名可改）。

## 1. 准备环境变量

```bash
cd /root/live-admin
cp .env.example .env
# 编辑 .env（数据库密码、JWT、ADMIN_PASSWORD、R2、SECRETS_ENCRYPTION_KEY 等）
# CORS_ORIGINS 建议设为 https://s.gitxx.xyz
```

## 2. 构建并启动容器

`docker-compose.override.yml` 会将 **api** 绑定 `127.0.0.1:8000`、**web** 绑定 `127.0.0.1:8081`。

```bash
cd /root/live-admin
docker compose config          # 校验合成配置
docker compose up -d --build postgres api worker web
# 录制在宿主机运行 DouyinLiveRecorder/main.py，见 deploy/host-recorder.md
# docker compose --profile recorder … 仅用于集成测试假录制器
```

Caddy **默认不启动**（`profiles: caddy`）。仅调试 TLS 时可：`docker compose --profile caddy up -d caddy`（会与宿主机 nginx 端口冲突，勿在生产使用）。

## 3. 数据库迁移

```bash
docker compose exec api alembic upgrade head
```

（API 容器 entrypoint 也会在启动时执行 `alembic upgrade head`。）

## 4. 本机自检（无需 nginx）

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8081/
```

## 5. 安装 nginx 站点（在宿主机手动执行）

**不要**在仓库内运行 `systemctl`、`certbot` 或改写 `/etc/nginx` 以外路径。

1. 复制站点配置：

   ```bash
   sudo cp /root/live-admin/deploy/nginx/s.gitxx.xyz.conf /etc/nginx/sites-available/s.gitxx.xyz.conf
   sudo ln -sf /etc/nginx/sites-available/s.gitxx.xyz.conf /etc/nginx/sites-enabled/
   ```

2. 检查并重载 nginx：

   ```bash
   sudo nginx -t
   sudo systemctl reload nginx
   ```

3. **HTTPS（certbot）**：在宿主机按需为 `s.gitxx.xyz` 申请证书，并改为 `listen 443 ssl` 站点（勿影响 Drupal 既有 server 块）。常见方式：

   ```bash
   sudo certbot --nginx -d s.gitxx.xyz
   ```

   证书就绪后，确保 API 收到的 `X-Forwarded-Proto` 为 `https`，且 `.env` 中 `CORS_ORIGINS` 含 `https://s.gitxx.xyz`。

## 路由对照（与 Caddyfile 一致）

| 路径 | 后端 |
|------|------|
| `/api/*` | `127.0.0.1:8000`，去掉 `/api` 前缀 |
| `/events` | `127.0.0.1:8000`，关闭代理缓冲（SSE） |
| 其它 | `127.0.0.1:8081`（web） |

## DNS

`s.gitxx.xyz` A/AAAA 记录指向本机公网 IP（与 Drupal 站同机即可，靠 `server_name` 区分）。
