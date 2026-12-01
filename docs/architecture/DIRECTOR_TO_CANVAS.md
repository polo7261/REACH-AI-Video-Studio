# Director-to-Canvas Contract（M0 草案）

- 狀態：M0 草案，待審查
- 重用：`canvas_sources` 冪等（`_ingested`、`_record_source`）、節點身份欄位（`shot_id`、`_source_shot_id`、`_source_rev`）、分歧偵測（`_track_diverged` → `_diverged_fields`）、同步（`_wb_sync_existing` 的「只改未分歧欄位」規則）、AssetVersion（`_shot_version`）。

---

## 1. 前置條件

1. DirectorProject 有 `state=approved` 的 ProductionPlan（凍結 script/shots/characters/visual_bible revision 與預算）。
2. 使用者對目標 Canvas 專案有 `write`（S2 `authorize`）；目標可為新建或既有 Canvas 專案。
3. 計畫中每個 Shot 的模型能力已通過 Model Registry 驗證（首幀/尾幀/參考圖/秒數/解析度）。

## 2. Canvas Graph 結構

新增節點種類（擴充 `CANVAS_KINDS`；既有 `text/image/video/audio/compose` 不變）：

| kind | 角色 | 執行 |
|---|---|---|
| `source` | 來源文件/素材（唯讀） | 不執行 |
| `character_ref` | 角色參考圖（含已核准 AssetVersion） | 可執行 image 生成 |
| `scene_ref` | 場景參考圖 | 可執行 image 生成 |
| `storyboard` | 分鏡卡（文字＋縮圖，群組化該鏡節點） | 不執行 |
| `image` | 分鏡圖（既有） | Job |
| `video` | 分鏡影片（既有；i2v 時上游接 image） | Job |
| `audio` | TTS/配音（既有） | Job |
| `music` | 背景音樂 | Job |
| `sfx` | 音效 | Job |
| `subtitle` | 字幕（SRT/VTT 產生） | 本地 |
| `compose` | 合成（既有 FFmpeg） | 本地 |
| `output` | 最終輸出與 Timeline 入口 | 不執行 |

每鏡標準子圖：

```
character_ref ─┐
scene_ref ─────┼─▶ image(shot) ─▶ video(shot) ─▶ compose ─▶ output
storyboard ────┘                    audio(shot) ─┘   ▲
                                    subtitle ────────┘  music / sfx ─▶ compose
```

## 3. 節點身份欄位（Server 管理，client 不可改）

```jsonc
{
  "id": "N42", "kind": "image",
  "shot_id": "sh_3f9a1c0e7b21",
  "_source_shot_id": "sh_3f9a1c0e7b21",
  "_source_rev": 4,                       // 既有欄位：來源 shot revision
  "_director": {                          // 新增
    "director_project_id": "dp_…",
    "binding_id": "cb_…",
    "plan_id": "pp_…", "plan_revision": 3,
    "role": "shot_image",                 // shot_image|shot_video|shot_audio|character_ref|scene_ref|storyboard|music|sfx|subtitle|compose|output
    "spec_hash": "sha256:…"               // 由 Director 產生的節點規格雜湊
  },
  "_diverged_fields": ["prompt"]          // 既有：使用者在 Canvas 改過的欄位
}
```

`_clean_canvas` 必須把 `_director` 列入「伺服器管理欄位」保留（同 `shot_id` 處理方式）。

## 4. Build 演算法（冪等）

```
build(dp, plan@rev, target_canvas):
  binding = find(CanvasBinding where dp, target_canvas)          # 唯一鍵 (dp_id, canvas_pid)
  specs   = derive_node_specs(plan@rev)                           # 決定性：同輸入同輸出
  for spec in specs:
      node = binding.node_map[spec.shot_id][spec.role]
      if node is None:            create(spec)                    → created
      elif node.spec_hash == spec.hash:                           → skipped
      else:
          # F11：prompt/model/mode/params 是相依的 generation-config 群組（沿用 _wb_sync_existing 規則）
          if node._diverged_fields ∩ {prompt, model, mode, params}:
              → conflict（整組保留，不做逐欄混合；列入 Diff）
          else:
              update(node, 整組 generation-config) + 非群組欄位（title 等）  → updated
          if node.output and 生成設定有變: mark node.stale=true（保留 output，不刪）
  removed shots → 節點標 orphaned=true（不刪除；使用者決定）
  record(binding, plan_rev, content_hash)
```

