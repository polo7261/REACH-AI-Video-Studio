# CONTEXT.md — REACH AI Video Studio

> 專案知識入口。詳細規格一律以相對路徑引用原文件，本檔不複製其內容。
> 狀態標記：**IMPLEMENTED**（已合併進 main）／**IN_PROGRESS**／**DESIGN_ONLY**（僅設計文件）／**DEFERRED**。
> 最後更新：2026-12-06（依 git main `59a9d6f` 實際合併結果記錄）。

## 1. 專案定位與產品目標

本機 AI 影片工作室：把「一句話」變成可追蹤的影片專案——**分鏡 → 關鍵影格 → 影片片段 → 配音 → 後製**。
單機版（`app.py`，127.0.0.1:35350）已可運作；現正沿 [docs/architecture/IMPLEMENTATION_ROADMAP.md](docs/architecture/IMPLEMENTATION_ROADMAP.md)
走向多使用者平台：IAM、Remote MCP、AI Director V3、Production Package、Canvas Graph、Timeline、NLE Export。
獨立於 `REACH-AI-Image`（35320）：不共用 DB、埠或檔案。模型走雲端 API（阿里雲 MaaS、MiniMax、火山方舟）＋地端 LTXV/ComfyUI，金鑰只存本機 `.env`。

## 2. 系統架構與技術棧

- **後端**：Python 3.11+ / Flask（`app.py`），正式服務以 waitress（`python app.py`）或單一 ASGI 程序（`serve_asgi.py`：uvicorn + Starlette `/mcp` + a2wsgi 包 Flask，方案 A 拓撲）。
- **服務層**：`reach_video/services/`（M1 抽出，Web 路由與 MCP 工具共用）；`reach_video/store.py` JSON 原子寫入＋`fcntl.flock`；稽核與額度類資料存 PostgreSQL（`reach_video/iam/db.py`＋migrations）。
- **前端**：Flask templates + `static/`（Design System 變數、Light/Dark、繁中/簡中/英文 i18n、Desktop/Mobile）。
- **測試**：pytest（`tests/test_*.py`）＋ Playwright e2e（`tests/e2e_*.spec.js`、`playwright.config.js`）。
- 架構總覽：[docs/04-architecture.md](docs/04-architecture.md)（單機版）；平台化契約見 [docs/architecture/](docs/architecture/)。

## 3. 核心目錄及模組責任

| 路徑 | 責任 |
| --- | --- |
| `app.py` | Flask 路由與 gate 接線（IAM、CSRF、授權） |
| `reach_video/config.py` | `.env` 載入、Provider/模型註冊表、金鑰遮罩 |
| `reach_video/providers.py` | 三家雲端真實呼叫（chat/image/tts/video task/poll） |
| `reach_video/pipeline.py` | 一句話 → 四鏡模板、運鏡目錄、Prompt 編譯（純函式） |
| `reach_video/store.py` | JSON 專案/任務儲存（原子寫入、檔案鎖、ID 白名單） |
| `reach_video/iam/` | 本地帳密 IAM、session/PAT token、OAuth 2.1 AS（M2c） |
| `reach_video/services/` | Application Services：director、package、authz、skill_access、storyboard_import 等 |
| `reach_mcp/` | Remote MCP 工具層（`tools.py` 17 支 P0 工具，全部經 services；`audit.py` ToolCall 紀錄） |
| `reach_mcp.py`（根目錄） | 舊 stdio 直連 server；多使用者模式預設拒絕啟動（`MCP_STDIO_DIRECT=1` 過渡） |
| `serve_asgi.py` | M2 方案 A 執行環境：`/mcp` Streamable HTTP＋RFC 9728＋WSGI 包裝 |
| `reach_cli/` | `reach` CLI（專案讀寫、模型/Job 查詢、token 管理） |
| `schemas/` | `director-turn/`、`production-package/` JSON Schema |
| `data/` | 運行資料（`projects/`、`director/`、`jobs/`、`media/`、`providers.json`）；不入版控 |
| `skill/`、`skills/` | 見 §7；`tools/` 為 SKL 治理腳本；`docs/` 見 §10 |

## 4. AI Director 定位

**AI Director V3** 是獨立的前期製作中心（取代 Phase F「Director 只產草稿→交棒 Workbench」，見 [ADR-0001](docs/architecture/ADR-0001-director-v3-supersedes-phase-f.md)）：
正式物件（劇本、分鏡、角色、場景、Visual Bible、ProductionPlan）直接在 Director 內編輯與版本化，
資料存 `data/director/`（`dp_` id、revision/409），外部 Agent 經 Remote MCP/CLI 匯入。
結構化對話 turn（`schemas/director-turn/`）＋ proposal 審閱/apply/discard；`DIRECTOR_V3` feature flag 控制（[flags.py](reach_video/services/flags.py)）。
Wireframe：[AI_DIRECTOR_V3.md](docs/architecture/AI_DIRECTOR_V3.md)；資料模型：[DIRECTOR_PROJECT_ISOLATION.md](docs/architecture/DIRECTOR_PROJECT_ISOLATION.md)。

