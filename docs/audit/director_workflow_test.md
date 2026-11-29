# AI Director 流程修正 — 測試與驗證報告

- 日期：2026-11-29
- 範圍：Phase F（P0）AI Director 資料與流程修正的測試證據。
- 執行原則：**全部 Mock Provider／隔離測試資料**；未呼叫付費模型；未動真實 `data/`（E2E 在隔離 tmp 目錄的獨立 server 上跑）；未刪除任何 Project/Session；未 git merge/push。
- 標記：✅ 已通過（實際執行）／🧩 需人工驗證／❌ 未涵蓋（符合約束）。

---

## 1. 總覽

| 套件 | 指令 | 結果 |
|---|---|---|
| Python 單元／整合 | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | ✅ **101 通過（65 passed + 36 skipped）** |
| Director E2E | `BASE_URL=http://127.0.0.1:35402 npx playwright test tests/e2e_director.spec.js` | ✅ **7 通過** |
| Workbench E2E（回歸） | `BASE_URL=http://127.0.0.1:35401 npx playwright test tests/e2e_workbench.spec.js` | ✅ **22 通過** |

- Python 略過的 36 項全屬 `tests/test_iam.py`（需 `TEST_DATABASE_URL`），與本次 Director 修正無關。
- Workbench E2E 22 項＝原「沉浸式工作台驗收」13 項＋響應式 5 視窗＋「送入 Canvas 流程」4 項（15–18），**全部保留並重跑通過**（滿足 item 12「保留所有回歸測試」）。
- Director E2E 在「隔離 tmp 目錄＋`providers.chat` 已 mock」的獨立 server（`/tmp/reach_e2e_director_server.py`）上跑，不呼叫付費模型。

---

## 2. 修正項 → 測試證據對照

| # | P0 修正項 | 證據 | 結果 |
|---|---|---|---|
| 1 | 兩作品同專案，對話完全隔離 | `test_two_works_isolate_conversations`；E2E `4`（切換＋深連結＋內容隔離） | ✅ |
| 2 | 一作品多對話可復原 | `test_multiple_conversations_per_work_recoverable`；E2E `1` | ✅ |
| 3 | 新對話不刪舊資料 | `test_new_conversation_does_not_delete_old`；E2E `1` | ✅ |
| 4 | 8 鏡不被靜默當 7 鏡 | `test_requested_shots_mismatch_warns`；E2E `3`（`.dr-warn` 顯示 8/7） | ✅ |
| 5 | 部分 JSON／Markdown 截斷正確報錯 | `test_truncated_shots_json_errors`（0 鏡＋警告） | ✅ |
| 6 | Director 草稿 → Workbench 內容一致 | `test_draft_to_workbench_content_identical`；E2E `5`（session 2 鏡） | ✅ |
| 7 | 送入 Canvas 不建重複節點 | `test_send_to_canvas_idempotent`（重送 `already=true`、仍 5 節點） | ✅ |
| 8 | auto 模式不執行付費產製 | `test_auto_mode_does_not_execute_paid_generation`（image/video/poll/tts 皆未呼叫） | ✅ |
| 9 | 舊 Director 資料惰性升級 | `test_legacy_director_messages_lazy_upgrade`（`legacy0001`、id 穩定、訊息保留） | ✅ |
| 10 | 跨專案素材不混用 | `test_canvas_brief_not_mixed_across_projects` | ✅ |
| 11 | E2E desktop＋mobile | `tests/e2e_director.spec.js` 7 項（含 390×844 無橫向溢出） | ✅ |
| 12 | 保留既有 Workbench/Canvas 回歸 | Python 101＋Workbench E2E 22（重跑） | ✅ |

---

## 3. 測試細目

### 3.1 `tests/test_director.py`（10 項，全 ✅）

| 測試 | 驗證行為 |
|---|---|
| `test_two_works_isolate_conversations` | 兩作品兩對話，訊息互不滲透、`work_id` 各自綁定 |
| `test_multiple_conversations_per_work_recoverable` | 一作品多對話，列表可復原、內容各自完整 |
| `test_new_conversation_does_not_delete_old` | 建立第二則後第一則訊息仍在（2 則） |
| `test_requested_shots_mismatch_warns` | 要求 8 鏡、只產 7 鏡 → `warnings` 同時含「8 鏡」「7 鏡」 |
| `test_truncated_shots_json_errors` | 分鏡 JSON 截斷 → `shot_count=0`＋警告，不靜默通過 |
| `test_draft_to_workbench_content_identical` | to-workbench 後 session 的 script/shots 與 draft 完全一致、`work_id` 綁定 |
| `test_send_to_canvas_idempotent` | 2 鏡→5 節點；重送 `already=true`、仍 5 節點 |
| `test_auto_mode_does_not_execute_paid_generation` | gen_mode=auto 下 image/video_create/video_poll/tts 皆未呼叫、Canvas 0 節點、media 空 |
| `test_legacy_director_messages_lazy_upgrade` | 舊 `director.messages` → 單一 `legacy0001`，兩次 GET id 一致、訊息保留 |
| `test_canvas_brief_not_mixed_across_projects` | 系統提示只含目前專案節點，不含他專案 |

