# M4 收尾 Phase 1 — 生成預授權閘門規格

- 狀態：**DESIGN_ONLY**（規格；本輪唯讀盤點，零程式變更）
- 基準：main `a87431a`；工作樹 `REACH-AI-Video-Studio-M4P`、分支 `feat/m4-preauth`（未 commit）
- 上游契約：[IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) M4／[MCP_TOOL_CONTRACT.md](MCP_TOOL_CONTRACT.md) §1／§5／§7／[AI_VIDEO_PRODUCTION_PLATFORM.md](AI_VIDEO_PRODUCTION_PLATFORM.md) §3.3
- 對應驗收：**未授權生成不呼叫任何 Provider（Mock 計數器＝0）**；AssetVersion 比較、追溯鏈、ComfyUI 實機**不在本 Phase**

---

## 1. 盤點結論（Step 1）

### 1.1 Provider 呼叫出口

所有外部／地端 Provider 網路呼叫都集中在 `reach_video/providers.py` 與 `reach_video/comfyui.py`
（`comfyui` 只由 `providers._comfy` 呼叫；`voices.py` 另打 MiniMax 音色 API，見 §1.4）。

`providers.py` 出口函式：

| 函式 | 行 | 實際用途 | 標記 |
|---|---|---|---|
| `chat` | 243 | LLM 文字（含 director 對話、劇本、畫布文字節點、audio-plan） | `@_mark_gen` |
| `image` | 264 | 圖片生成（含 ComfyUI／LibTV／雲端） | `@_mark_gen` |
| `tts` | 341 | 配音 | `@_mark_gen` |
| `video_create` | 383 | 影片送件（雲端／ComfyUI／LibTV） | 無（送件本身即計費） |
| `video_poll` | 461 | 影片狀態輪詢（成功時 `mark_model`） | 無 |
| `local_wan_generate` | 619 | 地端 Wan／LTX 同步生成 | 無 |
| `probe` | 547 | 連線測試；**會實打** `chat`、`volcano-plan` 的 `image` | 內含生成 |
| `custom_add` | 653 | 新增自訂 Provider 時 `probe(pid)` → 實打 | 內含生成 |
| `download` | 308 | 取回 Provider 結果檔（不計費、不生成） | 無 |

### 1.2 呼叫點總表（每一個 Provider 呼叫位置）

「現有檢查」只列**授權／額度**相關；`@ws.requires("project:write")` 是工作區角色檢查，不是額度檢查。

| # | 呼叫點（檔案:行號） | 觸發來源 | 現有檢查 | 同步／非同步 | 可繞過 UI 直接觸發？ |
|---|---|---|---|---|---|
| 1 | `app.py:1217` `_image_bytes()` → `providers.image` | REST | 工作區 write；M4-1 size 預檢在呼叫者 | 同步 | 是（直接 POST） |
| 2 | `app.py:1225` `_image_bytes()` → `providers.download` | REST | 同上 | 同步 | 是 |
| 3 | `app.py:1251` `api_character_add` → `_image_bytes` | REST `POST /api/projects/<pid>/characters` | 工作區 write | 同步 | 是 |
| 4 | `app.py:1307` `api_character_regenerate` → `_image_bytes` | REST `.../characters/<cid>/regenerate` | 工作區 write；`image_size_allowed` | 同步 | 是 |
| 5 | `app.py:1533` `api_shot_image` → `providers.image` + `:1543` `download` | REST `.../shots/<sid>/image` | 工作區 write；`image_size_allowed` | 同步 | 是 |
| 6 | `app.py:1749` `api_shot_video` → `providers.video_create` | REST `.../shots/<sid>/video`（雲端） | 工作區 write | 同步送件 | 是 |
| 7 | `app.py:1812` `api_job_status` → `providers.video_poll` + `:1827` `download` | REST `GET /api/jobs/<jid>`（GET 觸發） | 工作區 read ＋ `_user_can_write` | 同步（每次輪詢） | 是（任何人可持續輪詢） |
| 8 | `app.py:1620` `_local_wan_worker` → `providers.local_wan_generate` | Worker（`threading.Thread`，由 #6 分支建立） | **無**（工作區授權只在建立 job 時做） | 背景執行緒 | 是（經 #6 觸發） |
| 9 | `app.py:1607` `_local_wan_worker` → `providers.chat`（硬編 aliyun） | Worker | **無** | 背景執行緒 | 是 |
| 10 | `app.py:1627` `_local_wan_worker` → `providers.download` | Worker | **無** | 背景執行緒 | 是 |
| 11 | `app.py:1904` `api_project_tts` → `providers.tts` | REST `.../tts` | 工作區 write；D29 克隆音色 | 同步 | 是 |
| 12 | `app.py:790` `api_project_voice_preview` → `_tts_cached`（`2197` 定義，`2206` `providers.tts`） | REST `.../voices/preview` | 工作區 write | 同步 | 是 |
| 13 | `app.py:2170` `_compose_run` → `_tts_cached`（`2197` 定義，`2206`） | REST `.../canvas/run`（compose 節點） | 工作區 write | 同步（ffmpeg 期間） | 是 |
| 14 | `app.py:2583` `api_canvas_run` → `providers.chat` | REST `.../canvas/run`（text 節點） | 工作區 write | 同步 | 是 |
| 15 | `app.py:2593` `api_canvas_run` → `providers.image` + `:2600` `download` | REST `.../canvas/run`（image 節點） | 工作區 write；`image_size_allowed` | 同步 | 是 |
| 16 | `app.py:2610` `api_canvas_run` → `providers.tts` | REST `.../canvas/run`（audio 節點） | 工作區 write | 同步 | 是 |
| 17 | `app.py:2634` `api_canvas_run` → `providers.video_create` | REST `.../canvas/run`（video 節點） | 工作區 write | 同步送件 | 是 |
| 18 | `app.py:3187` `api_director_chat` → `providers.chat` | REST `.../director/<conv_id>/chat` | 工作區 write | 同步 | 是 |
| 19 | `app.py:3603` `api_wb_shot_image` → `providers.image` + `:3613` `download` | REST `.../workbench/<sid>/shots/<i>/image` | 工作區 write；`image_size_allowed` | 同步 | 是 |
| 20 | `app.py:4141` `api_wb_chat` → `providers.chat` | REST `.../workbench/<sid>/chat` | 工作區 write | 同步 | 是 |
| 21 | `app.py:843` `api_audio_plan` → `providers.chat` | REST `.../canvas/<nid>/audio-plan` | 工作區 write | 同步 | 是 |
| 22 | `app.py:1352` `api_script_expand` → `providers.chat` | REST `.../script/expand` | 工作區 write | 同步 | 是 |
| 23 | `app.py:1413` `api_project_script` → `providers.chat` | REST `POST .../script` | 工作區 write | 同步 | 是 |
| 24 | `app.py:898` `api_config_test` → `providers.probe`（內含 `chat`／`image`） | REST `POST /api/config/test` | `system:admin` | 同步 | 否（需 admin，但**仍耗額度**） |
| 25 | `app.py:573` `api_providers_add` → `custom_add`→`probe` | REST `POST /api/providers` | `system:admin` | 同步 | 否 |
| 26 | `reach_mcp.py:81` `tool_generate_image` → `providers.image` | **stdio MCP（legacy）** | **完全無**（無 IAM／無工作區／無額度） | 同步 | **是（最高風險）** |
| 27 | `reach_mcp.py:90` `tool_generate_video` → `providers.video_create` | 同上 | 無 | 同步 | **是** |
| 28 | `reach_mcp.py:104` `tool_get_task` → `providers.video_poll` | 同上 | 無 | 同步 | **是** |
| 29 | `reach_video/services/director.py:597` `_run_turn` → `providers.chat` | REST `POST /api/director/projects/<dp>/conversations/<c>/turns`（`app.py:4432`） | `director:write` scope／`authorize` | **背景執行緒**（202 先回） | 是 |

