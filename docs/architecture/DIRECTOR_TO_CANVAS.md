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
          changed = spec.fields - node._diverged_fields
          update(node, changed)                                   → updated
          if node._diverged_fields ∩ spec.changed_fields:         → conflict（列入 Diff，不覆寫）
          if node.output and spec 影響生成結果: mark node.stale=true（保留 output，不刪）
  removed shots → 節點標 orphaned=true（不刪除；使用者決定）
  record(binding, plan_rev, content_hash)
```

- **重複執行**同一 plan revision 且內容相同 → 全部 `skipped`，不新增節點（沿用 `_ingested` + `content_hash` 判斷）。
- 節點 id 由 `binding.node_map` 決定，不依陣列位置（避免 F04 類錯配）。
- 版面：新節點放在既有節點下方（沿用 `_wb_canvas_nodes` 的 y0 規則），不移動使用者已排版的節點。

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
