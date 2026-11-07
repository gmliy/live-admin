# 项目进度

## M1 工程骨架
- [x] 目录结构（api、worker、web、tools）
- [x] docker-compose（api, worker, recorder, web, postgres, caddy）
- [x] Caddyfile（s.gitxx.xyz，`/api` 反代 flush_interval -1）
- [x] .env.example 完整
- [x] API 健康检查 `/health`
- [x] pytest 跑通 — 1 passed；docker compose config 校验通过

## M2 后端核心
- [x] SQLAlchemy 模型 + Alembic 迁移
- [x] streamer CRUD API
- [x] ExternalProcessAdapter（URL_config.ini）
- [x] JWT 登录 — pytest 7 passed

## M3 文件扫描器
- [x] 封口判定（60s 无增长）入库
- [x] 本地下载 API
- [x] SSE 事件 — pytest 10 passed

## M4 R2 上传队列
- [x] 分片上传、并发与限速
- [x] 仅封口文件、校验后按策略删本地
- [x] 指数退避重试
- [x] moto/mock 测试 — pytest 11 passed

## M5 存储策略与统计
- [x] 磁盘水位清理
- [x] `/system/stats` — pytest 14 passed

## M6 前端
- [x] 六页：仪表盘、主播、任务、文件库、上传队列、设置
- [x] SSE 实时刷新
- [x] 深色/浅色主题
- [x] 构建通过 — vite build 成功；pytest 15 passed

## 收尾
- [ ] 验收清单 → docs/ACCEPTANCE.md
- [ ] README.md
