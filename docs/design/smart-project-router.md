# Smart Project Router — 唯讀分析與設計

- 日期：2026-11-29
- 範圍：REACH-AI-Video-Studio 的 Project Hub 入口路由（Studio／Workbench／Director／Canvas 四工作區）
- 狀態：**唯讀設計，暫不實作**。待 Security P0（S1→S2→S3）驗收完成後再安排。
- 硬約束：不改 IAM S1/S2、ACL、CSRF/RBAC、其他 WIP；不建立假 Shot；不覆寫既有 Canvas；不刪改真實專案資料。

## 0. 現況問題（證據）

1. 入口一律硬編碼 `/studio?pid=…`：
   - `static/home.js:33`（hero 建立成功）、`static/home.js:53`（recent 卡片）
   - `static/studio.js:176`（`openProject` pushState）、`static/studio.js:71/113`（卡片點擊 → `openProject`）
   - 於是 Skill 專案、Director 專案也被送進傳統 Studio，而不是其真正的資料所在。
2. `list_projects()`（`reach_video/store.py:136-164`）的摘要**只看頂層 `shots`**：
   - `cover` = 頂層 shots 第一張 `image`，否則 cast sheet；
   - `shots/images/videos/cover_video` 全數由頂層 shots 計。
   - Skill 專案的真正分鏡在 `workbench.sessions[*].shots`，畫布成果在 `canvas.nodes[*].output`；頂層 shots 為空 → 首頁顯示「0 鏡、0 圖、0 片」、封面失真、進度 0/N。
3. `pipeline.make_plan()`（`reach_video/pipeline.py:40`）產生的傳統一句話專案**沒有** `creation_source`／`primary_workspace`／`last_workspace` 欄位。
4. Workbench→Project 建立的新專案已設 `stage="storyboard"`、`script.source="workbench"`（`app.py:3091-3092`），是可用的相容信號，但目前沒被路由利用。

## 1. 資料契約（統一摘要 Summary Contract）

`GET /api/projects` 每個專案回傳下列欄位。**加欄位、不改語意、不 mutate 專案檔**（R7／R8）。

| 欄位 | 型別 | 來源與規則 |
|---|---|---|
| `id` | str | `plan.id` |
| `title` | str | `plan.title` |
| `style` | str | `plan.style` |
| `ratio` | str | `plan.ratio` |
| `duration_seconds` | num | `plan.duration_seconds` |
| `created_at` | str | `plan.created_at` |
| `updated_at` | str | 檔 mtime（保留現狀） |
| `stage` | str | `plan.stage`（既存） |
| `creation_source` | enum | `plan.creation_source`；缺則相容推斷（見 §2） |
| `primary_workspace` | enum | `plan.primary_workspace`；缺則相容推斷 |
| `last_workspace` | enum | `plan.last_workspace`（內容仍有效才採納，見 §2）；缺則推斷 |
| `last_session_id` | str? | 最新 workbench session（by `updated`） |
| `last_conversation_id` | str? | `director.active_conversation_id`，否則最新 conversation（by `updated_at`） |
| `shots` | int | **統一鏡數**：若存在含分鏡的 workbench session，取最新該 session 的 `len(shots)`；否則 `len(top-level shots)` |
| `images` | int | 跨來源去重計數（檔名去重）：頂層 shots 有 `image` ＋ workbench shots 有 `image` ＋ canvas nodes 有影像輸出 |
| `videos` | int | 同上，取 `video`／影片輸出 |
| `cover` | str? | 優先序見下 |
| `cover_video` | str? | 優先序見下 |
| `progress` | obj | `{ "done": videos, "total": shots }`（與 `studio.js` 現行 `p.videos`/`p.shots` 語意一致） |
| `wb` | int | 保留：workbench session 數 |

**enum**：`workspace ∈ { studio, workbench, director, canvas }`；`creation_source ∈ { studio, workbench, director, canvas }`（來源 = 建立路徑；`canvas` = 無限畫布直接建立）。

**cover 優先序（只讀既有素材，不造假，R8）**：
1. Canvas 最新帶輸出（`output.file`/影像）的 node；
2. 最新 workbench session 的 shots 第一張 `image`（Skill 分鏡圖）；
3. 頂層 shots 第一張 `image`（傳統 Studio）；
4. cast sheet（既存 fallback）。

**統一計數（images/videos）只做「讀取 + 檔名去重」**，不新增 Shot、不寫入 Canvas（R8）。同檔名跨來源只計一次。

## 2. 路由決策表（Routing Decision Table）

決策為**純讀、無副作用**；產出 `workspace`（目標工作區）與 `restore`（要恢復的 session／conversation id）。前置訊號：

- `last_ws` = `plan.last_workspace` 且對應內容仍存在（session／conv／canvas 內容在）；
- `has_skill` = 任一 workbench session（`skill` 可為空；Skill 工作台的「自由創作」亦算）；
- `has_canvas` = `canvas.nodes` 非空且至少一 node 有 `output` 或非空 `prompt`（`_default_canvas` 的佔位 N1 不算，見 R8）；
- `has_top_shots` = 頂層 `shots` 非空；
- `has_conv` = `director.conversations` 非空。

