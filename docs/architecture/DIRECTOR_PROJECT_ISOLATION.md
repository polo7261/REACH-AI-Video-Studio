# Director Project Isolation 與資料模型（M0 草案）

- 狀態：M0 草案，待審查
- 目標：Director 擁有自己的專案空間；與 Workbench／Canvas 專案分離，只透過**顯式、經授權的關聯**（CanvasBinding）建立製作鏈路。

---

## 1. 儲存決策

| 資料 | 存放 | 理由 |
|---|---|---|
| DirectorProject 及其創作物件 | `data/director/<dp_id>.json`（新命名空間，沿用 store 原子寫＋鎖＋rev） | 與既有 JSON 儲存一致；避免 M1 同時引入 ORM；與 `data/projects/` 完全分離，`store.list_projects()` 不會看到 |
| AgentRun / ToolCall / ExportRecord / ImportRecord | **PostgreSQL**（新 migration `005_director.sql`） | 追加型、需查詢與保留政策；與 audit_logs 同庫 |
| 媒體 | `data/media/director/<dp_id>/`（共用媒體根目錄，獨立子目錄） | 共用儲存、獨立授權 |
| 授權 | 沿用 S2：`DirectorProject.workspace_id` + `workspace.authorize()` | 不新建第二套 RBAC |

> 以後若改 PostgreSQL 存放創作物件，只換 `services/director_store.py` 實作，上層契約不變。

### 1.1 ID 格式

| 實體 | 格式 | 備註 |
|---|---|---|
| DirectorProject | `dp_[a-f0-9]{12}` | 與既有 pid（10 hex）格式刻意不同，路由與驗證不可混用 |
| Shot | `sh_[a-f0-9]{12}` | 沿用既有 `_SHOT_ID` |
| 其他 | `<prefix>_[a-f0-9]{12}`：`src_` `chr_` `scn_` `sb_` `vb_` `skr_` `pp_` `art_` `cb_` `tl_` `exp_` | |

---

## 2. 實體關係

```mermaid
erDiagram
  WORKSPACE ||--o{ DIRECTOR_PROJECT : owns
  DIRECTOR_PROJECT ||--o{ DIRECTOR_CONVERSATION : has
  DIRECTOR_PROJECT ||--o{ SOURCE_DOCUMENT : has
  DIRECTOR_PROJECT ||--|| SCRIPT_DRAFT : has
  DIRECTOR_PROJECT ||--o{ STORYBOARD : has
  STORYBOARD ||--o{ SHOT : orders
  DIRECTOR_PROJECT ||--o{ CHARACTER : has
  DIRECTOR_PROJECT ||--o{ SCENE : has
  DIRECTOR_PROJECT ||--|| VISUAL_BIBLE : has
  DIRECTOR_PROJECT ||--o{ SKILL_REFERENCE : cites
  DIRECTOR_PROJECT ||--|| MODEL_PREFERENCE : has
  DIRECTOR_PROJECT ||--o{ PRODUCTION_PLAN : versions
  DIRECTOR_PROJECT ||--o{ DIRECTOR_ARTIFACT : produces
  DIRECTOR_PROJECT ||--o{ CANVAS_BINDING : links
  CANVAS_BINDING }o--|| CANVAS_PROJECT : targets
  DIRECTOR_PROJECT ||--o{ TIMELINE : has
  TIMELINE ||--o{ EXPORT_RECORD : exports
  DIRECTOR_PROJECT ||--o{ AGENT_RUN : records
  AGENT_RUN ||--o{ TOOL_CALL : contains
  SHOT }o--o{ CHARACTER : features
  SHOT }o--o| SCENE : located_in
  DIRECTOR_ARTIFACT }o--o| SHOT : for
```

---

## 3. 實體定義

所有實體都有：`id`、`revision`（整數，自身每次修改 +1）、`created_at/by`、`updated_at/by`、`origin`（`user|agent|import|ai_chat`）。專案層另有 `rev`（任何寫入 +1，供樂觀併發）。

