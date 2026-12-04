# M3 追蹤（本輪不修）

## M3-09：無 ID proposal 重送 → 重複實體
- ✅ 已完成（2026-12-05）：
  - `apply_proposal` 鎖內重讀 turn 收據：以「proposal 實際含內容的型別」為準，
    全部已套 → 409 `already_applied`（新建實體無 revision 可擋）；部分套用（其餘型別）仍允許。
  - 內容＋收據合併為同一次 `save_document`（原兩次：中間崩潰會「內容已套但無收據」，
    且一次 apply rev 跳兩級）；receipt.rev 即本次落盤後的最終 rev。
  - 測試：`tests/test_m3_services.py` `M3P09ReapplyTest` 3 例。
- 現況（原記錄）：`apply_proposal` 對無 `shot_id` 等欄位的提案實體一律視為新建立（`new_id(prefix)`）。
  同一 turn 重複套用（或 UI 重送）會再新增一批重複實體。
- 影響：低（套用鈕套用後依收據隱藏），但 API 層重送無防護。
- 建議：turn 上記錄已簽發 id（proposal → 實際 id 對照），重複套用帶同 turn 提案時比對去重，
  或套用完成後將 turn 標記為 `applied` 並拒絕再套。

## M3-10：daemon worker 中斷 → turn 永遠停在 running
- ✅ 已完成（2026-12-05）：
  - `director.recover_stale_turns()`：啟動時掃 `data/director/*.json`，仍 `running` 的 turn
    一律標 `failed`（`error=STALE_TURN_MESSAGE`、補 `finished_at`）；壞檔略過不擋啟動。
    `app.py` 啟動區接在 `recover_orphan_local_jobs()` 之後（模式相同：啟動當下不可能有活 worker，故不看時限）。
  - `start_turn`：`thread.start()` 失敗 → turn 當場標 failed 後再 raise。
  - `_run_turn`：失敗寫回包 try/except，連寫回都失敗時留 log（由下次啟動回收收尾）。
  - 測試：`tests/test_m1_director.py` `RecoverStaleTurnsTest` 5 例。

## r2 追蹤（2026-12-03，Codex r2 4×P2 完成後新增；不修）
- 跨檔 $ref 內層 reference context 錯誤：proposal 內容若為跨檔 $ref，套用階段的
  `_validate_proposal_blocks`／`_proposal_conflicts` 內層 reference context 解析會錯誤（仍會拒絕，
  不會誤套；但錯誤訊息不精確）。
- ✅ `fact_confirmed` schema 過寬：應只能由確認 API 產生；模型輸出若含 `fact_confirmed`
  應於套用前剝除（現況模型可自帶該欄位通過驗證）→ 已完成（2026-12-05）：
  `_apply_proposal_entities` 套用前經 `_strip_fact_confirmed` 剝除（chat apply 與 SKL-01
  匯入共用路徑）；確認 API（confirm_facts → upsert_entity）不受影響。
  測試：`tests/test_m3_services.py` `M3R2FactConfirmedStripTest` 2 例。
- ✅ M3-05 捨棄狀態未持久化：proposal 捨棄只在前端記憶，重新開啟對話會再次呈現操作按鈕
  （收據還原不含「已捨棄」狀態）→ 已完成（2026-12-05）：
  - 新增 `discard_proposal`（service）＋ `POST .../turns/<turn_id>/discard`（route）：
    捨棄狀態記在 turn `discarded_receipts`（與 applied_receipts 同構）；冪等（重複捨棄回 discarded=[]）。
  - director3.js 還原邏輯過濾已捨棄型別、顯示「已捨棄」提示、rest 加「捨棄提案」按鈕；
    shell.js 三語系新增 `dv3.discard`／`dv3.discarded`。
  - 測試：`tests/test_m3_services.py` `M3P05DiscardTest` 3 例；矩陣路由 pin 143→144。
- 內容與收據分兩次寫入：`apply_proposal` 先存內容再存收據（兩次 save_document）；
  中間崩潰會有內容已套但無收據——併入 M3-09 一併處理（單一寫入或補償）。
- M3-10（同上）。
- ✅ 已完成（2026-12-05）：新增公開兌換頁 `/redeem`＋`GET /api/auth/redeem/preview`
  （`http.py`、`service.preview_redeem`、`templates/redeem.html`、`static/redeem.js`）；
  邀請／重設信改附 `{base}/redeem?token=…` 連結（POST 說明保留）。D16a 宣告已補
  （`EXACT_PUBLIC`）。測試：`test_iam.py` 5 例＋`test_mail.py` 信內連結斷言。
