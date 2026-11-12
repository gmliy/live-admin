# Live Admin

基于 [DouyinLiveRecorder](DouyinLiveRecorder/) 的单管理员直播录制后台：**主播配置**、本地入库、**手动上传 Cloudflare R2**、Web 管理（简约 UI）。

> **新服务器从零安装（克隆仓库 → Docker → 域名 → Cookie → tmux 录制）**：**[deploy/INSTALL.md](deploy/INSTALL.md)**（含架构图、`.env` 说明、检查清单、海外录快手）  
> 命令速查：**[deploy/QUICKSTART.md](deploy/QUICKSTART.md)**

示例生产域名：**https://s.gitxx.xyz**（可自行替换）。

## 架构

| 组件 | 说明 |
|------|------|
| **postgres** | 业务数据 |
| **api** | FastAPI，JWT 登录，REST + SSE |
| **worker** | 扫描 `downloads/` 入库；**仅处理手动提交**的 R2 上传队列 |
| **web** | React 管理界面 |
| **DouyinLiveRecorder** | **宿主机** tmux 运行 `main.py`（非 compose 内 recorder） |

录制目录在宿主机与容器间共享：`./DouyinLiveRecorder/downloads` → `/data/recordings`。

## 快速部署（摘要）

```bash
git clone https://github.com/gmliy/live-admin.git
cd live-admin
cp .env.example .env          # 编辑密码、JWT、域名等
mkdir -p DouyinLiveRecorder/config DouyinLiveRecorder/downloads
cp deploy/recorder-config/URL_config.ini.example DouyinLiveRecorder/config/URL_config.ini
cp deploy/recorder-config/config.ini.example DouyinLiveRecorder/config/config.ini
docker compose up -d --build postgres api worker web
```

宿主机录制：

```bash
cd DouyinLiveRecorder && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
tmux new -s recorder -d 'source .venv/bin/activate && python main.py'
```

完整安装步骤：**[deploy/INSTALL.md](deploy/INSTALL.md)**。速查命令：**[deploy/QUICKSTART.md](deploy/QUICKSTART.md)**。

与已有 nginx（如 Drupal）共存：**[deploy/README.md](deploy/README.md)**。  
宿主机录制细节：**[deploy/host-recorder.md](deploy/host-recorder.md)**。

## 环境变量要点

见 `.env.example`。生产请务必修改：

- `POSTGRES_PASSWORD`、`JWT_SECRET`、`ADMIN_PASSWORD`
- `SECRETS_ENCRYPTION_KEY`（Fernet，用于加密 Cookie / R2）
- `PUBLIC_DOWNLOAD_BASE_URL`、`CORS_ORIGINS`（与对外 HTTPS 域名一致）
- `DEFAULT_STORAGE_POLICY=local`（默认仅本地；R2 靠文件库手动上传）
- `AUTO_UPLOAD_ON_SEAL=false`（录制封口**不**自动上传）

R2 可在 **设置页**填写，不必全部写在 `.env`。

Fernet 密钥：

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## 端口与反向代理

| 服务 | 默认绑定 |
|------|----------|
| API | `127.0.0.1:8000` |
| Web | `127.0.0.1:8081` |

nginx 示例：`deploy/nginx/s.gitxx.xyz.conf`（改 `server_name` 即可）。

独立 TLS：`docker compose --profile caddy up -d`（勿与宿主机 nginx 抢 80/443）。

## 文件库与上传

- Worker 定时扫描，**入库不自动上传 R2**。
- **文件库**勾选 → **上传到 R2**；**上传到 R2** 页查看进度、删除任务、重试失败。
- R2 桶内路径：**`recordings/<主播名>/<文件名>`**（同一主播共用一个文件夹）。
- **设置 → 存储策略**：控制上传成功后是否删除本地副本。

排查扫描：`docs/FILES_DEBUG.md`。

## 预览与下载（带宽说明）

| 方式 | 数据路径 | 适用场景 |
|------|----------|----------|
| **本机播放** | 观众 ↔ 你的 VPS 出口 | 同机房/内网或 VPS 上行充足 |
| **R2 播放** | 观众 ↔ Cloudflare R2 **直连**（默认） | 已上传 R2；**不占用 VPS 上行** |
| 备用线路 | 观众 ↔ VPS ↔ R2 | 仅当直连在浏览器里失败时自动切换（会慢） |

单段竖屏 MP4 常见 **300MB～700MB**，网页预览需要持续 **数 Mbps** 下行。VPS 出口慢时：**本机播放/下载都会慢**，这与程序是否正常无关。

**建议**：上传 R2 后用 **R2 播放**；仍卡顿时用「新窗口播放」或复制链接用 VLC 本地看。`UPLOAD_RATE_LIMIT_MBPS` 只影响上传队列，**不限制**下载/预览。

文件库支持 **本机播放 / R2 播放** 切换（`本地+云端` 文件）。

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
cd web && npm run build && npm test
docker compose config
```

## 文档索引

| 文档 | 内容 |
|------|------|
| [deploy/INSTALL.md](deploy/INSTALL.md) | **新服务器逐步安装（推荐）** |
| [deploy/QUICKSTART.md](deploy/QUICKSTART.md) | 部署命令速查 |
| [deploy/README.md](deploy/README.md) | nginx 与 Drupal 共存 |
| [deploy/host-recorder.md](deploy/host-recorder.md) | tmux、URL_config、Cookie |
| [docs/SPEC.md](docs/SPEC.md) | 需求规格 |
| [docs/FILES_DEBUG.md](docs/FILES_DEBUG.md) | 文件库排障 |

## 常见问题

**登录 401** — 检查 `.env` 管理员账号；数据库无用户时 api 启动会自动创建。

**上传一直排队 / 失败** — 确认 `worker` 容器运行；设置里配置 R2；看「上传」页错误文案；勿把旧版 `object_key` 报错当「配置错误」。

**预览黑屏 / 极慢** — 大文件先等 10～30 秒；优先 **R2 播放**；出口带宽不足时请下载后用 VLC。

**不会自动上传** — 预期行为；在文件库勾选后上传。

**SSE 不刷新** — 登录后连接 `/events?token=`；nginx 对 `/events` 关闭缓冲。

**仓库不含真实 Cookie** — `DouyinLiveRecorder/config/` 在 `.gitignore`；用 `deploy/recorder-config/*.example` 初始化。

## License

与上游 DouyinLiveRecorder 及本仓库约定保持一致；录制第三方直播请遵守平台条款与当地法律。
