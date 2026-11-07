# 1. 目标
基于 DouyinLiveRecorder（方案 A：外挂进程）的独立管理后台，管理抖音/快手直播录制，
文件存本地并可上传 Cloudflare R2。域名 s.gitxx.xyz，仅单管理员。

# 2. 技术栈
后端 FastAPI + SQLAlchemy(async) + Alembic + PostgreSQL；上传 boto3(R2)；
前端 Vite + React + TypeScript + Tailwind + shadcn/ui + TanStack Query；
部署 docker-compose（api, worker, recorder, web, postgres, caddy）。

# 3. 架构
定义 RecorderAdapter 抽象（add/remove/start/stop/status）。
实现 ExternalProcessAdapter：改写 DouyinLiveRecorder 的 URL_config.ini，
监控其下载目录推断状态。预留 NativeAdapter 空实现，业务层不得依赖具体适配器。

# 4. 数据模型
streamer, recording_task, recording_file, upload_job, storage_policy, settings。
字段见对话设计：平台/URL/清晰度/启用；状态 idle|live|recording|error；
文件路径/大小/时长/存储位置 local|r2|both/校验值；上传状态与重试次数。

# 5. API
/auth/login；/streamers CRUD 与 start|stop；/tasks 与日志；/files 列表、
流式下载、R2 预签名；/uploads 列表与 retry；/system/stats；/events (SSE)。
所有接口（除登录）需 JWT。

# 6. 里程碑
M1 工程骨架：目录、docker-compose、Caddyfile(s.gitxx.xyz，/api 反代且
   flush_interval -1)、.env.example、api 健康检查、pytest 跑通
M2 后端核心：模型+迁移、streamer CRUD、ExternalProcessAdapter、JWT 登录
M3 文件扫描器（忽略写入中文件，封口后入库）、本地下载、SSE 事件
M4 R2 分片上传队列：并发与限速可配、只传封口文件、校验后按策略删本地、
   指数退避重试；用 moto 或 mock 测试
M5 存储策略与磁盘水位清理、系统统计接口
M6 前端六页：仪表盘、主播管理、实时任务、文件库(播放预览/下载)、
   上传队列、设置；SSE 实时刷新；构建通过

# 7. 默认决策
数据库 PostgreSQL；前端深色/浅色双主题；封口判定=文件 60 秒无增长；
首个管理员账号由环境变量创建。

# 8. 安全
仅 Caddy 暴露 80/443；CORS 限定 https://s.gitxx.xyz；登录限流；密码 bcrypt。

# 9. 验收清单
pytest 全绿；前端 build 通过；docker compose config 校验通过；
假录制器写入文件 → 自动入库 → 推送 SSE → 上传到 mock R2 → 校验后删除本地。
