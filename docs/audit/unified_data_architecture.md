# 工作台與 Canvas 統一資料架構 — 現況調查與技術設計

- 日期：2026-11-29（B1＋C1a 裁示定稿版）
- 範圍：Phase A 架構調查（唯讀）＋ Phase B～E 技術設計。
- 狀態：**設計文件，未動任何正式程式碼與資料**。已納入社長 B1＋C1a 裁示；採用/版本化細節以 `canvas_adopt_writeback.md` 為準。
- 分支：`main @ 76bce10`（未 commit、未 merge、未 push）。

> **B1＋C1a 裁示重點**（詳見 `canvas_adopt_writeback.md`）：採用目標＝工作台分鏡（`plan.shots[]` 暫不納入，service UI-agnostic）；分鏡音訊＝單鏡台詞/口白（與全域旁白/BGM 分離）；分歧改欄位級 `_diverged_fields`/`_source_shot_id`/`_source_rev`（非單一布林）；Canvas I2V 保留上游圖（不強制正式圖）、影片記錄實際來源圖 version id；冪等以 version/generation id 判斷（非 `output.file`）；OCC 需跨請求寫入鎖＋鎖內重讀 rev＋409＋原子寫；既有影片不刪不重生、`source_updated` 推導；per-project ACL 未完成，不宣稱多人協作安全。

---

## 0. 執行摘要

工作台（Workbench）、Canvas、AI 導演與影片生成流程，目前**各自持有互不引用的分鏡副本**，同步靠「陣列順序＋內容複製」進行，沒有穩定的 `shot_id`、沒有版本管理、Canvas 節點寫入也無併發控制。這造成三類風險：分鏡重排/插刪後同步錯位、重新產圖舊圖被孤立（無法回復/採用）、多分頁/多使用者整份 JSON 互覆。

本文件提出 **Single Source of Truth** 的統一模型：引入穩定 `shot_id`、Canvas 節點改為「引用 shot」而非複製、圖片/提示詞版本化（候選→採用→回復）、以及專案層樂觀併發控制（OCC）。實作採**加法式 schema 升級**（`plan@1` → `plan@2`），不動既有 JSON 檔以外的正式資料、不引入資料庫。

---

## 1. Phase A — 現況調查（AS-IS）

### 1.1 儲存層

| 層 | 位置 | 機制 |
|---|---|---|
| 專案 | `data/projects/<pid>.json`（`pid`＝10 位 hex） | 單一 JSON 檔，**一個專案全部資料都塞在一個 dict** |
| 媒體 | `data/media/<pid>/<檔名>` | 直接放檔案，無 manifest、無 metadata |
| 生成任務 | `data/jobs/<job_id>.json`（12 位 hex） | 影片生成的非同步任務 |
| 寫入 | `reach_video/store.py:21-25` `_atomic_write` | `os.replace` 原子寫，防半寫但不防「遺失更新」 |

`plan` dict 同時持有：`shots`、`cast`、`script`、`workbench.sessions`、`canvas`、`canvas_sources`、`director`、`clips`、`narration`。**任何欄位寫入都是 load → mutate → save 整份 plan**。

### 1.2 三套分鏡資料結構（核心問題）

| | `plan.shots[]` | `workbench.sessions[*].shots[]` | `canvas.nodes[]` |
|---|---|---|---|
| 建立點 | `pipeline.make_plan()`（`pipeline.py:66`）、`script/expand` | 工作台 chat 解析 ```shots```（`app.py:2160 _wb_json`） | `_wb_canvas_nodes`（`app.py:2415`）從工作台複製 |
| 有無 id | ✅ `id: "S01"`（但**重展開會重編**） | ❌ **無 id，靠陣列 index 辨識** | ✅ `id: "N1"`（版面本地 id） |
| 圖片欄位 | `image`（字串檔名） | `image`（字串檔名 `wb-<sid>-<idx>-<hash>.png`） | `output.file`（字串檔名） |
| 影片欄位 | `video`／`video_job` | 無 | `output.file` + `job_id` |
| 相互引用 | 無 | 無 | **無 `shot_id`，只有 `canvas_sources.node_ids[]` 間接記住** |

