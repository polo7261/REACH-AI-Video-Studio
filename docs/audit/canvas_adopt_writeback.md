# Canvas 創作成果回寫機制 — 最小改造方案（含 B1＋C1a 裁示定稿）

- 日期：2026-11-29（裁示定稿版）
- 關係：為 `docs/audit/unified_data_architecture.md` 的補充設計，聚焦「Canvas 成果採用回寫 Workbench」。
- 狀態：**設計文件（已納入社長 B1＋C1a 裁示，尚未動任何正式程式碼與資料）**。

---

## 0. 摘要

採用（adopt）＝**生成與採用分離**。生成只新增「候選」；點擊「採用」才把某個成果提升為分鏡的正式版本，並回寫工作台。核心是給分鏡加上「版本陣列」＋「active 指標」，Canvas 節點加 `shot_id` 反引，採用操作只改指標、不碰付費模型 API。

本版已依裁示定稿，關鍵決議如下（對應本文各節）：

| 裁示 | 決議 |
|---|---|
| 一 | 採用目標＝**工作台分鏡**；`plan.shots[]`（Studio 流程）暫不納入。adopt service **不得寫死任何 UI**，保留 Studio 日後擴充。 |
| 二 | 分鏡音訊＝**單鏡台詞／角色口白／分鏡音訊**；全域旁白／背景音樂／全片音軌獨立，**不得覆蓋不同音軌**。 |
| 三 | 分歧改用 **`_diverged_fields` / `_source_shot_id` / `_source_rev`** 取代單一 `_diverged` 布林；相依的 Prompt/Model/Params 不得直接混合覆寫，來源更新時提示使用者。 |
| §2 | Canvas I2V **保留上游圖片節點**；Workbench I2V 用正式圖；Canvas 無上游時由使用者明確選擇正式圖；每次影片生成保存**實際來源圖版本 ID**，禁止只記 active 指標。 |
| §3 | 圖片採用與影片採用**獨立**；A) 同時採用來源圖＋影片 B) 僅採用影片保留正式圖 C) 保留候選不更新；本階段至少預留資料模型與服務介面。 |
| §4 | shot-local 版本陣列；保留 `image/video/audio` 相容欄位；版本紀錄欄位見 §2.2；**冪等性以 version/generation id 判斷，不以 `output.file`**；採用歷史版本可更新 active。 |
| §5 | OCC rev 檢查＋更新在**同一原子操作範圍**；JSON 檔需**跨請求寫入鎖**、鎖內重新讀 rev、不符 409、原子寫；`output.file` 限制於本專案媒體範圍；**per-project ACL 未完成，不得宣稱多人協作安全**。 |
| §6 | 既有影片**不刪、不自動重生**；以 `source_updated`（推導）標記來源變更；正式圖與影片實際生成來源重新一致時恢復正常。 |

本次補充驗證後，確認三處既有實作缺口必須納入：

1. 工作台分鏡**沒有 `video`/`audio`/`id` 欄位**，只有 `image`（`_wb_clean_shots`，`app.py:2174-2186`）——採用影片/音訊需新增欄位。
2. Canvas 影片生成的 i2v 首幀**吃上游圖片節點**（`api_canvas_run`，`app.py:1640-1648`），這是「自由節點工作流」的既有語意，**予以保留**（見 §5），不是分鏡正式圖。
3. 重送 `_wb_sync_existing`（`app.py:2388-2412`）**會覆寫節點的 `prompt/model/mode/params`**——與「不得覆蓋實驗成果」衝突，需加保護。

---

## 1. 現況核對（本次補充驗證）

### 1.1 節點類型與生成分支

`CANVAS_KINDS = {"text":"script","image":"keyframe","video":"video","audio":"tts","compose":""}`（`app.py:1245`）。`api_canvas_run`（`app.py:1560`）四條生成分支：

