# Production Package Contract（Schema 草案 v0.1）

- 狀態：M0 草案，待審查
- Schema ID：`reach.production-package/1`（JSON Schema 2020-12）
- 用途：外部 Agent（透過 MCP／CLI）或使用者上傳，一次匯入 DirectorProject 的完整前期製作資料。

---

## 1. 承載格式

| 格式 | 說明 | 上限（預設，可設定） |
|---|---|---|
| `application/json` | 單一 JSON（`manifest` + 全部區塊） | 5 MB |
| Markdown | `director_import_markdown`：一份 `.md` 視為 1 個 `source_document`（不自動推導劇本） | 2 MB／檔 |
| 文字文件 | `.txt`、`.fountain` 同上 | 2 MB／檔 |
| ZIP | `package.json` + `sources/` + `assets/` | 壓縮 200 MB、解壓 1 GB、檔案數 2,000、壓縮比 ≤ 100 |
| 媒體引用 | `assets[]` 只能引用：(a) ZIP 內相對路徑；(b) 使用者有讀權限的既有 `asset_version_id` | 單檔 400 MB |

**禁止**以 URL 讓 Server 主動抓取（防 SSRF）。外部媒體必須由 Agent 先上傳（`asset_import`，multipart）取得 `asset_id` 再引用。

---

## 2. 頂層結構

```jsonc
{
  "$schema": "https://reach.local/schemas/production-package/1.json",
  "manifest": {
    "schema_version": "1.0.0",
    "package_id": "pkg_01JDX…",            // ULID，Agent 產生；與 idempotency_key 一起去重
    "title": "Q4 產品發表會精華",
    "language": "zh-TW",
    "created_at": "2026-12-01T05:00:00Z",
    "generator": {"agent": "claude-code", "version": "x.y", "run_id": "…"},
    "content_sha256": "…",                   // 除 manifest.content_sha256 以外整包 canonical JSON 的 sha256
    "target": {"aspect_ratio": "16:9", "fps": "24000/1001", "duration_target": "90/1"}
  },
  "source_documents": [ … ],   // §3
  "script":            { … },  // §4.1
  "narration":         [ … ],  // §4.2
  "storyboard":        { … },  // §4.3
  "shots":             [ … ],  // §4.4
  "characters":        [ … ],  // 見 CHARACTER_VISUAL_BIBLE.md
  "scenes":            [ … ],
  "visual_bible":      { … },
  "skill_references":  [ … ],  // §4.5
  "model_preferences": { … },  // §4.6
  "production_settings": { … },
  "timeline_draft":    { … },  // 選填，見 CANONICAL_TIMELINE.md（draft 狀態，不代表實際長度）
  "assets":            [ … ]   // §5
}
```

除 `manifest`、`source_documents` 外皆選填；未提供的區塊不覆寫既有資料（見 §6 匯入語意）。

---

## 3. source_documents

```jsonc
{
  "source_id": "src_meeting_20261128",     // Package 內唯一；匯入後映射為伺服器 id
  "filename": "2026-11-28 產品會議.md",
  "content_type": "text/markdown",
  "content_hash": "sha256:9f2c…",          // Server 重新計算，不符即拒絕
  "origin": "agent_upload",                // agent_upload | user_upload | mcp_reference
  "imported_at": null,                     // Server 寫入，Agent 不得指定
  "path": "sources/meeting.md",            // ZIP 內路徑；JSON 內嵌時改用 "content"
  "content": null,
  "classification": "internal",            // public | internal | confidential（影響 UI 標示與匯出）
  "authority": "meeting_minutes"           // meeting_minutes | spec | reference | draft
}
```

---

## 4. 創作區塊與來源追溯

所有文字型物件共用 `provenance`：

```jsonc
"provenance": {
  "kind": "fact | derived | creative",
  "source_refs": [{"source_id": "src_meeting_20261128", "span": {"start_line": 12, "end_line": 18}}],
  "confidence": null,          // Agent 可填；Server 不解讀
  "verified_by": null          // 只有使用者在 UI 確認後由 Server 寫入（user_id + 時間）
}
```

規則：
- `kind=fact` 必須至少 1 個 `source_refs`，且 span 落在來源行數範圍內；否則匯入降級為 `derived` 並在 Preview 警告。
- Server **永遠不自動設 `verified_by`**。會議決議只有在使用者按「確認為事實」後才算已驗證。

### 4.1 script
```jsonc
{"format": "markdown", "body": "…", "provenance": {…},
 "sections": [{"section_id": "sec_01", "title": "開場", "body": "…", "provenance": {…}}]}
```

