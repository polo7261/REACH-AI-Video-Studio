# START-01 回報（OMP 實作）

- 日期：2026-12-10
- 派工：`docs/specs/START-01-brief.md`（社長裁示 2026-12-10 18:49：P0+P1+P2、只顯示真實節點、AI 命名維持在劇本展開時）
- Worktree：`~/REACH-AI-Video-Studio-startcreate`，分支 `feat/start-create-bgjob`（基於 `feat/bgjobs-p0` @ `d4019eb`）
- 限制遵守：未 merge、未 push、未 deploy；未碰 127.0.0.1:35350、正式 `data/`、正式 PostgreSQL。測試一律 `REACH_DATA_DIR` 暫存目錄＋獨立 port（或 in-process test_client）＋Mock Provider／`REACH_MOCK_CHAT`，未呼叫付費 LLM。

## 總覽

| Phase | Commit | 摘要 |
|---|---|---|
| P0 | `89b92a8` | 建立專案 0 LLM 呼叫（一律 `_auto_title`＋`title_source=="cut"`）、Idempotency-Key 冪等、首頁進度彈窗（僅「建立創作專案」真實節點）、成功不自動跳轉、失敗保留輸入同鍵重試 |
| P1 | `1c01ae8` | 劇本與分鏡改背景 job：`kind: "script"`、`POST /api/projects/<pid>/script/jobs`、`_run_script_expand` 抽出共用、重啟重排一次（attempts 上限 1）、首頁/studio 進行中狀態與輪詢 |
| P2 | `0618049` | `/api/projects` 每筆附 `lifecycle`（preparing/scripting/failed/done/awaiting）、首頁卡片 chip＋有進行中專案時每 5 秒更新 |

## P0（commit `89b92a8`）

### 改動
- `app.py`
  - `:1243` `_create_request_sha`：冪等內容雜湊（idea＋duration＋style＋ratio＋character＋location＋title）。
  - `:1293` `api_project_create`：移除同步 `_ai_title()` 呼叫（建立 0 LLM 呼叫）；一律 `_auto_title`＋`title_auto=True`＋`title_source="cut"`；`Idempotency-Key` header → `idempotency.claim()`（operation=`project_create`，reserved_ids 含 pid），`DONE` 回原 plan、`CONFLICT` 409、`IN_PROGRESS` 409＋`retry_after`、`TAKEOVER` 接手重做；成功 `idempotency.complete()`、401 路徑不消耗鍵（gate 在 claim 前）。`X-Expected-User` 身分比對維持不變。
- `static/home.js`
  - `:9-20` 冪等鍵語義：每次「新提交」產生新 key；同一段輸入的重送（401 登入後重送、失敗重試）沿用同一 key；輸入改變才換 key。
  - `:29-103` `openCreateModal`：沿用 `auth-pop` card 樣式、點遮罩/ESC 不可關閉（`cfabab4` 模式）；節點清單只有「建立創作專案」，**無任何虛構節點或百分比**；前端已執行時間僅顯示。
  - `:104-179` `start()`：401 → 登入彈窗 → `onSuccess` 原地同鍵重送；409 分流（`identity_changed`／`idempotency_pending`／同鍵不同內容換新 key）；成功 → 顯示「專案已建立」＋「前往專案」（`/studio?pid=`）＋「背景執行」（僅關彈窗）＋新專案即時插入最近專案列表。
  - `:180-200` `pollScriptStage`（P1 擴充）：輪詢 `GET /api/jobs/<jid>`（3s），失敗顯示中文原因＋重試（重試沿用原專案）。
- `static/shell.js` `:86-93`：彈窗與 `life.*` 三語系 i18n。
- `static/app.css` `:176-190`：`.start-pop`（暖色系 `--warn` 變數、明暗主題）。
- `tests/test_script_expand_theme.py`：`AiTitleOnCreateTest` → `CreateTitleTest`（釘住新契約：建立不呼叫 LLM）。
- `tests/test_start_create.py`：P0 案例（見下方測試結果）。

