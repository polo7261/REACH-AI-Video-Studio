# AI Video Production Platform — 現況架構與新版 Production Pipeline（Phase M0）

- 狀態：**M0 草案，待獨立審查**（審查通過前不得開始 M1）
- 日期：2026-12-01
- 範圍：唯讀調查 `/Users/sky/REACH-AI-Video-Studio`（branch `main`，HEAD `24004a4`）
- 原則：本文件只描述現況與目標設計；未修改任何業務程式碼、正式資料、ComfyUI 或 Provider 設定。

> 本文件涵蓋 M0 交付 1（現況架構圖）、2（耦合分析）、3（新版 Production Pipeline）。
> 其餘交付見同目錄各文件，索引見 [`README.md`](README.md)。

---

## 0. 先校正的事實：實際技術堆疊 ≠ 專案說明

專案說明寫的是 Next.js / FastAPI / Redis + Celery。**實際程式碼不是**：

| 層 | 專案說明 | 實際（已驗證） | 證據 |
|---|---|---|---|
| Web 框架 | FastAPI | **Flask 3 + waitress** | `requirements.txt`、`app.py`（4013 行單檔） |
| 前端 | Next.js / React / TS | **Jinja2 模板 + 原生 JS**（無建置步驟） | `templates/*.html`、`static/*.js` |
| 業務資料 | PostgreSQL | **JSON 檔**：`data/projects/<pid>.json`、`data/jobs/<jid>.json` | `reach_video/store.py`、`reach_video/config.py` |
| IAM 資料 | PostgreSQL | **PostgreSQL**（users / sessions / workspaces / audit_logs） | `reach_video/iam/migrations/001–003` |
| 任務佇列 | Redis + Celery | **in-process `threading.Thread` + JSON job 檔** | `app.py` 影片任務、`store.save_job` |
| 媒體 | 本機 / NAS / S3 | **本機** `data/media/<pid>/` | `store.media_dir` |
| 影片合成 | FFmpeg / Remotion | **FFmpeg**（canvas `compose` 節點）；無 Remotion | `app.py::_compose_run` |
| MCP | 未提 | **已有 stdio MCP**（`reach_mcp.py`），**直連 store、繞過 IAM** | `reach_mcp.py` |

**M0 結論**：本計畫以**實際堆疊**為基準演進，不重寫成 FastAPI/Next.js。任何換框架的提議必須另開 ADR，不屬於本計畫範圍。

---

## 1. 現況架構圖（交付 1）

```mermaid
flowchart LR
  subgraph Browser["瀏覽器（Jinja2 + 原生 JS）"]
    H[home.js 首頁]
    ST[studio.js 專案]
    WB[workbench.js Skill 工作台]
    DR[director.js AI 導演]
    CV[canvas.js 無限畫布]
  end

  subgraph Ext["外部"]
    CLI[reach_cli（HTTP + Bearer*）]
    MCPS[reach_mcp.py（stdio MCP）]
  end

  subgraph Flask["app.py（Flask，單一程序）"]
    GATE[iam.http.gate<br/>Session Cookie / CSRF / default-deny]
    WS[workspace.requires + authorize<br/>S2 工作區 RBAC]
    R1[/api/projects/*/]
    R2[/api/projects/&lt;pid&gt;/director/*/]
    R3[/api/projects/&lt;pid&gt;/workbench/*/]
    R4[/api/projects/&lt;pid&gt;/canvas/*/]
    R5[/api/jobs/&lt;jid&gt;/]
    R6[/media/&lt;pid&gt;/&lt;name&gt;/]
  end

  subgraph Core["reach_video（函式庫）"]
    STORE[store.py<br/>JSON 原子寫 + threading 鎖]
    CFG[config.py<br/>PROVIDERS / routing / model_status]
    PROV[providers.py / comfyui.py / voices.py]
    PIPE[pipeline.py make_plan / timeline]
  end

  subgraph Data["資料"]
    PJ[(data/projects/*.json<br/>單一 plan 內含 shots/director/workbench/canvas)]
    JB[(data/jobs/*.json)]
    MD[(data/media/&lt;pid&gt;/)]
    PG[(PostgreSQL：IAM / workspaces / audit_logs)]
  end

  subgraph Gen["生成"]
    COMFY[ComfyUI 192.168.0.240:8188<br/>flux2-dev / flux2-turbo / wan22-i2v]
    CLOUD[雲端 API：aliyun / volcano / minimax / ...]
  end

  Browser --> GATE --> WS --> R1 & R2 & R3 & R4 & R5 & R6
  CLI -->|"Bearer（*伺服器端未驗證）"| GATE
  R1 & R2 & R3 & R4 & R5 --> STORE & PROV
  R6 --> MD
  MCPS -. "直接 import，繞過 gate/WS" .-> STORE & PROV & PIPE
  STORE --> PJ & JB & MD
  GATE & WS --> PG
  PROV --> COMFY & CLOUD
```