- **設定群組**（審查 P2-6）：不得把 Director 的 model/params 與使用者手改的 prompt 混成未確認的設定；群組任一欄位分歧即整組進入衝突。
- **重複執行**同一 plan revision 且內容相同 → 全部 `skipped`，不新增節點（沿用 `_ingested` + `content_hash` 判斷）。
- 節點 id 由 `binding.node_map` 決定，不依陣列位置（避免 F04 類錯配）。
- 版面：新節點放在既有節點下方（沿用 `_wb_canvas_nodes` 的 y0 規則），不移動使用者已排版的節點。

## 4.1 跨檔案提交與中斷恢復（審查 P1-3）

Build 會寫兩份檔案（Director 的 CanvasBinding、Canvas 專案的節點），單檔原子寫不足以保證交易性。協定：

1. **鎖序**：一律依資源鍵字典序取鎖：`director:<dp_id>` → `project:<canvas_pid>`（字串排序，與既有 `_locks_for` 相同規則）；兩把鎖都持有後才開始寫。
2. **權威紀錄＝Canvas 專案內的 build journal**：`canvas.director_builds[op_id] = {binding_id, plan_revision, content_hash, state: pending|committed, node_ids_reserved, committed_at}`；`content_hash` 為該次 build 的節點規格雜湊，第 5 步判重使用。
3. 步驟（全部在雙鎖內）：
   1. 在 Canvas 專案寫入 journal `state=pending`，並**先保留**節點 id（`node_ids_reserved`，由 binding.node_map 推導，缺的才分配新 id）。
   2. 同一次 `save_project` 寫入節點（節點帶 `_director.op_id`）＋把 journal 改為 `committed`。→ **Canvas 檔是提交點**（一次原子寫）。
   3. 更新 Director 的 CanvasBinding（node_map、plan_revision）。此步驟失敗不影響正確性：binding 可由 Canvas journal 重建。
4. **恢復**：每次 build 或讀取 binding 前，以 Canvas 專案的 `committed` journal 與節點 `_director.op_id` 為準重建 binding.node_map；`pending` 而無對應節點的 journal 直接丟棄。節點查找一律依 `(_director.binding_id, shot_id, role)`，不依 binding 檔是否已更新 → 崩潰後重跑不會重建重複節點。
5. 並發：同一 binding 的第二個 build 在鎖外等待；取鎖後重讀 journal，若同 `(binding_id, plan_revision, content_hash)` 已 committed → 全部 skipped。

## 5. Diff Preview（劇本/分鏡修改後）

`POST /api/director/<dp>/canvas/<binding>/diff` 回傳：

```jsonc
{"plan_revision": {"from": 3, "to": 4},
 "created": [{"shot_id": "sh_…", "roles": ["shot_image", "shot_video"]}],
 "updated": [{"node_id": "N42", "fields": ["prompt"], "will_stale_output": true}],
 "conflicts": [{"node_id": "N43", "field": "prompt", "canvas_value": "…", "director_value": "…"}],
 "orphaned": [{"node_id": "N50", "shot_id": "sh_removed"}],
 "skipped": 31}
```

使用者在 UI 對每個 conflict 選「保留畫布」或「採用導演」；未選者預設保留畫布。

## 6. 生成鏈

| 情境 | 規則 |
|---|---|
| 從已選圖片續生影片 | video 節點上游 image 的 `selected` AssetVersion 作為首幀；記錄 `source_asset_version_ids`（沿用 `_shot_image_version_ids`） |
| 首幀/尾幀 | Shot 的 `first_frame_ref` / `last_frame_ref`；模型無尾幀能力 → 422 `model_unavailable`，不靜默忽略 |
| 角色參考 | 只有 `approved=true` 的參考圖可輸入；模型不支援參考圖 → 只注入 prompt_anchor 並在結果標示「無參考圖一致性」 |
| 能力驗證 | `model_capabilities`：`{i2v, t2v, first_frame, last_frame, ref_images_max, durations[], resolutions[], fps[]}`（新增於 Model Registry，取代 UI 寫死） |

## 7. 不可違反

- 不刪除任何既有 output、AssetVersion、影片檔；舊結果標 `stale`。
- 不覆寫 `_diverged_fields` 內的欄位，除非使用者在 Diff Preview 明確選擇。
- 不建立重複節點；不建立重複 compose 節點（沿用「併入既有 compose」規則）。
- 所有生成節點可追溯 `director_project_id + shot_id + plan_revision + node_id + job_id`。