補充：

- **Remote MCP（`reach_mcp/tools.py` 17 支工具）目前沒有任何生成工具**（只有 director／skill／model），
  所以不會透過 Remote MCP 呼叫 Provider。`generate:image`／`generate:video`／`generate:audio`／
  `canvas:execute` 已在 `workspace.py:139-141` 宣告、`oauth_http.py:147-152` 有文案，**但沒有任何路由宣告這些 scope**。
- CLI（`reach_cli/`）沒有生成指令（`basic.py`／`canvas.py` 只是讀寫專案與畫布），不會直接呼叫 Provider。
  但 `canvas.py` 的 `node_add`／`edge_add` 可改畫布，`/canvas/run` 只能由 REST 觸發。
- `app.py:1139` `api_project_create`（`POST /api/projects`）不呼叫 Provider（`pipeline.make_plan` 是純函式）。

### 1.3 現在就能「繞過 UI、直接觸發生成」的路徑

1. **`reach_mcp.py`（stdio legacy）**：`tools/call generate_image|generate_video|get_task` 完全不經 IAM、不檢查
   工作區、無額度。`APP_ENV=development` 或 `MCP_STDIO_DIRECT=1` 時就會啟動（`reach_mcp.py:200` `direct_mode_refusal`）。
   這是本 Phase 最大的缺口。
2. **直接對 `/api/*` 打 POST**：任何具 `project:write` 的 Cookie 成員，可對 #3–#21 直接送生成請求；
   目前沒有任何「這個請求要花多少錢／是否通過核准」的關卡，額度只受供應商端 429 限制
   （`providers._quota_like` 僅事後寫入 `model_status`，不阻止）。
3. **GET 觸發生成後處理**：#7 的 `GET /api/jobs/<jid>` 每一次輪詢就會 `video_poll`；`_user_can_write` 只擋 viewer 寫回，
   但 `video_poll` 在 `_user_can_write` **之前**（`app.py:1805-1812`）——viewer 也能觸發輪詢。目前輪詢不計費，
   但 M4 之後應視為 Job 生命週期的一部分，需明確歸類。
4. **admin「測試連線」**：`POST /api/config/test`（#24）與新增自訂 Provider（#25）會實打 `chat`／`image`，
   `system:admin` 可無限次觸發付費呼叫。
5. **背景執行緒脫離請求授權**：#8–#10、#29 在 `threading.Thread` 內執行，沒有 Flask 請求上下文，
   `ws.authorize` 在執行緒內是 `g` 缺失 → `None` → 404（fail-closed），所以 worker **無法**自行做工作區授權；
   目前完全依賴「建立 job 之前的授權」。額度閘門若只靠請求層授權，worker 路徑會漏。

### 1.4 非生成但有成本的 Provider 呼叫（需鎖定否決的範圍）

| 位置 | 內容 | 是否屬本 Phase 閘門 |
|---|---|---|
| `reach_video/voices.py:57` `catalog()` `POST /get_voice` | MiniMax 讀音色目錄（不計費） | 否 |
| `reach_video/voices.py:138/147` `clone()` | MiniMax 音色克隆（可能計費） | **未確認（需社長裁示）** |
| `providers.download` | 取檔；不生成 | 否 |
| `comfyui.installed`／`health` | 讀清單／健康檢查 | 否 |

### 1.5 現有機制盤點

| 機制 | 位置 | 現況 | 對預授權的可用性 |
|---|---|---|---|
| IAM default-deny gate | `reach_video/iam/http.py:218` `gate()` | 所有 `/api/*` 需登入；Bearer 走 PAT | 只驗身份，不驗額度 |
| 路由政策宣告 | `reach_video/workspace.py` `requires()` / `KNOWN_POLICIES` / `verify_route_declarations()` | 每條路由都有政策（D16a 啟動檢查） | **可作為「閘門必須存在的啟動檢查」的模板** |
| Token scopes | `workspace.py:137-142` `KNOWN_SCOPES`、`TOKEN_SCOPES`；`oauth_http.py:147-152` | `generate:*`／`canvas:execute` **已宣告但未使用** | 可直接綁定生成路由，但不含額度 |
| 工作區授權 | `workspace.authorize()`、`app._ws_enforce` | 每請求即時查 PG | 只驗角色 |
| `_quota_like`／`_mark_gen`／`mark_model` | `providers.py:24-40`；`config.py:329` `mark_model`、`config.py:312` `STATUS_PATH` | **事後**記錄供應商 429／額度錯誤到 `data/model_status.json` | 不是事前閘門；但可作為「供應商額度」狀態來源 |
| `model_status` | `config.py:329-351`、`data/model_status.json` | 模型 `ok`／`quota`／`license` 狀態；`valid_choice` 擋 `license` | 可作為「不可用模型」預檢，不是預算 |
| `routing.json` | `config.py:275` `ROUTING_PATH`、`config.py:448` `resolve()` | 全域每步驟預設；`save_routing` 需 admin | 只決定用哪個模型 |
| Idempotency | `reach_video/services/idempotency.py`（file store `data/idempotency/`）＋PG `idempotency_keys`（`005_director.sql`） | MCP 寫入工具用 `Idempotency-Key` | **不覆蓋生成**；生成端點沒有冪等 |
| Job 終態協定 | `app.py:1046` `_job_terminal_guard`、`app.py:1071` `_job_apply`、`app.py:1847` `_job_finish_download` | cancelled／error 後不寫回 | 可讓「額度扣抵」跟隨 job 終態 |
| 稽核 | PG `tool_calls`（`005_director.sql:59`）、`audit_logs`、`reach_mcp/audit.py` | 只記 MCP 工具呼叫 | 生成 endpoint 呼叫目前**不記稽核** |
| STAB-01 GPU 併發 | `app.py:1564-1569` `_LOCAL_GPU_SLOTS` | 地端 GPU 同時 1 | 只限並發，不是額度 |

