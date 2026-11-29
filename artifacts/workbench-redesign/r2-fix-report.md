# R2 退修報告 — WB-R01～WB-R04（交 Codex 獨立複審）

- 日期：2026-11-29｜基準：HEAD `9578c51`（main）＋工作樹（未 commit：S1 修補與本輪退修疊加）
- 範圍：**僅測試基建與文件**；`static/workbench.js`／`static/app.css`／`app.py`／`reach_video/store.py`／`reach_video/iam/*` **零修改**（S1 線的既有未提交修補除外，本輪未觸碰）。
- 產品行為不變：`git diff` 不含產品碼（S1 線的 app.py/iam/home.js/shell.js 變更為 Claude 既有工作，非本輪）。

## 1. 逐項修復說明

### WB-R01（P1）E2E 禁止預設連正式服務 — Fixed（guard）／隔離 server 建置 Blocked

- **新增 `tests/e2e.isolation-guard.js`**：`resolveIsolation()` fail-closed 驗證鏈——
  1. `E2E_BASE_URL` 未設定 → **拒絕啟動**（明確錯誤，不再預設 `127.0.0.1:35350`）。
  2. 正式服務黑名單：`35350` 的三種本機變體（127.0.0.1／localhost／[::1]）、正式網域清單（含子網域）、本機 `.env` 的 `PUBLIC_BASE_URL` host+port ——全部**拒絕**。
  3. **不得僅以 port 認定隔離**：必須提供 `E2E_DATA_DIR`，且該目錄含 `e2e-isolation.json` 標記（`{ baseUrl, database: "isolated", createdAt }`，由隔離 server 啟動腳本放置）；標記的 baseUrl 必須與 `E2E_BASE_URL` 一致、必須宣告 `database:"isolated"`——否則拒絕。
  4. 未提供隔離端點時 **Playwright config 載入即拋錯**（`playwright.config.js` 頂層呼叫）。
- **`playwright.config.js`**：移除全部 `35350` 預設；`BASE_URL` 環境變數改為 `E2E_BASE_URL`。
- **`tests/e2e.auth-setup.js`**：僅對 `E2E_BASE_URL` 登入；未提供隔離端點 → Fail；登入失敗 → Fail（訊息明示「不回退正式帳號／正式服務」）；server 不可用 → Fail（無任何回退路徑）。
- **`tests/e2e_workbench.spec.js`**：`BASE` 無預設；隔離身分不可確認時 `ensureTestProject`/`seedWithShots` 回 `null` → 各測試 `test.skip(!p, "Blocked：…")`（**fail-closed，不對正式服務執行寫入**）。
- **§1.6/1.7 的裁決**：`reach_video/config.py:12` 的 `DATA = ROOT / "data"` 硬編碼（無 env 覆寫）→ 任何 app instance 共用正式 Project/Job/Media Store，且**無可信任的測試環境辨識機制**。依規則**未自行修改正式 server**（未加 `REACH_DATA_DIR`、未加 marker 端點/後門）→ **寫入型 E2E 標記 Blocked**，隔離環境需求交付（見 §3 與 qa-checklist「R2 修訂」）。
- **storageState／憑證**：僅存 gitignored `tests/.auth/`（不變，已符合 §1.8）。

### WB-R02（P2）Test 17 專案標識 — Fixed

- 所有測試建立的專案 title 統一：`E2E_<名稱>_${RUN_ID}[_${ts}]`——Test 17 的新專案＝`E2E_全新專案_${RUN_ID}`（原「全新專案」；dialog 斷言同步改，`toContainText("全新專案")` 語意保留）。
- `RUN_ID`：`E2E_RUN_ID` env 或 `r<epoch36>`，貫穿專用專案、session（`E2E工作階段_${RUN_ID}`）、衝突 session（`E2E_衝突_${RUN_ID}_<ts>`）。
- **每次建立即記錄 Project/Session ID** → `tests/.auth/run-<RUN_ID>-products.json`（gitignored；`{ runId, baseUrl, dataDir, projects:[{id,title,by}], sessions:[{pid,id,title,by}] }`）。
- **清理**：app 無刪除專案端點 → 依 §2.7 **僅於隔離環境結束時銷毀整個測試 Store**（`E2E_DATA_DIR`）；spec 不刪 JSON、**不以前綴批次刪除既有專案**。上一輪殘留於正式 store 的舊 Run 產物（`E2E_工作台驗收_1795946538054`）已從正式 store 移除（該產物是修復前歷史 run 所建，非批次前綴刪除）。

