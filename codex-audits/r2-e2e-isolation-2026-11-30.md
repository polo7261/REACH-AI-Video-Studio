---
source: codex-review.sh
date: 2026-11-30
effort: high
targets: artifacts/workbench-redesign/r2-fix-report.md tests/e2e.isolation-guard.js tests/e2e.auth-setup.js playwright.config.js tests/e2e_workbench.spec.js tests/test_e2e_isolation_guard.js .gitignore codex-audits/r2-e2e-isolation-2026-11-29.md
raw_log: /tmp/codex-review-20261130-004812.log
---

# codex second-opinion raw output — r2-e2e-isolation

**Review focus**: Review the uncommitted E2E isolation changes (run 'git diff HEAD' and read the untracked files listed) against the claims in artifacts/workbench-redesign/r2-fix-report.md and against the 12 findings recorded in codex-audits/r2-e2e-isolation-2026-11-29.md. For EACH of those 12 prior findings, state whether the current code now closes it, with file:line evidence. Additionally check: (1) whether any code path lets Playwright run write-type tests against the production server or without a valid e2e-isolation.json marker; (2) whether the isolation guard runs before every request including the auth setup, and whether a redirect could cross the isolation boundary; (3) whether login failure or unconfirmable isolation can fall back to writing instead of failing or skipping; (4) whether the test product naming and the run-<RUN_ID>-products.json record cover every create path and are gitignored; (5) whether the report's statistics, counts and commands match the code, including the appended correction section. For each finding give file:line, severity, a concrete failure scenario, and your confidence. Say explicitly if a claim in the report is not supported by the code.

```
1. **原 finding 1：no finding，已關閉。** 位置：`tests/e2e.isolation-guard.js:36、72、73`。35350 已對所有 host 封鎖；正式網域比對會處理大小寫、尾點及子網域。原列出的等價位址均被拒絕。信心：高。

2. **原 finding 2：no finding，已關閉。** 位置：`tests/e2e.isolation-guard.js:46、75`。目前確實讀取 repo `.env` 的 `PUBLIC_BASE_URL`，以 `process.env` 優先；原本「完全未讀 `.env`」的問題已消失。信心：高。

3. **原 finding 3：no finding，已關閉。** 位置：`tests/e2e.isolation-guard.js:78`。對可正常解析的非 loopback 正式 host，換 port 仍會拒絕。信心：高。

4. **原 finding 4：未關閉，逐請求防護與 redirect 邊界仍缺失。** 位置：`tests/e2e.auth-setup.js:16、24`、`tests/e2e_workbench.spec.js:25、50`、`playwright.config.js:25`。嚴重度：**high**。setup 僅登入前檢查一次，spec 快取 `ISO`；記憶體重現中，marker 移除後仍送出兩個建立請求，未重新檢查。登入 POST 也未限制 redirect，本機 Playwright 實作會保留 307／308 的 method 與 body，可將登入資料轉送正式服務。報告 `r2-fix-report.md:163` 所稱啟動檢查已「達成」逐請求與 redirect 防護，**不受程式碼支持**。信心：高。

5. **原 finding 5：no finding，已關閉。** 位置：`tests/e2e_workbench.spec.js:39`。`recordProducts` 僅剩一次宣告；語法檢查及本機 Playwright Babel 轉換均通過。信心：高。

6. **原 finding 6：部分修復，複製出的 session 仍未記錄。** 位置：`tests/e2e_workbench.spec.js:360、363`、`app.py:3111`。嚴重度：**medium**。Test 17 現在會記錄目標專案，但沒有將目標專案內的 session 加入 `PRODUCTS.sessions`；成功路徑的記憶體重現亦確認缺漏。若建立成功後 toast 斷言失敗，連目標專案都不會記錄。報告 `r2-fix-report.md:135` 宣稱 finding 6 已關閉，**不受程式碼支持**。信心：高。

7. **原 finding 7：no finding，已關閉。** 位置：`tests/e2e_workbench.spec.js:295、296、298`。seed 專案已在建立 session 前記錄；後續 session request 失敗不會再阻止該專案紀錄落盤。信心：高。

8. **原 finding 8：no finding，已關閉。** 位置：`tests/e2e_workbench.spec.js:43`。產物紀錄寫入失敗會拋錯，不再靜默忽略並讓測試通過。信心：高。

9. **原 finding 9：no finding，已關閉。** 位置：`tests/e2e_workbench.spec.js:64、202、297`、`app.py:3102`。明確建立的 session 名稱均含 `E2E_` 與 RUN_ID；Test 17 複製時保留來源名稱。信心：高。

10. **原 finding 10：no finding，附錄已更正。** 位置：`artifacts/workbench-redesign/r2-fix-report.md:146、147`、`playwright.config.js:16`。附錄明確撤回「實際 skipped 22」的解讀，承認缺設定時在 config 載入階段失敗，22 僅為預期 instances。信心：高。

11. **原 finding 11：no finding，附錄已更正。** 位置：`artifacts/workbench-redesign/r2-fix-report.md:141`、`tests/e2e_workbench.spec.js:198、261`。`-g "10"` 對應 Test 10 加三個響應式 instances，再加 setup；更正後的拆解符合目前標題。信心：高。

12. **原 finding 12：no finding。** 位置：`tests/e2e.isolation-guard.js:93、110、118、121`、`tests/e2e.auth-setup.js:22、25`、`playwright.config.js:39`、`.gitignore:27`。初始缺設定、缺 marker 或 marker 不匹配會拒絕；明確登入失敗沒有帳號或服務回退路徑。憑證、state 與產物紀錄均被 gitignore；22 個 workbench instances 及精確 Test 10 篩選也符合程式碼。信心：高。

13. **額外問題：本機 marker 無法證明服務使用隔離 Store。** 位置：`tests/e2e.isolation-guard.js:105、117、125`、`reach_video/config.py:12`、`artifacts/workbench-redesign/r2-fix-report.md:19`。嚴重度：**high**。guard 只核對本機 JSON，沒有確認遠端服務的資料目錄或 DB。若在另一個 port 啟動同一份 app，再提供匹配 marker，guard 即允許執行，但 app 仍使用正式 `ROOT/data`。報告所稱隔離環境未就緒便會維持 Blocked，**並非程式保證**。信心：高。

14. **額外問題：worker 重啟可覆寫同一 run 的既有產物紀錄。** 位置：`tests/e2e_workbench.spec.js:30、31、42、54`。嚴重度：**medium**。設定固定 `E2E_RUN_ID` 時，測試失敗後的新 worker 會重新建立空的 `PRODUCTS`，再覆寫相同 JSON；重用既有專案與 session 時也不補記。後續建立可使先前紀錄消失，違反完整追蹤宣稱；記憶體重現已確認覆寫。信心：高。

15. **額外問題：報告仍將目前 guard 套件寫成 8 個測試。** 位置：`artifacts/workbench-redesign/r2-fix-report.md:46、58、72、103`、`tests/test_e2e_isolation_guard.js:37`。嚴重度：**low**。目前檔案有 **14 個**頂層測試；附錄新增案例後未同步更正套件數量，因此現行驗證指令旁的預期數量不符程式碼。信心：高。

16. **額外問題：省略 scheme 且含 port 的 `PUBLIC_BASE_URL` 會漏封正式 host。** 位置：`tests/e2e.isolation-guard.js:61、64、78`。嚴重度：**medium**。例如 `PUBLIC_BASE_URL=prod.example.io:8443`，`new URL()` 會將冒號前內容視為 scheme，回傳沒有 hostname 的 URL，使補上 `http://` 的分支不執行；此時 `http://prod.example.io:9443` 不被認定為正式位址，搭配 marker 即可通過。程式註解宣稱支援此格式，實際行為不支持。信心：高。```