| # | 條件（由上而下，先中先回） | 目標 `workspace` | `restore` | 對應需求 |
|---|---|---|---|---|
| 0 | `creation_source=workbench`（自由創作） | `workbench` | `last_session_id` 仍在 → 還原它；否則最新 session | D 社長裁定 fix/workbench-route |
| 1 | `last_ws` 有效（**非 workbench 來源**） | `last_ws` | workbench→`last_session_id`；director→`last_conversation_id`；其餘無 | R3 |
| 2 | `creation_source=studio` 或 `has_top_shots`（傳統） | `studio` | — | R5 |
| 3 | `creation_source=director` 或（`has_conv` 且無 top shots 且無 workbench session） | `director` | `last_conversation_id` | R1 |
| 4 | `creation_source=canvas` | `canvas` | — | R1 |
| 5 | `primary_workspace=canvas`（無來源欄位的舊專案） | `canvas` | — | R1 |
| 6 | 其他無法判定 | `studio` + 前端顯示「選擇工作區」提示 | — | R6 |

**自由創作流程（D 社長裁定，fix/workbench-route）**：Skill 庫 → Skill 工作台（劇本、分鏡、出圖）→ 無限畫布（最後的製作與合成）。
首頁「自由創作」區與專案頁的卡片**一律**導回起點 Skill 工作台 `/workbench?pid=&sid=<最新 session>`——
不論畫布有沒有內容、`last_workspace` 是 canvas 或 studio 都不得跳走；`last_workspace`／`last_session_id`
對 workbench 來源**只用來還原 session（sid）**。什麼時候進畫布由使用者在工作台按「下一步：無限畫布 →」：
畫布已有內容（`has_canvas`，D2）→「繼續在畫布製作」直接進 `/canvas?pid=`；還沒有 →「送到無限畫布」
沿用既有「送入 Canvas」流程（`workbench.js` `sendToCanvas` → `to-project`，viewer 寫入被拒顯示提示）。
畫布下拉選單照 f7f399f：照樣列出有畫布內容的自由創作專案。

**舊專案相容推斷（缺欄位時，`creation_source`／`primary_workspace` 由訊號推導，不寫回）**：
- `has_skill`（任一 workbench session）→ `creation_source=workbench`、`primary_workspace=workbench`；
- `has_top_shots`（且無 workbench session）→ `creation_source=studio`、`primary_workspace=studio`；
- `has_conv`（且無 top shots、無 workbench session）→ `creation_source=director`、`primary_workspace=director`；
- 全空 → `creation_source=unknown`、`primary_workspace=null`（落 #7，不猜）。

**R6 保障**：推斷只產生「建議 workspace」，不寫入 JSON、不搬移資料；「無法判定」時落在 #7，由使用者手動選工作區，杜絕自動破壞。

## 3. 最小修改清單（Minimal Change List）

### 後端

1. `reach_video/store.py`
   - `list_projects()`：改用 §1 統一摘要；新增純函式 `_summary(plan, mtime)` 與 `_routing(plan) -> {workspace, restore}`（純讀、無副作用）。
   - 不碰 `_migrate_plan`（或僅選擇性加 `creation_source` 惰性欄位，**本設計不要求寫入**）。

2. `reach_video/pipeline.py`
   - `make_plan()`：加入 `creation_source="studio"`、`primary_workspace="studio"`、`last_workspace="studio"`（R2，傳統入口）。

3. `app.py`
   - `api_wb_to_project`（約 3085 建新專案處）：`new["creation_source"]="workbench"`、`new["primary_workspace"]="canvas"`、`new["last_workspace"]="canvas"`（R2/R4，製作階段）。
   - `api_wb_new_session`／`api_wb_chat`／`api_director_to_workbench`：寫 `last_workspace="workbench"`＋`last_session_id`（R3）。
   - `api_director_get`／`POST`／`chat`：寫 `last_workspace="director"`＋`last_conversation_id`（R3）。
   - `api_canvas_get`／`PUT`／`run`／`adopt`：寫 `last_workspace="canvas"`（R3）。
   - `api_project_create`（581）：由 `make_plan` 帶入，無額外改動。
   - 摘要回應附 `workspace`（由 `_routing` 產出），前端免二次請求。

### 前端（vanilla JS）

4. `static/home.js`：`renderRecent`（53）與 hero 成功跳轉（33）依 `p.workspace` 導到 `/studio|/workbench|/director|/canvas?pid=…&sid=…`。
5. `static/studio.js`：`openProject`（165/176）與卡片點擊依 `workspace` 導航；`workspace=unknown` 時顯示「選擇工作區」選單（R6）。
6. `static/workbench.js`／`director.js`／`canvas.js`：跨來源連結已正確（`workbench.js:548`→canvas、`director.js:170`→workbench、`director.js:194/356`→canvas）；僅確保不被統一入口改壞，通常無需改動。

