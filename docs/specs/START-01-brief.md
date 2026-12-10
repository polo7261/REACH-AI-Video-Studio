# START-01｜首頁「開始創作」：立即回應＋背景 script job＋專案生命週期狀態

- 派工：OMP（實作）→ claude bridge（獨立審查）→ 社長核准。Codex 只在必要時給第二意見。
- Worktree：`~/REACH-AI-Video-Studio-startcreate`，分支 `feat/start-create-bgjob` @ `d4019eb`（基於 `feat/bgjobs-p0`）。
- 依據：As-Is Audit「Video Studio 開始創作流程 As-Is Audit 與修正方案」（2026-12-10）；社長裁示 2026-12-10 18:49：做 P0＋P1＋P2、只顯示真實節點、AI 命名維持在劇本展開時。

## 0. 硬性限制

1. 不 merge、不 push、不 deploy；不碰正式服務 127.0.0.1:35350、正式 `data/`、正式 PostgreSQL。
2. 測試一律 `REACH_DATA_DIR` 暫存目錄＋獨立 port＋Mock Provider（`CONTEXT.md` §9）；不呼叫付費 LLM。
3. 沿用既有機制，不另建平行架構、不新增框架、不新增 DB 表：
   - job：`reach_video/store.py` `save_job`／`load_job`／`list_jobs`／`job_lock`；`app.py:56` 的 `save_job` 包裝；`app.py:1107` `_job_terminal_guard`、`:1132` `_job_apply`；狀態契約沿用 `803c97a`。
   - 背景執行：比照 `app.py:1895` `_local_wan_worker` 與 `:2141` `threading.Thread`。
   - 重啟回收：擴充 `app.py:1864` `recover_orphan_local_jobs`（呼叫點 `app.py:5149`、`serve_asgi.py:83`）。
   - 冪等：`reach_video/services/idempotency.py` `claim`（:79）／`complete`（:127）。
   - 失敗原因：`app.py:1149` `explain_failure`。
   - 彈窗：沿用 `static/shell.js:536` `auth-pop` 的 card 樣式與「不允許點遮罩／ESC 關閉」實作（`cfabab4`）、暖色系與明暗主題變數。
4. 不虛構階段或百分比：後端真實節點只有「建立專案」與「生成劇本與分鏡」。不得顯示「AI 分析故事構想」「準備工作台」「分鏡生成中」或任何進度百分比。
5. AI 命名維持現行語意：建立時用 `_auto_title`＋`title_auto=True`，劇本展開時才由 AI 改名（`app.py:1625` 一帶）；使用者自訂片名不覆蓋。
6. 三段各自一個 commit（P0、P1、P2），每段都要附測試證據；文件（CLAUDE.md／CONTEXT.md 相關段落）隨改動同步更新。
7. 不改：Auth Gate、工作區授權、影片／圖片 job、`providers.py`、Canvas、Director、Workbench、M4 額度預授權。

## 1. P0：建立專案立即回應、防重複、進度彈窗

| # | 檔案 | 要求 |
|---|---|---|
| P0-1 | `app.py` `api_project_create`（:1231） | 移除同步 `_ai_title`（:1253）；沒給片名時一律 `_auto_title` 並設 `title_auto=True`、`title_source="cut"`。`_ai_title` 函式保留（劇本展開仍可能用到則照舊，沒用到就不動）。 |
| P0-2 | 同上 | 接 `Idempotency-Key` header（缺少時行為不變）：principal＝目前使用者 id；operation＝`project:create`；request_sha256＝正規化 body 的 sha256。同鍵同內容 → 回第一次的 `{plan}`（200）；同鍵不同內容 → 409；pending → 409 並帶 `retry_after`。`X-Expected-User`（D23）檢查維持在最前面。 |
| P0-3 | `static/home.js` `start()` | 每次新提交產生一個 key（`crypto.randomUUID()`）；同一段輸入的重送（含 401 登入後重送、網路錯誤重試）沿用同一個 key；輸入改變才換 key。 |
| P0-4 | `static/home.js`、`static/app.css`、`static/shell.js`（i18n） | 點擊後立即：按鈕文字改「正在建立創作…」並 disabled；開啟進度彈窗。彈窗內容：標題「正在準備你的故事」、使用者輸入（escape）、目前階段、已執行時間（前端計時，只顯示）、階段清單（P0 只有「建立創作專案」）、錯誤訊息、「背景執行」與「前往專案」按鈕。「前往專案」在拿到 Project ID 前 disabled。點遮罩、按 ESC 不關閉。 |
| P0-5 | 同上 | 建立成功：不自動跳轉；彈窗顯示「專案已建立」，「前往專案」→ `/studio?pid=`；「背景執行」→ 關閉彈窗、留在首頁。新專案立即插入「最近專案」。 |
| P0-6 | 同上 | 失敗：彈窗保留輸入、顯示錯誤、提供「重試」（沿用同一個 key）；按鈕恢復可用。 |

## 2. P1：劇本與分鏡改成後端 script job

