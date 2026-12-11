# START-01 R2 回報（OMP）

- 日期：2026-12-10
- 對象：`feat/start-create-bgjob`（接 R1 `93ac2de` 之後，本回報單一 commit）
- 範圍：審查 S5（金鑰無效訊息）、S6（頁尾 port 寫死）。
- 限制遵循：只在本 worktree；未 merge/push；未用 `git stash`／`stash pop`／`reset --hard`；測試用 `REACH_DATA_DIR` 暫存＋獨立 port＋Mock／無效 Key（本輪 0 次付費 LLM 呼叫）；未碰 127.0.0.1:35350、正式 `data/`、正式 PostgreSQL（`reach_iam_test` 測試庫僅唯讀列表確認存在）。

## S5：Key 無效訊息（根因→修法→驗證）

**根因確認**：`explain_failure` 的規則以子字串 `"401"` 比對，但 aliyun 的 401 原文是
`[aliyun] Invalid API-key provided. For details, see: …`——無 "401" 字樣 → 未命中 → passthrough 原文。

**改動**：

| 檔案:行 | 內容 |
|---|---|
| `app.py:1186-1198`（`explain_failure`） | 新增通用金鑰規則：`invalid[\s_-]*api[\s_-]*key|incorrect[\s_-]*api[\s_-]*key|unauthorized|401`（`re.I`，不分大小寫），命中→`「<provider> API Key 無效或未授權，請到『API 與網址』（/api-page）檢查金鑰（原始訊息：<原文>）」`；無 provider 時 `<provider>` 為「服務」。舊 `("401", …)` 規則刪除（被新規則取代）。圖片／影片／劇本 job 共用同一函式→同一條規則（`_shot_job_failed`、`_record_script_failure` 等所有呼叫端不變）。冪等：既有守衛 `（原始訊息：` 已轉換→原樣返回。 |
| `app.py:1191-1195` | 劇本流程的例外先被 `ScriptExpandError` 包過一層「LLM 產生劇本失敗：…」——金鑰規則比對與引用時剝除，讓「原始訊息」貼近 Provider 原文；未命中的 passthrough 維持原訊息（非金鑰錯誤的既有顯示不變）。此層為**實測中發現**（見「偏差 1」），規格未明列。 |
| `static/home.js:88-96`（`setFailed`） | 彈窗失敗區塊附加 `<a href="/api-page">`「前往模型設定」（i18n `home.openModelSettings`）。 |
| `static/studio.js:354-358`（`renderScriptBanner`） | script_error 橫幅加 `<a class="ghost small" href="/api-page">前往模型設定</a>`（重試鍵之前）。 |
| `static/shell.js:90/238/387` | 新增 `home.openModelSettings` 三語系（前往模型設定／前往模型设定／Open model settings）。 |
| `static/app.css:184-185` | `.start-err a`／`.script-banner a` 連結配色（主題變數）。 |

**單元測試**（`tests/test_start01_r2.py::S5ExplainFailureTest`＋`S5FailureUiLinkTest`）：
- aliyun `Invalid API-key provided` ✔、minimax `Unauthorized` ✔、volcano `invalid_api_key` ✔（規格要求三種原文各一）。
- 不分大小寫（`Incorrect API key`）＋裸 `HTTP 401`（無 provider→「服務」）。
- 冪等：轉換過的訊息再進一次不重複包一層 ✔。
- 通用性：影片 job 情境原文（`[minimax] video task failed: 401 Unauthorized`）同樣轉換 ✔。
- ScriptExpandError 前綴剝除（原始訊息不含「LLM 產生劇本失敗：」）＋非金鑰錯誤保留既有格式。
- UI 斷言：home.js 彈窗與 studio.js 橫幅都含 `/api-page` 連結；i18n 鍵三語系齊。

**隔離實測**（`REACH_PORT=35381`＋`ALIYUN_API_KEY=invalid-r2-live`，401 零計費）：
- 彈窗（`evidence/14-modal-failure-link.png`）：「aliyun API Key 無效或未授權，請到『API 與網址』（/api-page）檢查金鑰（原始訊息：[aliyun] Invalid API-key provided…）」＋「前往模型設定」連結 ✔。
- 工作台橫幅（`evidence/16-studio-banner-link.png`）：同訊息＋時間＋provider＋前往模型設定＋重試 ✔。
- **冪等實測**：橫幅 reload 後逐字相同（不重複包一屍）✔（腳本斷言 `idempotent: true`）。
- 首頁卡片：紅色「生成失敗」chip ✔（`evidence/15-card-failed.png`）。

## S6：頁尾 port 寫死

**改動**：

| 檔案:行 | 內容 |
|---|---|
| `app.py:12`（`import os`） | 原本 `os` 只在函式內 import；提昇至模組層。 |
| `app.py:79-93` | `service_addr_from_env(environ)`：讀 `REACH_PORT`（預設 35350）＋`REACH_HOST`（空或 `0.0.0.0` 顯示 `127.0.0.1`；明確 host 則原樣顯示）；`SERVICE_ADDR = service_addr_from_env()`＋`@app.context_processor` 注入所有模板。 |
| `templates/base.html:57` | `v0.4 · {{ service_addr }}`（取代寫死的 `127.0.0.1:35350`）。 |
| `templates/plugin.html:87-89` | `reach.localNote` 的 no-JS 後備文字同樣改用 `{{ service_addr }}`。 |
| `static/shell.js:30/177/324` | 三語系 `reach.localNote` 的 `127.0.0.1:35350` → `{addr}` 佔位。 |
| `static/shell.js:456-463`（`applyLang`） | 渲染時從頁尾 `.side-bottom .ver`（後端注入的真實位址）取值替換 `{addr}`；取不到時後備 `127.0.0.1:35350`。 |