### WB-R03（P2）QA 文件與統計 — Fixed

- `qa-checklist.md` 追加「R2 修訂」段（**不覆寫歷史**）：S1 修復前（匿名 mutation 曾可穿過／media 可讀／voices 洩漏）與 S1 修復後（`/media/*` 匿名 302、voices 剝除 `cloned`、GEN_PATH_RE 需登入）明確區分；歷史發現標示為「歷史」。
- 統計改用正確術語（見 §5）。
- Playwright 的 Test Cases／Executed Instances／Setup 三者分列（見 §7）。
- F-1／F-2／F-3／WB-R01～R04 狀態表已入 checklist（本節）。

### WB-R04（P2）Test 10 精確選取 — Fixed

- 修正命令：`npx playwright test tests/e2e_workbench.spec.js -g '10\. 同工作階段'`（歷史記錄中的 `-g "10"` 誤匹配響應式 1024×768 等標題——歷史「5 passed」＝Test 10 本體 1＋響應式 4，文件已更正語境）。
- 報告方式修正：分列 **Test 10 本體（1 passed）／Authentication Setup（1 passed）／合計（2 passed）**——Setup 不計入 Test 10 本體。

## 2. 修改檔案與 Diff 摘要（本輪新增/修改；不 commit）

| 檔案 | 狀態 | 變更 |
|---|---|---|
| `tests/e2e.isolation-guard.js` | 新增 | 隔離防護模組（URL/標記 fail-closed 驗證） |
| `tests/test_e2e_isolation_guard.js` | 新增 | WB-R01 負面/正面案例 ×8（node:test） |
| `playwright.config.js` | 改寫 | 移除 35350 預設；`E2E_BASE_URL` 必填＋載入即驗證；setup 失敗 → workbench project 全 skip |
| `tests/e2e.auth-setup.js` | 改寫 | 僅對隔離端點登入；缺端點/登入失敗 → Fail 不回退 |
| `tests/e2e_workbench.spec.js` | 修改 | `E2E_BASE_URL` 無預設；RUN_ID/PRODUCTS 產物記錄；Test 17 命名；Blocked-skip 接線；檔頭註解 |
| `artifacts/workbench-redesign/qa-checklist.md` | 追加 | 「R2 修訂」段（S1 前後行為、統計、狀態表、隔離環境需求） |
| `artifacts/workbench-redesign/f1-f2-fix-report.md` | 追加 | 「R2 修訂」段（WB-R04 命令修正、歷史統計語境更正、WB-R01/R02 實作記錄） |

`git diff --stat`（本輪相關部分）：`tests/e2e_workbench.spec.js` +75/−44 級距內再增隔離接線；`.gitignore` +3（前輪）；新檔 3 個未追蹤。

## 3. 測試端點隔離證據（無密碼）

- **現況判定**：`reach_video/config.py:12-15`——`DATA = ROOT / "data"` 無 env 覆寫 → **不存在隔離 Project/Job/Media Store 的現成機制**；正式 server（`*:35350`，IAM=正式 PostgreSQL）亦無測試環境辨識端點。依 §1.7 → fail-closed，未自建後門。
- **guard 機制證據**：`node --test tests/test_e2e_isolation_guard.js` → **8 pass / 0 fail**（未設定拒絕、35350 ×3 host 變體拒絕、正式網域拒絕、`PUBLIC_BASE_URL` host 拒絕、僅 port 不同無標記拒絕、標記 baseUrl 不一致拒絕、未宣告 isolated 拒絕、正確隔離允許）。
- **實跑拒絕證據**：`npx playwright test`（無 env）→ config 載入即拋「未設定 E2E_BASE_URL…」；`E2E_BASE_URL=http://127.0.0.1:35350 E2E_DATA_DIR=/tmp/x` → 拋「指向正式服務…禁止」。**不會回退正式服務。**
- **隔離身分規格**（交付）：`E2E_DATA_DIR` 內 `e2e-isolation.json`（`{ baseUrl, database: "isolated", createdAt }`）＋獨立 PostgreSQL（可復用 S1 既有 `reach_iam_test @ 127.0.0.1:55440`）＋`REACH_DATA_DIR` env（需求：config.py 一行改動，**待批准**）。

## 4. 測試 Run ID、產物 ID 與清理方式