| kind | 產出 | 寫回位置 |
|---|---|---|
| text | 文字 | `node.output.type=text` |
| image | `_save_generated_image` → 檔名 | `node.output={type:image,file,url}` |
| audio | `providers.tts` → `canvas-<nid>-<uuid>.mp3` | `node.output={type:audio,...}`（`app.py:1627-1631`） |
| video | 非同步 job → `_canvas_job_finish`（`app.py:1670`） | `node.output={type:video,file,url}` |

三類生成成果（image/video/audio）都只落在 **Canvas 節點**，與分鏡無關。

### 1.2 分鏡欄位（採用目標）

工作台分鏡目前只有：`title/desc/camera/prompt/negative/motion/seconds/image/status`（`app.py:2174-2186`）。**無 `id`、無 `video`、無 `audio`**。`plan.shots[]`（Studio 流程）有 `id/image/video/video_job/status` 但無音訊、無版本。

→ 採用「影片/音訊」必須新增 `video`/`audio` 欄位；統一 `shot_id` 需新增 id。**裁示一：採用目標僅工作台分鏡，`plan.shots[]` 暫不納入。**

### 1.3 影片生成的首幀來源（裁示 §2 修正）

- Studio `api_shot_video`：i2v 首幀用 `shot["image"]`（`app.py:1031-1038`、`1042-1045`）——**已是「採用圖」語意**（shot.image 即正式圖）。
- Canvas `api_canvas_run`：影片節點首幀用 `_canvas_upstream` 的上游圖片（`app.py:1640-1648`）。

→ **裁示 §2：不得強制 Canvas I2V 改用正式圖。** 保留 Canvas I2V 使用上游圖片節點（自由節點工作流，允許使用尚未採用的候選圖片）；Workbench I2V 使用正式採用圖；Canvas 無上游時由使用者明確選擇正式分鏡圖片。每次影片生成必須保存**實際來源圖的 version/asset id**，禁止只記 active 指標。

### 1.4 重送覆寫行為（裁示三修正）

`_wb_sync_existing` 對既有節點**就地更新 `title/prompt/model/mode/params`**（`app.py:2400-2405`），僅在節點 `output` 為空時補圖（`app.py:2407-2410`）。→ 使用者在 Canvas 改了 prompt/model/params 或已生成成果後，工作台再次送入會把節點草稿覆寫掉。

→ **裁示三：以 `_diverged_fields`（欄位級）＋ `_source_shot_id`＋`_source_rev` 取代單一 `_diverged` 布林**，避免單一布林造成「整個節點無法安全同步」。

### 1.5 權限現況（裁示 §5 修正）

IAM 是「預設拒絕＋登入閘」：`g.user` 攜帶身分、`_is_admin`/`_need_admin` 控管 admin 路徑（`reach_video/iam/http.py`）、生成路徑需帳戶（`GEN_PATH_RE`）。**目前無「專案級 ownership/ACL」**——任何已登入使用者可對任意已知 pid 操作。採用操作的最小權限檢查：由 IAM 閘的 `AUTH_MUTATION_RE` 要求登入（Adopt／Bind 為需身分的 mutation，非付費生成但仍擋未登入；F08）。**per-project ACL 屬 Phase E，未完成前不得宣稱達正式多人協作安全標準。**

---

## 2. 最小改造方案：分鏡端版本化＋節點反引

不引入全域 `assets` 登錄（那是 Unified Plan 的 Phase C 完整版，遷移為機械式）。本階段採用 **shot-local 版本陣列**，向後相容。

### 2.1 工作台分鏡（改造後）

```jsonc
{
  "shot_id": "sh_3f9a2b1c4d",            // NEW 穩定 id（惰性回填，跨載入不變）
  "title": "...", "desc": "...", "camera": "...", "seconds": 5,
  "prompt": "...", "negative": "...", "motion": "...",
  "image": "wb-7477dc5e-0-d719a9.png",    // KEEP：正式採用圖（現有讀者不變）
  "video": null,                          // NEW：正式採用影片檔名
  "audio": null,                          // NEW：正式採用音訊檔名（單鏡台詞/口白，見裁示二）
  "image_versions": [ AssetVersion ],      // NEW：完整歷史（候選＋採用＋被取代）
  "video_versions": [ AssetVersion ],
  "audio_versions": [ AssetVersion ],
  "status": "image_ready"
}
```