| # | 檔案 | 要求 |
|---|---|---|
| P1-1 | `app.py` | 把 `api_script_expand`（:1537）主體抽成 `_run_script_expand(pid, body) -> dict`；同步端點照舊呼叫它，回應與錯誤碼不變（`test_script_expand_theme.py` 必須維持綠燈）。 |
| P1-2 | `app.py` | 新增 job `kind: "script"`（欄位：id、kind、project_id、created_by、workspace_id、state、message、attempts、created_at、updated_at）；worker 以 `threading.Thread(daemon=True)` 執行 `_run_script_expand`，寫回前在 `project_lock` 內重讀與 `_job_terminal_guard`；失敗寫 `explain_failure` 的中文原因到 job 與 `plan["script_error"]`（含時間、provider）。 |
| P1-3 | `app.py` | 新端點 `POST /api/projects/<pid>/script/jobs`（`project:write`）：排入 script job。同一專案已有 queued／running script job → 409 並附既有 job。 |
| P1-4 | `app.py` `api_project_create` | body `auto_script: true` 時，建立後在同一請求排入 script job，回 `{plan, job}`；冪等重送回同一個 plan 與 job，不再排第二個。 |
| P1-5 | `app.py` `recover_orphan_local_jobs` | 啟動時把 queued／running 的 script job 重新排入一次（`attempts` 上限 1）；超過上限 → error，原因「伺服器重啟中斷」。 |
| P1-6 | `static/home.js` | 提交帶 `auto_script: true`；彈窗第二階段「生成劇本與分鏡」以 `GET /api/jobs/<jid>` 輪詢**只顯示**；彈窗關閉或離開頁面後停止輪詢，不影響 job。 |
| P1-7 | `static/studio.js` | 進入專案時，若有該專案進行中的 script job → 顯示「劇本與分鏡生成中」並停用「② 生成劇本與分鏡」；失敗 → 顯示原因與「重試」（呼叫 P1-3，同一專案）。完成時若使用者正在看其他專案 → 只 toast，不跳轉。「② 生成劇本與分鏡」按鈕改走 P1-3。 |
| P1-8 | `app.py` `api_job_status`（:2223） | 確認 script job 走既有讀取隔離（`803c97a` job 讀取隔離），其他帳號／工作區 404。 |

## 3. P2：專案卡片真實狀態

| # | 檔案 | 要求 |
|---|---|---|
| P2-1 | `app.py` `/api/projects`（:1000） | 每筆專案加 `lifecycle`，由後端推導：`preparing`（最新 script job queued）、`scripting`（running）、`failed`（最新 script job error／failed 且沒有分鏡）、`awaiting`（有分鏡、沒有 `plan["film"]`）、`done`（有 `plan["film"]`）；其餘（新舊專案無 job、無分鏡）→ `awaiting`。匿名與 PAT 無 `job:read` 的分支不得洩漏 job 內容（只回 lifecycle 字串）。 |
| P2-2 | `static/home.js` `zoneHtml`、`static/shell.js` i18n | 用既有 `chip` 顯示：準備中／劇本與分鏡生成中／等待操作／已完成／生成失敗。有 preparing／scripting 的專案時，首頁每 5 秒重抓一次清單（只顯示）；沒有就不輪詢。 |

## 4. 測試（新增 `tests/test_start_create.py`，Mock Provider）

1. 建立專案不呼叫 LLM：`providers.chat` mock 成 raise，`POST /api/projects` 仍 200、`title_source=="cut"`。
2. 冪等：同鍵連送 5 次只建 1 個專案；兩執行緒同鍵並發只建 1 個；同鍵不同內容 409；沒帶鍵時行為不變。
3. 401 → 登入 → 同鍵重送只建 1 個；`X-Expected-User` 不符仍 409。
4. `auto_script`：回 `{plan, job}`；job 成功後專案有分鏡；LLM timeout／ProviderError／401 Key → job error、專案保留、`script_error` 有中文原因。
5. 同專案進行中再排 → 409；重試沿用原專案，不新增專案。
6. 重啟回收：queued／running script job → 重新排入一次；第二次 → error。
7. 隔離：帳號 B 讀不到帳號 A 的 script job（404）；`/api/projects` lifecycle 對匿名不含 job 細節。
8. lifecycle 五種狀態各一個案例。
9. 回歸：`test_bgjobs_p0.py`、`test_script_expand_theme.py`、Auth Gate、工作區授權、Provider 相關既有測試全綠；記錄完整 pytest 結果（passed／failed 數與既有紅燈清單）。
10. Playwright（若環境可跑）：首頁彈窗在桌面、窄視窗、行動版截圖；不可跑則標「未驗證」。

## 5. 回報（寫入 `docs/audit/2026-12-10_START-01_omp-report.md`）

- 每段（P0／P1／P2）：改動檔案與行號、commit hash、測試指令與結果。
- 與本派工單的偏差（若有）與理由。
- 未驗證項目明列（例：真實 LLM、行動版實機）。
- 不得宣稱未跑過的測試為 PASS。