**測試**（`tests/test_start01_r2.py::S6ServiceAddrTest`）：
- `service_addr_from_env`：預設 `127.0.0.1:35350`、`REACH_PORT=35381`→`127.0.0.1:35381`、`0.0.0.0`→`127.0.0.1`、明確 host 原樣 ✔。
- 頁尾渲染：patch `SERVICE_ADDR` 後 `GET /` 回 HTML 含 `v0.4 · 127.0.0.1:35381` 且不含 `127.0.0.1:35350` ✔；`/plugin` 後備文字同理 ✔。
- 靜態斷言：`base.html` 無 `35350`；`shell.js` 三條 `reach.localNote` 皆用 `{addr}` 且無 `35350`（applyLang 的 JS 後備值除外）✔。

**隔離實測**（`REACH_PORT=35381`）：
- 頁尾（server HTML 與瀏覽器皆驗）：`v0.4 · 127.0.0.1:35381` ✔（`evidence/16-studio-banner-link.png` 左下）。
- `reach.localNote` 三語系（Playwright 實際切換語言讀取 `textContent`）：繁中／簡中／英文都顯示 `127.0.0.1:35381` ✔（`evidence/13-plugin-localnote.png`）。

## 測試結果

```
REACH_DATA_DIR=<tmp> DATABASE_URL= python -m pytest tests/test_start01_r2.py -q
→ 17 passed
REACH_DATA_DIR=<tmp> python -m pytest tests/test_iam.py tests/test_start01_r2.py tests/test_start_create.py tests/test_bgjobs_p0.py -q
→ 130 passed, 0 failed
```

完整全套（序列執行；環境與 R1 基線一致：`TEST_DATABASE_URL=<reach_iam_test>`）：
```
TEST_DATABASE_URL=<reach_iam_test> REACH_DATA_DIR=<tmp> python -m pytest tests/ -q
→ 40 failed, 933 passed, 3 skipped, 16 subtests passed (577s)
```

紅燈歸因（與 R1 基線 41 逐檔比對）：
- `test_skl04e_env_guard.py` 18＋`test_skl04e_r7_closure.py` 14＋`test_skl04e_network_guard.py` 6－＝環境守衛（要求在 SKL04* worktree＋Seatbelt 沙箱；本 worktree 必紅）。network_guard 本輪 6（R1 記 5）——多的是 `N2TransportGuardTest::test_mock_miss_no_real_network_fallback`（`KeyError: 'nonexistent-provider'`，mock reload 狀態依賴的既有 flake，逐輪浮動），與本工作線改動無關。
- `test_authz_matrix.py` 2＝既有紅燈（路由總數硬編碼落後；與 R1 同因同集合）。
- `test_skl02_skill_access.py` **0**（R1 記 1）——R1 與本輪前兩次全掃的該紅燈源自**執行環境被正式 `.env` 變數汙染**（見偏差 3），乾淨環境下本輪通過。

## 偏差

1. **「LLM 產生劇本失敗：」前綴剝除（規格外補充）**：首次隔離實測發現劇本失敗的「原始訊息」內含 `ScriptExpandError` 先包過的「LLM 產生劇本失敗：」前綴（`app.py:1764` 的例外組合先於 `explain_failure`），讀起來像雙層包裝。在金鑰規則的比對與引用時剝除該前綴（`app.py:1191-1195`）＋2 個案例鎖定行為；未命中金鑰規則的訊息維持既有顯示（前綴保留）。屬 S5「通用規則」的完成度修正，非行為擴張。
2. **S6 的 `{addr}` 後備值**：`applyLang` 在頁尾元素不存在時後備 `127.0.0.1:35350`（與 app 預設一致）。所有走 `base.html` 的頁面皆有頁尾，後備僅防 DOM 變更。
3. **執行環境汙染事故（非產品碼、已隔離）**：本工作線啟動隔離 server 時以 `set -a; source 正式 .env; set +a` 載入金鑰——`set -a` 把 `.env` 全部變數（含 `REGISTRATION_ENABLED=true` 等）永久 export 進**持久 shell session**，之後同 session 的 pytest 全掃繼承它們：`test_iam.py::test_register_disabled_by_default`（202≠403）與 `test_skl02_skill_access`（200≠403）因此多紅（R1 基線 41 的計數也受此影響；R1 當時 shell 尚未被汙染）。已改用 for 迴圈逐一 `unset` 清除 `.env` 帶入的變數後重跑——定案數字見上（`test_iam` 回綠、skl02 回綠）。教訓：sourcing `.env` 應在子殼或用 `env -i`，不影響本工作線任何 commit 內容。

## 未驗證項

- 真實（有效）金鑰的雲端呼叫路徑不受影響——本輪 0 次付費 LLM，成功路徑的訊息顯示不變由 R1 實測涵蓋。
- Playwright 僅桌面 viewport（1440×900）；行動版未重拍（S5/S6 不影響行動版版面）。