### 1.6 Mock Provider 測試設施

- `tests/test_providers_mock.py`：只涵蓋 `REACH_MOCK_CHAT` 開關（`APP_ENV` gate），**只能 mock `chat`，無計數器**。
- `tests/test_m4_capabilities.py:60-70`：`mock.patch.object(appmod.providers, "image", side_effect=...)` ＋ `self.calls` 計數器，
  已是「不支援的 size 呼叫數＝0」的既有模式——本 Phase 的正／負向測試可直接沿用。
- `tests/test_authz_matrix.py:100-145`：`setUpClass` 一次性 patch `providers.video_poll`／`image`／`chat`／
  `video_create`／`tts` 為 lambda，配合 `REACH_DATA_DIR` ＋ 隔離 PG。**是最完整的 Mock 基礎**，但沒有計數。
- `tests/test_skl04e_network_guard.py`：`NetGuard`（patch `socket.connect`／`connect_ex`／`getaddrinfo`），
  可作為最後一道「真的沒有走出去」的證明。
- 現有 patch 方式有 **三個入口要同時蓋到**：`app.py:33` 的 `providers`（module 物件）綁定、
  `reach_mcp.py:4` 的 `from reach_video import ... providers`（同一 module 物件）、
  `director.py:597` 在 `_run_turn` 內 `import reach_video.providers as providers`（runtime 匯入，patch module 物件有效）。
  → 以 **module object patch** 即可；不要 patch `app.providers` 這個名字（app 沒有 `providers` 屬性）。
- **可加計數器**：實作時新增 `tests/m4_preauth_mock.py`：以 `mock.patch.object(reach_video.providers, 函式名)`
  包一個 `Counter`，對 `chat/image/tts/video_create/video_poll/local_wan_generate/download` 七個出口計數；
  另以 `NetGuard` 驗證外部連線 0 次。

---

## 2. 資料模型

### 2.1 物件與欄位

沿用 PG 為稽核／額度權威（`CONTEXT.md` §2：稽核與額度類資料存 PostgreSQL）。三張表＋一個 JSON 欄位。

#### `generation_allowances`（token allowance：token 的小額試算額度）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | BIGSERIAL PK | |
| `token_id` | BIGINT NOT NULL REFERENCES access_tokens(id) ON DELETE CASCADE | 綁 PAT（OAuth access token 若有獨立表時另加 `oauth_grant_id`，未確認） |
| `workspace_id` | TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE | allowance 只在該工作區有效 |
| `kind` | TEXT NOT NULL CHECK (kind IN ('image','video','audio','text')) | 生成類別 |
| `limit_jobs` | INTEGER NOT NULL DEFAULT 0 CHECK (limit_jobs >= 0) | 剩餘可用 Job 數（額度單位，見 §2.4） |
| `limit_gpu_seconds` | INTEGER NOT NULL DEFAULT 0 CHECK (limit_gpu_seconds >= 0) | 地端 GPU 秒上限（0＝不允許地端） |
| `limit_cost_micro` | BIGINT NOT NULL DEFAULT 0 CHECK (limit_cost_micro >= 0) | 雲端費用上限（micro-unit，USD×10⁶） |
| `used_jobs` | INTEGER NOT NULL DEFAULT 0 | |
| `used_gpu_seconds` | INTEGER NOT NULL DEFAULT 0 | |
| `used_cost_micro` | BIGINT NOT NULL DEFAULT 0 | |
| `expires_at` | TIMESTAMPTZ | 未設定＝不過期 |
| `created_by` | BIGINT REFERENCES users(id) ON DELETE SET NULL | 頒發者（必須是 owner） |
| `created_at`、`revoked_at` | TIMESTAMPTZ | 撤銷即不再可用，但保留累計 |

#### `plan_budgets`（ProductionPlan／Director 預算）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | BIGSERIAL PK | |
| `director_project_id` | TEXT NOT NULL | `dp_` id（JSON store，不 FK） |
| `plan_revision` | INTEGER NOT NULL | 核准時凍結的 revision |
| `workspace_id` | TEXT NOT NULL REFERENCES workspaces(id) | |
| `limits` | JSONB NOT NULL | `{"image": {"jobs": n, "cost_micro": n}, "video": {...}, "audio": {...}, "gpu_seconds": n}` |
| `used` | JSONB NOT NULL DEFAULT '{}' | 同結構累計 |
| `approved_by` | BIGINT NOT NULL REFERENCES users(id) | **僅使用者**（Cookie 請求）；Agent 不得寫 |
| `approved_via` | TEXT NOT NULL DEFAULT 'ui' CHECK (approved_via = 'ui') | 為「Agent 不可自我核准」留白 |
| `approved_at` | TIMESTAMPTZ NOT NULL DEFAULT now() | |
| `expires_at` | TIMESTAMPTZ | 未設定＝隨 plan revision 失效 |
| `status` | TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','exhausted','revoked','superseded')) | |
| `revoked_at`、`revoked_by` | | |

同一 `(director_project_id, plan_revision)` 只允許一筆 `active`（部分唯一索引）。