三套資料**互不引用**，等於同一支影片的「分鏡」被存了三份、各自演化。

### 1.3 同步機制：複製＋陣列順序（脆弱）

工作台 → Canvas 有兩條路徑（`app.py:2415 _wb_canvas_nodes` 建立、`app.py:2388 _wb_sync_existing` 重送更新）：

1. **建立**：`_wb_canvas_nodes` 把每個工作台 shot **逐欄複製**成一個 image 節點＋一個 video 節點（`app.py:2429-2444`），回傳 `node_ids` 清單。
2. **重送**：`_wb_sync_existing` 依 **`k*2` / `k*2+1` 的陣列 index** 對到既有節點（`app.py:2396-2405`）。
3. **去重**：`canvas_sources[]` 記 `source_document_id + source_revision + target_project_id + node_ids[] + content_hash`（`app.py:2103-2127`），`_ingested()` 判斷是否已送過；`_wb_content_hash()`（`app.py:2359`）＝ sha1(script+shots) 用於「改了分鏡但版本號沒動」的偵測。

**根本缺陷**：shot ↔ node 的對應是**位置對位置**，不是 id 對 id。只要：

- 工作台分鏡被**插入/刪除/重排** → `k*2` 對應錯位；
- 使用者**手動刪了 Canvas 節點** → `_wb_sync_existing` 的 `ids` 對不齊（`app.py:2393`），直接略過該鏡；
- `mode=other` 跨專案複製時，節點內容是**整份拷貝**，來源改了不會追隨。

### 1.4 圖片/影片生成與媒體

- 圖片：`api_wb_shot_image`（`app.py:2285`）、`api_shot_image`（`app.py:851`）、`api_canvas_run` image 分支（`app.py:1612`）。三者都呼叫 `providers.image()`，然後 `_save_generated_image()`（`app.py:636`）寫檔。
- **`_save_generated_image` 每次都用 `uuid4().hex[:6]` 產生新檔名**（`app.py:637`）→ 舊圖**永遠不被覆蓋，但也永遠不被追蹤**：沒有版本 metadata、沒有「採用/候選」概念、沒有回復機制，舊檔只是被孤立在 `data/media/<pid>/`。
- 工作台產圖（`wb-` 前綴）與 Canvas 產圖（`canvas-` 前綴）**為同一鏡生成兩份不同檔案**，沒有共用資產。
- 影片：`api_shot_video`（`app.py:971`）→ job；Canvas `api_canvas_run`（`app.py:1633`）→ job，`_canvas_job_finish`（`app.py:1670`）把結果寫回 `node.output`。job 已有 `shot_id` 欄位（`app.py:1662`），但目前被填成 **Canvas 節點 id**，不是真 shot id。

### 1.5 ID 對應問題

- 工作台 shot：無 id，檔案名內含 `sid`＋`index`，**index 會漂移**。
- Canvas 節點：`N<1-5 位數字>`（`_NODE_ID`，`app.py:1249`），是「版面本地」id，與 shot 無關。
- `canvas_sources.node_ids[]` 是唯一把「哪幾個節點來自某 session」記下來的地方，但它是**扁平 id 清單**，靠順序隱含 `[img0, vid0, img1, vid1, ...]`。

### 1.6 併發控制現況（Phase E 焦點）

| 端點 | 有無 OCC | 風險 |
|---|---|---|
| `api_wb_put` | ✅ `rev` + `_wb_conflict`（`app.py:2138`） | 已有，只保護 workbench session |
| `api_canvas_put` | ❌ **無**，`_clean_canvas` 後直接 `save_project`（`app.py:1515-1524`） | 兩分頁同時編輯 canvas，後寫的整份覆蓋先寫的 |
| `api_shot_update`／`api_shot_image`／`api_shot_video` | ❌ 無 | load→mutate→save 整份 plan，無 rev 檢查 |
| `api_wb_to_project` | ❌ 無（session 內有 rev，但本端點不檢查） | 送 Canvas 同時他人改 canvas 會被覆蓋 |