## 5. Workbench 與 Canvas 的責任邊界

- **Skill Workbench**：Skill 導向的結構化創作模式，產生正式文件（劇本/分鏡）。與 Director **平行**，不強制互轉（ADR-0001 決策 2）。
- **Canvas**：視覺化生成與組裝畫布（節點 graph：text/image/video/audio/compose；Job 執行、素材版本 AssetVersion）。來源文件經 `canvas_sources` 冪等 adopt，含分歧偵測（`_track_diverged`→只同步未分歧欄位）。
- **Director → Canvas**：以 CanvasBinding 顯式關聯，重用同一套冪等與分歧偵測機制——此為 **M5，DESIGN_ONLY**（[DIRECTOR_TO_CANVAS.md](docs/architecture/DIRECTOR_TO_CANVAS.md)）；現階段 Director 未寫入 Canvas。

## 6. MCP / CLI 外部 Agent 整合

- **Remote MCP（IMPLEMENTED，M2/M2c）**：`serve_asgi.py` 掛官方 MCP Python SDK（Streamable HTTP，stateless）；`McpAuthMiddleware`（Origin 白名單＋Bearer→scope `reach:mcp`）；OAuth 2.1 AS（PKCE、resource indicator）＋ RFC 9728 metadata；PAT 發放/撤銷。契約：[MCP_TOOL_CONTRACT.md](docs/architecture/MCP_TOOL_CONTRACT.md)。
- **stdio 直連（過渡）**：`reach_mcp.py` 僅限單機無 DB 模式；多使用者模式需 `MCP_STDIO_DIRECT=1`（M1-8），M2 後由 stdio→Remote 代理取代（待做）。
- **CLI**：`reach`（`reach_cli/`）走 REST＋Bearer；外部 Agent 一律走 CLI 或 MCP，不自行捏造 HTTP。
- IAM 與 S2 工作區授權約束所有入口（[docs/design/s2-workspace-ownership.md](docs/design/s2-workspace-ownership.md)）。

## 7. Skill Library 與開發輔助 Skills 的區別

- **`skill/`**：產品資料——257 個內容創作 Skill（14 分類；電商帶貨、廣告TVC、劇本喜劇…），供 AI 導演選用；索引見 [SKILLS-INDEX.md](SKILLS-INDEX.md)。存取控制（admin-only 未授權內容）見 `reach_video/services/skill_access.py`。
- **`skills/`**：開發輔助——`reach-video`（教 Agent CLI 用法）、`compute-pool`。修改需走 SKL 治理流程。
- 兩者性質不同：前者是使用者創作素材，後者是本 repo 的 agent 工作說明；**不得互相混寫**。

## 8. 各工作線狀態（依 git main 實際合併結果）

| 工作線 | 狀態 | 說明 |
| --- | --- | --- |
| 單機版 v0.2（分鏡/出圖/影片/TTS） | **IMPLEMENTED** | [docs/00–07](docs/00-overview.md)；火山 Seedream 已實測；Seedance 程式就緒、模型待開通 |
| IAM 本地帳密＋gate | **IMPLEMENTED** | [THREAT_MODEL.md](docs/security/THREAT_MODEL.md)（Phase 1） |
| M1 Director 隔離＋Package | **IMPLEMENTED** | `data/director/`、services/、flock、MCP stdio guard、Idempotency |
| M2 Remote MCP＋IAM＋CLI | **IMPLEMENTED** | Bearer、OAuth 2.1（M2c r5 已合併）、17 支工具 |
| M3 AI Director V3 | **IMPLEMENTED**（r2 已合併；UI hotfix 已合併） | r2 追蹤清單遺留項（跨檔 `$ref`、兌換頁等）**IN_PROGRESS** 待確認 |
| M4-1 Model Registry capabilities | **IMPLEMENTED**（PR #21 已合併） | M4 其餘（AssetVersion 選定、額度預授權）未確認，視為未完成 |
| SKL-01（chaoge 分鏡匯入 Director） | **IMPLEMENTED** | S3→M3 proposal 轉換器（PR #17 前） |
| START-01 首頁「開始創作」 | **IN_PROGRESS**（分支 `feat/start-create-bgjob`，P0–P2 已實作待審查） | 依 [docs/specs/START-01-brief.md](docs/specs/START-01-brief.md)：P0 建立 0 LLM 呼叫＋Idempotency-Key 冪等＋進度彈窗（已）；P1 背景 script job（`kind: "script"`、`POST /api/projects/<pid>/script/jobs`、重啟重排）＋首頁/studio 進行中狀態（已）；P2 專案 lifecycle（`/api/projects` 附 `lifecycle` 欄位＋首頁 chip 與 5s 更新）（已）；待 claude bridge 獨立審查＋社長核准 |
| SKL-02（Skill 存取控制） | **IMPLEMENTED** | admin-only 限制內容檢視 |
| SKL-04A–04E（Skill 正規化＋品牌適配） | **IMPLEMENTED** | r7 security closure 已 merge（`e23b795`）並結案 **CLOSED**（`59a9d6f`） |
| M5 Director→Canvas Builder | **DESIGN_ONLY** | [DIRECTOR_TO_CANVAS.md](docs/architecture/DIRECTOR_TO_CANVAS.md)、[CANVAS] |
| M6 Job Scheduler／M7 Timeline＋NLE／M8 Desktop Bridge | **DESIGN_ONLY** | [IMPLEMENTATION_ROADMAP.md](docs/architecture/IMPLEMENTATION_ROADMAP.md)；M8 只做研究報告 |
| Production Package／Canonical Timeline／NLE Export | **DESIGN_ONLY** | M0 草案，部分未經獨立審查鎖定 |
| SKL-05 Skill Trigger 評測 | **DEFERRED** | [SKL05_TRIGGER_EVAL_SPEC.md](docs/audit/SKL05_TRIGGER_EVAL_SPEC.md)（`NOT_IMPLEMENTED`） |
| 自動 Skill Router | **DEFERRED** | ARCH-SKL-001：現為使用者明確指定 slug |

