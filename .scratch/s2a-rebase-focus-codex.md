# S2a rebase 定向確認（Codex）——只看這次 rebase 的合併語義，最多 2 輪

背景：`s2a/rebase`（f98419b，3 commits）rebase 到 `origin/main`=5608279（feat(home): 首頁分區）。
git 自動合併**零文字衝突**，但 main 的 home-split 主要動 `reach_video/store.py`（list_projects 摘要），
S2a 動 `app.py` 的 /api/projects（workspace 過濾）——請驗證**合併後語義**正確。

## 驗收點（只有這 3 點）

1. **列表先依 workspace 過濾，再（跟著已過濾列表）回傳首頁摘要**：
   `app.py` 的 `api_projects`（約 L815）先 `_visible_wids()` → `?workspace_id` 縮限 →
   `projects = [p for p in projects if p.get("workspace_id") in wids]`；`store.list_projects()`
   逐專案算摘要（creation_source、canvas_has_content、shots/wb/images/videos、cover/cover_video、
   workspace/restore_sid/restore_conv 路由三欄，另有 S2a 加的 `workspace_id` 欄）。
   確認：回傳給 client 的每個 project 都同時帶齊摘要與 workspace_id，且未授權專案的任何欄位不會洩漏。
2. **project_route 的導向不能繞過授權**：摘要的 `workspace/restore_sid/restore_conv` 來自
   `store._routing(plan)`（純讀決策表 §2）；前端 `static/project_route.js` 用這些欄位導向目標頁，
   而所有目標 API/頁面仍各有 `@ws.requires`／`_ws_enforce` 授權。請抽查導向目標
   （workbench/canvas/director/studio 的恢復入口）沒有無授權的新端點或捷徑。
3. **摘要計算本身是純讀**（main 的 R8 承諾）：`list_projects()`、`_routing()`、`_summary_cover()`、
   `_cross_source_counts()` 不得有任何寫檔／寫 DB 副作用（不得呼叫 save_project／_migrate_plan／_atomic_write）。

## 輸出格式

- 逐點標示「**通過／不通過**」＋一句證據（檔案:行號）。
- 非阻塞備註（P3 以下）允許，但不改變判定。
- 最後一行輸出：`VERDICT: PASS` 或 `VERDICT: FAIL`。

## 可審檔案

- app.py（重點 api_projects 約 L815–847、_visible_wids、_project_ws、_ws_enforce 約 L73–117）
- reach_video/store.py（重點 list_projects 約 L373–415、_routing 約 L196、_summary_cover 約 L293、_migrate_plan）
- static/project_route.js、static/home.js（前端導向）
- tests/test_home_zones.py（R8 純讀案）、tests/test_authz_matrix.py（授權矩陣）

規則：全程唯讀，不得修改任何檔案或 DB。