因整份 plan 是單一 JSON，**即使 OCC 只加在 canvas，也擋不住「A 改 workbench、B 改 canvas」彼此覆蓋**——兩人都 load 同一份、各改各的、後 save 者贏。

### 1.7 已觀察到的資料分歧實例

- `data/projects/2dd3eb6270.json` 的 canvas 節點 `N5`，其 `output.url` 指向 **`/media/0355f16150/...`** —— 跨專案媒體引用（來自節點複製/舊 bug），正是「複製非引用」的產物。

### 1.8 AS-IS 架構圖

```
┌─ data/projects/<pid>.json（單一檔，全部資料）──────────────────────┐
│  shots[]  ──────────┐                                             │
│  cast[]             │  無 id 對應                                  │
│  script             │                                             │
│  workbench.sessions │  sessions[*].shots[]  ──複製──┐              │
│  canvas.nodes[]  ◄──┴────────── node_ids[]（順序隱含）─┘              │
│  canvas_sources[]                                             │
└──────────────────────────────────────────────────────────────────┘
        │ load→mutate→save（整份）          │ 產圖/產片
        ▼                                  ▼
  data/media/<pid>/*.png|mp4          data/jobs/<id>.json
```

---

## 2. Phase B — 統一資料模型（TO-BE）

### 2.1 實體

| 實體 | 說明 | 目前對應 |
|---|---|---|
| **Project** | 專案 meta + `rev` + 各區塊引用 | `plan` 頂層 |
| **Scene** | 場景（本階段可暫以 shot 分組，不強制實體化） | 暫無 |
| **Shot** | 唯一分鏡，穩定 `shot_id` | 工作台 shot 升級、`plan.shots[]` 升級 |
| **PromptVersion** | 每次產圖/產片時的快照（prompt＋參數） | 新增 |
| **MediaAsset** | 一組邏輯資產（如「鏡 1 關鍵影格」）含多版本 | 新增（取代散落的檔名字串） |
| **AssetVersion** | 資產的單一版本（一次生成） | 新增 |
| **CanvasNode** | 版面節點，`shot_id` 反引、座標/連線獨立 | `canvas.nodes[]` 升級 |
| **GenerationJob** | 非同步生成任務 | `data/jobs/*.json` 既有 |

### 2.2 資料結構（schema `reach-video/plan@2`）

```jsonc
{
  "schema": "reach-video/plan@2",
  "id": "<pid>",
  "rev": 42,                       // ★ 專案層 OCC revision
  "title": "...",
  "meta": { "idea": "...", "style": "...", "ratio": "16:9", "duration_seconds": 10 },

  // ★ 工作台 session 的分鏡升級為「帶 shot_id 的引用」，不再整份複製
  "workbench": { "sessions": {
    "<sid>": {
      "shots": [ { "shot_id": "sh_3f9a2b1c4d", "order": 0 } ],   // 只記 shot_id + 順序
      "script": "...", "rev": 6, "...": "..."
    }
  }},

  // ★ 唯一分鏡來源
  "shots": {
    "sh_3f9a2b1c4d": {
      "shot_id": "sh_3f9a2b1c4d",
      "title": "分鏡 1・開場", "desc": "...", "camera": "...", "seconds": 5,
      "motion": "...", "prompt": "...", "negative": "...", "status": "image_ready",
      "active_image_version": "av_8b2c1d9e",   // ★ 指向採用版本
      "active_video_version": null,
      "source_session_id": "7477dc5e",
      "image_asset_id": "as_7f0e1d2c",
      "video_asset_id": null
    }
  },

  // ★ 版本化資產（Single Source of Truth for media）
  "assets": {
    "as_7f0e1d2c": {
      "asset_id": "as_7f0e1d2c", "kind": "image", "shot_id": "sh_3f9a2b1c4d",
      "versions": [
        { "version_id": "av_8b2c1d9e", "status": "adopted", "file": "sh_3f9a2b1c4d-8b2c1d9e.png",
          "provider": "volcano-plan", "model": "doubao-seedream-5.5",
          "prompt_version_id": "pv_...", "created_at": "...", "adopted_at": "..." },
        { "version_id": "av_9d1e2f3a", "status": "candidate", "file": "sh_3f9a2b1c4d-9d1e2f3a.png",
          "provider": "...", "model": "...", "prompt_version_id": "pv_...", "created_at": "..." }
      ]
    }
  },

  // ★ Prompt 快照（來源/模型/提示詞可追溯）
  "prompt_versions": {
    "pv_...": { "prompt_version_id": "pv_...", "shot_id": "sh_3f9a2b1c4d",
                "prompt": "...", "negative": "...", "motion": "...", "camera": "...",
                "seconds": 5, "created_at": "...", "author": "..." }
  },

  // ★ Canvas 節點：反引 shot_id；版面/連線/實驗參數獨立
  "canvas": { "nodes": [
    { "id": "N1", "kind": "image", "shot_id": "sh_3f9a2b1c4d",   // ★ 可空：採用目標反引
      "_source_shot_id": "sh_3f9a2b1c4d",   // ★ 可空：重送同步來源分鏡
      "_source_rev": 6,                      // ★ 上次同步時的 session rev
      "_diverged_fields": ["prompt"],        // ★ Canvas 端改動的欄位（欄位級）
      "x": 0, "y": 0, "prompt": "...", "model": "...", "mode": "t2i", "params": {...},
      "output": null, "status": "idle", "message": null, "job_id": null }
  ], "edges": [...], "viewport": {...} },

  "canvas_sources": [ { "shot_ids": ["sh_..."], "node_ids": ["N1","N2"], "...": "..." } ],
  "director": {...}, "cast": [...]
}
```

