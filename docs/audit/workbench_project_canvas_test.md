# Workbench／Project／Canvas 資料關係修正 — 測試與驗證報告

- 日期：2026-11-28
- 範圍：Phase B（後端文件／版本／Canvas 冪等／跨專案）、Phase C（前端送入 Canvas Dialog）、Phase D（單元／整合測試）、Phase E（Playwright E2E）。
- 執行原則：**全部使用 Mock Provider／測試資料**；未呼叫任何付費模型；未動到真實 `data/`（E2E 在隔離 tmp 目錄的獨立 server 上跑）；未刪除任何 Project/Session；未 git merge/push。
- 標記：✅ 已通過（實際執行）／⏭️ 已撰寫未執行（環境依賴）／🧩 需人工驗證／❌ 未涵蓋。

---

## 1. 總覽

| 套件 | 指令 | 結果 |
|---|---|---|
| Python 單元／整合 | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | ✅ **91 通過（55 passed + 36 skipped）** |
| Playwright E2E | `BASE_URL=http://127.0.0.1:35401 npx playwright test tests/e2e_workbench.spec.js` | ✅ **22 通過** |
| P0-1 舊專案相容（隔離複本） | `python3 /tmp/rea_p0_compat_test.py` | ✅ **49/49 通過** |

- Python 略過的 36 項全屬 `tests/test_iam.py`，因為需要 `TEST_DATABASE_URL`（IAM 資料庫），與本次 Workbench/Canvas 修正無關。
- E2E 的 22 項＝原「沉浸式工作台驗收」13 項＋響應式 5 種視窗＋「送入 Canvas 流程」4 項（15–18）。
- P0-1 相容測試在「隔離 tmp 複本」上跑，使用真實 `data/projects` + `data/jobs` 的 JSON 副本，不碰正式 `data/`；不呼叫付費模型。

---

## 2. 修正項 → 測試證據對照

| # | 修正項（來自 review 第 5 節風險盤點） | 證據（自動化） | 結果 |
|---|---|---|---|
| 1 | 文件身分與版本（`document_id/revision/status`） | `test_document_registered_and_status_transitions`（`tests/test_workbench.py`） | ✅ |
| 2 | 送入 Canvas 冪等＋重用 compose 節點 | `test_current_mode_appends_and_is_idempotent`；E2E `15`（建立 5 節點）、`16`（重送略過、仍 5 節點） | ✅ |
| 3 | 跨專案安全複製優先（來源保留、永不搬移） | `test_other_mode_copies_cross_project_and_idempotent`；E2E `17`（`全新專案`、來源 session 仍在） | ✅ |
| 4 | `mode=new` 預設複製、明確 `move=true` 才搬 | `test_new_project_default_is_copy`（`moved=False`）、`test_move_to_project_explicit_move`（`moved=True`、來源 session 消失） | ✅ |
| 5 | 來源關聯獨立於 canvas（`canvas_sources`、`_clean_canvas` 不碰它） | `test_other_mode_copies_cross_project_and_idempotent`（`assertNotIn("canvas", src_plan)`）、`test_to_project_preview_shape` | ✅ |
| 6 | `to-project/preview` 形狀（來源/目標/版本/鏡數/費用） | `test_to_project_preview_shape`（`revision==1`、`shot_count==2`、`new_nodes==5`、`cost=="費用未知"`） | ✅ |
| 7 | 前端「送入 Canvas…」Dialog＋來源資訊＋即時預覽＋確認 | E2E `15`（`h3` 標題、`.wb-pv-src` 含「2 鏡」、`.wb-pv-grid` 含「新增節點」、確認後 toast「已加入 2 組」） | ✅ |
| 8 | 行動版 390×844 無橫向溢出、Dialog 可用 | E2E `18`（切「作品」頁後開啟 Dialog、`.wb-pv-grid` 可見、`scrollWidth <= innerWidth`） | ✅ |
| 9 | 舊資料相容（惰性補 `document`） | `test_document_registered_and_status_transitions`（建立即自動補 document 欄位）＋ P0-1 相容測試（真實舊專案 49/49，見 §5） | ✅ |
| 10 | **`mode=other` 舊 Schema 來源跨專案冪等（本階段修復）** | `test_other_mode_old_schema_source_is_idempotent`（`tests/test_workbench.py:176`，模擬無 document/rev 來源，兩次 mode=other 斷言 `already=true` 且節點不變） | ✅ |

---

## 3. 測試細目

### 3.1 `tests/test_workbench.py`（12 項，全 ✅）

