# 验收清单（SPEC §9）

| 项 | 结果 | 说明 |
|----|------|------|
| pytest 全绿 | ✅ | `cd api && pytest -q` → 15 passed |
| 前端 build | ✅ | `cd web && npm run build` 成功 |
| docker compose config | ✅ | `docker compose config` 无错误 |
| 假录制器 → 入库 | ✅ | `tests/test_integration.py` 写入 `.ts` 后扫描入库 |
| SSE 推送 | ✅ | 封口时 `file.sealed` 事件；`tests/test_sse.py` |
| mock R2 上传 | ✅ | `tests/test_upload.py`、集成测试删除本地 |
| 校验后删本地 | ✅ | 策略 `r2` 上传完成后 `unlink` |

执行时间：2026-11-07
