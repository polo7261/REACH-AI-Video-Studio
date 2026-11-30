# S2a-impl 審查存證：Codex r3-verify（omp，2026-11-30）

- 審查者：codex exec（全唯讀，未修改檔案/DB）
- 範圍：定向 2 項（r2 P2-①矩陣成功分支嚴格化＋自我測試；r2 P2-②api_job_status raw 讀預檢不落盤）＋ALLOW_400 白名單合理性
- focus 檔：.scratch/s2a-review-focus-codex-r3.md
- 驗證：Python 195 tests OK（skipped=2，reach_iam_test_s2a）＋ node 42/42＋矩陣 10 tests OK

## Codex r3 結論原文（/tmp/s2a-codex-r3.log L4908–4925，tokens used 122,581）

```
社長，r3-verify 結果：**兩項 P2 均已關閉**。全程唯讀，未修改檔案或 DB。

- **P2-①：已關閉。** [矩陣斷言](/Users/sky/REACH-AI-Video-Studio-s2a/tests/test_authz_matrix.py:581)要求成功 GET 嚴格為 2xx；非 GET 僅接受 2xx 或白名單內的 400，401、429、5xx 均失敗。[自我測試](/Users/sky/REACH-AI-Video-Studio-s2a/tests/test_authz_matrix.py:621)確實替換 `api_projects`，分別注入 401、500，要求同一矩陣拋出 `AssertionError`。

- **P2-②：已關閉。** [api_job_status](/Users/sky/REACH-AI-Video-Studio-s2a/app.py:1563)先經 `_project_ws()` raw 讀取，再判斷 write 權限；viewer 直接返回，無法進入 job 推進或寫入 helper。[raw 路徑](/Users/sky/REACH-AI-Video-Studio-s2a/app.py:120)及 `load_job()` 都只有讀取；會觸發遷移落盤的 [load_project()](/Users/sky/REACH-AI-Video-Studio-s2a/reach_video/store.py:156)已不在該預檢路徑。抽查 `app.py:878` 與 report 開頭，分別已有 hook write／read 授權；目前實際剩 **67 個** `load_project()` 呼叫。

- **`ALLOW_400`：本輪用途合理。** [白名單](/Users/sky/REACH-AI-Video-Studio-s2a/tests/test_authz_matrix.py:22)共 13 項，以精確 `(rule, method)` 集中管理並附原因；GET 無法套用，預期拒絕的角色仍必須得到指定的 403／404。

P3 非阻塞備註：

- 部分白名單理由需校正：adopt 實際先因缺 `kind` 回 400；workbench image 缺 `prompt/desc`；provider DELETE 的 fixture 並非已證實的「內建不可刪」。
- 無痕測試有比較完整檔案集合、`mtime_ns` 與 SHA-256，但 fixture 已先載入／遷移，建議補上刻意保留的 legacy plan。
- 自我測試可再確認注入 handler 確實被呼叫，避免其他斷言失敗被誤認為成功偵測。
- report 通過 read hook 後仍可能觸發惰性遷移；本次結論僅涵蓋指定 job 預檢。

驗證包含四個指定檔案的靜態檢閱、AST 解析及純記憶體探針：36 組狀態碼、自我測試 401／500、viewer 提前返回均符合預期；未執行會寫檔或變更 DB 的完整整合測試。

VERDICT: PASS
```