### 測試（實跑）
```
REACH_DATA_DIR=<tmp> python -m pytest tests/test_start_create.py tests/test_script_expand_theme.py -q
→ 27 passed
```
涵蓋：同鍵 5 連發/兩執行緒並發只建 1 個、同鍵不同內容 409、沒帶鍵行為不變、建立 0 Provider 呼叫（mock 計數）、401→登入（真實 IAM 模式，TEST_DATABASE_URL=`reach_iam_start01_test`）→同鍵重送只建 1 個、X-Expected-User 不符 409。

## P1（commit `1c01ae8`）

### 改動
- `app.py`
  - `:1638` `ScriptExpandError`（message, status）：`_run_script_expand` 對應原同步端點 404/400/502 錯誤碼。
  - `:1647` `_run_script_expand(pid, body, *, reverify=True)`：自 `api_script_expand` 抽出；`reverify=False` 供背景 worker（無 request context）；成功寫回時清除 `plan["script_error"]`。
  - `:1752` `api_script_expand`：同步端點改為薄包裝，契約不變（`test_script_expand_theme.py` 全綠）。
  - `:1771` `_enqueue_script_job`：project_lock 內建立 job（`kind: "script"`，欄位 id/kind/project_id/created_by/workspace_id/state/message/attempts/created_at/updated_at）；同專案已有 queued/running script job → 回 `(None, 既有job)` → 端點 409 `code=script_busy`。
  - `:1814` `_script_job_worker`：`threading.Thread(daemon=True)`（比照 `:2141` `_local_wan_worker` 模式）；寫回前 project_lock 內重讀＋終態守衛（沿用 `_job_terminal_guard` 模式）；失敗寫 `explain_failure` 中文原因到 job 與 `plan["script_error"]`（含時間、provider）。
  - `:1853` `api_script_job_create`：`POST /api/projects/<pid>/script/jobs`（`project:write`）。
  - `:2097` `recover_orphan_local_jobs` 擴充：queued/running script job 重排一次（attempts 上限 1），第二次 → error「伺服器重啟中斷」；cancelling → cancelled。
  - `:2476` `api_job_status`：`kind=script` 直接回 job 檔（worker 直接更新，無 Provider 輪詢）。
  - `api_project_create`：body `auto_script=true` → 建立後同請求排入 script job，回 `{plan, job}`；冪等重送（DONE）回同一 plan＋job、不再排。
- `static/home.js`：提交帶 `auto_script: true`（`:129`）；彈窗第二階段「生成劇本與分鏡」輪詢只顯示；關彈窗/離頁即停。
- `static/studio.js`
  - `:323` `expandScript`：改走 P1-3；進行中 409 → toast 既有 job。
  - `:337` `renderScriptBanner`：專案頁狀態列——進行中（停用按鈕＋提示）；失敗（原因＋重試，沿用原專案）。
  - `:361` `watchScriptJob`：5s 輪詢；完成時若在看其他專案只 toast 不跳轉。
  - `:224` `openProject` 接 `active_script_job`＋接續輪詢。
- `templates/studio.html` `:55-56`、`static/app.css` `:185-189`：`#script-banner` 元素與樣式（暖色 warn、明暗主題變數）。

### 測試（實跑）
```
REACH_DATA_DIR=<tmp> python -m pytest tests/test_start_create.py -q → 21 passed
REACH_DATA_DIR=<tmp> python -m pytest tests/test_bgjobs_p0.py tests/test_script_expand_theme.py \
  tests/test_mcp_tools.py tests/test_authz_matrix.py tests/test_m1_rest.py tests/test_m2c_oauth.py \
  tests/test_asgi_root.py -q
→ 2 failed, 142 passed（2 failed 為 authz_matrix 既有紅燈，見「既有紅燈」）
```
新增涵蓋：auto_script 成功（job succeeded→專案有分鏡、AI 暫定片名被展開時改名、`title_source=="cut"`）、ProviderError（ReadTimeout→job error＋專案保留＋`script_error` 中文「逾時」）、401 Key、冪等重送同 job、同專案進行中 409＋失敗後重試沿用原專案（不新增）、重啟回收（queued→重排一次→成功；running 已重排過→error；cancelling→cancelled）、非成員讀 job 404。

## P2（commit `0618049`）

