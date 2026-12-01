# MCP Tool Contract（M0 草案）

- 狀態：M0 草案。工具名稱為建議值，M2 依 SDK 與既有 CLI/API 命名最終確認。
- 所有工具：輸入輸出皆提供 JSON Schema（`inputSchema` / `outputSchema`），回傳 `structuredContent` 並附同內容的 text block 供舊客戶端。

---

## 1. 共通欄位

| 欄位 | 說明 |
|---|---|
| Required Scope | 見 `MCP_SERVER.md` §4.3 |
| Ownership Check | `workspace.authorize(action, project.workspace_id)`；非成員 404、角色不足 403 |
| Revision Check | 寫入型工具必帶 `expected_revision`；不符回 `conflict` 並附目前 revision |
| Side-effect | `none`（唯讀）／`write`（改資料）／`cost`（耗用 GPU 或雲端額度）／`external`（產生檔案供外部下載） |
| Approval Policy | `none`／`preauthorized`（在 token 或 ProductionPlan 預授權額度內）／`user`（必須使用者在 UI 核准） |
| Idempotency | 寫入型與 cost 型工具接受 `idempotency_key`（24h 去重，鍵含 user_id） |
| Timeout | 工具同步上限；超過即回 `job_id` 改非同步 |
| Audit | 每次呼叫寫 ToolCall + audit_logs |

---

## 2. P0：專案與前期製作

| 工具 | Scope | Side-effect | Approval | Idem | Timeout | 說明 |
|---|---|---|---|---|---|---|
| `director_create_project` | director:write | write | none | ✔ | 10s | 在指定 workspace 建 DirectorProject；回 `project_id`、`url` |
| `director_list_projects` | director:read | none | none | – | 5s | 只列 DirectorProject；分頁 |
| `director_get_project` | director:read | none | none | – | 5s | 回摘要 + 各實體 revision；不含全文來源 |
| `director_import_markdown` | director:write | write | none | ✔ | 30s | 單一 Markdown → SourceDocument（不自動推導劇本）；**M2** |
| `director_import_package` | director:write | write | none／`dry_run` | ✔ | 60s | Production Package；`dry_run=true` 回 Preview |
| `director_get_sources` | director:read | none | none | – | 10s | 列來源 metadata；`include_content` 需逐一指定 source_id |
| `director_update_script` | director:write | write | none | ✔ | 10s | 全量或 section 更新；需 expected_revision |
| `director_update_shots` | director:write | write | none | ✔ | 10s | 依 shot_id upsert／刪除；回 diff 與受影響 Canvas 節點清單 |
| `director_set_characters` | director:write | write | none | ✔ | 10s | 依 character_id upsert |
| `director_set_scenes` | director:write | write | none | ✔ | 10s | 依 scene_id upsert |
| `director_set_style` | director:write | write | none | ✔ | 10s | Visual Bible |
| `director_attach_skill` | director:write | write | none | ✔ | 10s | 存 SkillReference（slug + version + sha256） |
| `director_get_artifacts` | director:read | none | none | – | 10s | 圖片/影片/音訊 AssetVersion 清單（URL 為短效簽章連結） |
| `skill_list` / `skill_read` | skill:read | none | none | – | 5s | 沿用 `/api/skills` 資料；`skill_read` 回內容與 sha256 |
| `model_list` / `model_capabilities` | model:read | none | none | – | 5s | 來自 Model Registry；不含金鑰 |

## 3. P1：生成與製作

