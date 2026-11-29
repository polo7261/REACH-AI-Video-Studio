# AI Director 流程與架構修正 — 審查報告

- 日期：2026-11-29
- 範圍：Phase F — AI Director（`/director`）從「重複實作 Workbench 的對話腳本工具」修正為「具專案脈絡與創意決策的 AI 導演」。
- 執行原則：**全程 Mock Provider／隔離測試資料**；未呼叫付費模型；未動真實 `data/`；未刪除任何歷史聊天；未覆寫正式影片；未 git merge/push。
- 標記：✅ 已修正並驗證／🧩 需人工驗證／⏭️ 後續待辦。

---

## 1. 現況流程（修正前）

```
輸入 ──► AI Director 對話
           ├─ 把所有對話塞進「project 層級單一 director.messages」扁平 list
           │    （無 conversation 概念、無 work 歸屬、無穩定 id）
           ├─ 「＋新對話」按鈕 = 清空 messages（刪除歷史）
           ├─ 用脆弱 Markdown regex 數分鏡：8 鏡/7 鏡不一致被靜默當成完成
           ├─ Director 自行維護第二份正式劇本／分鏡，與 Workbench 未同步
           └─ 一鍵自動規劃：跳過文件版本／正式分鏡核准／Canvas 冪等／產製前費用確認
                 └─ 直接建 Canvas 節點或觸發付費產製
```

問題本質：Director 是一份「複製 Workbench 功能但資料不互通」的獨立工具，不是導演。

---

## 2. 修正後流程（目標架構）

```
輸入 ──► AI 導演（創意需求、互動規劃、選項、決策）
           ├─ Conversation（每則有穩定 id，綁 project + work，可多則、可搜尋/改名）
           ├─ 結構化解析 → draft {script, shots, shot_count, total_duration, warnings}
           │     └─ 鏡數／片長與要求不符 → 顯示差異警告，可重試（不靜默完成）
           ├─ 「存入工作台草稿」→ 共享文件服務（_wb_new_session/_wb_document，DRAFT）
           │     └─ 綁定 work_id，Director 不再重複管理正式劇本
           └─ 正式採用：Workbench 核准 → 送入指定專案 Canvas（api_wb_to_project，冪等）
                 └─ 手動 gen_mode 才觸發產製；auto 模式不執行付費生圖／生片
```

分工邊界（單一職責）：

| 模組 | 職責 |
|---|---|
| Skill（影視語言） | 提供鏡頭語言／敘事規範（`_skill_prompt` 提示詞） |
| AI Director | 創意需求、互動規劃、選項、決策；只產**草稿**（`draft`） |
| Workbench | 正式劇本／分鏡／版本（`document`/`revision`/`status`） |
| Canvas | 素材／生成（`nodes`/`edges`） |
| Timeline | 後製 |

---

## 3. 資料實體與單一資料來源

| 資料實體 | 唯一來源（single source of truth） | 說明 |
|---|---|---|
| 對話 Conversation | `plan["director"]["conversations"][conv_id]` | `conv_id` 穩定（10-hex），欄位：`id/project_id/work_id/title/mode/messages/created_at/updated_at` |
| 草稿 draft | 對話內最後一則 assistant message 的 `draft` | `{script, shots, shot_count, total_duration, warnings}`；**只算草稿** |
| 正式劇本／分鏡 | Workbench session `script`／`shots` | Director 不重複管理（P0-2） |
| 文件身分與版本 | Workbench session `document`（`revision`/`status`） | `_wb_document`（app.py:2039） |
| Canvas 節點 | `plan["canvas"]["nodes"]` | 共用寫入服務 `api_wb_to_project`（app.py:2446），冪等 `_ingested`（app.py:2076） |
| Skill 選擇 | `plan["director"]["settings"].skill` | `_skill_prompt`（app.py:1786） |
| 對話偏好 | `plan["director"]["settings"]`（`models`/`gen_mode`）＋前端 sessionStorage | mode/model/gen_mode |
| 啟用中對話 | `plan["director"]["active_conversation_id"]` | 深連結 `?pid&conv` 復原 |

---

## 4. 根因分析（P0 對照）