### 3.2 `tests/e2e_director.spec.js`（7 項，全 ✅）

| 測試 | 驗證行為 |
|---|---|
| 1 | 新對話不刪舊對話：兩則並存，切回第一則訊息仍在、內容隔離 |
| 2 | 送出後渲染**摘要卡**（`.dr-draft`：標題／鏡數／秒數／動作列），完整回覆摺疊於 `.dr-raw`（`hidden`），不另以 `.md` 區塊灌進聊天 |
| 3 | 8 鏡要求 → `.dr-warn` 顯示「8 鏡」「7 鏡」差異 |
| 4 | 切換對話＋深連結 `?pid&conv=<id>`，內容隔離 |
| 5 | 草稿→工作台：toast「已存入工作台草稿」、出現「開啟 Workbench 編輯」、後端 session 2 鏡 |
| 6 | 刪除兩段確認：第一段「確認」、第二段才移除 |
| 7 | 行動版 390×844 無橫向溢出 |

---

## 4. 截圖

修正後（after）截圖，位於 `docs/audit/screenshots/`（以隔離 server＋mock chat 產生，非正式資料）：

| 檔案 | 內容 |
|---|---|
| `director_after_summary_card.png` | Desktop 1440×900：對話送出後渲染摘要卡（標題「森林的迴響」、2 鏡 · 10 秒、分鏡表、動作列） |
| `director_after_conversations.png` | Desktop：對話清單兩則並存；主動對話顯示 8/7 鏡差異警告條 |
| `director_after_mobile.png` | Mobile 390×844：單欄無橫向溢出 |

「修正前（before）」狀態因舊 UI 已不復存在（本次未回退程式碼），以本報告 §1 現況流程圖＋§根因分析文字描述替代；若需逐張 before 對照，需另起舊版 commit 擷取（超出 P0 範圍，未施作）。

---

## 5. 如何重跑

```bash
# Python（不需資料庫；IAM 會略過）
.venv/bin/python -m unittest discover -s tests -p "test_*.py"

# Director E2E（隔離資料目錄＋mock chat，不動真實 data/、不呼叫付費模型）
REACH_PORT=35402 PYTHONPATH=/Users/sky/REACH-AI-Video-Studio \
  .venv/bin/python /tmp/reach_e2e_director_server.py &   # 啟動後：
BASE_URL=http://127.0.0.1:35402 npx playwright test tests/e2e_director.spec.js

# Workbench E2E（回歸；隔離資料目錄）
REACH_PORT=35401 PYTHONPATH=/Users/sky/REACH-AI-Video-Studio \
  .venv/bin/python /tmp/reach_e2e_server.py &   # 啟動後：
BASE_URL=http://127.0.0.1:35401 npx playwright test tests/e2e_workbench.spec.js
```

> 註：Workbench E2E 的 1–14 項依賴既有專案＋工作階段，隔離 server 起動後須先 seed 一個 project＋session（見 `/tmp/reach_e2e_server.py` 註解與本 session 的 seed 步驟）；15–18 項自行建專案、不需 seed。

---

## 6. 未涵蓋／需人工驗證

- ❌ **未呼叫付費模型**（約束，故未驗證「實際產圖/產片」路徑）。
- ❌ **未在真實 `data/` 上跑 E2E**：E2E 使用隔離 tmp 目錄（`/tmp/reach_e2e_director_server.py`），不碰既有專案。
- ❌ **跨瀏覽器**：僅 Chromium；未跑 Safari/Firefox。
- ⏭️ **IAM 36 項**：`TEST_DATABASE_URL` 未設定而略過（與 Director 路徑無關）。
- 🧩 **「to-workbench 取最後一則 draft」**：後端固定取最後一則 assistant draft；UI 每張卡皆有按鈕但暫無「任選版本」之設計（見 review §7）。

---

## 7. git diff 摘要

- 分支：`main @ 76bce10`（未 commit、未 merge、未 push）。
- 本次 Phase F 相關新增：
  - `tests/test_director.py`（新增，10 項）
  - `tests/e2e_director.spec.js`（新增，7 項）
  - `docs/audit/director_workflow_review.md`、`docs/audit/director_workflow_test.md`（本報告）
  - `docs/audit/screenshots/`（3 張 after 截圖）
- 既有未提交修改（沿用上一階段，勿覆寫）：`app.py`、`static/director.js`、`static/workbench.js`、`static/app.css`、`templates/director.html`、`templates/workbench.html` 等（`git diff --stat`：14 files，+1717/−353）。

---

## 8. 最終建議：**GO**

**範圍內建議 GO**。P0-1～P0-5 全數有單元（10 項）＋E2E（7 項）證據，且既有 Workbench/Canvas 回歸（Python 101＋Workbench E2E 22）全數保留通過。無正式上線阻擋項目；P1 UI 精修依使用者要求留待 P0 之後。
