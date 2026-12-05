# M4 切分規劃：圖片生成與素材版本（2026-12-05）

來源：`docs/architecture/IMPLEMENTATION_ROADMAP.md` M4 段＋`MCP_TOOL_CONTRACT.md` §4.6/§7＋`DIRECTOR_PROJECT_ISOLATION.md` ProductionPlan。

## 現況盤點（證據）

| 項目 | 現況 |
|---|---|
| Model Registry | `reach_video/config.py` `PROVIDERS`：provider→`models[{id, kind, status, note}]`；`valid_choice()` 只比對 kind＋status≠license；`resolve()` 已是單一路徑（請求 > 專案 model_preferences > 全域 routing > 預設） |
| UI 模型來源 | 下拉已由 registry 組成（studio.js optgroup）——真正寫死的是**能力參數**：`CANVAS_RATIOS`、image size、影片時長、TTS 語者等 |
| AssetVersion | `_shot_version()`（app.py:2329）欄位完整（asset_version_id/generation_id/prompt/source_job_id/adopted_*）；workbench 圖已掛 `image_versions`＋`active_image_version_id`；**director 側（shots/characters）完全沒有** |
| 生成方式 | 多為同步 `providers.image()` 直呼（app.py:1213/1519/2576/3583）；只有 local wan/comfy 走 Job（JOBS dir＋STAB-01 GPU 併發＋orphan recovery） |
| 額度 | 未實作。Token 無生成額度（MCP_TOOL_CONTRACT §7：額度來自 ProductionPlan budget 或 token 試算額度）；`authorized_by` 未實作；director `production_settings` 是空 dict |

## 切分（每片一個 PR，可獨立驗收）

### M4-1：Model Registry `capabilities` ✅ 已完成（2026-12-05，PR #21）

- `config.py`：models[] 加 `capabilities`（image.sizes/max_refs、video.durations/i2v、tts.speakers；
  **未宣告＝寬鬆不擋**——自訂 provider、未實測模型預設寬鬆，避免過度宣告擋掉既有流程）；
  新增 `model_capability()`／`image_size_allowed()`。
- 內建宣告：minimax image-01／image-01-live `sizes`（本系統映射支援的 4 個）；其餘未宣告。
- `app.py`：5 個 image 呼叫點（角色設定圖×2、shot image、canvas run、workbench shot image）
  在 `providers.image()` 前預檢 → 422 `unsupported_capability`（**不呼叫 Provider**）。
- UI：`/api/config` 回 `ratios`＋`ratio_sizes`（原寫死於 canvas.js／studio.html）；
  canvas.js 比例面板改讀 config、模型不支援的比例 disabled；studio.js 建立表單選單由 config 填入。

### M4-2：分鏡圖／角色參考圖 Job 化＋AssetVersion

- director shots/characters 生成走既有 Job 管線（JOBS、STAB-01 併發、orphan recovery 全部現成）：
  - `POST /api/director/projects/<dp>/<entity_type>/<id>/image-jobs`：建立當下快照 prompt/refs/model（比照 turn 的 context_snapshot 慣例）
  - worker：`providers.image` → 存 `data/media/director/<dp_id>/` → 沿用 `_shot_version()` 欄位形狀（抽成共用 helper）掛到實體 `image_versions`，記 `source_job_id`＋`prompt_hash`
  - 選定：PATCH `active_image_version_id`（adopt）；比較＝列 versions＋縮圖
- 驗收：每張圖 `shot_id/character_id → job_id → prompt_hash` 可追溯；取消/重試沿用終態協定（§4 worker 終態協定已存在）。
- 檔案：**新** `reach_video/services/director_media.py`（app.py 已 4600 行，不再膨脹）、`app.py` routes、`static/director3.js` 生成區。

### M4-3：額度與預授權（approval_required）

- 資料模型：director `production_settings` 接 ProductionPlan 語義——`budget {gpu_seconds, cloud_cost_cap, max_jobs}`＋`approved_by/at`；IAM token 加小額「試算額度」（`token_allowance`）。
- 閘：所有 cost 型生成端點（image/video/tts 的 job 建立）先過 `authorize_generation()`——額度不足 → 402/422 `approval_required`，**不建 job、不呼叫 Provider**；job 記 `authorized_by: plan:<id>@rev | token_allowance:<id>`。
- UI：設定頁額度面板＋`approval_required` 提示。
- 切小：(a) 模型＋閘函式 → (b) 接端點 → (c) UI，可 2–3 個 PR。
- 驗收：未授權生成 Provider 呼叫數 = 0（mock 計數器）。

### M4-4：ComfyUI 實機驗證（需社長同意）

- `local-comfy-240` flux2-dev 產圖一次；未執行則標示未驗證（roadmap 原文）。

## 相依與順序

M4-1 → M4-2 → M4-3 → M4-4（job 建立點先用 capabilities 預檢、再套額度閘；實機最後）。

## 風險

1. **app.py 膨脹**：M4-2/M4-3 生成與額度邏輯收斂到 `services/director_media.py`（新模組），app.py 只留路由。
2. **AssetVersion 結構分岔**：legacy/workbench 既有消費者（package.py `_versions` 掃描、Canvas、`_wb_content_hash` 的 managed 欄位清單）——director 側必須複用同一欄位形狀，勿另創結構。
3. **閘的範圍**：不可做在 providers 層（會攔到 director turn 的合法文字模型呼叫）；只閘 cost 型生成端點。
4. **額度語義未定**：GPU 秒數/雲端費用的計價來源（本地實測秒數？provider 回傳用量？）——M4-3 動工前需向使用者確認最小可行版本（建議先做 max_jobs＋token_allowance，費用型暫記 0 不擋）。