---

## Round 3（2026-11-30）
聚焦第三輪 4 項未關閉（4／6／13／修復請求）。判定：14/15/16 關閉；退回 4 項（P1×2：redirect 繞過 route handler——`route.continue()` 後 redirected request 直接 `Fetch.continueRequest` 不再進 handler；防護只在 `gotoWb()` 註冊，Test 15–18 直達導覽未受防護。P2×2：Test 17 等待建立；重跑記入不存在 pid/sid 關聯）。

## Round 4（2026-11-30）
第三輪 4 項中 2/3/4 關閉（13 僅確認現行 config 的執行期阻擋）；退回 2 個 P1：①緩衝模式仍把 307 fulfill 給瀏覽器——Chromium adapter 對 redirect 不區分回應來源、跟隨請求仍不進 handler（`coreBundle.js:37945-37950,37985-37994`）；②`[{}, fn, { auto: true }]` 三元素非合法 fixture tuple——FixturePool 解析為普通陣列值、handler 不執行、所有用 page 的測試無法開始。

## Round 5（2026-11-30）
9/9 mock 測試與語法檢查通過；FixturePool 重現確認 fixture 誤解析、Chromium adapter 原始碼確認 redirect 放行分支仍在。退回 2 個 P1：①應在 handler 內**逐跳**驗證並取得最終回應（或拒絕 redirect）；②改用獨立命名、依賴 context 的 `[fn, { auto: true }]` fixture＋加入實際 fixture 執行的回歸測試。

## Round 6（2026-11-30）— 放行
P1-a 已關閉（`tests/e2e.route-guard.js:42-64` 每跳先驗證、fetch 禁止自動 redirect、只 fulfill 非 3xx；鏈式越界斷言 `tests/test_e2e_route_guard.js:38-49`）。P1-b 已關閉（`tests/e2e.fixture.js:10-15` 合法 auto fixture；workbench spec:20 與 fixture probe:5 共用；guard 於 use() 前註冊）。單元測試 10/10 通過；Chromium probe 唯讀限制未重跑（1 passed 為修復報告記載）。VERDICT: 放行。