### 2.3 CanvasNode → Shot 引用（取代複製）

- 每個 Canvas 節點新增 `shot_id`（可空）。`_wb_canvas_nodes` / `_wb_sync_existing` 從「位置對應」改為「`shot_id` 對應」。
- `canvas_sources` 由 `node_ids[]` 扁平清單改為 `shot_ids[]` ＋ `node_ids[]` 成對（或每節點直接帶 `shot_id`），刪掉「順序隱含」。
- **Canvas 專屬**（座標 `x/y`、`edges`、`viewport`、`params` 裡的使用者實驗值）**仍只存在 Canvas 節點**，不進 Shot。
- 產圖/產片時：Canvas 節點若帶 `shot_id`，生成結果**寫入該 shot 對應的 MediaAsset 為「候選版本」**；無 `shot_id` 的獨立節點則寫入自身節點私有資產。**採用後才更新 shot 的 `active_image_version`**。

### 2.4 TO-BE 架構圖

```
        ┌────────────── plan@2（data/projects/<pid>.json）──────────────┐
        │  meta · rev(OCC)                                             │
        │  shots{shot_id}── active_*_version ──┐                        │
        │  assets{asset_id}── versions[] ◄─────┤（引用，非複製）          │
        │  prompt_versions{pv_id} ◄────────────┘                        │
        │  workbench.sessions → shots: [{shot_id, order}]               │
        │  canvas.nodes → shot_id（可空）＋ x/y/edges/params（獨立）       │
        └──────────────────────────────────────────────────────────────┘
               │  load→mutate→save（rev 檢查 + 原子寫）
               ▼
   data/media/<pid>/<asset_file>        data/jobs/<id>.json
```

---

## 3. Phase C — 版本管理

規則與資料對應：

| # | 規則 | 實作 |
|---|---|---|
| 1 | 每次重新生成建立新版本 | `assets[*].versions[]` 追加 `AssetVersion`，不覆寫檔案 |
| 2 | 不覆蓋原始圖片 | `AssetVersion.file` 每版唯一（沿用現有 uuid 檔名） |
| 3 | 生成結果預設候選 | `status: "candidate"` |
| 4 | 提供「採用此版本」 | 新端點 `POST /api/projects/<pid>/assets/<asset_id>/versions/<version_id>/adopt` |
| 5 | 採用後更新 active | shot.`active_image_version = version_id`；原 adopted 版 → `superseded` |
| 6 | Workbench 與 Canvas 共同讀已採用版 | 兩邊 UI 都讀 shot.`active_image_version` 對應的 asset version |
| 7 | 支援版本回復 | 「恢復舊版」＝把該舊版設回 `adopted`，新舊都保留 |
| 8 | 候選版不影響正式影片 | compose/ffmpeg 合成流程（`app.py:1312 _compose_clips`、`app.py:1330 _compose_run`）只取 `active_*_version`，無視 `candidate` |

