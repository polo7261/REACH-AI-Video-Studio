# Runbook — M4 預授權（Generation Preauth）運維手冊

> 適用：正式站（單機 127.0.0.1:35350 或 ASGI 部署）。
> 規格：[M4_PREAUTH_SPEC.md](../architecture/M4_PREAUTH_SPEC.md)。
> 狀態：P1a 已實作（`feat/m4-preauth`，2026-12-09 裁示 merge 上線）；enforce 切換流程／approval API/UI 屬 P1b。

## 1. 模式一覽（`GEN_PREAUTH_MODE`）

| 值 | 行為 | prod 允許 |
|---|---|---|
| `shadow`（**預設**，未設亦為此） | 記錄「若 enforce 會不會擋」的觀察列，不阻擋任何生成 | ✅ |
| `enforce` | 無有效預授權票 → 拒絕（`preauth_required`），0 Provider 呼叫 | ✅（P1b 完成 approval API/UI 後才可開） |
| `off` | 完全略過、不記錄 | ❌ 啟動即拒（`verify_startup`） |
| （`PREAUTH_BYPASS=1`） | 非正式環境測試用繞道，記錄 `authorized_by=bypass` | ❌ 啟動即拒 |

非法值一律視為 `shadow`（fail-safe）。

## 2. 緊急程序：停止阻擋（2026-12-09 裁示）

**不設獨立緊急開關。** prod 本來就允許 shadow——緊急時：

```bash
# .env：GEN_PREAUTH_MODE=enforce 改回
GEN_PREAUTH_MODE=shadow
# 重啟正式服務（waitress 或 serve_asgi.py）
```

效果：立即停止阻擋（shadow 只記錄不擋），**觀察列仍持續寫入**（每次耗額度生成 1 筆）。
恢復阻擋＝改回 `enforce` 重啟（P1b 前不得在 prod 開 enforce——approval API/UI 未完成）。

啟動檢查保證：`prod＋shadow`（明設或未設）必定可啟動——測試 `test_40b_prod_shadow_startup_ok_emergency_off_procedure`。

## 3. Migration

- `013_generation_allowances`／`014_plan_budgets`（active 部分唯一索引）／`015_generation_requests`＋`approval_grants`。
- 全部 `CREATE TABLE IF NOT EXISTS`，可安全重跑；無 down migration（回滾＝改 flag，不需 DROP）。
- `db.migrate()` 於服務啟動時自動執行；手動套用：

```bash
REACH_DATA_DIR=<正式 data 目錄> .venv/bin/python -c "from reach_video.iam import db; db.migrate()"
```

## 4. Shadow 觀察（上線後 3 天）

- 寫入量：**每次耗額度生成 1 筆**；不耗額度出口（poll/probe/download/health，`kind=free`）不寫列。每列 ~1KB。
- 查詢觀察列（誰會被擋）：

```sql
-- would-deny（shadow 期間若 enforce 會被擋的請求）
SELECT created_at, principal, kind, provider, model, error_code, authorized_by
FROM generation_requests
WHERE status = 'rejected' AND error_code = 'quota_exceeded'
ORDER BY created_at DESC LIMIT 100;

-- 模式分佈（確認還在 shadow、沒有意外 bypass）
SELECT error_code, count(*) FROM generation_requests GROUP BY error_code;
```

- 觀察期結束判讀：`would-deny` 為 0（或僅剩預期對象）→ 具備 enforce 前提之一（仍需 P1b approval API/UI）。
- 觀察列屬稽核資料，保留不清理；量大時可按 `created_at` 歸檔。

## 5. 相關檔案

| 檔案 | 責任 |
|---|---|
| `reach_video/services/preauth.py` | 閘門、授權、終態扣抵、`verify_startup` |
| `reach_video/services/flags.py` | `reach_env`／`gen_preauth_mode`／`preauth_bypass` |
| `reach_video/providers.py` | 9 個出口 `_gate`＋`_mark_gen`＋`verify_provider_gates()` |
| `tests/test_m4_preauth.py` | 16 案（含 prod 啟動檢查） |