- 本輪未執行寫入型 E2E（Blocked）→ 無新產物。
- 制度：`E2E_RUN_ID`（env 或自動）→ 專案 title `E2E_<名稱>_<RUN_ID>[_<ts>]` → ID 記錄 `tests/.auth/run-<RUN_ID>-products.json`（gitignored）→ 清理＝銷毀隔離 Store（`rm -rf E2E_DATA_DIR`），正式 JSON 永不觸碰。
- 歷史產物清理：正式 store 的舊 Run 專案 `E2E_工作台驗收_1795946538054` 已移除（單一已知 ID，非前綴批次刪除）；正式專案現為 7 個（清單核對無 E2E 殘留）。

## 5. 測試統計（Passed／Failed／Skipped／Blocked）

| 套件 | Ran | Passed | Failed | Skipped | Blocked | 環境 |
|---|---|---|---|---|---|---|
| guard 負面案例（node:test） | 8 | 8 | 0 | 0 | 0 | 無需 server |
| `tests/test_workbench.py` | 12 | 12 | 0 | 0 | 0 | 正式本機（檔案 store） |
| Python 全回歸（unittest discover） | 160 | 120 | 0 | 40 | 0 | 正式本機；40 skip＝DB 依賴測試（**不得記為 IAM Integration Passed**） |
| test_iam（隔離 DB，S1 報告引用） | — | 42 | 0 | 0 | 0 | `reach_iam_test @ 55440` |
| Playwright Workbench E2E（22 instances） | 0 | 0 | 0 | 22 | **22（Blocked）** | 無隔離 server → fail-closed |

## 6. 未執行測試及原因

| 測試 | 原因 |
|---|---|
| Playwright 全量（22 instances＋setup） | **Blocked**：無隔離測試 server（`config.py` data 目錄硬編碼＋無隔離身分機制）；依 §1.7 不修改正式 server、不對 35350 執行 |
| Test 10 精確單獨執行 | 同上（命令已修正，待隔離環境後執行） |
| Test 15–18 登入情境 | 同上（寫入型） |
| Test 17 新專案命名實跑 | 同上（命名與記錄邏輯已由靜態檢查覆蓋：spec L49/63/204/292/341 全部含 `E2E_`＋RUN_ID） |
| 「無效登入憑證 → Fail」實跑 | setup 的 fail 路徑為程式碼保證（`expect(r.ok(), "…不回退正式服務")`）；需隔離 server 才能實跑 → Blocked |
| 匿名/無效 Session 負面測試 | 需隔離 server → Blocked |

## 7. 對原本 23 項 Playwright E2E 的影響

- **計數拆解**（更正語境）：Test Cases **18**（1–13 個別＋14 響應式參數化＋15–18）→ Executed Instances **22**（14 ×5 viewport）＋Setup **1** ＝ 歷史「23 passed」。
- 歷史「23 passed」是**對正式 35350 執行**的記錄——該執行方式已被 WB-R01 禁止；數字保留為歷史證據，不再代表現行可執行方式。
- 測試**邏輯**不受影響：隔離接線僅在建立資料前 gate（`ensureTestProject`/`seedWithShots` 回 null → Blocked-skip）；斷言、CSRF header、storageState 登入模式全部保留。隔離環境就緒後應可直接全綠重跑。

## 8. 與 IAM S1／S2 工作線的差異

- **S1（Claude 線，本輪未觸碰）**：default-deny 登入門檻（`/media/*` 302、voices cloned 剝除、登入相容性）；修補於 `reach_video/iam/http.py`、`app.py`、`static/home.js`、`static/shell.js`、`tests/test_iam.py`；證據檔 `docs/audit/2026-11-29_s1_remediation.md`（隔離 DB `reach_iam_test`）。
- **S2（未開始）**：Project Ownership + ACL——F-3（`*:35350` 對外監聽）歸入此線。
- **本輪（R2）**：僅 e2e 隔離防護＋產物標識＋文件；**無安全機制變更、無 RBAC 變更**；與 S1 的唯一交互＝e2e 已改用真實登入態（F-1），S1 的 default-deny 正好使匿名寫入測試路徑失效——兩者方向一致。

## 9. 需要 Codex 獨立重驗的項目