| 實體 | 主要欄位 | 備註 |
|---|---|---|
| **DirectorProject** | `id, workspace_id, title, status(active|archived), target{aspect_ratio,fps,duration_target}, rev, created_by, import_receipts{import_id: receipt}`（見 PRODUCTION_PACKAGE.md §6.1） | 不再寫 `creation_source` 進 `data/projects/` |
| **DirectorConversation** | `id, title, mode, messages[{id, role, response_type, content, refs[], at, model}]` | `response_type`：`text|question|proposal|patch|tool_result|error`（V3 不再強制 Draft 卡） |
| **SourceDocument** | `id, filename, content_type, content_hash, origin, imported_at, classification, authority, size, storage_path` | 內容檔存 `data/director/<dp>/sources/<id>`；唯讀，不可原地修改（修訂＝新 SourceDocument）。**M1 暫存**：`content` inline（≤2MB，Schema `maxLength`），`storage_path` 於 M3 遷移 |
| **ScriptDraft** | `id, format, body, sections[{section_id, title, body, provenance}], revision, history[]` | `history` 存近 N 版差異；完整版本另存檔 |
| **Storyboard** | `id, title, shot_order[shot_id]` | 一專案可有多個（如 A/B 版） |
| **Shot** | 見 `PRODUCTION_PACKAGE.md` §4.4；另含 `state(draft|ready|locked)`、`selected_image_av`、`selected_video_av` | `locked` 後修改需解鎖並產生 Diff Preview |
| **Character** | 見 `CHARACTER_VISUAL_BIBLE.md` | |
| **Scene** | `id, name, description, location, time_of_day, reference_images[], provenance` | |
| **VisualBible** | 見 `CHARACTER_VISUAL_BIBLE.md` | |
| **SkillReference** | `id, slug, version, content_sha256, applies_to[], attached_at/by` | Skill 檔變更後 sha 不符 → UI 顯示「Skill 已更新，是否改用新版」 |
| **ModelPreference** | `image/video/tts/music/sfx: {provider, model, params}` | 執行時再經 Model Registry 驗證 |
| **ProductionPlan** | `id, revision, state(draft|approved|superseded), frozen{script_rev, shots_rev, characters_rev, vb_rev}, budget{gpu_seconds, cloud_cost_cap, max_jobs}, approved_by/at` | 核准只能由使用者在 UI 完成 |
| **DirectorArtifact** | `id, kind(image|video|audio|subtitle|doc), asset_version_id, for{shot_id|character_id|scene_id}, job_id, provider, model, prompt_hash, source_revision` | 對齊既有 `_shot_version` 欄位 |
| **CanvasBinding** | `id, director_project_id, canvas_project_id, plan_id, plan_revision, node_map{shot_id: {image: Nx, video: Ny}}, content_hash, created_at/by` | 雙邊各存一份引用；見 `DIRECTOR_TO_CANVAS.md` |
| **Timeline** | 見 `CANONICAL_TIMELINE.md` | |
| **ExportRecord**（PG） | `id, director_project_id, timeline_id, timeline_revision, target, format_version, package_sha256, status, report, created_by` | |
| **AgentRun**（PG） | `id, user_id, token_id, client_id, director_project_id, started_at, ended_at, summary` | 一次 Agent 工作階段（由 client 傳 run_id 或 Server 依時間窗歸併） |
| **ToolCall**（PG） | `id, agent_run_id, tool, scope, args_sha256, args_size, result_status, error_code, side_effect, job_ids[], duration_ms, at` | 不存參數全文 |

---

## 4. 隔離規則

| 規則 | 落實方式 |
|---|---|
| 不混入其他模組專案清單 | `GET /api/projects`（既有）不讀 `data/director/`；新增 `GET /api/director/projects`；首頁另開「導演專案」分區 |
| 不自動載入其他專案素材 | Director 素材面板只列本專案 `DirectorArtifact` 與使用者**明確引用**的外部 AssetVersion |
| 外部素材引用 | 引用時呼叫 `authorize("read", 來源專案.workspace_id)` 並記錄 `AssetReference{asset_version_id, source_project_id, granted_by, at}`；之後每次讀取再驗一次（權限可能被撤回） |
| 媒體 URL | 新路由 `/media/director/<dp_id>/<name>`，以 `director:read` 驗證；既有 `/media/<pid>/<name>` 不變 |
| 跨模組寫入 | 只有 CanvasBinding 流程可以寫 Canvas 專案，且要求使用者對目標 Canvas 專案有 `write` |
| Workbench | Director 不再寫 Workbench；保留「匯出到 Workbench」為**可選**動作（M3 評估，非必要） |

---

## 5. Revision 與併發

- 每個寫入 API／工具帶 `expected_revision`（專案 `rev` 或實體 `revision`，依操作粒度）；不符 409，回傳目前值。
- store 寫入：`threading` 鎖 ＋ `fcntl.flock`（M1）＋ 鎖內重讀 ＋ `rev+1`（沿用 `save_project` 模式，抽成通用 `save_document(namespace, id, doc)`）。
- 長時間 AI 呼叫在鎖外執行，寫回前鎖內重讀並比對 revision（沿用 `api_director_chat` 現有做法）。

---

## 6. Audit Trail

| 動作 | audit_logs.action |
|---|---|
| 建立/封存專案 | `director.project.create` / `.archive` |
| 匯入 | `director.import`（含 package_id、sha256、差異統計） |
| 劇本/分鏡/角色/場景/風格修改 | `director.<entity>.update`（含 entity id、revision 前後） |
| 確認事實 | `director.fact.verify` |
| 計畫核准 | `director.plan.approve`（含預算） |
| Canvas build | `director.canvas.build` |
| 匯出 | `director.export` |

所有 audit 採既有 `pending→done/failed` 狀態機（audit-first）。
