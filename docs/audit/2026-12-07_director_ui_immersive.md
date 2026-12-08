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

# Round 2（2026-12-08，branch `fix/director-structured-response-rendering`）

## ROOT_CAUSE（Round 2）

第一輪 candidate（`165066c`）仍有五項未達 §八 裁示：無工作台內 Toolbar、欄保留卡片樣式
（padding/圓角/陰影/外框）、高度未以 `100dvh` 為基準、body class 由 JS 注入（解析期空白 → 閃爍）、
未做多解析度驗收。本輪（R2）全部補完。

## CHANGED_FILES（Round 2）

| 檔案 | 變更 |
|---|---|
| `app.py:344-350` | `page_director_workspace()` 傳 `dv3_ws=True`（伺服器端 flag） |
| `templates/director3.html:5,24-32` | `{% block body_class %}` 帶 `dv3-immersive`（防閃爍）；新增 `nav.dv3-toolbar`（`#dv3-go-home`／`#dv3-go-list`，SVG path 取自 `templates/_icons.html:3-4`） |
| `static/director3.js:744-746` | toolbar 接線：`location.href = "/"`／`"/director"` |
| `static/app.css`（檔尾 R2 區塊） | `--dv3-chrome-h:62px`（實測 topbar 高）、`--dv3-toolbar-h:36px`；`.dv3` 高度 `calc(100dvh - var(--dv3-chrome-h))`；欄去卡片樣式（`background:none;border:none;border-radius:0;box-shadow:none;padding:10px`）、`gap:0`；side `border-right:1px`、props `border-left:1px`；toolbar `grid-column:1/-1`＋`.dv3-ws` `grid-template-rows:auto minmax(0,1fr)`（toolbar 混入 grid 自動排放會壞版——修正過的坑） |
| `tests/e2e_director_r2.spec.js`（新） | §八 18 項驗收＋DIR-RENDER Phase C/D/E（見另份報告 Round 2） |
| `playwright.config.js:87-95` | 新 project `director-r2`（隔離 server port 35392） |
| 截圖基線 8 檔 | `tests/e2e_director_v3.spec.js-snapshots/` desktop-ws-{shots,script}、mobile-{ws,side} × dark/light |

## TEST_RESULTS（Round 2）

隔離環境：`REACH_DATA_DIR=/tmp/dirr2-e2e/data`＋DB `reach_iam_e2e_r2` @127.0.0.1:55440＋
port 35392＋Mock Provider。`npx playwright test --project=director-r2`：**12/12 PASS**
（版面驗收 ×5 解析度＋⑫⑬⑭⑮⑯⑰⑱）；全套（directorv3vis＋directorv3＋director-r2＋directorrender）
乾淨 store 下 **20/20 PASS**。

註：R1 的 turn-restore 測試與 R2 spec 對同一專案建同名對話，重跑不冪等（strict mode
duplicate）——非本輪代碼缺陷，重跑前需清 store＋重啟 server（harness 已知限制）。

## §八 18 項驗收對照（原文未隨任務附上，18 項由裁示 A.1–A.4＋R1 範圍枚舉，待社長確認）

| # | 項目 | 狀態 |
|---|---|---|
| ① | body 解析期即帶 `dv3-immersive`（防閃爍） | PASS（spec ⑬：raw HTML `<body>` 含 class；`app.py:344-350`） |
| ② | 全域 sidebar 於工作區收合 | PASS（`display:none`，列表頁不受影響） |
| ③ | `.dv3` 無外層 padding | PASS（computed `0px/0px`） |
| ④ | 欄無圓角、無陰影 | PASS（computed `0px`、`none`） |
| ⑤ | 欄間僅 1px 分隔線（gap 0） | PASS（side `border-right:1px solid`、props `border-left:1px solid`） |
| ⑥ | 欄內 padding 8–12px | PASS（10px；chat pane 刻意 0，由 composer 自帶 10px——spec 改量 script pane） |
| ⑦ | 欄內部捲動（overflow auto） | PASS（side/pane `auto`） |
| ⑧ | composer 貼工作區底部 | PASS（composer bottom ＝ ws bottom，5 解析度皆然） |
| ⑨ | msgs 於 composer 上方正常流 | PASS |
| ⑩ | toolbar 高度變數化 | PASS（`--dv3-toolbar-h:36px`） |
| ⑪ | 高度基準 100dvh | PASS（`calc(100dvh - 62px)`；`--dv3-chrome-h` 為實測 topbar 高 62px——初值 50px 會造成 ws bottom 812>800 的 12px 溢出，已修正） |
| ⑫ | toolbar aria-label／Tooltip／鍵盤操作 | PASS（aria-label＝title＝「回首頁」/「專案列表」；Tab→Enter 導航實測） |
| ⑬ | 列表路由不帶沉浸 class | PASS |
| ⑭ | tabs 互斥不退步 | PASS（⑭＋directorv3vis 回歸） |
| ⑮ | composer 送出正常 | PASS（含 proposal 卡片渲染） |
| ⑯–⑱ | Phase D/E、解析失敗 | PASS（見 DIR-RENDER 報告 Round 2） |
| ⑰ | 版面驗收 ×5 解析度 | PASS（1280×800、1440×900、1920×1080、2560×1440、mobile 390×844） |
| ⑱ | 長對話捲動實測 | NOT TESTED（Mock 資料量少；同 R1） |

