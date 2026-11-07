# 默认决策记录（见 SPEC §7）

| 决策 | 选择 |
|------|------|
| 数据库 | PostgreSQL |
| 前端主题 | 深色/浅色双主题 |
| 封口判定 | 文件 60 秒无增长 |
| 首个管理员 | 环境变量 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 启动时创建 |
| 集成测试录制 | 使用 `tools/fake_recorder.py`，不访问真实抖音/快手 |
