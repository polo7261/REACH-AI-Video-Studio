# REVIEW-START-01｜claude（Claude App）獨立審查

- 對象：`feat/start-create-bgjob` @ `913ba53`（已 rebase 到 `269137b` tela 補提交之上）；diff 基準 `d4019eb`
- 方式：逐段讀 `app.py`、`reach_video/store.py`、`static/home.js` 的 diff，並對照 `reach_video/services/idempotency.py` 與 `store.list_jobs` 的語意。審查者未在本機重跑 pytest，測試數字引用 OMP 回報。
- 結論：**FAIL（1 項必修）**。P0 的同步命名移除、P1 的 job 寫回守衛與重啟回收、P2 的 lifecycle 推導方向都正確；必修只有冪等鍵洩漏這一項。

## 必修

### F1（P1）冪等鍵在 claim 之後的提前返回／例外路徑會卡在 pending 24 小時

- 位置：`app.py:1321` 取得鍵（claim）之後、`:1369` 的 `try` 之前，還有三個出口沒有釋放鍵：
  - `:1359` `ws.authorize("write", twid)`：拋出 403／404 例外
  - `:1363` `return jsonify(error="workspace_id 無效"), 400`
  - `:1367` `return jsonify(error="個人工作區尚未建立"), 409`
- 語意：`idempotency.claim` 的 pending `expires_at` = now＋`TTL_SECONDS`（86400 秒）。這三個出口不會呼叫 `fail()`，所以鍵會一直停在 pending。
- 後果：前端收到 `idempotency_pending` 後，「重試」**沿用同一個鍵**（`static/home.js:145-150`），接下來 24 小時內都會一直拿到 409「專案建立進行中」。使用者卡住，只能改輸入內容才會換新鍵。新帳號在「個人工作區尚未建立」時一定會碰到。
- 同類問題：伺服器在 claim 之後、complete 之前崩潰或重啟時，鍵也會 pending 24 小時。這違反規格 §7「Server 重啟後任務狀態恢復」。
- 修法（擇一，建議 A）：
  - A. 把 claim 移到所有驗證與授權（workspace 判定）之後、`save_project` 之前，並把 claim 到 complete 的整段包進 `try/except BaseException` → `fail()`。
  - B. 維持現在的位置，但 claim 之後的每一個提前返回都要先 `fail()`；例外路徑則用 `try/finally` 統一處理。
- 崩潰情境：建立專案的 pending 改用較短的接手時限（例如 60 秒，可設定），超過就允許 TAKEOVER。TAKEOVER 時要先用「該鍵已記錄的 project id 是否已存在」判斷，避免重建出第二個專案（可在 claim 時預留 project id，或在 `save_project` 之後立刻 `complete`）。
- 必補測試：上面三個出口各一個案例，加上「claim 後模擬崩潰 → 逾時接手 → 只有 1 個專案」。全部都要斷言同鍵重送不會卡在 409 pending。

## 建議（不阻擋合併，可併入同一輪）

- **S1**：同步端點 `/script/expand`（`app.py:1752`）沒有檢查進行中的 script job。前端雖然有停用按鈕，但直接呼叫 API 仍會跟背景 job 同時呼叫 LLM，並且互相覆寫劇本。建議有進行中的 job 時回 409 `script_busy`，跟 `/script/jobs` 一致。
- **S2**：`_latest_script_job_states`（`app.py:1281-1284`）沿用 `list_jobs` 預設的 `limit=30`。script job 超過 30 筆之後，較舊的失敗專案會顯示成 `awaiting`。另外，`/api/projects` 每次呼叫都會讀所有 job 檔，加上首頁每 5 秒輪詢，job 檔愈多 IO 就愈重。建議 limit 改用足夠大的值，或改成依專案建索引；並在回報中記錄目前的 job 檔數量。
- **S3**：再次發生用 `git stash pop` 驗證 base 的事故（已復原，stash 堆疊完好）。往後派工單一律寫明禁止 `git stash`／`stash pop`／`reset --hard`；驗證 base 一律用拋棄式 worktree。

## 已確認通過

- P0：建立專案不再呼叫 LLM；`title_source="cut"`、`title_auto=True`；使用者自訂片名不覆蓋；`X-Expected-User` 檢查仍在最前面；同鍵同內容回第一次的結果，`auto_script` 重送也不會排第二個 job。
- P1：排入在 `project_lock` 內檢查進行中的 job（不會並發雙排）；worker 的 running 與成功、失敗收斂都在鎖內重讀並做終態守衛；hard delete 不重建 job 檔；失敗原因走 `explain_failure` 並寫入 `plan["script_error"]`；成功會清掉 `script_error`；重啟只重排一次，超過上限設為 error；cancelling 改成 cancelled；`api_job_status` 對 script job 直接回 job 檔，不向 Provider 輪詢，讀取隔離沿用既有機制。
- P2：lifecycle 由後端推導；匿名與 PAT 只回狀態字串，不含 job 內容；改用 `script_expanded` 判定的偏差理由成立。
- `test_script_expand_theme.py` 的改動是配合新行為（建立時不再命名），沒有放寬斷言。
- 前端：成功時不自動跳轉；「前往專案」在拿到 pid 之前是 disabled；ESC 和點遮罩都被攔下；輪詢只用來顯示，關閉後就停止。

## 下一步

OMP 依 F1（必修）加上 S1～S3 返修 → 審查者複審 F1 → 社長核准合併。
