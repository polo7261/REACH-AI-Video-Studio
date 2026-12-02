# M3 追蹤（本輪不修）

## M3-09：無 ID proposal 重送 → 重複實體
- 現況：`apply_proposal` 對無 `shot_id` 等欄位的提案實體一律視為新建立（`new_id(prefix)`）。
  同一 turn 重複套用（或 UI 重送）會再新增一批重複實體。
- 影響：低（套用鈕套用後依收據隱藏），但 API 層重送無防護。
- 建議：turn 上記錄已簽發 id（proposal → 實際 id 對照），重複套用帶同 turn 提案時比對去重，
  或套用完成後將 turn 標記為 `applied` 並拒絕再套。

## M3-10：daemon worker 中斷 → turn 永遠停在 running
- 現況：`start_turn` 以 `threading.Thread` 跑 turn；進程重啟／worker 未捕捉的例外漏改狀態時，
  turn 永遠 `running`，UI 會無限輪詢（openConv 續接輪詢）。
- 建議：啟動時掃描 `running` 且超過時限（如 10 分鐘）的 turn → 標記 `failed`（error="stale_worker"）；
  worker try/except 兜底已存在者，補足讓「未捕捉例外」也落入 failed。