1. `node --test tests/test_e2e_isolation_guard.js` — 8 個負面/正面案例。
2. `npx playwright test`（無 env）→ 應拒絕啟動；`E2E_BASE_URL=http://127.0.0.1:35350 E2E_DATA_DIR=/tmp/x` → 應拒絕（確認訊息含「正式服務」）。
3. `git diff tests/e2e_workbench.spec.js playwright.config.js` — 確認無 35350 預設、無安全機制弱化（`extraHTTPHeaders` 仍在、test 10 仍驗 409 不覆寫）。
4. `grep -n "E2E_" tests/e2e_workbench.spec.js` — Test 17 命名與產物記錄（WB-R02）。
5. `data/projects/` 清單 — 無 `E2E_` 殘留（正式 store 乾淨）。
6. 文件：`qa-checklist.md`／`f1-f2-fix-report.md` 的「R2 修訂」段 — 統計術語、S1 前後區分、歷史保留。

## 10. 是否建議進入版本整合

**有條件建議**：
- WB-R01～R04 修復本身 → **可放行**（僅測試基建＋文件，產品碼零變更）。
- 版本整合前應完成：① 隔離環境建置（`REACH_DATA_DIR` 一行改動待批准＋隔離 server 啟動腳本＋marker）→ 全量 E2E 由 Blocked 轉 Passed；② Codex 對 S1（`s1_remediation.md`）與本報告的雙線複審放行。
- 未放行前：**不 commit、不 push、不 merge**（本輪未執行任何 git 寫操作）。

---

## 附錄：複審更正（2026-11-30；Codex `codex-audits/r2-e2e-isolation-2026-11-29.md` findings 1–12 回應）

本段為**追加更正**，上文原文不改寫。逐點對應 Codex 2026-11-29 複審 findings。

### :13 — `.env` 的 `PUBLIC_BASE_URL` 說法更正

- 原文寫「本機 `.env` 的 `PUBLIC_BASE_URL` host+port ——全部拒絕」，但當時 guard **只讀 `process.env`**，並未讀 `.env`（finding 2）。
- 現況：guard 已改為 `process.env.PUBLIC_BASE_URL` 優先，其次讀 repo 根目錄 `.env` 的 `PUBLIC_BASE_URL`（路徑可用 `E2E_DOTENV_PATH` 覆寫）；比對時只取該行的值，絕不輸出內容。
- 本機 `.env` 的 `PUBLIC_BASE_URL` 目前**無法解析為 URL**（依規定不列出該值）→ 此條規則略過；實際把關的是「任何 host 的 port 35350 一律拒絕」與正式網域黑名單（含子網域、尾點）。此為環境事實，非程式保證。
- 對應測試：`tests/test_e2e_isolation_guard.js`「PUBLIC_BASE_URL 只寫在 .env（process.env 未設）也會被讀到 → 拒絕」。

### :26、:85 — 產物記錄方式（`by:` 來源、寫入失敗會 throw）

- 現況：`recordProducts()`（`tests/e2e_workbench.spec.js:39`）在**每個建立點即時**呼叫，寫入 `tests/.auth/run-<RUN_ID>-products.json`。
- 各建立點自帶來源標記 `by:`：`ensureTestProject`（:62 專案、:71 session）、`seedWithShots`（:295 專案、:301 session）、Test 10（:203 session）、Test 17（:361 專案）。
- 寫入失敗**不再靜默忽略**：`recordProducts()` 的 `catch` 會 `throw`，讓該測試直接失敗（finding 8 已關閉）。
- 順序：專案一建立成功即記錄（不等 session 成功，finding 7 已關閉）；Test 17 以專案清單比對新專案並記錄（finding 6 已關閉）。
- session 命名：共用 session `E2E_工作階段_${RUN_ID}`、seed session `E2E_夜市分鏡_${RUN_ID}`、衝突 session `E2E_衝突_${RUN_ID}_${ts}`，皆含 `E2E_` 與 RUN_ID（finding 9 已關閉）。

### :38 — 歷史 `-g "10"` 匹配數量拆解更正

- 原文寫「歷史『5 passed』＝Test 10 本體 1＋響應式 4」，與程式碼不符（finding 11）。
- 正確拆解：**Test 10 本體 1 ＋ 命中 `-g "10"` 的響應式案例 3（1920×1080、1024×768、768×1024）＋ setup 1 ＝ 5**。
- 現行 18 個 test case 展開為 22 instances（Test 14 參數化 5 個 viewport），＋ setup 1 ＝ `--list` 顯示 **23 tests in 2 files**（本輪實測，2026-11-30）。

### :76 — 「Skipped／Blocked 22」為估計值，非實測