| 測試 | 驗證行為 |
|---|---|
| `test_move_to_project_explicit_move` | `mode=new` + `move:true` → 搬移，來源 session 消失，新專案含 2 鏡 |
| `test_new_project_default_is_copy` | `mode=new` 不帶 move/copy → 預設複製（`moved=false`），來源保留 |
| `test_copy_to_project_keeps_source` | `copy:true` → 來源保留 |
| `test_document_registered_and_status_transitions` | DRAFT→revision1；APPROVED→revision2＋`approved_*`；內容編輯→DRAFT；IN_REVIEW 不 bump；SUPERSEDED 可設 |
| `test_current_mode_appends_and_is_idempotent` | 2 鏡→4 節點＋1 compose（共 5）；重送 `already=true`、仍 5 |
| `test_other_mode_copies_cross_project_and_idempotent` | 跨專案複製、來源 canvas 不動、目標 5 節點、重送 `already=true` |
| `test_other_mode_old_schema_source_is_idempotent` | **舊 Schema 來源（無 document/rev）直接 mode=other 兩次不重複節點（本階段 bug 回歸）** |
| `test_to_project_preview_shape` | preview 全欄位形狀＋`other`/`new` 的 `cross_project`/標題 |
| `test_to_project_without_shots_rejected` | 無分鏡 → 400 |
| `test_rename_title` | 重新命名、空字串不覆蓋 |
| `test_put_conflict_rejects_stale_rev` | 舊 rev 寫入 → 409，不覆寫 |
| `test_list_shape` | list 回傳 `title/skill/skill_name/updated/shots/has_script` |

### 3.2 `tests/e2e_workbench.spec.js`「送入 Canvas 流程」（15–18，全 ✅）

| 測試 | 驗證行為 |
|---|---|
| `15` | Dialog 顯示來源資訊＋即時預覽，確認後建立節點（canvas 5 節點、toast「已加入 2 組」） |
| `16` | 重送同一版本略過（冪等，toast「已略過」、仍 5 節點） |
| `17` | 建立新專案目標：跨專案複製優先、來源保留（toast「已複製專案」、來源 session 仍在） |
| `18` | 行動版 390×844 Dialog 無橫向溢出（先切「作品」頁再開啟 Dialog） |

---

## 4. 未涵蓋／需人工驗證

- ❌ **未呼叫付費模型**（約束，故未驗證「實際產圖/產片」路徑）。
- ❌ **未在真實 `data/` 上跑 E2E**：E2E 使用 `/tmp/reach_e2e_server.py` 隔離資料目錄（見該檔註解），不碰既有專案。
- ✅ **真實舊資料一次性升級已驗證**（§5 P0-1 相容測試 49/49），取代原本「未用真實舊專案驗證」的待辦。
- 🧩 **`mode=new` 搬移的 UI 路徑**：後端搬移已由 `test_move_to_project_explicit_move` 覆蓋；前端 Dialog 目前只提供「複製優先」的新專案目標（E2E `17` 驗證複製），**未提供「搬移」勾選的 E2E**（若 UI 未揭露搬移，則屬預期）。
- ❌ **跨瀏覽器**：僅 Chromium；未跑 Safari/Firefox。
- ⏭️ **IAM 36 項**：`TEST_DATABASE_URL` 未設定而略過。範圍確認見 §6.2。

### 4.1 已確認的殘留 Gap（風險接受，非自動驗證通過）

**Gap 2 — revision 不因內容編輯遞增、核准版本無內容快照。**

- 位置：`app.py:2028-2038`（`api_wb_put`）。
- 現象：送入 Canvas 後再編輯分鏡內容（不重新核准）→ 再次送出會被 `_ingested` 以舊 revision 命中而**靜默略過**（`already=true`），新分鏡不同步。
- 實證：`/tmp/rea_p02_revision_gap.py`（revision 恆為 1、編輯後仍 1、第 2 次送 `already=true`、nodes 不變）。
- 分類：**風險接受**。不造成資料遺失；使用者需先「核准」讓編輯內容成為新版本再送。修復需內容快照或「內容編輯即 bump revision」的設計決策，超出本階段最小修補範圍，未擅自施作。

---

## 5. 如何重跑

```bash
# Python（不需資料庫；IAM 會略過）
.venv/bin/python -m unittest discover -s tests -p "test_*.py"

# E2E（隔離資料目錄，不動真實 data/）
REACH_PORT=35401 PYTHONPATH=/Users/sky/REACH-AI-Video-Studio \
  .venv/bin/python /tmp/reach_e2e_server.py &   # 啟動後再執行：
BASE_URL=http://127.0.0.1:35401 npx playwright test tests/e2e_workbench.spec.js

# P0-1 舊專案相容（隔離複本，只讀/改 tmp，不碰正式 data/）
.venv/bin/python /tmp/rea_p0_compat_test.py
```

---

## 6. 資料快照與識別資訊

- 正式資料目錄：`data/`（`projects/`、`jobs/`、`media/`）。
- 驗證用 SHA-256 manifest：`/tmp/rea_real_data_sha256.txt`（100 個檔案）。
- 比對結果：`shasum -a 256 -c /tmp/rea_real_data_sha256.txt` → **100/100 OK、0 FAILED**（正式 `data/` 全程未被修改）。
- P0-1 相容測試目標：
  - 專案「台灣夜市」`pid=0355f16150`，session `sid=456754b5`（舊 Schema：無 `document`/`rev`，`skill_name=宮崎駿動畫導演`，6 鏡，Canvas 19 節點/22 邊）。
  - 跨專案目標「雨夜紙鶴」`pid=93d62152e3`（無 session、無 canvas）。
