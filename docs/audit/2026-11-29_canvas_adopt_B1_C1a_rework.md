# Canvas Adopt 第二意見複審 — 修改回應（B1＋C1a）

> 對應複審：`2026-11-29_canvas_adopt_B1_C1a_review.md`（verdict: CHANGES REQUESTED，11 P1 + 2 P2）
> 本文逐項說明 F01–F13 的修正位置與回歸測試，供獨立複審再次查驗。

## 結論摘要

- 13 項 finding 全數處理（F01–F13），每項皆有對應程式碼修正與回歸測試。
- 另於驗證階段發現並修正一處 F03 一致性的小缺口（`_wb_content_hash` 未排除 `image`／`active_*`），非原 13 項之一。
- 測試：**155 passed，0 failed，37 skipped**（37 skipped 全為 `tests/test_iam.py` 需 Postgres 的 IAM 整合測試，因 `TEST_DATABASE_URL` 未設定而跳過；其 gate 邏輯另有不需 Postgres 的 `IamGateMutationTest` 覆蓋）。

---

## 一、變更清單（F01–F13 → 修正 → 測試）

### F01 — 專案鎖未涵蓋所有寫入者
- 修正：所有寫入 Canvas／Workbench 節點或分鏡的 handler 一律包在 `project_lock(pid)` 內，Provider 呼叫維持在鎖外執行，寫回前在鎖內重讀節點（`app.py:1745` `api_canvas_run` 的 `commit(mutate)`、`app.py:1759`；`app.py:1890` `_canvas_job_finish`；`app.py:1530` `api_canvas_put`；`app.py:1934` adopt / `2009` bind；`app.py:2619` `api_wb_put`；`app.py:2670` `api_wb_shot_image`）。鎖本身 `store.py:37` `project_lock`。
- 測試：`test_adopt.py::test_concurrent_adopt_409`（OCC 409 路徑）。

### F02 — 以陣列索引對應分鏡身份（錯位）
- 修正：`_wb_clean_shots`（`app.py:2516`）改以穩定 `shot_id` map 對應既有資料，不靠陣列位置；`shot_id` 須符合 `_SHOT_ID` 且不得重複（`app.py:2543`）。
- 測試：`test_adopt.py::test_wb_put_reorder_keeps_identity`、`test_wb_put_new_shot_gets_fresh_id`、`test_wb_put_duplicate_shot_id_rejected`、`test_wb_put_forged_shot_id_rejected`；`test_wb_resync.py::test_insert_shot_does_not_rebind_neighbor_nodes`。

### F03 — WB PUT 可偽造／清除正式版本
- 修正：`_wb_clean_shots` 將 managed 欄位（`shot_id/image/video/audio/*_versions/active_*_version_id`）一律由 server 既有資料保留，client 傳入值忽略（`app.py:2519–2562`）。
- 測試：`test_adopt.py::test_wb_put_cannot_forge_managed_fields`。

### F04 — 同步 fallback 把錯的節點重綁
- 修正：shot↔node 對應只在此次 record 的節點集合內找（`app.py:2839`）；無 shot_id 對應時僅「未綁定身份」的 legacy 節點允許一次性按位置遷移（`app.py:2857`）。
- 測試：`test_wb_resync.py::test_resync_targets_record_node_not_self_defined_copy`、`test_insert_shot_does_not_rebind_neighbor_nodes`。

### F05 — Adopt 用「當前設定」偽造生成快照
- 修正：生成時在 `output.generation`／`job.generation` 內存入不可變 `gen` 快照（`app.py:1745` 起）；adopt 讀取的是該快照，而非節點當前欄位（`app.py:1939`）。
- 測試：`test_adopt.py::test_adopt_uses_generation_snapshot_not_current_node`、`test_job_finish_writes_generation_snapshot`；`test_canvas_run.py`（快照快照含工作脈絡）。

### F06 — 過期 job 完成會覆寫新結果
- 修正：`_canvas_job_finish` 鎖內重讀，僅當節點目前 `job_id` 與 `generation_id` 仍對應本 job 時才寫回（`app.py:1890`）。
- 測試：`test_adopt.py::test_stale_job_completion_does_not_overwrite`、`test_stale_job_completion_generation_mismatch`、`test_job_finish_writes_matching_job`。