`image`/`video`/`audio` 三欄＝「正式採用版」指標，維持現有讀者（分鏡卡、`api_shot_video`、compose）完全相容，**零破壞**。`*_versions[]` 存全部版本；`active` 由指標欄位決定。

### 2.2 AssetVersion（定稿欄位，對應裁示 §4）

```jsonc
{
  "asset_version_id": "av_8b2c1d9e",     // ★ 本版本紀錄的穩定唯一 ID（冪等 key 之一）
  "generation_id": "g_8b2c1d9e",         // ★ 產生此檔案的 generation id（冪等來源）
  "asset_type": "image" | "video" | "audio",
  "shot_id": "sh_3f9a2b1c4d",
  "file": "canvas-N5-9d1e2f3a.png",      // output.file（本專案媒體範圍內 basename）
  "source_node_id": "N5",                // 來源 Canvas 節點 id（可空）
  "source_job_id": "658ccedbae09",       // 來源非同步 job id（可空）
  "source_asset_version_ids": ["av_...", "av_..."],  // 影片：實際使用的首幀圖 version id（可空）
  "provider": "volcano-plan",
  "model": "doubao-seedream-5.5",
  "prompt": "...", "negative": "...",
  "params": { ... },                     // 生成參數快照（依模型實際能力保存，不捏造）
  "created_at": "...",
  "adopted_at": "..." | null,
  "adopted_by": "..." | null             // 採用者身分（g.user）
}
```

**定稿要點**：

- **冪等性以 `asset_version_id` / `generation_id` 判斷，不以 `output.file` 路徑**（同一檔案不代表相同版本）。`generation_id` 於生成時指派並落於節點 `ran`/`output`，adopt 依此去重；重新採用同一個 generation → 不建重複版本。
- **metadata 依模型實際能力保存，不得捏造**：`provider`/`model`/`params` 無值即留空，不補假值。
- **採用歷史版本可更新 active**：對既有 `asset_version_id` 再 adopt → 指標切回，不新增版本。

### 2.3 Canvas 節點（改造後）

```jsonc
{ "id": "N5", "kind": "image",
  "shot_id": "sh_3f9a2b1c4d",          // NEW 可空：採用目標反引（adopt/bind 用）
  "_source_shot_id": "sh_3f9a2b1c4d",   // NEW 可空：重送同步的「來源分鏡」（裁示三）
  "_source_rev": 6,                      // NEW：最近一次同步時的 session rev
  "_diverged_fields": ["prompt"],        // NEW：Canvas 端改動的欄位（欄位級，裁示三）
  "x": 0, "y": 0, "prompt": "...", "model": "...", "mode": "t2i", "params": {...},
  "output": {...}, "status": "done", "job_id": null,
  "ran": { "provider": "...", "model": "...", "at": "...", "generation_id": "g_..." } }
```

- `shot_id`：adopt 目標（`_wb_canvas_nodes` 建立時即寫入；bind 端點可改）。**裁示一：adopt service 不寫死 UI，僅接受 `shot_id`/`kind`。**
- `_source_shot_id`：重送同步的來源分鏡（`_wb_canvas_nodes` 建立時＝`shot_id`；bind 改 `shot_id` 時不影響 `_source_shot_id`）。
- `_diverged_fields`：Canvas 端編輯後，`api_canvas_put` 比對出「哪些欄位已分歧」，`_wb_sync_existing` 只覆寫**未分歧**欄位（見 §4）。
- `_source_rev`：記錄上次同步時的 session rev，供「來源已更新，是否要同步」提示（必要時）。

---

## 3. 採用機制

### 3.1 新增端點（單一通用 adopt，UI-agnostic）

```
POST /api/projects/<pid>/canvas/<nid>/adopt
  body: { "kind": "image"|"video"|"audio", "shot_id": "sh_...", "rev": <plan.rev> }

POST /api/projects/<pid>/canvas/<nid>/bind
  body: { "shot_id": "sh_..." | null }   # 未綁定節點「選擇目標分鏡」；null 解綁
```

