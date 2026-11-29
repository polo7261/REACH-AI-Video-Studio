---
source: codex-review.sh
date: 2026-11-29
effort: high
targets: artifacts/workbench-redesign/r2-fix-report.md tests/e2e.isolation-guard.js tests/e2e.auth-setup.js playwright.config.js tests/e2e_workbench.spec.js tests/test_e2e_isolation_guard.js .gitignore
raw_log: /tmp/codex-review-20261129-230851.log
---

# codex second-opinion raw output — r2-e2e-isolation

**Review focus**: Review the uncommitted E2E isolation changes (see 'git diff HEAD' and the untracked files listed) against the claims in artifacts/workbench-redesign/r2-fix-report.md items WB-R01 to WB-R04. Check: (1) whether any code path lets Playwright run write-type tests against the production server (port 35350 in any localhost form, the production domain, the PUBLIC_BASE_URL host from .env) or without a valid e2e-isolation.json marker; (2) whether the guard runs before every request, including the auth setup project; (3) whether login failure or unconfirmable isolation can fall back to writing instead of failing or skipping; (4) whether test product naming (E2E_ plus RUN_ID) and the run-<RUN_ID>-products.json record cover every create path and are gitignored; (5) whether the report's statistics, counts and commands match the code. For each finding give file:line, severity, and a concrete failure scenario. Say explicitly if a claim in the report is not supported by the code.

```
1. **正式位址黑名單可被等價 hostname 繞過** / 位置：`tests/e2e.isolation-guard.js:34` / 嚴重度：**high** / 原因：未正規化尾端句點與 IPv4-mapped IPv6。直接執行 guard 已確認：搭配匹配的 marker，`http://localhost.:35350`、`http://[::ffff:127.0.0.1]:35350`、`https://reach-video.com.` 均被接受，可能對正式服務登入及寫入。WB-R01 的正式服務封鎖保證不受程式碼支持。/ 信心：高。

2. **沒有讀取 `.env` 的 `PUBLIC_BASE_URL`** / 位置：`tests/e2e.isolation-guard.js:40`、`playwright.config.js:12` / 嚴重度：**high** / 原因：只讀 `process.env.PUBLIC_BASE_URL`，入口沒有載入 `.env`。若正式網域僅設定在 `.env`、未 export 且不在硬編碼名單，提供匹配 marker 後即可通過。報告 `r2-fix-report.md:13` 宣稱封鎖本機 `.env` 位址，程式碼不支持。/ 信心：高。

3. **`PUBLIC_BASE_URL` 只封鎖相同 host＋port，沒有封鎖整個正式 host** / 位置：`tests/e2e.isolation-guard.js:43` / 嚴重度：**medium** / 原因：例如正式設定為 `https://prod.example.io`，測試指定 `http://prod.example.io:35350` 並提供匹配 marker，仍會通過；若該位址暴露同一正式服務，就會執行正式寫入。未滿足本次要求的正式 host 封鎖。/ 信心：高。

4. **guard 沒有在每次 request 前執行，redirect 亦可越過隔離邊界** / 位置：`tests/e2e.auth-setup.js:24`、`tests/e2e_workbench.spec.js:25`、`playwright.config.js:25` / 嚴重度：**high** / 原因：setup 僅登入前驗證一次，spec 快取 `ISO.ok`；marker 後續失效仍可繼續寫入。也沒有攔截 request 目的地或 redirect；本機 Playwright 實作會跟隨 307/308 並保留 POST body，因此通過檢查的端點可將登入 POST 轉送正式服務。包含 auth setup 的逐請求防護要求未成立。/ 信心：高。

5. **重複函式宣告導致 Playwright 無法載入 spec** / 位置：`tests/e2e_workbench.spec.js:73`，首次宣告於 `:39` / 嚴重度：**medium** / 原因：使用本機 Playwright 的 `babelTransform` 已重現 `Identifier 'recordProducts' has already been declared`。即使隔離環境就緒，仍會在收集測試時失敗；報告 `r2-fix-report.md:93` 所稱可直接重跑，不受目前程式碼支持。/ 信心：高。

6. **Test 17 建立的新專案及複製 session 沒有記錄** / 位置：`tests/e2e_workbench.spec.js:343` / 嚴重度：**medium** / 原因：UI 完成跨專案複製後，只檢查 toast 與來源 session，未取得目標 ID，也沒有更新 `PRODUCTS`。成功執行時，產物清單必定缺少目標專案及其 session。報告 `r2-fix-report.md:26` 的「每次建立即記錄」不成立。/ 信心：高。

7. **seed 建立專案後，要等 session 建立成功才落盤記錄** / 位置：`tests/e2e_workbench.spec.js:292` / 嚴重度：**medium** / 原因：專案成功建立後，若下一個 session request 超時、回傳錯誤或解析失敗，`:296` 的 `recordProducts()` 不會執行，留下未記錄的專案。WB-R02 的逐次建立記錄保證不成立。/ 信心：高。

8. **產物記錄寫入失敗會被靜默忽略** / 位置：`tests/e2e_workbench.spec.js:73` / 嚴重度：**medium** / 原因：`catch {}` 吞掉所有檔案錯誤；例如 `tests/.auth/` 不可寫或磁碟已滿，測試仍繼續建立資料並可能通過，但完全沒有產物紀錄。報告的記錄保證不受程式碼支持。/ 信心：高。

9. **session 命名未全面包含 `E2E_` 與 RUN_ID** / 位置：`tests/e2e_workbench.spec.js:63`、`:294` / 嚴重度：**low** / 原因：共用 session 使用 `E2E工作階段_…`，seed session 固定為「夜市分鏡」，後者也沒有 RUN_ID；Test 17 會複製此名稱。以要求的命名規則辨識所有測試產物時會漏掉這些 session。/ 信心：高。

10. **未啟動的 E2E 被列為已 skipped** / 位置：`artifacts/workbench-redesign/r2-fix-report.md:76` / 嚴重度：**low** / 原因：表格同時列 `Ran=0`、`Skipped=22`；但缺少隔離設定時，`playwright.config.js:16` 直接拋錯，尚未進入測試收集或執行 skip。22 是預期 instance 數，不能據此宣稱有 22 個實際 skipped 結果。/ 信心：高。

11. **歷史 `-g "10"` 的匹配數量拆解錯誤** / 位置：`artifacts/workbench-redesign/r2-fix-report.md:38` / 嚴重度：**low** / 原因：現有標題只匹配 Test 10，加上 `1920×1080`、`1024×768`、`768×1024` 三個響應式案例，共四個 workbench instances；若合計五個，另一個應是 setup。報告寫成「Test 10＋響應式四個」，與程式碼不符。/ 信心：高。

12. **明確登入錯誤後回退正式帳號／服務：no finding。** 缺設定與缺 marker 的初始拒絕、`.auth` 的 gitignore、18 類測試展開為 22 instances，以及修正後的 Test 10 精確篩選命令：**no finding**。```