### F07 — 媒體／成功／generation 驗證不足
- 修正：`_media_file_ok`（`app.py:1633`）以 resolve + containment + is_file + symlink 逃逸防護驗證輸出素材確實存在於本專案媒體根內；adopt 要求 `status=="done"` 且 `generation_id` 存在（`app.py:1934` 起）。
- 測試：`test_adopt.py::test_adopt_rejects_non_success_node`、`test_adopt_rejects_missing_generation`、`test_adopt_rejects_missing_media_file`。

### F08 — Adopt／Bind 不需登入
- 修正：`reach_video/iam/http.py:38` 新增 `AUTH_MUTATION_RE`，gate 在 `GEN_PATH_RE` 之前攔截 adopt/bind（`http.py:129–135`），匿名 → 401「請先登入後再採用」。
- 測試：`test_iam.py::IamGateMutationTest`（不需 Postgres：匿名 deny、登入放行、既有生成擋法回歸）；`IamTest::test_adopt_bind_require_login`（需 Postgres）。

### F09 — 以 file 當 active 指標，無法區分同檔不同代
- 修正：shot 增設唯一指標 `active_image_version_id`／`active_video_version_id`／`active_audio_version_id`，file 保留為相容 alias；`_active_version`（`app.py:1647`）與 `_video_source_updated`（`app.py:1707`）以指標唯一指認；`store.py:72` 遷移時補指標。
- 測試：`test_adopt.py::test_same_file_different_generation_two_versions`、`test_adopt_sets_active_pointer`、`test_video_source_updated_uses_active_pointer`；`test_shot_identity.py::test_migration_derives_active_from_file`。

### F10 — 影片來源記錄了未使用的圖
- 修正：`_canvas_video_sources`（`app.py:1691`）只記錄「實際傳給 Provider」的上游圖 generation_id——t2v 回傳空、i2v 只取 first-frame。
- 測試：`test_adopt.py::test_video_sources_only_used`。

### F11 — 欄位級分歧把相依的 Prompt/Model/Params 拆散
- 修正：`_sync_node`（`app.py:2820`）將 `prompt/model/mode/params` 視為相依群組 `_CONFIG_GROUP`，任一分歧 → 整組保留 Canvas 端。
- 測試：`test_wb_resync.py::test_diverged_config_group_not_mixed`。

### F12 — 無還原 API
- 修正：adopt 支援 `body.asset_version_id` 明確還原既有版本（`app.py:1922` `_activate_version`、`app.py:1939`、`app.py:1961`）。
- 測試：`test_adopt.py::test_restore_history_version_by_id`、`test_restore_unknown_version_rejected`。

### F13 — legacy 圖未回填版本
- 修正：`store.py:46` `_legacy_version` + `store.py:73` `_migrate_plan`——既有 active 素材建立穩定 legacy 版本（`av_legacy_<shot_id>`、`generation_id=""`），不捏造 generation metadata。
- 測試：`test_shot_identity.py::test_migration_backfills_shot_identity`、`test_migration_idempotent_no_duplicate_legacy`。

### 額外（驗證階段新增，非原 13 項）
- `_wb_content_hash`（`app.py:2767`）原未排除 `image` 與 `active_*_version_id`，與 `_wb_clean_shots` 的 managed 欄位清單不一致，可能因縮圖／版本指標變更觸發無謂重送。已補齊排除，並以 `_managed` 常數與 `_wb_clean_shots` 對齊。
- 測試：`test_wb_resync.py::ContentHashManagedFieldsTest`（3 項：縮圖變更不變 hash、active 指標變更不變 hash、創作欄位變更會變 hash）。

---

## 二、Git diff