### 改動
- `reach_video/store.py` `:548-553`：`list_projects` 摘要新增 `script_expanded`／`has_film` 布林（lifecycle 推導用；摘要不帶 script/film 內容）。
- `app.py`
  - `:1258` `_project_lifecycle(summary, latest_script_state)`：preparing（最新 script job queued）／scripting（running）／failed（error/failed 且未展開分鏡）／done（有分鏡且已合成影片）／awaiting（其餘）。
  - `:1281` `_latest_script_job_states`：pid → 最新一筆 script job state（`list_jobs` mtime 新→舊取首見）。
  - `:1005-1050` `api_projects` 三分支（匿名 public／workspace 縮限／dev anon）每筆附 `lifecycle` 字串；匿名與 PAT 無 `job:read` 分支只回狀態字串，不含任何 job 內容。
- `static/home.js`
  - `:249-254` `lifeChip`：lifecycle → 既有 chip 樣式（preparing/scripting=warn、done=ok、failed=err、awaiting=中性）。
  - `:271` 專案卡 `.rmeta-tags` 內插入 lifecycle chip。
  - `:284-292` `scheduleLifeRefresh`：有 preparing/scripting 專案時每 5 秒重抓 `/api/projects`，否則不輪詢。
- `static/app.css` `:230`：`.rmeta-tags` 樣式。

### 測試（實跑）
```
REACH_DATA_DIR=<tmp> python -m pytest tests/test_start_create.py -q → 29 passed（×3 次穩定）
REACH_DATA_DIR=<tmp> python -m pytest tests/test_bgjobs_p0.py tests/test_script_expand_theme.py \
  tests/test_mcp_tools.py tests/test_m1_rest.py tests/test_asgi_root.py -q → 65 passed
```
新增涵蓋：lifecycle 五態各一案例＋成功未合成→awaiting＋最新 job 優先（error 後重新排入→preparing）；IAM 模式（TEST_DATABASE_URL）：匿名 `/api/projects` 有 lifecycle、`jobs==[]`、專案物件不含 job；帳號 B 讀帳號 A 的 script job → 404。

## 既有紅燈清單（全套 pytest，非本工作線造成）

完整全套（序列執行）：
```
TEST_DATABASE_URL=<reach_iam_test> REACH_DATA_DIR=<tmp> python -m pytest tests/ -q
→ 41 failed, 905 passed, 3 skipped, 16 subtests passed (595s)
```
41 個 failed 全數為既有紅燈，逐一歸因：

| 檔案 | 數量 | 原因 |
|---|---|---|
| `test_skl04e_env_guard.py` | 18 | 環境守衛：要求在 `REACH-AI-Video-Studio-SKL04[E][-R4/R6/R7]` worktree 執行；本 worktree 名稱 `…-startcreate` 必紅 |
| `test_skl04e_network_guard.py` | 5 | 同上＋需 macOS Seatbelt 沙箱（本機未啟用） |
| `test_skl04e_r7_closure.py` | 14 | 同上 |
| `test_skl04e_verify07_usage.py` | 1 | 同上（受限 Skill 揭露檢查需沙箱環境） |
| `test_authz_matrix.py` | 2 | base `d4019eb` 即紅（已用 `git stash` 在 base 實測確認）：路由總數 150≠146（硬編碼清單落後 4 條）；`B POST /api/projects/<pid>/film 400 不在 ALLOW_400 白名單`。本工作線新增 1 條路由後為 151≠146，紅燈性質不變 |
| `test_skl02_skill_access.py` | 1 | base `d4019eb`＋`reach_video/tela.py`（未版控的本機檔）即紅：`test_anonymous_blocked_on_locked` 期望匿名讀受限 skill 403、實得 200。已用拋棄式 worktree 在 pure base 實測確認 |

與本工作線相關的檔案（start-create、script expand、jobs、projects 列表、store 摘要）全部綠燈。

## 與派工單的偏差