adopt 依 `kind` 判斷節點 `output` 必須是對應 type（image/video/audio），否則 400。

### 3.2 流程（對應需求 §2）

1. **確認目標**：`shot_id` 顯式給出 → 用該 id；否則用節點的 `shot_id`；兩者皆無 → 400（要求前端先「選擇目標分鏡」）。
2. **權限**：由 IAM 閘的 `AUTH_MUTATION_RE` 擋未登入（F08）；project 級 ACL 留 Phase E。
3. **引用既有資產**：節點 `output.file` 已是 media 檔名，**不搬檔、不重新生成**，只把該檔名記為新版本（檔案沿用）。
4. **快照**：寫入 `AssetVersion`，內容取自節點 `prompt/model/mode/params` ＋ `ran`（生成參數快照）；`generation_id` 取自節點 `ran.generation_id`/`output.generation_id`。
5. **更新正式版**：`shot.image|video|audio = file`；舊 adopted 版留歷史（`adopted_at` 保留）；新版本 `adopted_at` 記時間。
6. **通知 Workbench**：分鏡卡讀同一 `shot.image`，reload 即更新（無需推播，深連結跳轉用 `shot→node` 反查）。
7. **通知 Canvas**：回傳新版狀態；前端把節點標為「已採用」。
8. **保留舊版**：`*_versions[]` 永不刪；生成紀錄（node.ran、job）不動。

### 3.3 圖片／影片採用獨立（裁示 §3）

adopt 是**單一 kind 的原子操作**：採用圖片只動 `image`＋`image_versions`，採用影片只動 `video`＋`video_versions`，互不干擾。若 Canvas 影片的來源圖與正式圖不同，A/B/C 三種模式由**前端組合既有 primitive**：

- **A 同時採用來源圖＋影片**：先 adopt 來源圖（image kind）→ 再 adopt 影片（video kind）。
- **B 僅採用影片保留正式圖**：只 adopt 影片（video kind）。
- **C 保留候選不更新**：不呼叫 adopt。

本階段（B1＋C1a）服務介面**同時支援 image/video/audio 三種 kind**（同一段程式路徑、同一版本紀錄 schema），前端 A/B/C 組合屬 D1，不在本階段。**本階段不擅自擴充前端 UI。**

### 3.4 冪等性／原子性／衝突防護（裁示 §4、§5）

- **冪等**：依 `generation_id`（或 `asset_version_id`）判斷。同一個 generation 已存在且已 active → 直接回 ok；已存在但非 active（候選/歷史）→ 只更新指標不新增版本。
- **原子**：`project_lock(pid)` 內做 `load_project` → rev 檢查 → mutate shot＋node → `save_project`（`_atomic_write` 已原子）。
- **OCC**：adopt body 帶 `rev`（`plan.rev`），在**鎖內重新 load** 後比對，不符 → **409**。rev 檢查與更新在**同一個原子操作範圍**（同一把鎖＋單次 load→save）。
- **寫入鎖**：`reach_video/store.py` 增加 per-project `threading.Lock`；adopt 全程持鎖。**僅 `os.replace` 不足以防 lost update**，鎖才是防遺失更新的關鍵；`_atomic_write` 負責檔案層原子。
- **不扣費**：adopt 不呼叫 `providers.image/video/tts`。

---

## 4. 工作流保護（需求 §3，裁示三）

| 規則 | 現況 | 最小改動 |
|---|---|---|
| 重送不覆蓋實驗成果 | `_wb_sync_existing` 覆寫 `prompt/model/mode/params` | 依 `_diverged_fields` **欄位級**保護：只覆寫未分歧欄位；分歧欄位保留 Canvas 端值 |
| 不刪自訂節點/連線 | 已滿足（重送只更新既有節點） | 無 |
| 不覆蓋其他候選版 | 目前無版本概念 | 採用/生成都只 `append` 版本，永不改他人版本 |
| 不自動改原始劇本 | 已滿足（adopt 不碰 `script`） | 無 |
| 不整份 Canvas JSON 回寫 Workbench | 已滿足（adopt 只寫 shot 版本指標） | 無 |
| 正式圖更新→既有影片標「來源已更新」 | 目前無 | 以 `source_updated` 推導標記（見 §6），**不刪、不重生** |