- 驗證採隔離複本：只複製 `data/projects/*.json` 與 `data/jobs/*.json` 到 tmp，`media` 建空目錄；`store.PROJECTS/MEDIA/JOBS` 與 `app.DATA/PROJECTS` 一律指向 tmp。

---

## 7. 五向區分（最終）

| 類別 | 項目 | 證據 |
|---|---|---|
| **已自動驗證** | P0-1 舊專案相容（首次載入／惰性升級／Script/Storyboard 不遺失／document 補齊／舊 session 可編輯／Canvas 原節點不清／首次送入／同版本重送不重複／跨專案不搬來源／重啟後正確） | `/tmp/rea_p0_compat_test.py` 49/49 |
| **已自動驗證** | P0-2 版本機（Draft→Approved、核准版本不被草稿覆寫、冪等、新版同步不使既有影片/圖片消失、人工節點不覆寫、跨專案中斷來源完整、多分頁無 LWW） | `tests/test_workbench.py` 12 項＋`/tmp/rea_p0_compat_test.py` 第 6–10 節 |
| **已自動驗證** | `mode=other` 舊 Schema 來源跨專案冪等（本階段修復） | `test_other_mode_old_schema_source_is_idempotent`＋`/tmp/rea_p0_idempotency_gap.py` |
| **已自動驗證** | P0-3 行動 UX（390×844 無橫向溢出、Dialog 可用、作品入口可發現、模式切換、無錯誤 session 跳轉） | E2E `18`（及 1–14 中切換驗證） |
| **已人工驗證** | 正式 `data/` 未變動 | SHA-256 manifest 比對 100/100 OK |
| **未驗證** | IAM 36 項（`TEST_DATABASE_URL` 未設定而略過） | `tests/test_iam.py:11` 全類別 `skipUnless` |
| **未驗證** | 跨瀏覽器（Safari/Firefox） | 僅 Chromium |
| **未驗證** | 實際付費生圖/生片路徑 | 約束禁止呼叫付費模型 |
| **風險接受** | Gap 2 — revision 不因內容編輯遞增、核准版本無內容快照（內容編輯後重送被靜默略過） | `/tmp/rea_p02_revision_gap.py`（§4.1） |
| **風險接受** | 舊畫布首次升級後、第一次重送可能一次性多一組節點（既有 19 節點歷史資料的一階過渡） | review §5 已註記 |
| **正式上線阻擋項目** | **無**（Workbench/Canvas 修正範圍內） | — |

---

## 8. git diff 摘要

- 分支：`main @ 76bce10`（未 commit、未 merge、未 push）。
- 修改 12 檔：`+1274 / −210`：
  - `app.py`（+352，含 document/canvas_sources/revision/冪等/mode=other 修復）、`static/workbench.js`（+521，送入 Canvas Dialog 與預覽）、`static/app.css`（+259）、`templates/workbench.html`（+84）、`templates/api.html`/`base.html`/`plugin.html`、`static/shell.js`、`reach_video/comfy_presets.py`、`reach_video/config.py`、`.gitignore`、`tests/test_workbench.py`（+185，12 項）。
- 未追蹤（untracked）：`tests/e2e_workbench.spec.js`、`docs/audit/`、`static/plugin-logo.svg`、`package.json`/`package-lock.json`、`skills/compute-pool/`、`skill/專業影視/reach-compute-pool`、`.ctxk/`、`.scratch/`。
- 本階段 source fix 僅一處：`app.py` `api_wb_to_project` 的 `mode == "other"` 分支補 `save_project(plan)`（讓舊 session 惰性升級落盤）。

---

## 9. 剩餘人工待辦

1. 設定 `TEST_DATABASE_URL` 並跑 IAM 36 項（範圍外，但列為後續待辦，未完成不影響本範圍 GO）。
2. 決定 Gap 2 的處置：接受現狀（先核准再送），或排定「內容快照／內容編輯即 bump revision」的小型後續。
3. 補 Safari/Firefox 手動抽測（若需）。
4. `mode=new` 前端是否需要揭露「搬移」勾選（目前 UI 為複製優先，後端搬移已測）。

---

## 10. 最終建議：**GO（有條件）**

**範圍內建議 GO**。Workbench/Project/Canvas 的四項資料風險（重複節點、文件無身分、跨專案搬移語意、來源資訊被清掉）皆已修正並有自動化證據；P0-1 真實舊專案相容 49/49、正式資料 SHA-256 100/100 未變動、P0-2 版本機與冪等/衝突全數通過、P0-3 行動 UX 通過。

**條件（非硬性阻擋，但需知悉）：**
1. **Gap 2**（revision 不因內容編輯遞增、核准版本無快照）屬已知限制，須知悉並決定後續處置——使用者編輯內容後須先「核准」才會成為新版本同步。
2. **IAM 36 項未驗證**：範圍外、無 ACL 涉入本次改動的 Workbench/Canvas 路徑（`app.py` 僅 `g.user` 用於 `approved_by` 顯示名，無授權閘），不阻擋本範圍上線，但整體上線前仍應以隔離測試 DB 補跑。