## BASELINE（Round 2）

Flat 改版再次改變工作區像素：差異 846,800 px（ratio 0.83，bbox 全區）。
對照圖 `docs/audit/evidence/2026-12-08_round2/r2-ws-diff-stack.png`（左原版／右 R2）；
回歸 5 頁 pixel-identical（前輪 studio/workbench 偽差異經 3 次隔離實驗確認為頁面動態內容）。
**社長已目視核准對照圖並授權更新**（2026-12-08）；`--update-snapshots` 後 `git status`
恰為 8 檔、全套重跑 20/20 PASS。

## CONSOLE_NETWORK_ERRORS（Round 2）

無。工作區（含 proposal 卡片渲染＋解析失敗 warn＋tab 巡覽＋toolbar 導航）：console error、
requestfailed、HTTP ≥400 全數 0。

## MERGE_GATE（Round 2）

- [x] 範圍內實作完成、隔離測試全綠（12/12＋全套 20/20）
- [x] 基線更新經社長授權（條件「更新後全套重跑、變動恰 8 檔」已滿足）
- [ ] 社長實機目視驗收後始可 merge（本輪未授權 merge/push/deploy）

## ROLLBACK（Round 2）

`git revert <R2_COMMIT>`；基線隨 revert 還原，無 DB/data 遷移。

# Round 3（2026-12-08，裁示 D＋E 之 E 部分：Composer 版面）

## ROOT_CAUSE（R3）

社長實測發現：①「模式」選單在輸入框下方（未先選模式再輸入）；②`.dv3-mode` label 缺
`white-space:nowrap`，「模式」兩字直排。D 部分（結構化輸出降級）見 DIR-RENDER 報告 Round 3。

## CHANGED_FILES（R3，E 部分）

| 檔案 | 變更 |
|---|---|
| `templates/director3.html:68-83` | `.dv3-mode` 移至 `.dv3-composer-top`（輸入框上方）；`.dv3-composer-bar` 只留 turn-state＋送出（右下） |
| `static/app.css:1010-1012` | `.dv3-composer-bar` 加 `justify-content:flex-end`（送出右下）；`.dv3-mode` 加 `white-space:nowrap` |
| `tests/e2e_director_r2.spec.js` | 新增「E.1/E.2」測試（幾何斷言） |
| `docs/audit/evidence/2026-12-08_round2/r3-composer-{light,dark,mobile-dark}.png` | E.3 截圖（目視驗證：模式上方、送出右下、橫排） |

## TEST_RESULTS（R3，E 部分）

| 檢查 | 結果 |
|---|---|
| E.1 模式在輸入框上方（mode.bottom ≤ input.top） | PASS（spec E.1/E.2 幾何斷言） |
| E.1 送出維持右下 | PASS |
| E.2 label nowrap、單行高（<30px） | PASS |
| E.3 截圖亮／暗／手機 | DONE（evidence 目錄三檔；亮色版經目視複核） |
| 全套 e2e | 22/22 PASS |

## BASELINE（R3）

| 基線 | 狀態 |
|---|---|
| `desktop-ws-shots-light` | **壞基線修正**——R2 授權 update run 當時 store 被先前測試的對話污染，捕捉到「對話」tab（XSS 氣泡＋r2-* 清單）而非分鏡 tab（dark 版與其餘 6 檔皆正確）。乾淨 store 重拍 |
| `mobile-ws-{dark,light}` | R3 composer 版面變更（模式移上方）的真實像素差異，隨 update 更新 |

（合計 3 檔變動；`git status` 可驗。）

## MERGE_GATE（R3）

- [x] 範圍內實作完成、隔離測試全綠
- [x] 基線變動已列差異並記錄（ws-shots-light＝壞捕捉修正；mobile-ws＝E.1 真實變更）
- [ ] 社長實機目視驗收後始可 merge（本輪未授權 merge/push/deploy）

## ROLLBACK（R3）

`git revert <R3_COMMIT>`；基線隨 revert 還原，無 DB/data 遷移。