| 工具 | Scope | Side-effect | Approval | Timeout | 說明 |
|---|---|---|---|---|---|
| `image_generate` | generate:image | cost | preauthorized | 非同步 | 綁 project_id + shot_id/character_id；回 job_id |
| `image_edit` | generate:image | cost | preauthorized | 非同步 | 以既有 asset_version_id 為輸入 |
| `asset_import` | asset:write | write | none | 120s | multipart 上傳（不支援 URL 抓取） |
| `asset_list` | asset:read | none | none | 5s | |
| `production_plan` | director:write | write | none | 30s | 產生/更新 ProductionPlan 草稿與成本估計 |
| `production_approve` | — | write | **user** | – | **Agent 不可呼叫成功**：回 `approval_required` + UI 連結 |
| `canvas_build_workflow` | canvas:write | write | 需已核准的 ProductionPlan | 30s | 冪等；回 created/updated/skipped 節點與 diff |
| `canvas_get_workflow` | canvas:read | none | none | 10s | |
| `canvas_update_workflow` | canvas:write | write | none | 10s | **不得改任何使用者已分歧的設定群組**；Agent 沒有 force 能力。衝突只能回報，由使用者在 UI 處理（見 §6） |
| `canvas_execute` | canvas:execute | cost | preauthorized | 非同步 | 依節點建立 Job |
| `video_generate` / `audio_generate` | generate:video/audio | cost | preauthorized | 非同步 | |
| `job_status` | job:read | none | none | 5s | |
| `job_cancel` | job:cancel | write | none | 10s | 沿用 cancelling→cancelled 協定 |

## 4. P2：時間軸與交付

| 工具 | Scope | Side-effect | Approval | 說明 |
|---|---|---|---|---|
| `timeline_build` | timeline:write | write | none | 依實際 AssetVersion 長度建立 Timeline revision |
| `timeline_get` / `timeline_update` | timeline:write | none / write | none | |
| `export_create` | export:write | external | none | 參數 `target: premiere|resolve|finalcut|otio|media_only` |
| `export_status` | export:write | none | none | |
| `export_premiere` / `export_resolve` / `export_finalcut` | export:write | external | none | `export_create` 的捷徑 |

---

## 5. 錯誤契約

```jsonc
{"isError": true,
 "structuredContent": {
   "error": {"code": "conflict", "message": "分鏡已被其他人修改", "retryable": false,
             "details": {"current_revision": 14}}}}
```

| code | 何時 | HTTP 對應 |
|---|---|---|
| `unauthenticated` | token 缺失/失效 | 401（傳輸層） |
| `forbidden_scope` | scope 不足 | 403 |
| `not_found` | 不存在或非成員（不區分） | 404 |
| `forbidden_role` | 成員但角色不足 | 403 |
| `conflict` | revision 不符、冪等鍵內容不同 | 409 |
| `validation_failed` | Schema／大小／checksum／路徑 | 422 |
| `approval_required` | 需使用者核准 | 428 |
| `quota_exceeded` | 額度不足 | 429 |
| `rate_limited` | 頻率限制 | 429 |
| `model_unavailable` | 模型不可用或能力不符 | 422 |
| `provider_error` | 上游失敗（訊息已遮蔽） | 502 |
| `timeout` | 同步逾時（未改非同步者） | 504 |
| `internal` | 其他 | 500 |

---

## 6. 分歧欄位與衝突（審查 P1-2）

- Agent 工具**不提供** `force_fields` 或任何覆寫使用者分歧欄位的參數。
- `canvas_build_workflow` / `canvas_update_workflow` 遇到分歧群組 → 該節點列入 `conflicts`、不寫入，回傳 `approval_required` 與 UI 連結。
- 使用者在 UI 的 Diff Preview 逐項選擇；每個「採用導演版本」產生一次性核准 `{binding_id, plan_revision, node_id, group, value_sha256, expires_at(15 分鐘), approved_by}`，Server 套用時比對上述全部欄位，任一不符即作廢。
- 核准不可轉讓給 Agent 重放：核准只能由 Cookie 授權的 UI 請求消耗。

## 7. 預授權（Agent 能做多少生成）

- Token 本身**沒有**生成額度；額度來自 ProductionPlan 核准時使用者設定的上限（GPU 秒數、雲端費用、Job 數），或使用者在設定頁給某 token 的小額「試算額度」。
- 超出即 `approval_required`，不排入佇列、不呼叫 Provider（**未授權生成不消耗任何 GPU/雲端額度**）。
- 每次 cost 型呼叫在 Job 上記錄 `authorized_by: plan:<id>@rev | token_allowance:<id>`。
