# S2a r3-verify（Codex r3）——定向確認，只驗這 2 項，不再擴大範圍

背景：s2a/impl 逐路由授權矩陣（tests/test_authz_matrix.py）經 r1、r2 兩輪，剩 2 個 P2。
本輪只確認這 2 項是否關閉，以及 ALLOW_400 白名單是否合理。其他問題只記錄、不影響判定。

## 待驗項 1（r2 P2-①：矩陣成功回應的斷言不夠嚴）

r2 指控：[tests/test_authz_matrix.py] 的成功分支只排除 403/404，400、401、429、500 都會通過。

已修（D48）：
- `ALLOW_400` 白名單集中定義在檔案開頭（(rule, method) → 原因），非 GET 路由回 400 時必須在白名單內，否則 fail。
- 401、403、404、5xx 一律 fail（assertEqual/assertTrue 嚴格斷言）。
- GET 路由成功分支必須嚴格 2xx；外部依賴全部 mock（providers.video_poll、providers.image、providers.chat、providers.video_create、providers.tts 都在 setUpClass patch、tearDownClass stop）。
- 自我測試 `test_matrix_fails_on_authz_regression`：用 mock.patch.dict 把 api_projects 換成回 401 與 500 的殘缺 handler 各跑一次矩陣，斷言兩者都必擲 AssertionError（防止矩陣鈍化）。

驗證要求：
1. 檔頭 ALLOW_400 白名單的設計是否合理（集中、有原因欄、GET 不得用）。
2. 自我測試是否真的能在授權回歸時讓矩陣失敗。
3. 標示：**P2-①已關閉／未關閉**。

## 待驗項 2（r2 P2-②：viewer 預檢仍觸發寫檔）

r2 指控：app.py api_job_status 在 write 檢查前呼叫 load_project()，未遷移專案會觸發 _migrate_plan 落盤（viewer 隱性寫）。

已修（D48）：改用 raw 讀 `_project_ws()`（唯讀、不觸發遷移）取得 workspace_id → `_user_can_write()` 判斷 write 權限 → 通過後才允許後續 _job_* 內的 load_project()（含惰性遷移）。另有新測試 `test_viewer_job_get_leaves_data_untouched`：viewer GET /api/jobs/<jid> 前後，REACH_DATA_DIR 下所有檔案的 mtime_ns 與 sha256 必須完全不變。

驗證要求：
1. 這個修法是否真正消除 viewer 的隱性寫（raw 讀路徑本身不得有任何落盤副作用）。
2. 全面檢查：`rg -n "load_project\(" app.py` 共 68 個呼叫點——唯一在授權判斷之前的就是 api_job_status 這處（已修）；其餘 67 個都在 _ws_enforce hook 授權之後（mutate 類為「鎖內重讀＋reverify」編號13 模式、read 類已由 hook 預檢）。請抽查這個分類是否成立，特別是 app.py:3897（report handler 開頭的 load_project）與 app.py:878（_ws_reverify 包住的 load_project）。
3. 標示：**P2-②已關閉／未關閉**。

## 輸出格式

- 逐項標示「已關閉／未關閉」＋一句理由。
- 允許附帶非阻塞備註（P3 以下），但不得改變本輪判定。
- 最後一行必須輸出：`VERDICT: PASS` 或 `VERDICT: FAIL`（兩項全關才 PASS）。

## 可審檔案

- app.py（重點 api_job_status 約 L1549–1580、_user_can_write 約 L174–182、_project_ws、_build_report 約 L3837–3905）
- reach_video/store.py（JOB_TERMINAL_STATES 約 L223）
- tests/test_authz_matrix.py（整份：ALLOW_400、_fire、_body_for、_fixture、自我測試、無痕測試）
- tests/test_s2_personal_ws.py（併發 personal workspace 建立的 Barrier 測試）

規則：全程唯讀，不得修改任何檔案或 DB。