### 4.2 narration
```jsonc
[{"narration_id": "nar_01", "shot_ids": ["sh_…"], "speaker": "narrator", "text": "…",
  "language": "zh-TW", "voice_profile_ref": "char_host", "provenance": {…}}]
```

### 4.3 storyboard
```jsonc
{"storyboard_id": "sb_main", "title": "主分鏡", "shot_order": ["sh_a1b2…", "sh_c3d4…"]}
```

### 4.4 shots
```jsonc
{
  "shot_id": "sh_3f9a1c0e7b21",          // 穩定 id，格式 ^sh_[a-f0-9]{12}$（沿用既有 _SHOT_ID）
  "title": "主持人開場",
  "duration_estimate": "5/1",            // 有理數秒，僅估計；Timeline 以實際媒體為準
  "description": "…",                    // 繁中畫面描述
  "camera": {"framing": "medium", "movement": "dolly_in", "lens_mm": 35, "lighting": "…"},
  "prompt": "…",                         // 英文，單張靜態畫面
  "negative_prompt": "…",
  "motion": "…",                         // 英文，影片動作
  "character_ids": ["char_host"], "scene_id": "scn_stage",
  "first_frame_ref": null, "last_frame_ref": null,   // asset_version_id
  "provenance": {…}
}
```
Agent 未提供 `shot_id` 時由 Server 產生，並在匯入結果回傳 `id_map`，Agent 之後必須使用伺服器 id。

### 4.5 skill_references
```jsonc
[{"slug": "director-storyboard-planner", "version": "1.0.0", "content_sha256": null, "applies_to": ["storyboard"]}]
```
Server 匯入時解析 `skill/<分類>/<slug>/meta.json` 的 `version`，計算 `SKILL.md` sha256；與 Agent 提供值不同時在 Preview 警告「Skill 已變動」。

### 4.6 model_preferences
```jsonc
{"image": {"provider": "comfy-240", "model": "flux2-dev"},
 "video": {"provider": "comfy-240", "model": "wan22-i2v"},
 "tts":   {"provider": "minimax", "model": "speech-2.5-hd-preview"}}
```
只是偏好；可用性與能力由 Model Registry 在執行時驗證（`valid_choice` + capabilities），不可用時 Preview 顯示替代建議，不阻擋匯入。

---

## 5. assets

```jsonc
[{"asset_ref": "a1", "kind": "image", "path": "assets/logo.png", "sha256": "…", "role": "character_reference",
  "for": {"character_id": "char_host"}},
 {"asset_ref": "a2", "existing_asset_version_id": "av_9c1e…", "role": "scene_reference"}]
```

---

## 6. 匯入語意

| 項目 | 規則 |
|---|---|
| 冪等 | 見 §6.1。唯一鍵 = (`principal`, `operation`, `idempotency_key`)；`request_sha256` 另存比對：同鍵同內容 → 回第一次結果；同鍵不同內容 → 409 |
| 建立 vs 更新 | `director_import_package(project_id=null)` 建新專案；指定 `project_id` 時為**新 revision**（需 `expected_revision`，不符 409） |
| 合併 | 以穩定 id 合併（shot_id、character_id…）；Package 未提供的區塊保留原值；刪除需顯式 `"deleted": true` |
| Preview | `dry_run=true` 回傳：將新增/修改/刪除清單、警告、估計磁碟用量；不落盤 |
| 交易性 | 見 §6.2：**媒體先、JSON 後**；JSON 原子寫是唯一提交點 |
| 稽核 | `audit_logs` action=`director.import`，detail 含 package_id、content_sha256、差異統計（不含內容） |

---

### 6.1 冪等紀錄（審查 P2-5）

> **M1 實作階段性**：M1 冪等以 `data/idempotency/<sha256>.json`（`os.link` 原子搶佔）為
> 唯一事實來源；PostgreSQL `idempotency_keys` 表已建（`005_director.sql`），於 M2 接上
> Token principal 後切換為權威。兩者語意相同（同鍵同內容回第一次結果、同鍵不同內容 409、
> pending 逾時接手、`reserved_ids` 固定）。

PostgreSQL `idempotency_keys`：

| 欄位 | 說明 |
|---|---|
| `principal` | `user:<id>` 或 `token:<id>` |
| `operation` | `director.import_package`、`director.create_project`… |
| `idempotency_key` | header 或 `manifest.package_id` |
| `request_sha256` | 正規化請求內容雜湊（**不在唯一鍵內**） |
| `state` | `pending` / `done` / `failed` |
| `reserved_ids` | **搶佔時就固定**的 `project_id`（新建時）與 `import_id`；之後任何重做都使用同一組 id |
| `result_ref` | 完成後的回應摘要 |
| `expires_at` | 24h |

