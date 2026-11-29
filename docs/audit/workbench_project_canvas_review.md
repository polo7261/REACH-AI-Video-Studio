# Workbench／Project／Canvas 資料關係與操作流程 — 審查報告

- 日期：2026-11-28
- 範圍：`app.py`（canvas 1438–1604、workbench 1824–2128）、`static/workbench.js`、`templates/workbench.html`、`static/app.css`、`reach_video/store.py`、`reach_video/pipeline.py`、`tests/test_workbench.py`
- 方法：全程唯讀審查（Phase A）；未呼叫付費生成、未刪資料、未改未提交檔案。
- 標記：✅ 已驗證（附 `file:line`）／🧩 推測（未經 runtime 觀察）。

---

## 1. 根本原因（Root Cause）

`Project`（`plan`）、`Work`（`session.title`）、`Skill Session`（`plan.workbench.sessions[sid]`）、`Script`、`Storyboard`、`Canvas` 之間的關係**實作上是正確分層的**，但存在四處資料風險：

1. **文件沒有身分與版本**：`Work`（session）沒有 `document_id`／`status`／`revision`。唯一類似欄位是 `rev`（樂觀併發計數器，`app.py:1837`），不是文件版本。因此「這份作品核准到第幾版」「這份文件屬於哪個專案」無從追蹤。
2. **送入 Canvas 不冪等**：`_wb_canvas_nodes()`（`app.py:2041`）每次呼叫都無條件 append「圖片→影片」節點並**新增一個 compose 節點**，重複點擊會產生重複節點與多個合成節點（台灣夜市畫布已累積 19 節點／22 邊為證）。
3. **跨專案輸出語意不安全**：`api_wb_to_project` 的 `mode=new` 預設 `moved=True`（`app.py:2113`），會**未經再次確認就把整個 Session 從來源專案搬走**；`copy=true` 才保留。跨專案「複製」也缺少來源關聯。
4. **Canvas API 會丟掉來源資訊**：`_clean_canvas()`（`app.py:1446`）以白名單重建節點，任何非版面欄位（含潛在的來源追蹤欄位）都會被丟棄；`api_canvas_put`（`app.py:1489`）整份替換 `plan["canvas"]`。

---

## 2. 修改前資料關係（現況，附證據）

```
Project (plan dict, data/projects/{pid}.json)
 ├─ id, title, idea, ratio, duration_seconds, stage, shots, script, clips…   （pipeline.make_plan）
 ├─ workbench.sessions[sid]            ← Skill Session  （_wb(), app.py:1827）
 │    ├─ title                         ← Work（作品名稱）
 │    ├─ skill / skill_name / models / gen_mode
 │    ├─ messages（AI 對話）
 │    ├─ script（劇本，純字串）
 │    ├─ shots（Session 私有分鏡表，_wb_clean_shots 清洗）
 │    └─ rev（樂觀併發計數器，非文件版本）
 ├─ shots[]                            ← 正式 Storyboard（plan.shots，欄位較完整）
 └─ canvas {nodes[], edges[], viewport} ← Canvas（_clean_canvas 白名單儲存）
```

- ✅ Session 存於 `plan["workbench"]["sessions"][sid]`：`_wb()` `app.py:1827`；`sid` 8-hex `app.py:1910`。
- ✅ `script` 為字串（`app.py:1911`）；`shots` 為 Session 私有，欄位 `title/desc/camera/prompt/negative/motion/seconds/image/status`（`_wb_clean_shots` `app.py:1877`）。
- ✅ 正式 Storyboard 是 `plan["shots"]`，由 `_wb_plan_shots()` 在建立專案時轉換（`app.py:2021`）。
- ✅ Canvas 存 `plan["canvas"]`，`PUT /api/projects/<pid>/canvas` 經 `_clean_canvas`（`app.py:1446`）儲存；節點白名單只有 `id/kind/title/x/y/prompt/model/mode/params/output/status/message/job_id`，**來源欄位一律被丟棄**。
- ✅ 無真實版本管理：`rev` 是每次寫入 +1 的整數計數器（`app.py:1962`），舊 session 可能是 `None`（台灣夜市 `456754b5`）。
- ✅ 重複節點風險已確認：`_wb_canvas_nodes` 無 dedup／冪等；`app.py:2064` 每次都新增 compose。
- ✅ `mode=new` 預設搬移：`moved = not body.get("copy")` `app.py:2113`；`copy=true` 才保留。