### 明確不改

- `reach_video/iam/*`、`static/shell.js`（登入）、CSRF／RBAC／redact／harden（R9）。
- `data/projects/*.json` 既有內容不寫入、不遷移（R6/R8）。

## 4. 測試方案（Test Plan）

### 單元測試（`_summary`／`_routing` 純函式，用 tmp PROJECTS fixture，不碰真實 data/）

| 案例 | 輸入 | 期望 `workspace`／restore |
|---|---|---|
| 傳統一句話 | top shots 非空、無 skill | `studio` |
| Skill 劇本階段 | skill session、無 canvas 內容 | `workbench`＋最新 session |
| Skill 製作階段 | skill session、canvas 有內容 | **`workbench`＋最新 session**（fix/workbench-route：一律回工作台，進畫布按「下一步」） |
| last_workspace=workbench | session 仍在（來源不限） | `workbench`＋`last_session_id`（原分支保留） |
| last_workspace 有效 | `last_workspace=director` 且 conv 在 | `director`＋`last_conversation_id` |
| last_workspace 失效 | `last_workspace=workbench` 但 session 已刪 | 回退到相容推斷 |
| 舊專案推斷 | 缺欄位，各有 skill/top shots/conv | 各分支正確 |
| 無法判定 | 全空 | `studio`＋`unknown` 標記 |
| 摘要正確 | skill 專案（頂層 shots 空、session 有 6 鏡＋3 圖） | `shots=6, images=3, cover=session 首圖, progress.done/total 正確` |
| 不造假 | 摘要執行後 | 專案檔內容不變（深比較）、canvas 不變 |

### 整合測試（Flask `test_client`）

- `GET /api/projects` 回傳 §1 全欄位（含 `workspace`）。
- `workbench→to-project` 建立的新專案帶 `creation_source=workbench`、`primary_workspace=canvas`、`last_workspace=canvas`。

### E2E（Playwright，沿用 `tests/e2e_workbench.spec.js` 與 auth setup）

- 首頁 recent 點 Skill 專案 → 進 Workbench（劇本）／Canvas（製作）。
- Studio 卡片點 Skill 專案 → 進 Workbench。
- 傳統專案 → Studio。
- `unknown` 專案 → 顯示「選擇工作區」，選後正確進入。

### 回歸

- IAM 測試（`tests/test_iam.py` 43 passed）與全庫 `discover -s tests`（160 passed）**不受影響**（R9：未改 IAM）。
- `node --check` 所有改動 JS。

## 5. 風險與取捨

- **不寫回欄位**：舊專案每次開啟都需純讀推斷（成本可忽略，`list_projects` 已整檔讀）。避免「猜錯寫死」的資料風險，符合 R6「不得自動破壞資料」。
- **Canvas「製作階段」判定**：以「node 有 output 或非空 prompt」為準，佔位 `_default_canvas` N1（空 prompt、`output=None`）不計，避免把空畫布誤判為製作中。
- **去重成本**：檔名去重需跨頂層 shots／workbench shots／canvas nodes 收集，純讀、O(檔案大小)，不影響首頁。

---

## 6. Codex S1 複審時對本設計的意見（2026-11-30，隨 S1 第三輪放行一併給出；實作時採納）

- **a) 值變更才寫**：採納；須比較 `last_workspace`／`last_session_id`／`last_conversation_id` **三欄**的值，而非僅比對 workspace 名。
- **b) 原子寫入**：採納；同目錄唯一 tmp 檔 + `os.replace`。
- **c) 只更新三欄**：採納＋**補充**——原子替換不防「併發讀改寫覆蓋」：須與所有專案檔寫入者共用同一同步機制（`project_lock`），在鎖內**重讀最新檔案**後僅合併三欄，不得以開啟時讀到的舊快照整檔寫回。
- **d) 寫入失敗不影響回應**：採納；失敗僅記錄 log。
- **R8 張力的建議解法**：若維持「GET 純讀」，`last_workspace` 的更新應改由**明確的 POST**（記錄「開啟事件」）承擔，而非夾帶在 GET handler 中。
- **R3 失效驗證**：自洽；實作時須驗證被指定的 session／conversation 仍存在、canvas 有實質內容（node 有 output 或非空 prompt，佔位 `_default_canvas` N1 不算）——對應 `tests/test_router_contract.py` 的 pending 契約。

**社長決議（2026-11-30，D4）**：採 Codex 建議——`last_workspace` 改由**明確的 `POST /api/projects/<pid>/open`** 記錄，GET 保持純讀；寫入須在鎖內重讀最新檔案並**只合併** `last_workspace`／`last_session_id`／`last_conversation_id` 三欄（與所有寫入者共用同步機制），原子寫入（同目錄唯一 tmp + `os.replace`），值未變不寫，失敗僅記錄。
