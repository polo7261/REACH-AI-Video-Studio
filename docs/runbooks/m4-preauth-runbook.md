# Runbook — M4 預授權（Generation Preauth）運維手冊

> 適用：正式站（單機 127.0.0.1:35350 或 ASGI 部署）。
> 規格：[M4_PREAUTH_SPEC.md](../architecture/M4_PREAUTH_SPEC.md)。
> 狀態：**P1a＋P1b 已實作**（P1a 上線 2026-12-09；P1b＝入口接線／X-Preauth-Would／approval／allowance API）。
> **enforce 尚未開啟**——切換流程見 §2／§7；本輪維持 shadow（社長裁示 2026-12-09）。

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
- **紀錄三種來源，意義不同（P1b 起）**：
  | 寫入者 | 特徵 | 意義 |
  |---|---|---|
  | 出口 gate（`preauth_gate`） | `error_code='preauth_shadow'` | 「生成未經入口預授權就出門」＝**路由未接線**（P1a 期間的全部；P1b 後應不再累積——殘留量視為盤點遺漏） |
  | 入口授權（`authorize_generation`） | `status='succeeded'`＋`authorized_by='token_allowance:<id>'` 或 `NULL` | **would-allow / would-deny**：帶 token_id＋workspace_id 查 allowance——查得到＝allow、查不到（含 cookie 無 token）＝`status='rejected'`＋`error_code='quota_exceeded'`＝**would-deny**（enforce 下 cookie 需單次核准、Bearer 直接 429） |
- 查詢（**分兩段看**）：

```sql
-- ① would-deny（若 enforce 會被擋：cookie→428 核准 / Bearer→429）
SELECT created_at, principal, kind, node_kind, provider, model, error_code
FROM generation_requests
WHERE status = 'rejected' AND error_code = 'quota_exceeded'
ORDER BY created_at DESC LIMIT 100;

-- ② 模式分佈（接線健康度：preauth_shadow 應為 0；denied＝would-deny 總量）
SELECT error_code, count(*) FROM generation_requests GROUP BY error_code;
```

- 觀察列屬稽核資料，保留不清理；量大時可按 `created_at` 歸檔。
- **Bearer／PAT 不會產生 would-deny 雜訊（2026-12-09 已驗證）**：Bearer 呼叫生成路由時，
  `_ws_enforce`（before_request）在 `_preauth` 之前就以 403 擋下（路由未宣告對應 generate:* scope →
  Bearer 一律 403）——驗證：Bearer 打 `/script`／shot image 後 `generation_requests` 0 筆新增。
  would-deny 列只來自 cookie 使用者（enforce 下走 428 核准流程）與有 scope 宣告路由的
  Bearer（429 額度不足）。
- **既有案（PAT 生成 scope 綁定，2026-12-09 裁示列案）**：`generate:image／video／audio` 與
  `canvas:execute` 目前只有宣告、未綁路由——PAT 本來就不能透過 REST 生成（既有行為，fail-closed，
  維持）。日後開放時四類＋`generate:text` 一次綁定（director_turn 需說明與 `director:write` 的關係）。

## 5. 額度發放（P1b，管理員介面）

- **UI**：Studio 專案頁「額度與核准」分頁（admin 顯示 token 額度管理：頒發／撤銷；所有人顯示剩餘）。
- **API**（Cookie 登入；**發放／撤銷僅 `system:admin`**——2026-12-09 PR 審閱裁示，workspace owner 條件移除）：
  - `GET /api/settings/allowances`——本人全部；`?all=1`／`?user_id=<id>` 需 admin。
  - `POST /api/settings/allowances`——body：`{"token_id", "workspace_id", "kind": "image|video|audio|text", "limit_jobs", "limit_gpu_seconds"?, "expires_at"?}` → 201；非 admin → 403。
  - `DELETE /api/settings/allowances/<aid>`——僅 admin（撤銷）。
  - `GET /api/settings/preauth`——模式＋該使用者每 kind 剩餘合計（composer「剩餘 N 次／需核准」的資料源，**後端計算**）。

## 6. 單次核准（P1b，Q3）

- **流程**：enforce 下 cookie 使用者無額度 → `428 approval_required`（body 帶 `request_id`）→
  對專案有 `project:write` 者（**僅 Cookie**——Bearer 不得自行核准；**含請求者本人**）在專案頁
  「額度與核准」分頁按「核准」→ 建立 `approval_grants`（**一次性、15 分鐘**）→
  **重送同一請求**（同 method+path+body → 同 payload 指紋）→ consume → 生成執行。
  拒絕 → `rejected`（保留紀錄）。
- **定位（2026-12-09 裁示）**：核准是**二次確認**（確認這次生成是本人意圖），**不是花費把關**——
  花費把關由額度（allowance）與 admin 發放承擔；故 write 權限者（含請求者）皆可核准。
- **API**：`GET /api/projects/<pid>/generation-requests`（project:read，僅列該 `pid`）、
  `POST .../generation-requests/<gr_id>/approve`、`POST .../reject`（均 project:write＋Cookie only；
  service 層驗 `gr_id.project_id = pid`，不符回 **404**——IDOR 防護，不透露存在與否）。
- **注意**：payload 指紋＝method+path+raw body 的 SHA-256；multipart（voice_clone）用「檔案內容」指紋。
  approval 過期（15 分）或已用 → 重送再回 428（需重新核准）。

## 7. enforce 切換流程（P1b 完成後）

1. 觀察期判讀（§4 查詢）：would-deny 量與對象可接受（或已發足額度）。
2. `.env` 改 `GEN_PREAUTH_MODE=enforce` → 重啟服務。不需 migration。
3. 預期行為：cookie 無額度 → 428（UI 提供核准）；Bearer 無 token allowance → 429；缺 scope → 403。
4. 緊急退回：§2（改 `shadow` 重啟，立即停止阻擋）。

## 8. 正式站操作紀律（2026-12-09 事故後增訂）

- **正式站（35350／正式 `data/`／正式 PostgreSQL）一律唯讀＋migration，不得觸發真實生成**
  （不呼叫任何生成端點、不在正式站跑任何會呼叫 Provider 的腳本／測試）。
- 跑測試前確認進程環境的 `DATABASE_URL` 未指向正式 DB——`tests/conftest.py` 已設防線
  （DATABASE_URL 指向名稱不含 "test" 的資料庫 → pytest 直接拒絕執行）。

## 9. 相關檔案

| 檔案 | 責任 |
|---|---|
| `reach_video/services/preauth.py` | 閘門、入口授權（含 approval 流程）、額度查詢、終態扣抵、`verify_startup` |
| `reach_video/services/flags.py` | `reach_env`／`gen_preauth_mode`／`preauth_bypass` |
| `reach_video/providers.py` | 9 個出口 `_gate`＋`_mark_gen`＋`verify_provider_gates()`；`_comfy` 第二道（contextvar） |
| `app.py` | `_preauth()` 入口接線、`X-Preauth-Would` 標頭、allowance／approval API |
| `tests/test_m4_preauth.py` | 17 案（閘門語意、prod 啟動檢查、would-deny 查詢命中） |
| `tests/test_m4_p1b_wiring.py` | 25 案（每入口雙段：shadow would-deny 命中＋enforce 0 Provider 呼叫；R2 並發） |