#### `generation_requests`（approval_required 流程＋扣抵紀錄）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | BIGSERIAL PK | |
| `request_id` | TEXT NOT NULL UNIQUE | `gr_<hex12>`，對外 idempotency 單位 |
| `idempotency_key` | TEXT | 呼叫方提供；`(principal, endpoint, idempotency_key)` 唯一 |
| `user_id` | BIGINT REFERENCES users(id) | 請求者（worker 由 job 帶入） |
| `token_id` | BIGINT REFERENCES access_tokens(id) | Bearer 請求才有 |
| `workspace_id` | TEXT NOT NULL | |
| `project_id` | TEXT | 一般專案；Director turn 為 NULL |
| `director_project_id` | TEXT | Director turn 才有 |
| `job_id` | TEXT | Worker 端回填 |
| `kind` | TEXT NOT NULL CHECK (kind IN ('text','image','video','audio','compose')) | |
| `node_kind` | TEXT | canvas 節點／來源 enum（`shot_image`／`characters`／`canvas_video`…）供稽核 |
| `provider`、`model` | TEXT NOT NULL | |
| `estimate` | JSONB | `{"jobs":1,"gpu_seconds":n,"cost_micro":n}`；估計值來源見 §2.4 |
| `authorized_by` | TEXT | `plan_budget:<id>`／`token_allowance:<id>`／`user_approval:<approval_id>` |
| `status` | TEXT NOT NULL CHECK (status IN ('pending_approval','approved','debited','succeeded','failed','rejected','expired','cancelled')) | |
| `error_code` | TEXT | `approval_required`／`quota_exceeded`／… |
| `payload_sha256` | TEXT | 請參數雜湊（冪等鍵重播比對） |
| `expires_at` | TIMESTAMPTZ | pending_approval 的有效期（建議 15 分鐘，沿用 `MCP_TOOL_CONTRACT.md` §6） |
| `created_at`、`updated_at` | TIMESTAMPTZ | |

#### `approval_grants`（使用者核准的憑證，一次性）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | BIGSERIAL PK | |
| `approval_id` | TEXT NOT NULL UNIQUE | `ap_<hex12>` |
| `generation_request_id` | BIGINT NOT NULL REFERENCES generation_requests(id) | |
| `approved_by` | BIGINT NOT NULL REFERENCES users(id) | **僅 Cookie 請求** |
| `payload_sha256` | TEXT NOT NULL | 核准時比對；不符即作廢（同 §6 套用契約） |
| `approved_value_sha256` | TEXT | 若 UI 顯示成本估計，一併納入 |
| `expires_at` | TIMESTAMPTZ NOT NULL | 15 分鐘 |
| `used_at` | TIMESTAMPTZ | 一次性；已用不得重放 |

### 2.2 存放位置

- 全部為 **PostgreSQL**（`reach_video/iam/migrations/`），與 `workspaces`／`access_tokens` 同庫：
  `generation_allowances`、`plan_budgets`、`generation_requests`、`approval_grants`。
- 理由：額度必須是多程序／多執行緒下的**單一事實來源**；現有 JSON store（`store.py`）只有 `fcntl.flock`
  與 process 內 lock，跨 `serve_asgi` 的 uvicorn 執行緒與 background worker 不足。M4-1 的 Registry 仍在檔案，
  但「額度」屬稽核類，依 `CONTEXT.md` §2 放 PG。
- 扣抵**與 Job 建立同一交易**：`generation_requests.status='approved'` → 建立 job 成功 → `status='debited'`；
  同一 `tx()` 完成兩者，避免「扣了但沒建 job」或「建了 job 沒扣」。

### 2.3 遷移

沿用現有編號規則（`db.migrate()` 依 `*.sql` 檔名排序套用，`schema_migrations` 記錄；目前到 `012_workspace_templates.sql`）：

| 檔名 | 內容 |
|---|---|
| `013_generation_allowances.sql` | `generation_allowances`（＋索引 `token_id`、`workspace_id`） |
| `014_plan_budgets.sql` | `plan_budgets`（＋部分唯一索引 `(director_project_id, plan_revision) WHERE status='active'`） |
| `015_generation_requests.sql` | `generation_requests`（＋`(principal endpoint idempotency_key)` 唯一索引、`status` 索引） |

`approval_grants` 併入 `015_generation_requests.sql`（同一流程物件），檔名維持 015。
全部 `CREATE TABLE IF NOT EXISTS`，可重跑；`description` 註解寫入欄位用途。
回滾：新增表不影響既有 schema；回滾只需停用 feature flag（§2.5），不必 drop。

### 2.4 額度單位（建議）

| kind | 計價單位 | 來源 |
|---|---|---|
| `text` | `jobs`＝1（或 token 數，未確認） | 先以 Job 數 |
| `image` | `jobs`＝1（＋`cost_micro` 估計） | Registry `capabilities` 未含價格；建議先只按 Job 數 |
| `video`（雲端） | `cost_micro`＋`jobs` | 價格需 Registry 新增 `pricing` 欄（未確認） |
| `video`（地端） | `gpu_seconds`＋`jobs` | Job 的 `duration` 與 provider 預估 |
| `audio` | `jobs` | |
| `compose`（ffmpeg） | **不耗額度**（本機 CPU），但需有 write 授權 | |

> **未確認**：`capabilities` 目前只有 `sizes`／`durations`／`i2v`／`speakers`（`config.py:370-410`），
> 沒有價格與 GPU 秒估計。`estimate` 的數值來源需社長裁定（見 §8 Q1）。

### 2.5 Feature flag

沿用 `reach_video/services/flags.py` 的機制，新增 `GEN_PREAUTH`（預設 `enforce`）與 `GEN_PREAUTH_MODE`：

| 模式 | 行為 |
|---|---|
| `enforce` | 有 allowance／plan budget 才放行，其餘 `approval_required` |
| `shadow` | 照常放行，但寫入 `generation_requests` 並在回應標 `X-Preauth-Would: approval_required`（觀察期用） |
| `off` | 完全略過（僅 S1 匿名開發模式允許；生產環境啟動檢查拒絕） |

---

## 3. 閘門放在哪一層

### 3.1 決策：**Provider 出口層（`reach_video/providers.py`）＋ `reach_video/comfyui.py` 的 `_req`，用授權上下文強制**

理由：

1. **唯一收斂點**：`chat`／`image`／`tts`／`video_create`／`video_poll`／`local_wan_generate` 是 §1.2 所有 29 個呼叫點的最後一站；
   `comfyui` 的所有網路請求都經 `comfyui._req`（`comfyui.py:57`）與 `upload_image`，而 `comfyui` 只由 `providers._comfy` 呼叫。
2. **Worker／背景執行緒同樣受管**：請求層授權在 `threading.Thread` 內會因 `g` 缺失而失效（§1.3 #8–#10、#29）。
   出口層用 **contextvar 傳遞授權上下文**，worker 啟動時由 job 帶入，不依賴 Flask 請求上下文。