**首次產圖預設採用**：為不破壞既有「產圖即見」體驗，某 shot 尚無 `active_image_version` 時，第一次產出的版本自動設為 `adopted`；之後再產都是 `candidate`。

**狀態機**：`candidate → adopted → superseded`；另可 `rejected`（使用者明確否決）。

> **B1＋C1a 中間態（本階段）**：不引入全域 `assets`/`prompt_versions` 登錄，改以 **shot-local 版本陣列**（`shot.image_versions[]/video_versions[]/audio_versions[]` + active 指標 `image`/`video`/`audio`）實作，欄位見 `canvas_adopt_writeback.md` §2.2。冪等性以 `asset_version_id`/`generation_id` 判斷（不以 `output.file`）；採用歷史版本可更新 active；metadata 依模型實際能力保存、不捏造。Phase C 完整版（全域登錄）上線時，把 shot-local 陣列機械式提升為 `assets[asset_id].versions[]`，前端與 adopt 端點語意不變。

---

## 4. Phase D — UI/UX

### 4.1 Canvas 圖片節點新增

- 「目前採用版本」縮圖 + 「候選版本」縮圖（並排）。
- 版本歷史面板：每版顯示縮圖、時間、provider/model、prompt 版本、狀態。
- 動作列：**採用此圖片**、**恢復舊版本**、**否決**。
- 節點角落顯示生成來源與模型（來自 `AssetVersion.provider/model`）＋ prompt 版本連結。

### 4.2 Workbench 分鏡卡新增

- 顯示**目前正式採用圖片**（`active_image_version`）。
- 若存在較新 `candidate` → 顯示「有新候選圖片」徽章。
- **查看版本歷史**（與 Canvas 共用同一資產歷史）。
- **跳轉至對應 Canvas 節點**（由 shot_id → node_id 反查，深連結 `?pid&node=<nid>`）。

### 4.3 鐵則

> **不得因同步而重新呼叫付費圖片生成 API。** 所有「同步/採用/回復」都只是改指標欄位，不碰 `providers.image/video`。

---

## 5. Phase E — 資料安全與多人協作

### 5.1 本階段（不引入資料庫）

1. **專案層 OCC＋寫入鎖**：`plan.rev` 每次 `save_project` 遞增。所有 mutate 端點要求 body 帶 `rev`（或 `base_rev`），不符 → **409**（沿用 `_wb_conflict` 語意，`app.py:2138`）。
2. **寫入鎖**：`reach_video/store.py` 提供 per-project `project_lock(pid)`；mutate 端點在鎖內 `load_project` → 重讀 rev 檢查 → mutate → `save_project`。**rev 檢查與更新必須位於同一個原子操作範圍**（同一把鎖＋單次 load→save）；`os.replace` 只負責檔案層原子，**不足以單獨防止 lost update**。
3. 舊 client 相容：缺 `rev` 時仍允許（與現有測試相容），僅當 client 明確帶 `rev` 才做衝突檢查——**逐步收緊**。
4. `api_canvas_put` 補上 rev 檢查（目前最危險的缺口）。
5. **媒體範圍校驗**：`output.file` 需為本專案 `media_dir(pid)` 內合法 basename（`_MEDIA_NAME`，無路徑穿越），並實際存在；**禁止跨專案引用未授權素材**。
6. **不宣稱多人協作安全**：per-project ACL 未完成，本階段僅限「登入閘＋OCC 防覆寫」，不具正式多人協作安全等級。

### 5.2 資料分層（遷移方向）