| 問題 | 根因 | 修正 | 證據 |
|---|---|---|---|
| **P0-1** 對話與作品歸屬 | 舊 Schema 把全部對話放 project 層級單一 `director.messages` 扁平 list，無 conversation/work/穩定 id | `conversations` dict＋`active_conversation_id`＋每則綁 `work_id`；舊資料惰性升級成單一「舊對話」`legacy0001` | `_director`（app.py:1693）、`tests/test_director.py` 4 項＋E2E 1/4 |
| **P0-2** 重複管理正式劇本 | Director 自行維護第二份未同步的 script/storyboard | Director 只產 `draft`，正式文件經共享文件服務寫入 Workbench（`_wb_new_session`/`_wb_document`，DRAFT） | `api_director_to_workbench`（app.py:1957）、`test_draft_to_workbench_content_identical` |
| **P0-3** 分鏡數量不一致 | 脆弱 Markdown regex 數鏡；8 鏡/7 鏡靜默接受 | 結構化 `_director_parse`（app.py:1747）＋`_director_requested_shots`（1737）／`_director_requested_duration`（1742）＋差異警告 | `test_requested_shots_mismatch_warns`、`test_truncated_shots_json_errors`、E2E 3 |
| **P0-4** 跳過文件版本/核准/冪等/費用 | 一鍵自動規劃直接建節點或觸發產製 | to-workbench 走 DRAFT 文件；送入 Canvas 走既有冪等 `api_wb_to_project`；auto 模式不執行付費生圖/生片 | `test_send_to_canvas_idempotent`、`test_auto_mode_does_not_execute_paid_generation`、E2E 5 |
| **P0-5** 新對話刪歷史 | 「＋新對話」實作其實是清空 messages | 新對話＝建立新 conversation；刪除獨立且需兩段確認 | `test_new_conversation_does_not_delete_old`、E2E 1/6 |

---

## 5. 修改檔案

| 檔案 | 變更 |
|---|---|
| `app.py` | Director 資料模型（`_director`/`_director_new_conversation`）＋7 個 Director 端點＋`_director_parse` 結構化解析＋`to-workbench` 寫入共享文件服務 |
| `static/director.js` | 前端：對話清單／搜尋／改名／兩段刪除／深連結／摘要卡渲染（`.dr-draft`）／草稿→工作台 |
| `templates/director.html` | 對話側欄、專案切換、素材庫、摘要卡容器 |
| `static/app.css` | Director 摘要卡、對話清單、警告條、行動版響應式樣式 |
| `tests/test_director.py` | **新增** 10 項 Director 單元／整合測試（Mock Provider＋隔離資料） |
| `tests/e2e_director.spec.js` | **新增** 7 項 Playwright E2E（desktop＋mobile） |

---

## 6. Schema 相容性（舊資料不遺失）

- 舊 Schema：`plan["director"]` 直接是 `{"messages": [...]}`（扁平 list）。
- 惰性升級：首次讀取 `_director()`（app.py:1693）偵測無 `conversations` 鍵時，把舊 `messages` 包成單一 conversation：
  - `id = "legacy0001"`（**確定性** id，重複讀取保持一致，直到首次寫入）
  - `title = "舊對話"`、`work_id = ""`、`mode = "original"`
  - `project_id` 回填目前專案
- 不搬移、不清空、不重建新對話覆蓋舊資料；首次寫入後以新結構落盤。
- 證據：`test_legacy_director_messages_lazy_upgrade`（兩次 GET id 一致、訊息數 2 保留）。

---

## 7. 剩餘風險

| 風險 | 說明 | 處置 |
|---|---|---|
| 🧩 「存入工作台草稿」只取**最後一則** draft | `to-workbench` 以最後一則 assistant `draft` 為準；若使用者改寫不同版本需手動選 | 目前 UI 每張摘要卡皆有按鈕，但後端固定取最後一則；如需「任選版本」需後續設計 |
| 🧩 跨瀏覽器未測 | E2E 僅 Chromium（Safari/Firefox 未跑） | 列後續人工抽測 |
| ⏭️ IAM 36 項略過 | `tests/test_iam.py` 需 `TEST_DATABASE_URL`，與本次 Director 路徑無關 | 範圍外待辦 |
| ⏭️ P1 UI 精修（LibTV 任務導向風格） | 依使用者要求，P1 於 P0 完成後再做 | 本次未動 |
| ✅ 付費產製路徑未驗證 | 約束禁止呼叫付費模型，故實際生圖/生片未驗證 | 符合約束，非缺漏 |

---

## 8. 結論

**範圍內 GO**。Director 已從「重複實作 Workbench 的對話腳本工具」修正為具專案脈絡、作品歸屬、草稿經共享文件服務流入 Workbench、鏡數差異診斷、Canvas 冪等、auto 不付費產製的 AI 導演；P0-1～P0-5 皆有單元＋E2E 證據，且保留既有 Workbench/Canvas 回歸（詳見 `director_workflow_test.md`）。