3. **不可能「忘了加檢查」**：一個新端點只要呼叫 Provider，就一定經過出口。
4. **可測**：出口層的 Mock 計數器能同時驗證所有入口（REST／MCP／CLI／Worker）。

### 3.2 機制

```
代碼：reach_video/services/preauth.py（新）
  - contextvar: current_grant (RequestGrant | None)
  - @contextmanager authorize_generation(kind, provider, model, *, budget_scope, meta) -> Grant
      # 1) 先查 allowance / plan budget（PG，SELECT ... FOR UPDATE）
      # 2) 不足 → 若可由使用者核准：建立 generation_requests(pending_approval)，
      #               raise ApprovalRequired(request_id, ui_url)
      #    否則 raise QuotaExceeded(...)
      # 3) 足夠 → generation_requests(status='approved'), set contextvar
  - preauth_gate(kind, provider, model)  # 在 providers 出口開頭呼叫
      # 沒有 current_grant 或 grant 不匹配 → raise ProviderError(code='approval_required')
  # 僅測試／S1 開發模式：PREAUTH_BYPASS=1（APP_ENV!=production）
```

`providers.py` 每個出口的**第一行**（在 `_mock_chat_allowed()` 之前、在 `_comfy`／`requests` 之前）呼叫
`preauth_gate(...)`；`comfyui._req`／`comfyui.upload_image` 再以模組層旗標 `_PREAUTH_REQUIRED` 做第二道（防直接從
`comfyui` 呼叫）。

**失敗即不呼叫 Provider**：`preauth_gate` 在 contextvar 缺 grant 時 raise，外層 `except ProviderError` 會回 502；
為了回正確碼，`ApprovalRequired` 與 `QuotaExceeded` 繼承 `ProviderError` 帶 `code`，由 app 的錯誤處理分支轉 428／429。

### 3.3 證明每個呼叫點都會經過閘門

| 呼叫點 | 所在路徑 | 是否經過出口閘門 | 證明 |
|---|---|---|---|
| #1–#5 | `app.py` → `providers.image`／`probe` | ✔ | 出口 `image`／`probe` 第一行 `preauth_gate('image')` |
| #6、#17 | `providers.video_create` | ✔ | 出口 `video_create` |
| #7 | `providers.video_poll`／`download` | ✔（poll 不耗額度 → `preauth_gate('compose')` 等價的 `'free'`） | 出口 `video_poll` 標 `'free'`；`download` 需已有 grant，否則拒絕 |
| #8 | `providers.local_wan_generate` | ✔ | 出口 |
| #9 | `providers.chat` | ✔ | 出口 |
| #10 | `providers.download` | ✔ | 出口 |
| #11–#13 | `providers.tts` | ✔ | 出口 |
| #14、#18、#20–#23 | `providers.chat` | ✔ | 出口 |
| #15 | `providers.image` | ✔ | 出口 |
| #16 | `providers.tts` | ✔ | 出口 |
| #19 | `providers.image` | ✔ | 出口 |
| #24、#25 | `providers.probe`→`chat`／`image`、`custom_add`→`probe` | ✔ | `probe` 為出口；`chat`／`image` 內亦再驗 |
| #26–#28 | `reach_mcp.py` → `providers.image`／`video_create`／`video_poll` | ✔ | 出口層不分入口 |
| #29 | `director._run_turn` → `providers.chat` | ✔ | 出口層 |
| `comfyui.*` 直呼 | 無（唯一入口 `providers._comfy`） | ✔（第二道 `_req`） | `comfyui.py:61`；`upload_image` 亦呼叫 `_req` |

**啟動檢查**：比照 `verify_route_declarations`（`workspace.py:186`），新增 `verify_provider_gates()`：
啟動時反射 `reach_video.providers` 的公開出口清單與 `reach_video.comfyui` 的網路函式，
若任一未標 `preauth_gate`（或標 `'free'` 的白名單）→ `RuntimeError`。新增出口忘加閘門＝啟動即敗。

### 3.4 為什麼不放請求層（REST handler 各自檢查）

- Worker／背景執行緒（#8–#10、#29）沒有請求上下文，請求層檢查不到。
- 每一條路由都要改，新路由容易漏；`system:admin` 的 `probe` 這類「合法但耗額度」的呼叫也需要專屬政策。
- 請求層放 `authorize_generation` 作為**入口預先取額度**（決定是否需 approval），出口層 `preauth_gate` 作為**強制執行**；
  兩層分工：請求層決定「要不要問人」，出口層保證「沒有票不得出門」。

### 3.5 為什麼不放 routes 也只放 providers（不另建 Job Service）

在 M4 範圍內不新增 Job Service（M6 才做）。Job 仍由 `app.py` 建立；`providers` 出口同時處理
`job_id` 回填（`generation_requests.job_id`）與終態（`succeeded`／`failed`／`cancelled`）。

---

## 4. 狀態流程

```
                ┌───────────── 使用者撤銷／過期 ─────────────┐
                ▼                                          │
 (無) ──► 未授權 ──分析額度──► 待核准 (pending_approval) ──► 已核准 (approved)
               │  有 allowance/plan budget            │          │
               │  且足夠                              │ 使用者核准│ 出口層 preauth_gate
               └──────────────────────────────────────┴──────────┤
                                                                  ▼
                                                           已扣抵 (debited)
                                                            │        │
                                            job 成功成功 ─────┘        └───── job 失敗
                                                 ▼                            ▼
                                         已成功 (succeeded)          已失敗 (failed)
                                                                        │ 可退回扣抵（見下）
                                                                        ▼
                                                                  已扣抵 (退回)
```

| 狀態 | 進入條件 | 轉出 |
|---|---|---|
| `unrequested`（無額度可用，非持久狀態） | 無 allowance、無 plan budget | 請求 → `pending_approval` 或 `rejected` |
| `pending_approval` | 需要使用者核准（額度不足或政策要求） | 使用者核准 → `approved`；拒絕 → `rejected`；過期 → `expired` |
| `approved` | 由 allowance／plan budget 直接放行，或取得 `approval_grants` | 出口層扣抵 → `debited` |
| `debited` | Provider 呼叫已送出（job 已建立或同步呼叫已開始） | 終態 → `succeeded`／`failed` |
| `succeeded` | Provider 成功（含 `video_poll` succeeded） | — |
| `failed` | Provider 失敗或 job error | — |
| `rejected` | 使用者拒絕或管理者封鎖 | — |
| `expired` | `expires_at` 到 | — |
| `cancelled` | job 取消（`_job_terminal_guard`） | — |