| 層 | 內容 | 目前 | 目標 |
|---|---|---|---|
| Project-level | meta、`rev` | 混在 plan | 單一 project.json |
| Shot-level | shots、prompt_versions | 混在 plan | 每 shot 或 shots.json（獨立 rev） |
| Canvas layout | nodes/edges/viewport | plan.canvas | canvas.json（獨立 rev） |
| User-level prefs | 視窗、偏好 | 無/雜 | prefs.json（per-user，不進專案） |
| Media asset | assets 登錄 | 無 manifest | assets.json（獨立 rev） |
| Media file | 實體檔 | `data/media/<pid>/` | 不變 |

### 5.3 遷移方案（相容、不刪資料）

採**加法式惰性升級**（沿用既有 `_director` 舊版升級的模式，`app.py:1725-1738`）：

1. `schema` 由 `plan@1` → `plan@2`。
2. **shot_id 回填**：工作台 shot 若無 `shot_id`，首次 load 時生成穩定 id 並落盤（session 內 `shots[]` 由「整份」改為 `{shot_id, order}` 引用）。
3. **資產登錄回填**：既有 `shot.image` 字串 → 建一個 `assets[asset_id]`，單一 `adopted` 版本（file 沿用舊檔名，**不搬動/不刪檔**）。
4. **Canvas 節點回填**：由 `canvas_sources` 既有的 `node_ids[]` 順序，反推 node ↔ shot 對應並寫入 `shot_id`；無法確定的節點 `shot_id=null`（安全）。
5. **跨專案媒體修正**：偵測 `output.url` 的 `pid` 與專案 id 不符者，標記或重新對映到正確專案（唯讀報告，不擅自改檔）。
6. **`rev` 初始化**：`plan.rev = 0`，首次寫入後遞增。

**向下相容**：所有新增欄位皆為增量，`plan@1` 的讀取路徑（`store.py:34 load_project`）仍可讀，舊欄位（`shot.image` 字串）在過渡期保留為相容別名，直到 UI 全切。

---

## 6. 需要修改的檔案清單

**後端（Python）**

| 檔案 | 變更 |
|---|---|
| `reach_video/store.py` | 加 `plan.rev` 遞增、`load_project` 惰性升級 hook、`assets` 登錄讀寫、每區塊 save helper |
| `reach_video/pipeline.py` | `make_plan` 產出 `plan@2`、`shots` 帶 `shot_id` |
| `reach_video/assets.py`（新增） | `AssetVersion`/`MediaAsset` 資料結構、adopt/revert、候選版判定 |
| `app.py` | shot_id 回填、`_wb_canvas_nodes`/`_wb_sync_existing` 改 shot_id 對應、`_save_generated_image` → 登錄 asset、`api_canvas_put` 補 rev、adopt/revert 端點、compose 只讀 active 版、跨專案媒體修正 |

**前端（JS）**

| 檔案 | 變更 |
|---|---|
| `static/workbench.js` | 分鏡卡顯示採用圖＋候選徽章＋歷史＋跳轉 |
| `static/canvas.js` | 節點版本面板＋採用/回復/否決＋來源資訊 |
| `static/api.js` | 新增 adopt/revert/history API 呼叫 |

**測試**

| 檔案 | 變更 |
|---|---|
| `tests/test_versions.py`（新增） | 版本管理（候選/採用/回復/不覆蓋） |
| `tests/test_concurrency.py`（新增） | OCC（409、多分頁） |
| `tests/test_workbench.py`、`tests/test_canvas.py` | 既有回歸，改 shot_id 對應後的斷言 |
| `tests/e2e_workbench.spec.js` | 新增「採用/回復」E2E 步驟 |

---

## 7. 分階段實作計畫

| 階段 | 內容 | 驗證門檻 |
|---|---|---|
| **B1** | schema v2 + `shot_id` 回填 + Canvas 節點 `shot_id` 反引（同步改為引用式） | 既有 110 單元 + 22 E2E 無回歸；重排/插刪不誤連 |
| **C1** | `assets`/`AssetVersion`/`PromptVersion` + adopt/revert 端點 + compose 只讀 active | 版本測試全過；候選不進正式合成 |
| **D1** | Canvas 版本面板 + Workbench 分鏡卡顯示/跳轉 | E2E 覆蓋採用→兩端一致、回復→兩端一致 |
| **E1** | 專案層 `rev` OCC（canvas/所有 mutate 端點）+ 跨專案媒體偵測 | 併發測試（409）過；無額外付費呼叫 |
| **F1** | 全量回歸 + 文件 + 發布 | 全綠；舊專案惰性升級後正常載入 |

