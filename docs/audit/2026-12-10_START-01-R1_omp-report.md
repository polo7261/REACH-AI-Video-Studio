# START-01 R1 返修回報（OMP）

- 日期：2026-12-10
- 對象：審查文件 `docs/audit/2026-12-10_REVIEW-START-01_claude.md`（FAIL：F1 必修＋S1–S3 建議）
- Worktree：`~/REACH-AI-Video-Studio-startcreate`，分支 `feat/start-create-bgjob` @ `913ba53`（已 rebase 到 `269137b` tela 補提交之上）
- 本次返修：**單一 commit**（F1＋S1＋S2＋測試＋本回報）。S3 為流程要求，見文末。
- 限制遵守：只在本 worktree；未 merge、未 push；全程未用 `git stash`／`git stash pop`／`git reset --hard`；未碰 127.0.0.1:35350、正式 `data/`（僅唯讀盤點 job 檔數量）、正式 PostgreSQL。

## F1（必修）冪等鍵卡 pending 24 小時——採審查建議 A

### 修法
1. **claim 移到所有驗證／授權之後**（`app.py` `api_project_create`，`@@ -1293` 起）：
   - 新順序：X-Expected-User → idea/duration/鍵長度驗證 → `make_plan`（純函式，取得 pid）→ **workspace 判定＋`ws.authorize`** → `idempotency.claim` → `save_project`。
   - 審查指出的三個出口（authorize 403/404、`workspace_id 無效` 400、`個人工作區尚未建立` 409）全部移到 claim 之前——不再消耗鍵、不可能卡 pending。
2. **claim→complete 整段包進 `try/except BaseException`**（`app.py:1399`）：`save_project`／`_enqueue_script_job` 例外時先 `svc_idem.fail(...)` 釋放鍵再 re-raise（原為 `except Exception`，放寬為 `BaseException` 含 KeyboardInterrupt/SystemExit）。
3. **崩潰接手改短時限**（`app.py:1258` `_create_pending_timeout`）：建立專案的 pending 存活判定改用 `updated_at` 年齡，預設 **60 秒**（env `REACH_IDEM_CREATE_PENDING_SECONDS` 可設定；`<=0` = 立即接手；未設定環境變數時亦為 60 秒——即預設行為已改，不再等 24h TTL）。
4. **TAKEOVER 防重建**（`app.py:1377-1389`）：claim 時 reserved_ids 帶 `{"pid": plan["id"]}`；接手時先讀**該鍵預留的 pid** 是否已落盤——已落盤 → `complete()` 後回既有專案（200，`{plan}`，不重建）；未落盤 → `plan["id"] = rpid` 沿用預留 id 重做（不產生第二個 id）。

### 服務層改動（向後相容）
- `reach_video/services/idempotency.py`：
  - `:45` `_parse_iso`：ISO 時間 → epoch 秒；無效視為 0（已逾時）。
  - `:87` `claim(..., pending_timeout=None)`：新選擇性參數；`None` 時沿用既有 `expires_at`（TTL 24h）語意——**M1 Director 等既有呼叫端行為不變**；給定時 pending 存活＝`now - updated_at < pending_timeout`（`:139` `_pending_fresh`）。
  - 接手重寫時仍會刷新 `updated_at`／`expires_at`，兩種時制皆正確起算。
- `reach_video/store.py` `:621` `list_jobs(..., limit=None)`：支援不截斷（S2 用；預設值仍是 30，其他呼叫端不變）。

### F1 測試（新增 4＋3 案例，全綠）
`tests/test_start_create.py`：
- `IdemKeyReleaseTest`（三出口＋例外釋放）：
  - `test_workspace_invalid_400_does_not_consume_key`：400 出口後**斷言無 idem 紀錄檔**、同鍵原樣重送得到同樣 400（非 `idempotency_pending`）、之後同鍵合法內容可正常建立。
  - `test_authorize_fail_does_not_consume_key`：`ws.authorize` 拋 403 → 同上三斷言。
  - `test_personal_workspace_missing_409_does_not_consume_key`：`_personal_wid()=None` → 409 出口 → 同上。
  - `test_save_failure_releases_key_via_fail`：`save_project` 拋 RuntimeError → 500 且紀錄 `state=="failed"`（fail() 已釋放）→ 同鍵重送 TAKEOVER 重做成功、只有 1 個專案。