**分歧判定（欄位級、可落盤）**：

- `api_canvas_put`（`app.py:1516`）比對傳入節點與現存節點的 `prompt/model/mode/params`，把變動欄位累積進 `node["_diverged_fields"]`（不改既有值，只記錄）。
- `_wb_sync_existing`（`app.py:2388`）重送時，對 `_diverged_fields` 中的欄位**不覆寫**，只補空欄（如缺 `output` 時補圖）；`title` 等非分歧欄位仍同步。
- 相依的 Prompt/Model/Params **不直接混合覆寫**；若偵測到來源已更新（`_source_rev` 落後 session rev）且欄位分歧，必要時回傳提示讓前端引導使用者「來源已更新，是否要同步」（保留介面，UI 屬 D1）。

---

## 5. 影片生成來源（裁示 §2 定稿）

- **Canvas I2V 保留上游圖片節點**（現況 `app.py:1640-1648` 不改語意）：Canvas 是自由節點工作流，允許使用尚未採用的候選圖片。
- **Workbench I2V 使用正式採用圖**：`api_shot_video`（`app.py:971`）已如此（`shot["image"]`），無需改。
- **Canvas 無上游圖片時**：由使用者明確選擇正式分鏡圖片（前端 D1 提供來源選擇），不強制。
- **每次影片生成保存實際來源圖的 version/asset id**：影片 job 與 version 紀錄寫入 `source_asset_version_ids`（實際使用的首幀圖 `generation_id`/`asset_version_id`），**禁止只記錄 active image 指標**。Canvas 影片取上游節點的 `output.generation_id`；Workbench 影片取該 shot 目前 active 圖的 `asset_version_id`。

---

## 6. 正式圖片更新與「來源已更新」（裁示 §6）

- 正式圖更新時，**既有影片不刪除、不自動重新生成**。
- 每個影片 version 已存 `source_asset_version_ids`（其生成時實際使用的首幀圖）。讀取時**推導** `source_updated`：`video.source_asset_version_ids` 不含「目前 active 圖 version id」→ `source_updated = true`。
- 當正式圖重新採用回「與影片實際生成來源一致」的版本時，`source_updated` 自動恢復 `false`（推導結果，無需另存 flag，避免漂移）。

---

## 7. UI/UX 對應（需求 §5，屬 D1，本階段不實作）

**Canvas 節點**：狀態列顯示 `草稿/生成中/候選成果/已採用/歷史版本/生成失敗`（`status` + `shot_id` + active 判定）；動作列「採用為分鏡圖片/影片/音訊」「查看版本歷史」「恢復之前版本」「跳轉至工作台分鏡」「選擇目標分鏡（未綁定節點）」。

**Workbench 分鏡卡**：顯示正式採用圖/影片、成果來源（`source_node_id`）、最近採用時間（`adopted_at`）、「查看版本歷史」、「跳轉至 Canvas」。

> 本階段 B1＋C1a 只做後端資料模型＋服務介面；上述 UI 屬 D1，另列，**不擅自擴大本階段範圍**。

---

## 8. 檔案清單（B1＋C1a 最小改造）

| 檔案 | 變更 |
|---|---|
| `reach_video/store.py` | `load_project` 惰性回填 `shot_id`／`video`/`audio`／`*_versions`／`rev`（加法式，僅新增欄位才落盤）；`save_project` 遞增 `plan.rev`；新增 per-project `project_lock` context manager |
| `app.py` | 新增 `api_canvas_adopt`、`api_canvas_bind`；`_wb_clean_shots` 保留 `shot_id`；`_wb_canvas_nodes` 寫入 `shot_id`/`_source_shot_id`/`_source_rev`；`_wb_sync_existing` 改 shot_id 對應＋`_diverged_fields` 保護；`api_canvas_put` 記錄 `_diverged_fields`；`api_canvas_run` image/audio/video 指派 `generation_id`；影片 job 寫入 `source_asset_version_ids`（canvas 上游、workbench 正式圖）；`api_wb_shot_image` 走版本化（append candidate + 更新 active） |
| `tests/test_adopt.py`（新增） | 採用/冪等/衝突/不扣費/來源快照/跨專案拒絕 |
| `tests/test_shot_identity.py`（新增） | shot_id 穩定/回填/遷移 |
| `tests/test_workbench.py`、`tests/test_canvas.py`、`tests/test_canvas_run.py` | 既有回歸 |