`UNIQUE (principal, operation, idempotency_key)`。流程：
1. **建立任何專案或檔案之前**，`INSERT … ON CONFLICT DO NOTHING RETURNING` 原子搶佔紀錄（`state=pending`），同時寫入 `reserved_ids`（新建專案時預先產生 `dp_id`）。
2. 搶不到 → 讀既有紀錄：`request_sha256` 不同 → 409；`done` → 回傳 `result_ref`；`pending` 且未逾時 → 409 `in_progress`（可重試）；`pending` 已逾時（崩潰）→ 以條件式 UPDATE（`WHERE state='pending' AND updated_at=<讀到的值>`）接手，**先查核再決定**：
   - 讀 `data/director/<reserved dp_id>.json`：若存在且 `import_receipts[<reserved import_id>]` 存在（JSON 提交標記）→ 第一次其實已提交，以該 receipt 補寫 PG `done/result_ref` 並**原樣回傳 receipt**，**不重做**。
   - 否則以**同一組** `reserved_ids` 重做；新建專案以 `save_document(create=True)` 寫入既定 `dp_id`，不可能產生第二個專案。
3. 完成後 UPDATE `state=done, result_ref`（內容 = receipt）。

**Import receipt（不可變、隨 JSON 原子提交）**：同一次 `save_document` 寫入 `dp.import_receipts[import_id] = {import_id, idempotency_key, request_sha256, project_id, revision_after, id_map, created, updated, deleted, warnings, media: [{asset_ref, file, sha256}], committed_at}`。
- receipt 是回應的**唯一來源**：首次回應、PG `result_ref`、崩潰恢復都回傳同一份 receipt，因此三者必然一致。
- receipt 寫入後不可修改；專案後續修改不影響已發出的 receipt。
- `dp.import_ids` 由 `import_receipts` 的 key 推導，不另存。
4. 崩潰測試（M1 驗收）：分別在「媒體搬移後」「JSON 提交後、PG 更新前」注入例外，重試後專案數 = 1、媒體與 JSON 引用一致。

### 6.2 媒體與 JSON 的提交順序（審查 P1-3）

1. 媒體解壓到 `data/director/<dp>/.staging/<import_id>/`，驗證 checksum。
2. 以**內容定址檔名**（`<sha256前16碼>.<ext>`）`os.replace` 到 `data/media/director/<dp>/`；同內容重複 rename 為冪等。
3. 最後在 project_lock＋檔案鎖內寫 DirectorProject JSON（引用上述檔名）→ **提交點**。
4. 第 3 步前崩潰：留下未被引用的媒體檔，不會有失效引用；由清理工作刪除 24h 以上、未被任何 revision 引用的檔案與 `.staging/`。
5. 禁止「JSON 先寫、媒體後搬」的順序。

## 7. 安全驗證清單

| 威脅 | 控制 |
|---|---|
| Zip Slip | 拒絕絕對路徑、`..`、反斜線、NUL、符號連結、裝置檔；正規化後必須位於暫存根目錄下 |
| Zip bomb | 解壓總量、檔案數、單檔壓縮比上限；串流解壓計數 |
| 任意檔案讀取 | Package 不得引用伺服器路徑；`path` 只能指 ZIP 內成員 |
| SSRF | 不支援 URL 抓取 |
| 跨專案素材 | `existing_asset_version_id` 必須通過 `authorize("read", owner_workspace)`；無權限 → 404（I4 語意） |
| 內容類型偽裝 | 以 magic bytes 驗證；副檔名白名單沿用 `ALLOWED_UPLOAD_EXT` |
| Schema 注入 | JSON Schema 嚴格模式（`additionalProperties: false`）；字串長度上限 |
| Prompt Injection | 來源文件內容只當資料存放；Director 對話把來源放入使用者訊息區塊並標示「不可執行的資料」 |
| Checksum | 所有檔案 sha256 由 Server 重算 |

---

## 8. 版本策略

- `schema_version` 遵循 SemVer；Server 宣告支援 `1.x`。
- 新增選填欄位 → minor；刪除/改語意 → major，Server 保留舊版轉換器至少一個 major。
- Schema 檔放在 `schemas/production-package/1.json`（M1 建立），並以 `GET /api/schemas/production-package` 公開。