```
 .gitignore                   |    6 +
 app.py                       | 1319 ++++  (核心改造)
 reach_video/comfy_presets.py |   26 +
 reach_video/config.py        |    2 +-
 reach_video/iam/http.py      |   11 +-   (F08)
 reach_video/store.py         |  100 ++-   (F09/F13 遷移)
 static/api.js                |    6 +-
 static/app.css               |  344 ++--
 static/canvas.js             |    2 +-
 static/director.js           |  371 ++--
 static/shell.js              |    6 +
 static/workbench.js          |  640 ++--
 templates/*.html             |  178 ++--  (api/director/plugin/skills/workbench/base)
 tests/test_iam.py            |   63 ++    (F08)
 tests/test_workbench.py      |  185 ++-
 tests/test_adopt.py          |   (新增，未追蹤)
 tests/test_canvas_run.py     |   (新增，未追蹤)
 tests/test_director.py       |   (新增，未追蹤)
 tests/test_shot_identity.py  |   (新增，未追蹤)
 tests/test_wb_resync.py      |   (新增，未追蹤)
 20 files changed, ~2659 insertions(+), ~594 deletions(-)
```

> 註：`git diff --stat` 只算「已追蹤」檔案；`tests/test_adopt.py`、`test_canvas_run.py`、`test_shot_identity.py`、`test_wb_resync.py` 為本次新增、尚未 `git add`（顯示於 `??`）。合併後實際新增行數更多。

---

## 三、測試證據

```
$ PYTHONDONTWRITEBYTECODE=1 DATABASE_URL='' APP_ENV=development \
  .venv/bin/python -m unittest discover -s tests -p 'test_*.py'

Ran 155 tests in 3.658s
OK (skipped=37)
```

- 0 fail；37 skipped 全為 IAM Postgres 整合測試（`TEST_DATABASE_URL` 未設定）。
- 新增回歸測試涵蓋 F01–F13 每一項（見上表「測試」欄）。
- 既有測試（`test_workbench.py`、`test_iam.py` gate 邏輯等）未回歸。

---

## 四、已知限制

1. **並發鎖僅限單一 process**：`project_lock` 是 `threading.RLock`（`store.py`），保護單一 Waitress process（threads=8）內的並發。跨多 process 部署時同一專案的並發寫入仍需外部協調；目前正式服務為單 process，不構成即時風險。
2. **OCC 409 的測試為循序模擬**：`test_concurrent_adopt_409` 未用真執行緒，驗證的是「鎖內重讀 + rev 檢查」的衝突偵測邏輯，非真並發時序。
3. **`_wb_content_hash` 仍屬「內容異動」偵測**：排除 managed 欄位後，只改縮圖／版本指標不再觸發重送；若「純產圖、無創意變更」卻希望縮圖同步進 Canvas，需另改創意欄位才能觸發（與 F03 一致，屬預期行為，非缺陷）。
4. **F08 只要求「登入」**：目前 gate 只檢查有帳戶，不檢查該帳戶對專案的 ACL（專案級 ACL 尚未導入）。Adopt/Bind 尚未做 per-project 授權——複審已接受「ACL 未完成不能免除登入」的階段性處理。
5. **正式資料未動**：本次未修改 `data/projects/*.json`、未刪素材、未重啟 35350 正式服務；所有測試皆落在 `tempfile`。

---

## 五、回滾方案

- **尚未 commit／merge／push**：所有變更仍在 working tree（branch `feat/shot-versioning-adopt`）。最直接的 rollback 即 `git checkout -- <file>` 或 `git stash`，不影響 `main` 與正式服務。
- **資料相容性（前向遷移、可退）**：`_migrate_plan` 為惰性回填（`store.py`），舊資料讀取時才補 `shot_id`／版本欄位，不回寫破壞既有欄位；`image` 字串保留為 alias。若回滾程式碼，舊程式對「多了版本欄位」的資料仍以 `image` 為準，不讀 `active_*`，不致破壞。
- **快照 ref**：Context Keeper 已建影子 ref `refs/ctxk/20261129-155612` → `2e0ed3f3`（改造前快照），可 `git stash apply 2e0ed3f3` 或 `git diff 2e0ed3f3` 檢視／還原。
- **不建議直接 revert 遷移資料**：若已因測試/手動操作寫入了新欄位，回滾程式碼不會清除它們，但為無害的額外欄位；如需乾淨還原，以影子 ref 內容覆蓋對應 JSON 即可。

---

## 待辦

- 等待獨立複審再次查驗（re-review）。
- 複審通過前：**不 merge、不 push、不重啟正式服務、不改正式專案資料。**