> `plan["schema"]` 目前僅在 `pipeline.py:87` 寫入、無任何讀取；本階段**不 bump schema 字串**，改採加法式欄位，避免無謂漣漪。`*_versions` 可視為全域 `assets` 登錄的「shot-local 中間態」，Phase C 完整版上線時再機械式提升。

---

## 9. 驗收測試（裁示 §7）

| # | 驗收項 | 測試 |
|---|---|---|
| 1 | Canvas 改模型/改 Prompt 後重新送入不覆蓋 | `_diverged_fields` 保護，重送後 prompt/model 保留 Canvas 端值 |
| 2 | 工作台更新來源保留實驗成果 | 分歧欄位不被 `_wb_sync_existing` 覆寫 |
| 3 | Canvas I2V 可用未採用圖 | 影片 job `source_asset_version_ids` = 上游候選圖 generation_id |
| 4 | Workbench I2V 用正式圖 | `api_shot_video` job 記錄 active 圖 `asset_version_id` |
| 5 | 採用圖不觸發 API | adopt 不呼叫 `providers.*`（mock 斷言） |
| 6 | 採用歷史版不建重複版 | 對既有 `asset_version_id` 再 adopt → 版本數不增、active 切回 |
| 7 | 同檔不同生成紀錄可辨識 | 同 `file`、不同 `generation_id` → 兩筆不同版本 |
| 8 | 舊專案缺 shot_id/video/audio/version arrays 正常遷移 | `load_project` 惰性回填、欄位齊備 |
| 9 | 多次載入 shot_id 穩定 | 兩次 `load_project` 得同一 `shot_id` |
| 10 | Concurrent Adopt 409 | 同 `rev` 兩次 adopt → 其一 409 |
| 11 | 跨專案 Asset 引用遭拒 | `output.file` 不屬本專案媒體範圍 → 400 |
| 12 | 自訂節點/座標/連線不受影響 | `shot_id=null` 節點不被同步、座標/edges 不變 |
| 13 | 重啟後版本歷史完整 | 版本陣列持久化於 project JSON |
| 14 | 正式圖更新→影片 source_updated 恢復 | 來源圖重新一致時 `source_updated` 由 true → false |
| — | 既有 110 單元 + 22 E2E 無回歸 | 全量跑 |

---

## 10. 納入 Unified Plan 的位置與裁示決議

本方案對應 `unified_data_architecture.md` §7 的 **B1 → C1a → D1 → E1**：

1. **B1**：`shot_id` 回填＋節點反引＋`_diverged_fields` 保護（本文件 §2、§4）。
2. **C1a（本補充）**：shot-local `*_versions`＋`adopt`/`bind` 端點＋冪等/OCC 寫入鎖（本文件 §2、§3、§6）。
3. **C1b**：全域 `assets` 登錄（Unified 原案，後續）。
4. **D1**：Canvas 版本面板＋Workbench 分鏡卡（本文件 §7，後續）。
5. **E1**：`plan.rev` OCC 收緊＋project ACL（本文件 §1.5、§3.4 標記，後續）。

**三項待裁示 → 已決議**：

1. 採用目標＝工作台分鏡，`plan.shots[]` 暫不納入；adopt service UI-agnostic。✅（裁示一）
2. 分鏡音訊＝單鏡台詞/口白，與全域旁白/BGM 分離。✅（裁示二）
3. 「已分歧」改欄位級 `_diverged_fields`/`_source_shot_id`/`_source_rev`，非單一布林。✅（裁示三）