**扣抵與退回**：

- `approved → debited` 在出口層呼叫 Provider **之前**以同一交易完成（`SELECT ... FOR UPDATE`），避免並發超額。
- 同步呼叫（`chat`／`image`／`tts`／`local_wan_generate`）失敗：`debited → failed`，並依 `error_code` 判斷是否退回：
  - 連線錯誤／4xx 驗證錯誤 → **退回**（供應商未處理）。
  - 429／5xx／逾時 → **不退**（供應商可能已處理；風險由 `_quota_like` 標記）。
  - 退回時 `used_*` 減回、`status='failed'`（保留紀錄，不刪）。
- 非同步（`video_create`＋輪詢）：`debited` 在送件時；`video_poll` 終態 `failed` → 依上述規則退回。

**錯誤碼（不得假裝已生成）**：

| 情境 | HTTP | MCP `error.code` | body |
|---|---|---|---|
| 需使用者核准 | **428** | `approval_required` | `{"error": "...", "code": "approval_required", "request_id": "gr_…", "approve_url": "/projects/<pid>?approval=gr_…"}` |
| allowance／plan budget 不足且不可申請核准 | **429** | `quota_exceeded` | `{"error": "…", "code": "quota_exceeded", "kind": "...", "request_id": "gr_…"}` |
| 使用者已拒絕 | **403** | `approval_rejected` | `{"code": "approval_rejected", "request_id": …}` |
| 核准已過期／已用 | **409** | `conflict` | `{"code": "approval_expired"}` |
| 冪等鍵不同內容 | **409** | `conflict` | 沿用現有 |
| 出口層無 grant（程式錯誤） | **500** | `internal` | **不得回 2xx，不寫 shot／canvas 任何欄位** |

**絕不假裝已生成**：在任何 `approval_required`／`quota_exceeded` 時：
- 不建立 job 檔、不寫 shot／canvas 節點、不寫 `status=queued`／`image_ready`；
- `generation_requests` 只到 `pending_approval`／`rejected`；
- 回應 body 不包含 `url`、`image_url`、`job_id`、`task_id`。

---

## 5. API／MCP／CLI 介面變更

### 5.1 生成路由（REST）

| 路由 | 變更 | 向下相容 |
|---|---|---|
| `POST /api/projects/<pid>/characters`（#3） | 新增 `Idempotency-Key` 選填；不足額度回 428／429 | 既有呼叫在額度充足時行為不變 |
| `POST .../characters/<cid>/regenerate`（#4） | 同上 | |
| `POST .../shots/<sid>/image`（#5） | 同上 | |
| `POST .../shots/<sid>/video`（#6） | 同上；job JSON 新增 `generation_request_id` | |
| `GET /api/jobs/<jid>`（#7） | `video_poll` 標 `'free'`，不需額度；但 **viewer 不得觸發輪詢**：改為 `_user_can_write` 通過才輪詢（viewer 只讀 job 現況） | 既有成員不受影響 |
| `POST .../tts`（#11） | 新增 `Idempotency-Key` | |
| `POST .../voices/preview`（#12） | 需 `generate:audio`／額度（preview 也打 TTS） | |
| `POST .../canvas/<nid>/audio-plan`（#21） | text 額度 | |
| `POST .../script/expand`（#22）、`POST .../script`（#23） | text 額度 | |
| `POST .../canvas/run`（#13–#17） | 依節點 kind 取額度；compose 節點不耗額度 | |
| `POST .../director/<conv>/chat`（#18） | text 額度 | |
| `POST .../workbench/<sid>/shots/<i>/image`（#19）、`.../workbench/<sid>/chat`（#20） | text／image 額度 | |
| `POST /api/config/test`（#24）、`POST /api/providers`（#25） | admin 仍需額度（`generation_allowances` 或 `system:admin` 專用 allowance）；否則 428／429 | admin 流程需先設定 allowance；這是行為變更 |

### 5.2 新增 REST 介面

| 方法 | 路由 | 政策 | 說明 |
|---|---|---|---|
| `GET` | `/api/settings/allowances` | `self`＋admin | 列出自己的 token allowance |
| `POST` | `/api/settings/allowances` | `system:admin` 或 workspace owner | 頒發 allowance（`token_id`、`workspace_id`、`kind`、上限、`expires_at`） |
| `DELETE` | `/api/settings/allowances/<id>` | 頒發者或 admin | 撤銷 |
| `GET` | `/api/projects/<pid>/generation-requests` | `project:read` | 列出本專案生成請求（含狀態） |
| `POST` | `/api/projects/<pid>/generation-requests/<gr_id>/approve` | `project:write`（**僅 Cookie**；Bearer → 403） | 建立 `approval_grants`；僅一次性 |
| `POST` | `/api/projects/<pid>/generation-requests/<gr_id>/reject` | `project:write` | 拒絕 |
| `POST` | `/api/director/projects/<dp>/plans/<rev>/budget/approve` | `director:write`（**僅 Cookie**） | 核准 plan budget（`approved_via='ui'`，Agent 不可） |

所有新路由必須在 `ws.requires(...)` 宣告政策（`verify_route_declarations` 啟動即擋未宣告）；
`KNOWN_POLICIES` 需加入新政策名稱（例如 `self`／`system:admin`／`project:write`／`director:write` 已存在，直接用即可）。

### 5.3 Remote MCP

- **現階段不加生成工具**（`MCP_TOOL_CONTRACT.md` §2 的 `canvas_execute`／`video_generate`／`audio_generate` 仍屬 DESIGN_ONLY）。
  既有 17 支工具不受影響。
- 為未來鋪路：新增 `idempotency_key` 參數時，`_with_idem`（`reach_mcp/tools.py:95`）已可重用；額度以
  `generation_allowances` 的 `token_id` 判斷。
- **錯誤碼**：沿用 `_error_result`，新碼 `approval_required`（428）／`quota_exceeded`（429）／`approval_rejected`（403）。
- **Token 本身沒有生成額度**（`MCP_TOOL_CONTRACT.md` §7）：新工具在 `require_scope('generate:*')` 後，
  再走 `authorize_generation`；`generate:*` scope 必須在新增路由時一併宣告 `token_scopes`。

### 5.4 `reach_mcp.py`（stdio legacy）

