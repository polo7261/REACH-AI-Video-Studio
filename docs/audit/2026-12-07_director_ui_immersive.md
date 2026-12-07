# UI-IMMERSIVE — Director 專案工作台沉浸式版面改造報告

- 日期：2026-12-07
- BRANCH：`feat/director-immersive-workspace`
- WORKTREE：`/Users/sky/REACH-AI-Video-Studio-DIRUI`
- BASE_COMMIT：`3096bc9`（main）
- CANDIDATE_COMMIT：本報告所在 commit（見 git log；實作＋基線更新一併入）
- 規格文件：未隨任務附上（社長確認後以裁示段執行，報告路徑自訂）

## ROOT_CAUSE

工作區非沉浸式的原因（皆為版面限制，非功能錯誤）：

1. `static/app.css:954` — `.dv3{max-width:1280px;margin:0 auto;padding:18px 20px 40px}`：內容被壓在 1280px 置中盒子裡。
2. `static/app.css:78`/`89-90` — 全域 shell（`.layout` 220px sidebar＋sticky `.topbar`）在所有頁面常駐，Director 工作區左側被導覽列佔去 220px。
3. 工作區無視窗高約束：`.dv3-ws`（app.css:967）僅 `align-items:start`，中欄對話區靠 `min-height:280px`（app.css:999）撐高，長對話需整頁捲動。

## 最小方案

- `static/director3.js`：新增 `setImmersive(on)`（toggle `body.dv3-immersive`）；在 `openProject()` 開 true、`renderList()` 開 false。列表頁與其他頁面不加 class，版面零變動。
- `static/app.css`：新增 `body.dv3-immersive` 規則區——隱藏全域 sidebar、`.dv3` 解除 max-width 改 full-bleed、工作區佔滿 `calc(100vh - 64px)`（沿用 Canvas `main.full` 的既有慣例，app.css:312）、三欄各自內部捲動、對話 composer 固定底部；≤760px 抽屜模式同步滿版。

不動 HTML 結構、不動 tabs/pane 互斥行為、不動任何業務邏輯。

## CHANGED_FILES

```
 static/app.css                        | 23 ++++++++++++++
 static/director3.js                   |  4 ++++
 tests/e2e_director_v3.spec.js-snapshots/*.png（8 檔基線更新）
```

- `static/app.css`（+23 行）：`body.dv3-immersive` 沉浸規則區（desktop grid 收合 sidebar、滿窗高、欄內捲動；≤760px mobile 覆寫）。
- `static/director3.js`（+4 行）：`setImmersive()` helper＋兩個呼叫點（openProject/renderList）。
- 8 個截圖基線：工作區截圖隨新版面更新（**經社長授權**，見 TEST_RESULTS）。

## TEST_RESULTS

環境：`REACH_DATA_DIR=/tmp/dirui-e2e/data`（含 e2e-isolation.json 標記）＋ port 35390 ＋ `DATABASE_URL=…@127.0.0.1:55440/reach_e2e_dirui`（全新隔離 DB，001–012 migration 全 apply）＋ `APP_ENV=development` ＋ `REACH_MOCK_CHAT` 分派表（proposal/question envelope，字串值）。未觸 35350／正式 data／正式 PG。

| 測試 | 結果 |
|---|---|
| `node --check static/director3.js` | PASS |
| `node --test tests/css_class_scan.test.js` | 2 pass / 0 fail |
| Playwright `directorv3vis`（可見性行為：列表/ws 互斥、tab pane 互斥、卡片對比、topbar 不透明） | 2/2 PASS |
| Playwright `directorv3`（截圖比對 Desktop/Mobile × Light/Dark） | 4/4 PASS（基線更新後） |
| Playwright `directorv3` turn-restore（M3-05 proposal/question 還原＋套用收據） | PASS |
| 截圖基線更新（--update-snapshots） | 社長授權後執行；實際更動恰為預先列出的 8 檔 |

解析度矩陣（Playwright 專案內建）：Desktop 1280×800、Mobile 390×844 × Light/Dark。

harness 校正備註（非 repo 問題）：
- `REACH_MOCK_CHAT` 分派表的 value 必須是 JSON **字串**；若寫成 JSON 物件，`chat()` 回傳 dict 使呼叫端 `.strip()` 爆炸（`reach_video/providers.py:206-218` 的既有行為，Provider 屬本輪禁區未動，僅記錄）。
- proposal envelope 帶明確 `shot_id` 而 store 無該 id → apply 409 `stale_proposal`（`reach_video/services/director.py:745-749`）；harness 改用無 id（新建語意）envelope 後 6/6 PASS。

## SCREENSHOTS

- 改造前（原版代碼，隔離環境 Mock 資料）：`/tmp/dirui-e2e/shots/before/`（20 張）
- 改造後：`/tmp/dirui-e2e/shots/after/`（20 張）
- 歸檔證據：`docs/audit/evidence/2026-12-07_dirui/`（ws-chat-dark 前/後對照、ws-shots/ws-mobile/regression-home 改造後）

## CONSOLE_NETWORK_ERRORS

無。`/director/<id>`（chat/shots/script 切換）與 `/` 實測：console error、pageerror、HTTP ≥400 全數 0。

## REGRESSION（其他頁面）

改造前後各拍 5 頁 × Light/Dark（Desktop 1280×800），pixel 比對 **10/10 IDENTICAL**：
首頁 `/`、專案列表 `/studio`、Workbench `/workbench`、Canvas `/canvas`、Director 列表 `/director`。
（首輪比較 home 出現差異為截圖腳本 race——模型清單 fetch 未完成即截圖；兩側補 networkidle 後 identical。）

## 各項狀態與 MERGE_GATE

| 項目 | 狀態 |
|---|---|
| 沉浸式工作區（Desktop） | PASS |
| 沉浸式工作區（Mobile 抽屜） | PASS |
| 回歸頁面零變動 | PASS（10/10 pixel-identical） |
| 既有 e2e（directorv3＋directorv3vis，8 測試） | PASS |
| 截圖基線更新 | PASS（社長已授權，8 檔） |
| 長對話／長分鏡列表的捲動實測 | NOT TESTED（Mock 資料量少；屬視覺極限，未以大量資料驗證） |
| 實機（社長瀏覽器）目視 | NOT TESTED（待社長驗收） |

MERGE_GATE：
- [x] 範圍內實作完成、隔離測試全綠
- [x] 基線更新經社長授權
- [ ] 社長實機目視驗收後始可 merge（本輪未授權 merge/push/deploy）

## ROLLBACK

`git revert <CANDIDATE_COMMIT>`（單一 commit，可整體回退）；截圖基線隨 revert 一併還原，無 DB／data 遷移，無需其他步驟。