### 1.1 關鍵事實（全部經程式碼驗證）

1. **單一 plan 檔承載所有模組**：`data/projects/<pid>.json` 同時有 `shots`（Studio）、`director.conversations`（Director）、`workbench.sessions`（Workbench）、`canvas.nodes/edges`（Canvas）、`canvas_sources`（Workbench→Canvas 冪等紀錄）。模組只靠 `creation_source` 與 `store.project_creation_source()` 推斷「屬於誰」。
2. **授權**：`iam.http.gate()` 只認 **Session Cookie**；非 GET 需 Origin／`X-Requested-With`。`workspace.requires()` 宣告政策、handler 內 `_ws_reverify()` 驗工作區角色。**伺服器端沒有任何 Bearer/PAT 驗證**（全庫 grep 無；`docs/architecture/IAM_ARCHITECTURE.md` 也列為 Phase 3–4 未做）。
3. **CLI**：`reach_cli/client.py` 會送 `Authorization: Bearer`，但 Server 版 gate 不認 → 目前只能在 `APP_ENV=development` 且未設 DB 的匿名模式下運作。
4. **既有 MCP**：`reach_mcp.py` 是 stdio、手寫 JSON-RPC、`protocolVersion: 2025-03-26`，工具 `create_project / list_projects / get_project / generate_image / generate_video / get_task`。**直接 import `store`、`providers`**：無使用者身份、無工作區授權、`list_projects` 回傳全系統專案、生成不建 job、不記稽核。IAM 文件已列為已知缺口。
5. **併發控制**：`store.project_lock` 是 **process 內 `threading.RLock`**。多程序（例如另起一個 MCP HTTP server 程序）同時寫同一 JSON 檔 → 沒有互斥。這直接影響 MCP Server 的部署方式（見 `MCP_SERVER.md` §2）。
6. **Job**：`data/jobs/*.json` + `threading.Thread` 輪詢；有終態保護（`JOB_TERMINAL_STATES`、`save_job` 鎖內重讀）；**無額度/預算/核准機制**。
7. **Model Registry**：`config.PROVIDERS`（程式內常數）＋ `data/providers.json`（自訂）＋ `data/model_status.json`（實測狀態）＋ `data/routing.json`（各步驟預設）。模型只有 `kind` 與 `status`，**沒有能力描述**（首尾幀、參考圖、最長秒數、解析度）。
8. **Skill**：`skill/<分類>/<slug>/{meta.json, SKILL.md}`；`meta.json` 有 `version`、`skillKey`；**沒有內容雜湊**；Director/Workbench 以 slug 引用並把 SKILL.md 前 24,000 字塞進系統提示詞（`_skill_prompt`）。
9. **時間軸**：`pipeline.timeline()` 回傳浮點秒；`_compose_run` 強制 `fps=24`、浮點裁切。**沒有 Timeline 資料模型、沒有任何 NLE 匯出**。
10. **媒體授權**：`/media/<pid>/<name>` 以 pid 做 `project:read`；`_safe()` 只接受 10 位 hex pid。

---

## 2. Director / Workbench / Canvas 耦合分析（交付 2）

### 2.1 耦合矩陣