---

## 3. 10 項澄清問題的答案（Phase A）

1. **Skill Session 存哪裡？** `plan["workbench"]["sessions"][sid]`，落在 `data/projects/{pid}.json`。
2. **script / shots 的型別與歸屬？** `script` 是 Session 上的純字串；`shots` 是 Session 私有清單（`_wb_clean_shots` 清洗），建立專案時才轉成 `plan.shots`。
3. **Storyboard 是哪一份？** 正式 Storyboard 是 `plan["shots"]`；Session `shots` 是工作台草稿，兩者分離。
4. **Canvas 節點/邊存哪？** `plan["canvas"].nodes/edges`，由 `PUT .../canvas` → `_clean_canvas` 儲存。
5. **Workbench 如何產出 Canvas 節點？** `_wb_canvas_nodes()`：每鏡一對「圖片→影片」+ 一個 compose 節點。
6. **專案/工作階段切換機制？** `#wb-project` onchange 導航 `location.href`；`#wb-session` onchange 走 `openSession()`（`replaceState`，不整頁 reload）。
7. **版本管理？** 目前無文件版本，僅 `rev` 併發計數器。
8. **跨專案複製？** 只有 `mode=new` + `copy=true`（整份 session 複製），無 document 層級版本。
9. **重複節點？** 已確認存在（見根本原因 #2）。
10. **mode=new 預設行為？** 預設搬移（`moved=True` 除非 `copy=true`）— 這是本次要修正的風險。

---

## 4. 修改後資料關係（目標設計，Phase B/C 實作）

- **文件登錄直接掛在 session 上**：`ss["document"] = {document_id, project_id, source_session_id, revision, status, created_at, updated_at, [approved_revision, approved_at, approved_by]}`，隨 session 搬移，`_clean_canvas` 不碰它（避免白名單丟欄位）。
- **來源關聯獨立於 canvas**：`plan["canvas_sources"]`（清單）記錄 `source_project_id / source_session_id / source_document_id / source_revision / target_project_id / node_ids / created_at`，作為冪等鍵與跨專案來源追蹤。
- **狀態機**：`DRAFT → IN_REVIEW → APPROVED →（再次編輯）→ DRAFT`；`SUPERSEDED` 保留給被取代版本。核准（APPROVED）時 `revision += 1` 並蓋 `approved_revision/approved_at/approved_by`。
- **送入 Canvas 冪等**：以 `(source_document_id, source_revision, target_project_id)` 為冪等鍵；已送過即略過。`_wb_canvas_nodes` 重用既有 compose 節點（不再每次新增一個）。
- **跨專案安全複製優先**：`mode=other`（新加入）把來源複製到另一專案，**永不搬移來源**；`mode=new` 預設複製（`moved=false`），僅在明確 `move=true`（或舊 `copy=false`）時搬移。

---

## 5. 風險盤點（Before → After）

| 風險 | 修改前 | 修改後 |
|---|---|---|
| 重複節點 | 每次送都 append + 新 compose | 冪等鍵略過 + 重用 compose |
| 文件無身分 | 只有 `rev` | `document_id/revision/status` |
| mode=new 搬移 | 預設搬走 | 預設複製，明確確認才搬 |
| 來源資訊被 `_clean_canvas` 清掉 | 會 | 來源存 `plan["canvas_sources"]`（不在 canvas 內） |
| 舊資料相容 | — | 惰性補 `document`；舊畫布無 `canvas_sources`，首次升級後第一次重送仍可能多一組（一次性），之後冪等 |

---

## 6. 修改檔案清單（規劃）

