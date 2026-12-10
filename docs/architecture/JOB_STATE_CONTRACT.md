# Job 狀態契約（P0，2026-12-10）

來源：`docs/audit/2026-12-10_background-jobs-asis.md` 修訂 v2 §C／§D。本文件定義**對外穩定狀態碼**與既有實作的對應；
`unknown` 為 P1 才落地的新狀態，本文件先列出所有需配合修改的「二值假設點」。

## 1. 狀態碼（對外契約，不得更名）

| 狀態碼 | 中文顯示 | 意義 | 終態 |
|---|---|---|---|
| `queued` | 等待排程 | 已受理，尚未開始執行（含排隊等 GPU） | 否 |
| `running` | 執行中 | 已送達 Provider／地端服務 | 否 |
| `succeeded` | 已完成 | 結果已下載並寫回 job（是否成為分鏡正式版另見 §3） | 是 |
| `failed` | 已失敗 | 確認失敗。既有資料的 `error` 視為 `failed` 的同義值（相容保留，不改寫舊檔） | 是 |
| `cancelling` | 已提出取消 | = 規格中的 `cancel_requested`；沿用既有值，不更名 | 否 |
| `cancelled` | 已取消 | 取消已確認；之後到達的結果一律丟棄 | 是 |
| `unknown` | 狀態確認中 | **P1 新增**：HTTP Timeout／Server 重啟後無法確定遠端是否仍在執行。不得直接視為 failed | 否 |

終態集合以 `reach_video/store.py:580` `JOB_TERMINAL_STATES` 為準（cancelled/done/failed/succeeded/error）；`done` 為歷史值。

規則：
- HTTP Timeout ≠ 遠端停止 → P1 起進 `unknown`，由核對程序決定後續。
- 不顯示虛構百分比進度；只顯示狀態、Provider、已執行時間。
- 終態不可再取消（P0 已修：`app.py:1096-1097`）。

## 2. 「queued/running 二值假設點」清單（P1 加入 `unknown` 時的修改義務）

| # | 位置 | 現行假設 | P1 需改為 |
|---|---|---|---|
| 1 | `app.py:1132` `_job_apply`（1138） | 非 queued/running 即丟棄 updates | 允許 `unknown` 接受核對結果 |
| 2 | `app.py:1790` `_job_still_active` | 僅 queued/running 算進行中 | 加入 `unknown`（避免核對中結果被丟棄） |
| 3 | `app.py:1830`、`1845` 地端 worker 成功／失敗寫回 | 非 queued/running 不寫回 | 加入 `unknown` |
| 4 | `app.py:2187` `_job_finish_download` | 同上 | 加入 `unknown` |
| 5 | `app.py:1776` `recover_orphan_local_jobs` | 重啟把 queued/running/cancelling 標 error | 改標 `unknown`（地端→TTL 後 failed；cancelling→cancelled） |
| 6 | `app.py:1239` 專案 GET 的 active_video_jobs | queued/running/cancelling | 加入 `unknown` |
| 7 | `app.py:1877` `_video_claim` 進行中判斷 | 同上 | 加入 `unknown`（核對中不得重送） |
| 8 | `app.py:1096` 取消 | 終態清單 | `unknown` 可取消→`cancelling` |
| 9 | `app.py:1107` `_job_terminal_guard`、`1142` `_shot_job_failed` 觸發條件 | error/failed | 統一以 `failed` 為主，相容 `error` |
| 10 | `app.py:3045` `_canvas_job_finish` | error/failed | 同上 |
| 11 | `static/canvas.js:921` pollJob 完成判斷 | succeeded/error/failed | 加入 cancelled；unknown 續等 |
| 12 | `static/studio.js:487` waitJob | 已把 unknown 視為續等 | 無需改（已相容） |
| 13 | `static/studio.js:503` genAllVideos 判斷進行中 | queued/running | 加入 cancelling/unknown |
| 14 | `static/studio.js:189` 任務表顯示 | succeeded/error 兩色 | 依 §1 顯示中文狀態 |

## 3. 分鏡寫回規則（P0 已實作）

- 每個影片結果一律存成 `shot.video_versions[]` 一筆（`source_job_id`＝job id）。
- 只有當 `shot.video_job == job.id`（或 shot 尚無 video_job）才設為正式影片（`shot.video`、`active_video_version_id`、`status=video_ready`）。較舊任務晚到 → 只留版本，不覆蓋。
- 媒體寫入、job 終態、shot 回寫在同一個 `project_lock` 臨界區（雲端 `_job_finish_download`、地端 worker）。
- 啟動時 `repair_video_writebacks()` 補寫「job 已 succeeded、shot 仍指向它但未回寫」的不一致（冪等）。

## 4. 防重複提交（P0 已實作）

- 影片：`_video_claim` 在 `project_lock` 內同時檢查「進行中 job」與「送出中佔位 `video_pending`（TTL 300s）」並寫入佔位；Provider 呼叫結束後 finally 釋放。送出中的佔位連 `force` 也不放行。
- 產圖：`_image_busy_claim` 鎖內檢查＋標記 `image_busy`（TTL 600s）。

## 5. 讀取權限（P0 已實作）

- `GET /api/jobs/<jid>`：專案不存在／未標記工作區 → 404；非工作區成員 → 404；viewer 可讀不可推進。