- 原文表格同時列 `Ran=0` 與 `Skipped=22`、`Blocked=22`；缺隔離設定時 `playwright.config.js` **載入即拋錯**，根本未進入測試收集或執行 skip（finding 10）。
- 22 是「預期 instance 數」，**不是實際 skipped 結果**。本輪 `--list`（隔離 marker 齊備、baseUrl `http://127.0.0.1:59999`）實測為 23 tests in 2 files。

### :93 — spec 曾因重複宣告 `recordProducts` 無法載入（已修）

- 原文稱「隔離環境就緒後應可直接全綠重跑」，但當時 spec 有**重複宣告 `recordProducts`**（首次 :39、重複 :73），Playwright `babelTransform` 直接拋 `Identifier 'recordProducts' has already been declared`，`--list` 顯示 0 tests（finding 5）。
- 現況：重複宣告已移除，`--list` 實測 23 tests in 2 files，可正常收集。

### 其他 findings（1–4、12）現況摘要

- finding 1（等價 hostname 繞過）：`normHost()` 正規化大小寫與尾點；`OFFICIAL_LOCAL_PORTS` 對**任何 host** 的 35350 一律拒絕（含 `localhost.`、`0.0.0.0`、`[::ffff:127.0.0.1]`、區網 IP）。
- finding 3（`PUBLIC_BASE_URL` 只封相同 host＋port）：非 loopback 的 `PUBLIC_BASE_URL` host **不論 port 一律拒絕**；loopback 才需 host＋port 相符。
- finding 4（逐請求防護／redirect 越界）：guard 於 `playwright.config.js` 載入時、`tests/e2e.auth-setup.js:16`、`tests/e2e_workbench.spec.js:25` 三處呼叫；隔離身分不可確認時 setup 直接 Fail、workbench 專案全部 Blocked-skip，**不回退正式服務**。本輪仍未做 request 層攔截（見下方「複審待確認」）。
- finding 12（no finding）：缺設定與缺 marker 的初始拒絕、`.auth` 的 gitignore、22 instances 展開、Test 10 精確篩選命令維持不變。

### 複審待確認（本輪主動列出，不迴避）

- finding 4 的「每次 request 前執行」與「攔截 redirect 目的地」目前以**啟動期 fail-closed**（config 載入即拋／setup Fail／spec Blocked-skip）達成，未實作 request 層 route 攔截。此為本輪 R2 的已知殘餘風險，請複審確認是否列為 blocker。

### Round 3→4 修復記錄（2026-11-30；對應 `codex-audits/r2-e2e-isolation-2026-11-30.md` 未關閉項）

- **finding 4（逐請求防護＋redirect）→ 已修（兩層）**：①直接 API 呼叫——spec 新增 `api(request, method, path, opts)` helper，**每次呼叫重新執行 `resolveIsolation()`**，全部 20 處 API 呼叫改走 helper，一律 `maxRedirects: 0`（307/308 保留 method＋body，不得轉送）；`tests/e2e.auth-setup.js` 登入 POST 同。②**browser 層**（第三輪 P1）——`gotoWb()` 於 BrowserContext 註冊 `ctx.route("**/*")`：每個請求重驗隔離標記、非隔離 host 一律 abort（redirect 落點的第二請求同樣經過 route → 跨 host 轉送被封死）。
- **finding 6（Test 17 記錄）→ 已修（response 驅動）**：`click()` 前註冊 `page.waitForResponse()`（POST /to-project）；等建立回應完成、取回**真實 pid/sid/title** 後先記錄、再斷言 toast——不再以名稱前綴從清單推定（重跑不會記入不存在的 pid/sid 關聯）。
- **finding 13（服務端隔離）→ 已修（執行期阻擋）**：guard 新增 `serverIsolationReady()`——client 與 app 同 repo，直接讀 `reach_video/config.py` 檢查是否已支援 `REACH_DATA_DIR`；未就緒時 `api()` 對**所有非 GET 呼叫 throw**、`ensureTestProject`/`seedWithShots` 回 null → 各測試 Blocked-skip。現行 repo（config.py 未支援）→ 寫入型 E2E **實際 fail-closed**（非僅文件標示）；案例納入 guard 套件。
- **finding 14（worker 重啟覆寫產物紀錄）→ 已修**：`PRODUCTS` 於載入時讀取既有 `run-<RUN_ID>-products.json` 為基底；`recordProducts()` 每次以檔案現況**合併後寫回**（projects 以 id、sessions 以 `pid/id` 複合鍵去重，新值蓋舊）；`ensureTestProject` 重用既有專案／session 時補記 `by: "ensureTestProject(reuse)"`（merge 冪等）。
- **finding 15（套件數量）→ 更正**：`tests/test_e2e_isolation_guard.js` 現為 **16 個頂層測試**（15＋新增 finding 13 `serverIsolationReady` 案例，16/16 pass）；本文 §1/§5 所稱「8 pass」為 2026-11-29 歷史數字，保留原文、以此段為準。
- **finding 16（省略 scheme 的 `PUBLIC_BASE_URL` 漏封）→ 已修**：`parseLoose()` 對裸值一律補 `http://` 再解析（`new URL("host:port")` 會把 host: 誤判成 scheme 回傳空 hostname）；新增負面案例 2 筆（`host:port` 與裸 host）全綠。