| # | 耦合點 | 位置 | 類型 | 對 V3 的影響 |
|---|---|---|---|---|
| C1 | 三個模組共用同一 plan JSON | `store.save_project` | 資料耦合（強） | Director 無法獨立授權、獨立版本；違反「不得自動混入其他模組專案清單」 |
| C2 | Director 解析器借用 Workbench 解析器 | `_director_parse` → `_wb_blocks/_wb_json/_wb_clean_shots` | 程式碼耦合 | **已造成 bug**：`direct` 模式要求 ` ```json `，`_wb_blocks` 只認 ` ```shots ` → 恆為 0 鏡；`original/adapt` 輸出一般 Markdown → script 恆空 |
| C3 | Director 交棒只能進 Workbench | `api_director_to_workbench` → `_wb_new_session/_wb_document` | 流程耦合（Phase F 設計） | V3 明確廢止「強制經 Workbench」 |
| C4 | Workbench→Canvas 的冪等紀錄掛在 plan | `canvas_sources`、`_ingested`、`_record_source` | 資料耦合 | **可重用**：其冪等鍵＝(document_id, revision, target_pid)＋content_hash |
| C5 | Canvas 節點身份欄位 | `shot_id/_source_shot_id/_source_rev/_diverged_fields` | 資料契約 | **可重用**：`_track_diverged` 已能偵測使用者手改欄位，是「不覆蓋使用者畫布」的基礎 |
| C6 | Shot 版本紀錄 | `_shot_version`（asset_version_id / generation_id / source_node_id / source_job_id） | 資料契約 | **可重用**：生成結果可追溯到 shot_id |
| C7 | 首頁/路由依 creation_source 推斷工作區 | `store._routing`、`static/project_route.js`、`home.js` | UI 耦合 | Director Project 改為獨立實體後，首頁需新增獨立「導演專案」分區，不再混在「自由創作」 |
| C8 | 設定（skill/models/gen_mode）在兩處各存一份 | `plan.director.settings` vs `workbench.sessions[*]` | 資料重複 | V3 以 `SkillReference`、`ModelPreference` 實體取代 |
| C9 | MCP 與 Web 兩條寫入路徑 | `reach_mcp.py` 直連 store | 架構違規 | 違反「MCP 不得繞過 Application Services」；必須退役或改接 |
| C10 | 業務邏輯全在路由函式 | `app.py` 4013 行 | 結構耦合 | MCP、CLI、Web 無共用的 Application Service 可呼叫 → M1 必須先抽出 service 層 |

### 2.2 可以保留重用的資產（不重建）

- IAM：Session、RBAC、S2 工作區（`workspace.authorize`）、`audit_logs`（含 `state` 欄）、D16a 路由宣告檢查。
- Store 原子寫、鎖內重讀、`rev` 遞增、`ProjectMissingError` 防重建。
- Job 終態協定（`save_job`、`_job_terminal_guard`）。
- Canvas 冪等與分歧偵測（C4、C5）、AssetVersion（C6）。
- Model routing／`valid_choice`／`resolve`。
- ComfyUI presets（flux2 / wan22）與 comfy-multi 多端點。
- CLI profile 與 Bearer 客戶端（只缺伺服器端驗證）。

### 2.3 必須處理的風險

| 風險 | 等級 | 處理 Phase |
|---|---|---|
| `reach_mcp.py` 繞過授權、可列出全系統專案、可直接耗用雲端額度 | **P0（安全）** | M2 前先停用或限縮為 dev-only；M2 以 Remote MCP 取代 |
| 多程序寫 JSON 無鎖 | P0（資料完整性） | M1：store 加檔案鎖（`fcntl.flock`）或規定單一寫入程序 |
| 無 Bearer/PAT/OAuth | P0（MCP 前置） | M2 |
| Director 解析 bug（C2） | P1 | M1 前可先以 hotfix 處理；V3 改用結構化實體，不再靠 regex 解析 |
| 無生成額度與核准 | P1 | M4／M6 |
| 浮點時間 | P1 | M7 |

---

## 3. 新版 Production Pipeline（交付 3）