- `tool_generate_image`／`tool_generate_video`／`tool_get_task` 在出口層被擋（無 grant → `approval_required`）；
  但為避免「合法的單機開發流程」被誤擋，建議：
  - `APP_ENV=development` 且 `PREAUTH_BYPASS=1` → 放行並計入「本機 allowance」（未確認是否存在）。
  - 其他情況一律拒絕（`approval_required`），讓 legacy stdio 無法成為繞過入口。
- **建議在 M4 後直接移除 stdio 直連模式**（`MIGRATION_PLAN.md` D5 已列 M2 後移除）；本 Phase 只加閘門。

### 5.5 CLI（`reach_cli/`）

- 目前沒有生成指令；新增 `reach allowance list|grant|revoke`、`reach approval list|approve|reject`。
- `approve`／`reject` 必須是 Cookie 登入（`Client.post("/api/auth/login")` 已支援），**不接受 PAT**。

### 5.6 向下相容策略

1. `GEN_PREAUTH_MODE=shadow` 提供觀察期：行為不變、只記錄。
2. 既有專案在 `enforce` 下若無 allowance，會開始收到 428：**UI 需提供「核准一次」按鈕**，否則使用者體驗倒退。
   建議先以 `shadow` 觀察一個 sprint，再 `enforce`。
3. 既有測試：`tests/test_authz_matrix.py` 等會對生成路由做成功分支，`enforce` 下需在測試 setup 建 allowance
   （或 `PREAUTH_BYPASS=1`），否則全數 428；本 Phase **不改測試**，實作時統一處理。

---

## 6. 測試計畫

### 6.1 測試隔離（硬性）

- `REACH_DATA_DIR` 暫存目錄、`DATABASE_URL` 指向**隔離 PG**（沿用 `tests/test_authz_matrix.py` 的 `TEST_URL`）、
  獨立 port（不用 35350）、`REACH_MOCK_CHAT` 僅在 `APP_ENV=test`。
- 最後一道：`NetGuard`（`tests/test_skl04e_network_guard.py`）阻擋所有外部連線；至少一輪以 seatbelt 執行器跑 mock 測試。

### 6.2 Mock 計數器設施（新增 `tests/m4_preauth_mock.py`）

```python
# 偽代碼
PROVIDER_FUNCS = ("chat", "image", "tts", "video_create", "video_poll",
                  "local_wan_generate", "download", "probe")
class Counter:
    def __init__(self): self.calls = []
    def wrap(self, fn):
        def _f(*a, **k): self.calls.append((fn.__name__, a, k)); return _fake(fn, a, k)
        return _f
def install(appmod):  # patch.object(reach_video.providers, name, counter.wrap(orig))
```

- **同一 module 物件**：`app.py`、`reach_mcp.py`、`director.py` 都透過 `reach_video.providers` 呼叫，
  `mock.patch.object(reach_video.providers, ...)` 一次即可覆蓋全部入口。
- `comfyui`：另 patch `reach_video.comfyui._req` 計數。

### 6.3 負向測試（每一個呼叫點一條，計數器必須＝0）

| 測試 | 呼叫點 | 斷言 |
|---|---|---|
| `test_character_add_no_allowance` | #3 | `POST /api/projects/<pid>/characters` → 428；`counter.calls == []` |
| `test_character_regenerate_no_allowance` | #4 | 同上 |
| `test_shot_image_no_allowance` | #5 | 428；計數＝0；shot 無 `image` |
| `test_shot_video_no_allowance` | #6 | 428；計數＝0；無 job 檔 |
| `test_shot_video_local_worker_no_allowance` | #6→#8 | 未授權時連 job 都不建立 → worker 不會啟動；計數＝0；`local_wan_generate` 0 次 |
| `test_local_wan_worker_llm_no_allowance` | #9 | 若 worker 直接呼叫（模擬），`chat` 計數＝0 |
| `test_job_poll_no_grant` | #7 | 人工建立 job 但無 grant → `video_poll` 計數＝0 |
| `test_tts_no_allowance` | #11 | 428；計數＝0 |
| `test_voice_preview_no_allowance` | #12 | 428；`)tts` 0 次 |
| `test_compose_tts_no_allowance` | #13 | canvas compose 有台詞但無 audio 額度 → 428／明確錯誤；`tts` 0 次；**不得產生半成品 mp4** |
| `test_canvas_text_no_allowance` | #14 | 428；`chat` 0 次 |
| `test_canvas_image_no_allowance` | #15 | 428；`image` 0 次 |
| `test_canvas_audio_no_allowance` | #16 | 428；`tts` 0 次 |
| `test_canvas_video_no_allowance` | #17 | 428；`video_create` 0 次；無 job |
| `test_director_chat_no_allowance` | #18 | 428；`chat` 0 次 |
| `test_wb_shot_image_no_allowance` | #19 | 428；`image` 0 次 |
| `test_wb_chat_no_allowance` | #20 | 428；`chat` 0 次 |
| `test_audio_plan_no_allowance` | #21 | 428；`chat` 0 次 |
| `test_script_expand_no_allowance` | #22 | 428；`chat` 0 次 |
| `test_script_no_allowance` | #23 | 428；`chat` 0 次 |
| `test_config_test_no_allowance` | #24 | admin 但無 allowance → 428；`probe` 0 次 |
| `test_provider_add_no_allowance` | #25 | 428；`probe` 0 次 |
| `test_stdio_generate_image_no_grant` | #26 | 呼叫 `_handle({"method":"tools/call","params":{"name":"generate_image",...}})` → error；`image` 0 次 |
| `test_stdio_generate_video_no_grant` | #27 | 同上；`video_create` 0 次 |
| `test_stdio_get_task_no_grant` | #28 | 同上；`video_poll` 0 次 |
| `test_director_turn_worker_no_allowance` | #29 | 無額度 → turn `status='failed'`、`error_code='approval_required'`；`chat` 0 次；**不得建 `running` 後卡住** |
| `test_comfy_direct_no_grant` | comfyui 直呼 | `ComfyError`；`_req` 0 次 |

**通用斷言模板**：`assertEqual(counter.calls, [])`；`assertNotIn("url", body)`；`assertNotIn("job_id", body)`；
`assertFalse((DATA/"jobs"/...).exists())`；以 `NetGuard` 斷言 `blocked == attempted`（無外部連線）。

### 6.4 正向測試