## 9. 開發、測試及安全契約

- **測試隔離**（硬性）：一律 `REACH_DATA_DIR` 暫存目錄＋獨立 port＋Mock Provider；**不得**指向 35350、正式 `data/`、正式 PostgreSQL 或未授權 GPU。真實 GPU/NLE 未實測者標「未驗證」，不得記 PASS。
- **安全**：寫入需 `X-Requested-With: fetch`（CSRF）；ID 白名單正則；媒體檔名擋 `..`；金鑰僅 `.env`、API 回遮蔽值；MCP 鎖序 users→FK 表（M2c 靜態掃描守門）；未授權生成不得呼叫 Provider。
- **治理**：每 Phase 獨立分支、獨立測試、獨立審查、獨立提交；Haiku 唯讀探索 → Sonnet 規格 → 實作 → Codex 第二意見 → Opus Advisor 鎖定。審查證據歸檔 `docs/audit/`（含 `evidence/`）。
- **禁止**：不假裝已生成（失敗回原始錯誤碼）；Skill/Provider/業務邏輯為 SKL-04E 禁區，變更需走守衛測試。

## 10. 重要文件索引

| 主題 | 文件 |
| --- | --- |
| 單機版總覽/流程/架構/路線圖 | [docs/00-overview.md](docs/00-overview.md)、[01](docs/01-production-flow.md)、[04](docs/04-architecture.md)、[05](docs/05-roadmap.md) |
| 平台化 M0 契約索引 | [docs/architecture/README.md](docs/architecture/README.md)（12 項交付總表） |
| Director V3 | [AI_DIRECTOR_V3.md](docs/architecture/AI_DIRECTOR_V3.md)、[DIRECTOR_PROJECT_ISOLATION.md](docs/architecture/DIRECTOR_PROJECT_ISOLATION.md)、[CHARACTER_VISUAL_BIBLE.md](docs/architecture/CHARACTER_VISUAL_BIBLE.md) |
| Director↔Canvas | [DIRECTOR_TO_CANVAS.md](docs/architecture/DIRECTOR_TO_CANVAS.md)、[CANONICAL_TIMELINE.md](docs/architecture/CANONICAL_TIMELINE.md) |
| MCP | [MCP_SERVER.md](docs/architecture/MCP_SERVER.md)、[MCP_TOOL_CONTRACT.md](docs/architecture/MCP_TOOL_CONTRACT.md) |
| Package/NLE/遷移 | [PRODUCTION_PACKAGE.md](docs/architecture/PRODUCTION_PACKAGE.md)、[NLE_EXPORT_BRIDGE.md](docs/architecture/NLE_EXPORT_BRIDGE.md)、[MIGRATION_PLAN.md](docs/architecture/MIGRATION_PLAN.md) |
| 安全 | [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md)、[docs/design/mcp-local-boundary.md](docs/design/mcp-local-boundary.md) |
| 審查/結案紀錄 | [docs/audit/](docs/audit/)（SKL04_FINAL_REPORT、2026-12-06_skl04e_r7_security_closure 等） |

## 11. 下一階段產品開發目標

1. **M4 收尾**：AssetVersion 選定/比較、額度與預授權（未授權生成 0 Provider 呼叫）；ComfyUI 實機驗證需社長同意。
2. **M5 Director→Canvas Graph Builder**：冪等 build、分歧 conflicts、orphaned 不刪除。
3. **M3 r2 遺留項**清償後，Legacy 寫入退役（`DIRECTOR_LEGACY_WRITE` off）。
4. **打通雲端影片**：Seedance 開通（標準 Ark 後付費或 Agent Plan Large）。
5. 之後依 roadmap：M6 Job Scheduler → M7 Timeline/NLE → M8 研究報告。
