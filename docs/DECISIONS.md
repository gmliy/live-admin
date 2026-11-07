# 默认决策记录（见 SPEC §7）

| 决策 | 选择 |
|------|------|
| 数据库 | PostgreSQL |
| 前端主题 | 深色/浅色双主题 |
| 封口判定 | 文件 60 秒无增长 |
| 首个管理员 | 环境变量 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 启动时创建 |
| 集成测试录制 | 使用 `tools/fake_recorder.py`，不访问真实抖音/快手 |
| 生产入口 | 宿主机 nginx 反代 `s.gitxx.xyz` → `127.0.0.1:8000/8081`；Caddy 不启用 |
| 录制进程 | 宿主机 `DouyinLiveRecorder/main.py`；容器写 `URL_config.ini` + 扫描 `downloads/` |