- `IdemCrashRecoveryTest`（模擬 kill -9：直接寫入 pending 紀錄）：
  - `test_takeover_pid_absent_recreates_with_same_pid`：預留 pid 未落盤（age 61s > 60s 時限）→ 接手重做**沿用同一 pid**、只有 1 個專案。
  - `test_takeover_pid_exists_returns_existing`：預留 pid 已落盤（crash 在 save 之後、complete 之前）→ 接手回既有專案、不重建、紀錄轉 done；再重送走 DONE 回同一 plan。
  - `test_fresh_pending_still_409_in_progress`：時限未到（age 1s）→ 仍是 409 `idempotency_pending`（不誤接手，並發語意不變）。

## S1 同步 `/script/expand` 與背景 job 互踩

- `app.py:1790` `api_script_expand`：執行前先 `_active_script_job(pid)` 檢查——有 queued/running script job → 409 `code=script_busy`＋附既有 job（與 `/script/jobs` 一致）。
- 已確認 `reach_mcp/`、`reach_cli/` 無同步 expand 的呼叫（grep 為空），409 不破壞 MCP/CLI 契約；`test_script_expand_theme.py` 呼叫時無進行中 job → 行為不變。
- 已知限制：檢查與執行間有極小 TOCTOU 窗口（同步端點不持鎖等待），擋掉的是「直接呼叫 API」的常規衝突；已註記在 docstring。
- 測試：`SyncExpandBusyTest`——進行中 job 時同步 expand 409（附 job id）；無進行中 job 時 200 行為不變。

## S2 `_latest_script_job_states` 的 limit=30 截斷

- `app.py:1295`：改呼叫 `list_jobs(predicate=..., limit=None)` 全掃——script job 超過 30 筆後，較舊專案的 failed 不再被擠成 awaiting。
- **job 檔數量盤點**（審查要求記錄）：正式服務資料目錄 `~/REACH-AI-Video-Studio/data/jobs/` 共 **53** 個 job 檔（`data/projects/` 21 個）；本 worktree `data/` 為空（0）。
- IO 評估：`/api/projects` 每次呼叫 = 讀 53 個小 JSON（本機檔案、毫秒級）；首頁 5 秒輪詢最壞約 10 檔讀/秒，單機可負荷。若未來 job 檔成長到數千筆，再考慮依專案建索引（另立工作線，不在此輪擴架構）。
- 測試：`LatestScriptJobScanTest.test_failed_beyond_30_jobs_still_failed`——1 筆 error job＋35 筆較新雜訊 job（總量 > 30）→ 該專案 lifecycle 仍為 `failed`。

## S3 流程要求

- 本輪全程未使用 `git stash`／`git stash pop`／`git reset --hard`；base 對照一律用拋棄式 worktree（`git worktree add <tmp> <sha>` 用後即除）。
- 本輪無需重新驗證 base 紅燈：41 個既有紅燈已在 START-01 首輪逐一歸因並實測確認（見 `2026-12-10_START-01_omp-report.md`），返修未觸及那些區域。

## 測試結果（皆實跑）

```
REACH_DATA_DIR=<tmp> python -m pytest tests/test_start_create.py -q
→ 39 passed（×3 次穩定；含本次新增 10 個 F1/S1/S2 案例）
```

完整全套（序列執行，返修後實跑；紅燈集合與返修前基準 `2026-12-10` 全套逐筆比對**完全一致**——41 個皆為既有紅燈，歸因見首輪回報「既有紅燈清單」）：
```
TEST_DATABASE_URL=<reach_iam_test> REACH_DATA_DIR=<tmp> python -m pytest tests/ -q
→ 41 failed, 915 passed, 3 skipped, 16 subtests passed (592s)
  （905→915：+10 為本次新增的 F1/S1/S2 案例；41 個 failed 與返修前同一集合）
```

## 與審查文件的對應

| 項 | 審查要求 | 處理 |
|---|---|---|
| F1 | 三出口不卡 pending | ✔ 出口移到 claim 前＋無鍵斷言 |
| F1 | claim→complete 包 try/fail | ✔ `except BaseException` → `fail()` → re-raise |
| F1 | 崩潰接手短時限（可設定） | ✔ 60 秒預設＋env `REACH_IDEM_CREATE_PENDING_SECONDS` |
| F1 | TAKEOVER 用預留 pid 防重建 | ✔ 已落盤回既有、未落盤沿用同 pid |
| F1 | 必補測試（三出口＋崩潰逾時接手，斷言不卡 pending） | ✔ 7 案例（見上） |
| S1 | 同步 expand 409 script_busy | ✔＋2 案例 |
| S2 | limit 過小／IO 記錄 | ✔ `limit=None` 全掃＋job 檔數量盤點（53） |
| S3 | 禁用 stash/reset 驗 base | ✔ 本輪遵守（拋棄式 worktree） |