1. **lifecycle「沒有分鏡」的判定**（P2-1）：規格原文「failed＝最新 script job error/failed 且**沒有分鏡**」。因 `pipeline.make_plan` 建立專案時恆給 4 鏡「模板分鏡」，若以 `shots` 是否為空判定，failed 對已建立專案**永遠不可達**（狀態形同虛設）。改以 `script_expanded`（`plan["script"]` 是否展開過）判定「沒有（展開出的）分鏡」。影響：模板鏡存在但從未展開的專案在 script job 失敗後正確顯示「生成失敗」。已註記在 `_project_lifecycle` docstring。
2. **`reach_video/tela.py` 未版控依賴**：base 的 `providers.py`（已 commit 於 `feat/bgjobs-p0`）import `tela`，但 `tela.py` 存在於任何 commit；本 worktree 憑未版控的本機檔才能 collect。非本工作線問題，建議補 commit 或另開工作線處理。
3. **stash 事故（已復原，無損失）**：驗證 base 紅燈時 `git stash pop` 誤彈出全域 stash 堆疊中**其他工作階段**的條目（`stash@{0}: On feat/studio-film-compose: local-misc-20261210`，Tela provider 工作），在錯誤 worktree 展開造成 `providers.py` 衝突。已 `git reset --hard HEAD` 復原；該 stash 條目因衝突仍保留在堆疊，未遺失。本工作線三個 commit 完好（`git log` 已核對）。
4. 測試期發現並修正：`IamBase` 需同時 patch `appmod.DATA/PROJECTS`（gate 的 `_project_ws` 讀 app 層 `DATA`），否則 IAM 模式授權讀到 class 層舊路徑而 404——已寫入 `tests/test_start_create.py` 並留註解。

## Playwright 視覺驗證（已實跑）

隔離 server×2（`REACH_PORT=35371` 成功路徑／`35372` 失敗路徑，皆 `APP_ENV=development`＋`REACH_DATA_DIR` 暫存＋`e2e-isolation.json` 標記＋`REACH_MOCK_CHAT` Mock Provider，未呼叫付費 LLM）。截圖存 `docs/audit/evidence/2026-12-10_START-01/`：

| 檔案 | 內容 | 目視結果 |
|---|---|---|
| `modal-success-desktop.png` | 送出後彈窗（生成中，輪詢延遲 800ms 攔截取景） | 兩個真實節點、無百分比、前往專案已可用 |
| `modal-success-desktop-done.png` | 完成態：兩節點皆綠、「專案與分鏡已就緒」 | ✔ |
| `modal-success-narrow.png`／`-mobile.png` | 820px／390px 彈窗排版 | ✔ 不溢出、按鈕全寬 |
| `modal-failure-desktop.png`／`-mobile.png` | 失敗態：中文原因（mock 失敗）＋重試鍵、專案保留 | ✔ |
| `home-chips-desktop.png` | 首頁最近專案 chips：排隊中／劇本與分鏡生成中／等待操作 | ✔ 與 job 檔真實狀態一致 |
| `home-chips-mobile-scrolled.png`／`-narrow-scrolled.png` | 捲動至專案區的 chips | ✔ |
| `*-open.png` | 送出瞬間＋ESC 後彈窗仍在 | ESC 不可關閉 ✔（腳本斷言） |

未驗證項：
- 真實 LLM（阿里雲 qwen3.7-plus 等）與真實行動裝置（僅以 Playwright viewport 模擬 390×844）。
- 「生成中」畫面取景用 Playwright 路由攔截延遲第一次輪詢回應 800ms——僅延後畫面更新，伺服器狀態為真；未攔截伺服器回應內容。
- Electron/desktop 實機、窄視窗真機瀏覽器。

## 驗收對照（規格 §4）

| # | 驗收項 | 結果 |
|---|---|---|
| 1 | 建立 0 LLM、title_source=="cut"、auto_title | ✔（mock chat 計數斷言） |
| 2 | 冪等：5 連發/並發 1 個、同鍵不同內容 409、沒帶鍵不變 | ✔ |
| 3 | 401→登入→同鍵重送 1 個；X-Expected-User 不符 409 | ✔（真實 IAM 模式） |
| 4 | auto_script 回 {plan, job}；成功有分鏡；失敗 job error、專案保留、中文原因 | ✔ |
| 5 | 進行中再排 409；重試沿用原專案 | ✔ |
| 6 | 重啟回收：第一次重排、第二次 error | ✔ |
| 7 | 帳號 B 讀不到 A 的 job（404）；匿名列表不含 job 細節 | ✔（單元層 404＋IAM 模式端到端） |
| 8 | lifecycle 五態各一案例 | ✔（「沒有分鏡」判定見偏差 1） |
| 9 | 回歸全綠＋既有紅燈清單 | ✔（見上表） |
| 10 | Playwright 截圖 | ✔（隔離環境實跑，見上節） |