---

## 8. 風險與回滾方案

| 風險 | 衝擊 | 緩解/回滾 |
|---|---|---|
| shot_id 回填時 node↔shot 錯配 | 同步錯位 | 回填採「能確定才回填、否則 null」；錯配不刪任何資料；`canvas_sources` 保留原始 `node_ids` 供對照 |
| 版本化使 project JSON 變大 | 載入變慢 | 版本僅存 metadata（縮圖走 media 檔）；後續可拆 assets.json |
| OCC 收緊造成 409 UX 摩擦 | 使用受阻 | 缺 `rev` 時先放行（相容），UI 逐步帶 rev |
| 跨專案媒體修正誤判 | 誤改正式資料 | 本階段僅**偵測＋報告**，不自動改檔 |
| 遷移出錯 | 舊專案打不開 | `plan@1` 讀取路徑保留；升級採原子寫＋寫前備份 `.bak` |

**回滾總則**：所有變更皆加法式、不刪檔、不搬動既有 media；任一階段可停在 `plan@1` 相容層，`git revert` 單一 commit 即回。

---

## 9. 驗收測試清單

對應任務書 §8，逐條可測：

1. Workbench 產圖後送入 Canvas → 節點帶 `shot_id`、引用同一 asset。
2. Canvas 對該節點生成新候選圖片 → `versions[]` 追加 `candidate`，原 adopted 不變。
3. 未採用候選時，Workbench 仍顯示正式（adopted）圖片。
4. 採用 Canvas 候選後 → Workbench 分鏡卡同步更新為新圖。
5. 恢復舊版本 → 兩介面都更新回舊圖。
6. 多次送入 Canvas → 不建重複節點（既有 `already`/`content_hash` 冪等保留）。
7. Canvas 自訂節點（`shot_id=null`）不被分鏡同步破壞。
8. 刪除 Canvas 節點 → 不誤刪 Shot 或 asset 版本。
9. 舊專案（`plan@1`）惰性升級後正常載入、歷史不丟。
10. 全程無額外付費 API 呼叫（同步/採用/回復皆純指標變更）。
11. 重啟服務後版本紀錄一致（持久化在 project JSON）。
12. 既有 110 單元測試 + Workbench E2E 22/22 無回歸。
13. 併發：兩 client 帶同一 `rev` 寫 canvas → 其一得 409。

---

## 10. 附錄：新增 API 設計

```
POST /api/projects/<pid>/assets/<asset_id>/versions/<version_id>/adopt   # 採用
POST /api/projects/<pid>/assets/<asset_id>/versions/<version_id>/reject  # 否決（可選）
GET  /api/projects/<pid>/assets/<asset_id>                              # 版本歷史
GET  /api/projects/<pid>/shots/<shot_id>/nodes                          # shot→canvas node 反查（跳轉用）
PATCH ... 現有 mutate 端點均加 body.rev（OCC）
```

---

## 11. 決策（已裁示定稿）

1. **`plan.shots[]`（studio 流程）與工作台 shot 是否在本次合併？** → **不**。本階段只統一「工作台 shot ↔ Canvas」，`plan.shots[]` 暫不納入採用目標；adopt service 保持 UI-agnostic，保留 Studio 日後擴充（裁示一）。
2. **首次產圖是否自動採用？** → **是**（保持現有「產圖即見」體驗），之後再產才變候選。
3. **Scene 實體是否本階段引入？** → **否**（YAGNI）。另依裁示補充：分鏡音訊＝單鏡台詞/口白（裁示二）、分歧改欄位級（裁示三）、Canvas I2V 保留上游圖（裁示 §2）等，詳見 `canvas_adopt_writeback.md`。