| 測試 | 內容 |
|---|---|
| `test_allowance_consume_once` | 有 allowance（`limit_jobs=1`）→ 第一次 200、`used_jobs=1`、`status='succeeded'`；計數＝1 |
| `test_allowance_exhausted` | 第二次 → 429 `quota_exceeded`；計數仍＝1 |
| `test_plan_budget_video` | plan budget 核准 → 影片送件扣 `cost_micro`；計數＝1 |
| `test_gpu_seconds_debit` | 地端影片 → `used_gpu_seconds` 增加 |
| `test_compose_no_debit` | compose 節點（無 TTS）→ 不寫 allowance |
| `test_preauth_shadow_mode` | `GEN_PREAUTH_MODE=shadow` → 200，回應標 `X-Preauth-Would`，且 `generation_requests` 有紀錄 |

### 6.5 冪等測試

| 測試 | 內容 |
|---|---|
| `test_idem_image_same_key_same_body` | 同 `Idempotency-Key`＋同 body → 回同一 `generation_request_id`／同一檔；`image` 計數＝1 |
| `test_idem_image_same_key_diff_body` | 同鍵不同 body → 409；計數＝1 |
| `test_idem_concurrent` | 兩執行緒同鍵 → 只有一個搶佔成功；計數＝1 |
| `test_idem_video_poll_not_double_debit` | 多次輪詢不重複扣抵 |

### 6.6 重複核准／濫用測試

| 測試 | 內容 |
|---|---|
| `test_approve_twice` | 同一 `gr_id` 核准兩次 → 第二次 409／`approval_expired`；只建立一個 grant |
| `test_approve_used_then_replay` | 已用 grant 重放 → 409；Provider 計數不變 |
| `test_approve_payload_mismatch` | 核准後請求 body 改變（`payload_sha256` 不符）→ 409 |
| `test_agent_cannot_approve` | Bearer（PAT/OAuth）呼叫 approve → 403（`approved_via='ui'` 限制） |
| `test_approve_expired` | 過期 grant → 409 |
| `test_viewer_cannot_poll_trigger` | viewer 打 `GET /api/jobs/<jid>` → 不觸發 `video_poll` |
| `test_reject_then_generate` | 拒絕後未建立新請求即再次生成 → 428 新 `gr_id`；計數＝0 |

### 6.7 啟動檢查測試

- `test_provider_gate_declarations`：反射 `providers` 出口，缺 `preauth_gate` → `RuntimeError`。
- `test_comfy_gate_set`：`comfyui._PREAUTH_REQUIRED` 為真。
- `test_new_route_has_policy`：沿用 `verify_route_declarations` 已覆蓋。

---

## 7. 不在本輪範圍

- **AssetVersion 選定／比較**（M4-2 另做）。
- **追溯鏈**（shot_id → job_id → prompt_hash；M4-3 另做；本規格只保留 `generation_requests` 的欄位鉤子）。
- **ComfyUI 實機驗證**（192.168.0.240／flux2-dev 需社長同意；本輪不連、不記 PASS）。
- 新 `capabilities.pricing`／GPU 秒估計的資料來源（§8 Q1）。
- M6 Job Scheduler、M5 Canvas Builder、Timeline／NLE。

---

## 8. 風險與未確認事項

| # | 項目 | 風險 | 狀態 |
|---|---|---|---|
| R1 | `reach_mcp.py` stdio 直連在 `APP_ENV=development` 或 `MCP_STDIO_DIRECT=1` 下仍可啟動 | 出口層閘門可擋，但若 `PREAUTH_BYPASS=1` 則可繞過 | **未確認**：建議本 Phase 一併讓 legacy stdio **一律拒絕生成**，Bypass 只限測試 |
| R2 | 出口層 contextvar 在 threadpool／uvicorn 多執行緒下可能跨請求洩漏 | 誤用他人額度或放行無票請求 | **未確認**：需以 `contextvars.copy_context()` 顯式傳入 worker，並在請求結束 `reset`；需跑並發測試 |
| R3 | `video_poll` 每次輪詢都打 Provider（#7）；目前 GET 觸發且有 viewer 可觸發 | 成本與限流 | 已定位；本規格建議 viewer 不得觸發 |
| R4 | 價格／GPU 秒估計來源不存在 | `estimate` 可能低估／高估，導致誤擋或超支 | **未確認**（Q1） |
| R5 | `compose` 內嵌 TTS（#13）可能「先產生半成品再失敗」 | 使用者看到半成品 | 需先取額度再開始 ffmpeg；`_compose_run` 需在開頭 `authorize_generation('compose')` |
| R6 | 既有測試（`test_authz_matrix` 等）在 `enforce` 下會 428 | 回歸紅 | 已列 §5.6；實作時統一加 allowance fixture |
| R7 | OAuth access token 是否需獨立 allowance | 目前 `access_tokens.kind` 只有 `pat`（`004_tokens.sql`） | **未確認**：M2c OAuth 的 token 存哪張表（`006_oauth.sql`／`007_oauth_grants.sql`），若無 `access_tokens` 列，`generation_allowances.token_id` 不適用 |
| R8 | 多程序並發扣抵（`serve_asgi` ＋ `python app.py`） | 重複扣抵 | PG `SELECT ... FOR UPDATE` 可解；需並發測試（§6.5） |
| R9 | `_user_can_write` 在 worker 執行緒內：`g` 缺失 → 404 | worker 若自行呼叫 `authorize` 會全部 404 | 已定位；worker 一律由 job 帶 `generation_request_id`，不重新授權 |
| R10 | `probe` 也會打 `image`（`volcano-plan`） | admin 測試連線耗費 | 已列 #24 |

### OPEN_QUESTIONS（需社長裁示）

1. **Q1**：`estimate` 的價格與 GPU 秒估計來源——先在 Registry `capabilities` 加 `pricing`／`gpu_seconds` 靜態值，
   還是只按 Job 數計價（不估費用）？
2. **Q2**：`generate:image`／`generate:video`／`generate:audio` scope 是否在 M4 Phase 1 一併綁到既有生成路由
   （即 PAT 也需 scope 才能生成），或等 Remote MCP 生成工具上線再做？
3. **Q3**：`approval_required` 的 UI 體驗——先做「單次核准」，還是必須先做 `plan_budgets`（批次預算）？
4. **Q4**：feature flag 預設值——`shadow` 觀察多久再 `enforce`？是否允許 `PREAUTH_BYPASS=1`（僅 development）？
5. **Q5**：`reach_mcp.py` 是否在本 Phase 直接移除生成工具（而非只加閘門）？
6. **Q6**：`voices.clone`（MiniMax 音色克隆）是否納入額度？