### 3.1 模組定位（取代 Phase F）

| 模組 | 定位 | 產出的正式物件 |
|---|---|---|
| **AI Director** | 獨立的前期製作中心 | DirectorProject、Source、Script、Storyboard/Shot、Character、Scene、VisualBible、ProductionPlan |
| Skill Workbench | 既有的結構化專業創作模式（**不變、不再是 Director 的必經站**） | Workbench session（維持現狀） |
| Infinite Canvas | 視覺化生成與製作執行中心 | Canvas Graph、節點輸出、AssetVersion |
| Timeline | 剪輯中心（新） | Canonical Timeline |
| NLE Bridge | 交付中心（新） | Export Package（XMEML / FCPXML / OTIO + 媒體） |
| MCP / CLI | 外部 Agent 入口 | 不持有資料；全部呼叫 Application Services |

### 3.2 端到端流程

```mermaid
flowchart TD
  A[外部 Agent：Claude Code / Codex / OMP<br/>讀會議紀錄、Markdown、技術文件] -->|整理、撰寫| B[Production Package<br/>manifest + sources + script + shots + characters + ...]
  B -->|MCP director_import_package<br/>Idempotency-Key| C{Import Preview<br/>Schema / Size / Checksum / 路徑 / 授權}
  C -->|使用者或預授權確認| D[DirectorProject（獨立空間）]
  D --> E[AI Director Workspace<br/>編輯劇本、旁白、分鏡、角色、場景、Visual Bible、Skill、模型]
  E --> F[角色參考圖 / 分鏡圖<br/>Job Service（需額度與核准）]
  F --> G[ProductionPlan 核准<br/>凍結 revision + 預估成本]
  G -->|CanvasBinding<br/>冪等 build| H[Canvas Production Graph]
  H --> I[影片 / 音樂 / 配音 / 音效 / 字幕<br/>Job Service]
  I --> J[Canonical Timeline<br/>依實際媒體長度、有理數時間]
  J --> K[NLE Export Adapter]
  K --> K1[Premiere：XMEML]
  K --> K2[Resolve：OTIO / XMEML]
  K --> K3[Final Cut Pro：FCPXML]
  K --> K4[Media Package + Relink Manifest + Compatibility Report]
  E -. 劇本/分鏡修改 .-> X[Diff Preview<br/>標記受影響節點與過期成果] -.-> H
```

### 3.3 每一關的「關卡」與責任

| 關卡 | 誰可以通過 | 寫入什麼 | 可回溯 |
|---|---|---|---|
| Import Preview → Commit | 使用者；或 Agent 在 `director:import` scope 內 | Source（原文、hash）、AI 產物（標 `origin=agent`） | `ToolCall` + `audit_logs` |
| 生成圖片 | 使用者；或 Agent 在預授權額度內 | Job、AssetVersion | job_id → shot_id → revision |
| ProductionPlan 核准 | **僅使用者**（Agent 不可自我核准） | 凍結 `plan_revision`、成本上限 | approval 稽核 |
| Canvas Build | 使用者；或 Agent 對**已核准**計畫 | CanvasBinding、節點（帶 director_project_id/shot_id/revision） | binding 紀錄 |
| 影音生成 | 依 ProductionPlan 預算 | Job、AssetVersion | 同上 |
| Timeline Build | 使用者／Agent | Timeline revision | 引用 asset_version_id |
| Export | 使用者／Agent | ExportRecord + 套件檔 | 套件 checksum |

### 3.4 事實與 AI 創作分離（企業會議情境）

Production Package 的每個文字物件都帶 `provenance`：

- `fact`：可逐字對應到 `source_id` 的段落範圍（`source_refs[].span`）。
- `derived`：AI 根據來源整理（摘要、改寫），必須保留 `source_refs`。
- `creative`：AI 創作（旁白修辭、鏡頭設計），**不得標成 fact**。

匯入時 Server 只驗證格式與引用是否存在，**不替 Agent 把 derived/creative 升級成 fact**；UI 以不同色標顯示。詳見 `PRODUCTION_PACKAGE.md` §4。