- `app.py`：flask import 加 `g`；新增 document／canvas_sources helpers；`_wb_summary`、`api_wb_create`、`api_wb_put`、`_wb_canvas_nodes`、`api_wb_to_project` 修正；新增 `to-project/preview`。
- `static/workbench.js`：`updateHeader()` 重整；「送入 Canvas…」Dialog（來源資訊＋三目標＋預覽＋確認）；`doToProject` 支援 `other` 模式。
- `templates/workbench.html`：按鈕文字改「送入 Canvas…」（不寫死專案名）。
- `static/app.css`：補 Dialog 預覽所需樣式（`.wb-preview` 等）。
- `tests/test_workbench.py`：更新 move→copy 預設，並新增冪等／status／preview 測試。

---

## 7. Phase E 最終驗收（2026-11-28）

### 7.1 驗收期間發現並修復的缺陷（本階段唯一 source fix）

**Bug：`mode=other` 對「舊 Schema 來源」的惰性升級未落盤 → 跨專案重送會重複建立節點。**

- 根因：`api_wb_to_project` 的 `mode == "other"` 分支只在 `_ingested` 未命中時建立節點並 `save_project(tplan)`（只存目標），**來源 `plan` 未存回**。舊 session 首次 `mode=other` 時 `_wb_document()` 剛補的 `document` 只留在記憶體，下次重送會再生成新的隨機 `document_id` → `_ingested` 永不命中 → 重複節點（實測 13→25 節點）。
- 修復：在 `_ingested` 早回傳之前補 `save_project(plan)`（`app.py:2258` 註解已標明），使舊 session 首次跨專案送出即把惰性升級落盤，冪等鍵成立。
- 回歸測試：`test_other_mode_old_schema_source_is_idempotent`（`tests/test_workbench.py:176`，第 12 項），模擬「來源 session 無 document/rev」後 mode=other 兩次，斷言 `already=true` 且節點數不變。

### 7.2 確認的殘留 Gap（未修復，列為風險接受）

**Gap：`revision` 只在 `APPROVED` 時遞增，內容編輯不觸發新版本；核准版本無內容快照。**

- 行為（`app.py:2028-2038`）：`content_changed`（script/shots/title/models/gen_mode）只把 `APPROVED` 退回 `DRAFT`，**不 bump revision**；僅 `status=APPROVED` 時 `revision += 1` 並蓋 `approved_revision/approved_at/approved_by`。
- 後果：把 session 送入 Canvas 後，再編輯分鏡內容（不重新核准）→ 再次送出時 `_ingested` 以舊 revision 命中而**靜默略過**（`already=true`），新分鏡不會同步。實證：`/tmp/rea_p02_revision_gap.py` 顯示「第1次送→編輯→第2次送 already=True、nodes 不變」。
- 影響面：**不會造成資料遺失**，但屬「新版內容未同步」的正確性/UX 缺口；使用者需先「核准」才能讓編輯內容成為新版本再送。
- 分類：**風險接受**（詳見 test doc §6）。修復需引入「核准時內容快照」或「內容編輯即 bump revision」的設計決策，屬超出本階段「最小修補」範圍的變更，未擅自施作。

### 7.3 五向區分（詳細證據見 test doc §6）

- **已自動驗證**：P0-1 舊專案相容（49/49）、P0-2 版本機與冪等/衝突、P0-3 行動 UX（E2E 18）、12 項 workbench 單元/整合、22 項 E2E。
- **已人工驗證**：正式 `data/` SHA-256 與 manifest 比對 100/100 一致（未變動）。
- **未驗證**：IAM 36 項（`TEST_DATABASE_URL` 未設定，全數略過）；跨瀏覽器（僅 Chromium）；實際付費生圖/生片路徑（約束禁止）。
- **風險接受**：上節 revision/快照 Gap（Gap 2）；舊畫布首次升級後第一次重送可能一次性多一組節點（review §5 已註記，屬既有 19 節點歷史資料的一階過渡行為）。
- **正式上線阻擋項目**：無硬性阻擋（Workbench/Canvas 修正範圍內）。IAM 未驗證屬範圍外議題，不阻擋本範圍上線，但列為後續待辦。