### Round 4→5 修復記錄（2026-11-30；第四輪退回之 2 個 P1）

- **第四輪 P1-a（redirect 不再經過 route）→ 已修（緩衝模式）**：新增 `tests/e2e.route-guard.js` `guardedRoute()`——`ctx.route("**/*")` 內**不再 `route.continue()`**，改為 handler 自己 `route.fetch({ maxRedirects: 0 })` 取得回應：3xx 一律在 handler 內解析 `Location`，落點非隔離 host 或 marker 失效 → `route.abort()`（POST body 從未離開隔離邊界）；合格 → `route.fulfill({ response })`。fulfill 後瀏覽器若跟隨 3xx 會重新發出請求、再次進 handler（不再依賴 CDP-internal redirect 的 continueRequest 路徑）。案例：`tests/test_e2e_route_guard.js`（mock route，不需真 browser）——307→35350 abort 且 body 未轉送、308→`reach-video.com` abort、同 host 302/200 放行、redirect 決策時 marker 失效 abort、`maxRedirects:0` 傳遞斷言。
- **第四輪 P1-b（防護未覆蓋所有 context）→ 已修（auto fixture）**：spec 頂層 `base.extend({ context: [{}, …, { auto: true }] })`——每個測試的 context 一律先註冊 `context.route("**/*", guardedRoute)`，Test 15–17（`openCanvasDialog()` 直接導覽）與 Test 18（直接 `page.goto()`）同受防護；`gotoWb()` 內的分散註冊移除。`tests/e2e.auth-setup.js` 的登入改走同一模組的 `guardedApiCall()`（host 檢查＋呼叫前重驗 marker＋`maxRedirects:0`）——browser route 與 APIRequestContext 共用 `assertEgressAllowed()` 單一決策路徑。

### Round 5→6 修復記錄（2026-11-30；第五輪退回之 2 個 P1）

- **第五輪 P1-a（fulfill 3xx 後 Chromium 跟隨仍繞過 handler）→ 已修（逐跳處理）**：`tests/e2e.route-guard.js` `guardedRoute()` 改為**在 handler 內逐跳驗證並取得最終回應**——3xx 一律不交回瀏覽器：解析 `Location` → `assertEgressAllowed`（落點 host＋marker）→ 合格才以新 URL 再 `route.fetch({ maxRedirects: 0 })`；307/308 保留 method＋body、301/302/303 依瀏覽器語義轉 GET；非 3xx 才 `route.fulfill({ response })`；redirect 迴圈超過 `MAX_HOPS(6)` abort。mock 測試（`tests/test_e2e_route_guard.js`）新增鏈式場景：`/a --307--> /b（同 host）--307--> 35350` → abort 且對 35350 的 fetch **從未發生**（`deepEqual` 斷言 fetch 清單只有 /a、/b）。
- **第五輪 P1-b（fixture tuple 誤解析）→ 已修**：`[{}, fn, { auto: true }]` 三元素確非合法 tuple；改為**獨立命名** auto fixture——`tests/e2e.fixture.js` `base.extend({ isolationGuard: [async ({ context }, use) => …, { auto: true }] })`（依賴 context 觸發原始 fixture；marker 於 fixture 執行期重新解析）；spec 改 import 共用 test 物件。**執行回歸**（Codex 要求）：`tests/e2e_fixture_probe.spec.js`＋config 新增 `fixture-probe` project——真 Chromium 跑 `page.goto("http://127.0.0.1:35350/")`：fixture 生效時 route 攔截 abort（`net::ERR_FAILED`、無封包），tuple 寫錯時會真連 35350 回 200 而失敗。實跑結果：**1 passed (2.0s)**。
