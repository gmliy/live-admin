# 部署速查（命令清单）

**第一次装服务器请先看 → [INSTALL.md](INSTALL.md)**（拉取 `git clone`、全部 `.env`、Docker 构建、nginx/Caddy、后台扫码 Cookie、宿主机 `main.py`、R2、更新与 [安装检查清单](INSTALL.md#安装完成检查清单)）。

## 最短路径（已熟悉环境时）

```bash
git clone https://github.com/gmliy/live-admin.git /opt/live-admin
cd /opt/live-admin
cp .env.example .env && nano .env
mkdir -p DouyinLiveRecorder/config DouyinLiveRecorder/downloads
cp deploy/recorder-config/URL_config.ini.example DouyinLiveRecorder/config/URL_config.ini
cp deploy/recorder-config/config.ini.example DouyinLiveRecorder/config/config.ini
docker compose up -d --build postgres api worker web
curl -sS http://127.0.0.1:8000/health
```

录制（宿主机）：

```bash
cd DouyinLiveRecorder && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
tmux new -s recorder -d 'cd /opt/live-admin/DouyinLiveRecorder && source .venv/bin/activate && python main.py'
```

域名：见 [INSTALL.md 第 6 步](INSTALL.md#第-6-步配置域名与-https二选一) 或 [README.md](README.md)。

## 行为说明

- 封口入库 **不自动上传 R2**（`AUTO_UPLOAD_ON_SEAL=false`）
- R2 路径：`recordings/<主播名>/<文件名>`
- 手动上传：文件库勾选 → 上传到 R2

## 升级

```bash
cd /opt/live-admin && git pull && docker compose up -d --build postgres api worker web
```
