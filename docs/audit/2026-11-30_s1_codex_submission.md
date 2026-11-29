# S1 Security 線 — Codex 複審送審說明（2026-11-30）

## 本次為第四輪送審：2026-11-29 複審 findings F1–F4 已修補

送審 diff 已重新產出：`docs/audit/2026-11-30_s1.diff`（基準 `9578c51`，5 檔：`app.py`、`reach_video/iam/http.py`、`static/home.js`、`static/shell.js`、`tests/test_iam.py`）。上一版送審內容過期（未含 F1–F4），本版已納入。

| # | Codex finding（2026-11-29 `codex-audits/s1-gate-2026-11-29.md`） | 修法（file:line） | 新增／改寫回歸測試 |
|---|---|---|---|
| F1 | hero 草稿跨帳號殘留：草稿 key 固定綁 sessionStorage、不綁使用者，登出也未清除（medium） | `static/shell.js:317-322` 登出 handler 於 `location.reload()` 前加入 `try { sessionStorage.removeItem("reach:hero-idea"); } catch (e) {}` | `tests/test_home_draft_storage.js`「登出 → 清除 reach:hero-idea 草稿」＋「登出且 sessionStorage 被禁用 → 不得拋錯，仍須完成登出流程」（node:test） |
| F2 | 含 `cloned` 的 `/api/voices` 回應缺快取隔離：無 `Cache-Control`／`Vary: Cookie`，代理依 URL 快取 GET 時登入者回應可能被匿名命中（medium） | `app.py:415-428` `api_voices` 改為先建 `resp`，再加 `resp.headers["Cache-Control"] = "private, no-store"` 與 `resp.headers["Vary"] = "Cookie"` 後回傳；剝除 `cloned` 的判斷不變 | `tests/test_iam.py:99` `test_public_voices_hides_cloned_from_anonymous` — 匿名與登入兩種回應都斷言 `Cache-Control` 含 `no-store`、`Vary` 含 `Cookie` |
| F3 | 登入重新導向遺失來源 query：`next` 未編碼，`/studio?pid=…&tab=…` 只剩第一個參數（low） | `reach_video/iam/http.py:9` 加 `from urllib.parse import quote, urlsplit`；`reach_video/iam/http.py:95-102` `_deny` 改為 `redirect("/login?next=" + quote(_safe_next(request.full_path.rstrip("?")), safe="/"))`。`login_page` 以 `request.args` 取值自動解碼，解碼後仍過 `_safe_next` → open redirect 防護不放寬 | `tests/test_iam.py:286` `test_login_redirect_encodes_next_query`（匿名 → `Location` 含 `next=/studio%3Fpid%3Daaaaaaaaaa%26tab%3Dvoices`）、`:293` `test_login_redirect_restores_full_query_after_login`（登入後導回完整來源）、`:303` `test_login_next_encoded_external_host_still_blocked`（`%2F%2Fevil.com` 仍被擋回 `/`） |
| F4 | media 測試的登入後 404 無法證明進入 handler：路由不存在同樣回 404（low） | `tests/test_iam.py:76` `test_media_requires_login` 改寫：以 `tempfile.TemporaryDirectory()` 建暫存 `media/aaaaaaaaaa/x.txt`（寫入已知 bytes），`mock.patch.object(appmod, "DATA", Path(tmp))` 指向暫存目錄；斷言匿名 → 302 至 `/login`，登入 → **200 且 body 與寫入 bytes 完全相等**。不碰真實 data 目錄 | 同檔 `test_media_requires_login`（改寫後即為 F4 的證據；原 404 斷言已移除） |

修補後回歸（隔離 DB `reach_iam_test @ 127.0.0.1:55440`）：`tests.test_iam` **Ran 49 / OK**（0 fail，`python3 -W error`）；全庫 `discover -s tests` **Ran 170 / OK (skipped=2)**（2 skip ＝ `tests/test_router_contract.py` 的 S2 契約前置）。JS：`node --test tests/test_home_draft_storage.js` → 4 pass／0 fail；`node --test tests/test_e2e_isolation_guard.js` → 14 pass／0 fail。Playwright 僅 `--list`（隔離 marker baseUrl `http://127.0.0.1:59999`）→ **23 tests in 2 files**；全程未對 35350 執行任何 E2E。

**請複審確認**：F1–F4 是否已全數關閉；F3 的編碼方式（`quote(..., safe="/")` ＋ 解碼後再過 `_safe_next`）是否維持 open redirect 防護不變寬。

---

## （第三輪送審原文，保留供對照）

## 本次為第三輪送審：第二輪僅剩 1 個 P2（B4），已修復

| # | 第二輪退回（file:line → 原因） | 修法（原本行為 → 新行為） | 新增回歸測試 |
|---|---|---|---|
| B4 | `app.py:419-421` → gate 已將 DB 異常時的登入態處理為 None，但 voices handler 仍**二次**無保護查詢 `session_user()`；PG 暫時不可用＋帶 cookie → 公開 `/api/voices` 500 | 原本：handler 內 `if db.configured(): user = service.session_user(...)` → 新：直接沿用 gate 已解析的 `g.user`（`getattr(g, "user", None)`），handler 不再查 DB、不再可能拋例外 | `tests/test_iam.py` `test_public_voices_survives_session_resolution_failure`（session 解析拋例外 → 仍 200、cloned=[]） |

修復後回歸（隔離 DB `reach_iam_test @ 55440`）：`tests.test_iam` **Ran 46 / OK**；全庫 `discover -s tests` **Ran 167 / OK (skipped=2)**（2 skip＝S2 契約前置）。

## 第二輪核對結果（引用）：B1–B3 修復已由 Codex 確認

## 本次為第二輪送審：上輪（同日稍早）退回的 3 個 P2 blocker 已修復

| # | 上輪退回（file:line → 原因） | 修法（原本行為 → 新行為） | 新增回歸測試 |
|---|---|---|---|
| B1 | `static/home.js:10-11` → sessionStorage 被禁用（無痕／隱私模式）時 `getItem()` 拋 SecurityError，中斷首頁初始化 | 裸 `sessionStorage.getItem/setItem/removeItem` → `draft` 安全 helper（get/set/clear 全部 try-catch，儲存不可用時功能照常） | `tests/test_home_draft_storage.js`（node:test，2 案例：禁用時初始化完成＋事件註冊；可用時還原/暫存/清除） |
| B2 | `reach_video/iam/http.py:190` → DB 未設定＋殘留 session cookie，`/login` 進 `session_user()` 拋 DbNotConfigured → 500 | 原本：`g.user or service.session_user(...)` 無條件查 DB → 新：`g.user` 為空且 `db.configured()` 才解析，異常時按未登入處理 | `tests/test_iam.py` `test_login_page_without_db_and_stale_cookie_is_200`（DATABASE_URL=""＋帶 stale cookie → 200） |
| B3 | `reach_video/iam/http.py:25` → `/api/config` 入 allowlist 後 gate 早退、`g.user=None`，`redact()` 連 owner 的 `key_mask` 也剝除 | gate 的 PUBLIC 分支新增：DB 已設定時解析有效 session 填 `g.user`（fail-closed：DB 未設定／解析失敗一律按匿名→遮蔽）；`redact()` 本身不變 | `tests/test_iam.py` `test_config_key_mask_owner_sees_member_and_anonymous_hidden`（owner 見 key_mask／匿名與 member 剝除） |

修復後回歸（隔離 DB `reach_iam_test @ 55440`）：`tests.test_iam` **Ran 45 / OK**；全庫 `discover -s tests` **Ran 166 / OK (skipped=2)**（2 skip＝S2 契約前置，見 `tests/test_router_contract.py`）。

## 上輪退回的風險點審查（last_workspace 設計約束）——仍未實作，維持設計審請求

`docs/design/smart-project-router.md` §3 的 S2 寫入設計，請就以下約束審查可行性與遺漏：
a) 只在值改變時才寫；b) 原子寫入（tmp + `os.replace`）；c) 只更新 `last_workspace`/`last_session_id`/`last_conversation_id` 三欄、不重寫其他欄位（避免併發覆蓋）；d) 寫入失敗不影響 handler 回應（log 即可）。另請確認與 R3 失效條件（對應內容已刪 → 視為無效 → 下探後續規則）自洽。

---

## （第一輪送審原文，保留供對照）

## 送審範圍

`docs/audit/2026-11-30_s1.diff`（S1 修補完整 diff，基準 `9578c51`，5 檔：`app.py`、`reach_video/iam/http.py`、`static/home.js`、`static/shell.js`、`tests/test_iam.py`）。不含 e2e 測試基建（playwright config/spec/isolation guard）與其他 WIP。修補細節與自我驗證記錄：`docs/audit/2026-11-29_s1_remediation.md`。

## 上輪 Codex 退回的 Blocker → 修法 → 新增回歸測試對應

| # | 上輪 Blocker（Codex 複審：S1 Gate FAIL） | 修法（file:line） | 新增回歸測試 |
|---|---|---|---|
| S1-01 | `/media/*` 匿名可讀——THREAT_MODEL 已知限制 3「登入門檻」未落地，匿名請求穿過 gate 直達 `send_from_directory` | `reach_video/iam/http.py:39` 新增 `LOGIN_PREFIXES = ("/media/",)`；`http.py` gate 匿名分支對 `path.startswith(LOGIN_PREFIXES)` 回 `302 /login`（API 路徑維持 401 JSON） | `tests/test_iam.py` `test_media_requires_login`（匿名 302／登入後過 gate 404） |
| S1-02 | `/api/voices` 在 Public Allowlist，匿名可見私人克隆音色（`cloned` 列表洩漏） | `app.py` voices handler 對匿名者剝除：`data = {**data, "cloned": []}`；登入態以 `service.session_user(request.cookies.get(COOKIE, ""))` 即時解析（不依賴 gate 的 `g.user`，因 allowlist 早退不會填它） | `test_public_voices_hides_cloned_from_anonymous`（匿名 `cloned=[]`／登入後可見）＋`test_public_voices_hides_cloned_when_db_unconfigured`（DB 未設定時匿名仍不得見） |
| S1-03 | 登入相容性（Codex browser 驗證失敗兩項）：`/login` 未自動開登入彈窗；登入 `location.reload()` 清掉未送出的 hero 想法 | `static/shell.js`：`location.pathname === "/login"` 時直接 `showAuth()`（`login_page` 成功後導回 `next`）；`static/home.js`：hero 輸入暫存 `sessionStorage["reach:hero-idea"]`、載入還原、建立成功後清除 | JS 層：`node --check static/home.js`／`node --check static/shell.js`；browser 層留待 e2e 隔離環境就緒後驗（WB-R01） |

## 自我驗證（供對照，非送審請求）

- 隔離 DB（`reach_iam_test @ 127.0.0.1:55440`）：`tests.test_iam` 43 passed、`discover -s tests` 160 passed / 0 fail。
- 正式本機環境（無 `TEST_DATABASE_URL`）：全回歸 Ran 160 / Passed 120 / Skipped 40 / Failed 0 / Errors 0（DB 依賴測試正常 skip）。

## 額外審查請求（風險點：`last_workspace` 寫入與 R8 純讀原則的張力）

Smart Project Router 設計（`docs/design/smart-project-router.md` §3 後端 3）將在 S2 於各 workspace handler 寫入 `last_workspace`／`last_session_id`／`last_conversation_id`，屬「開啟即寫入」，與 R8「`GET` 純讀不 mutate 專案檔」存在張力。請 Codex 就下述**設計約束**審查可行性與遺漏（S2 未開始，僅設計審）：

- a) 只在**值改變時**才寫入（重複開啟同 workspace 不得產生寫入）；
- b) **原子寫入**（tmp 檔 + `os.replace`，沿用 `store._atomic_write` 模式）；
- c) 只更新 `last_workspace`／`last_session_id`／`last_conversation_id` 三欄，**不得重寫**其他欄位（避免併發覆蓋其他 mutation 的寫入）；
- d) 寫入失敗**不得影響 handler 正常回應**（log 記錄即可，不 500）。

另請確認：此寫入與 R3「last_workspace 需對應內容仍存在才採納」的失效處理是否自洽（例如 canvas 檔被刪後 `last_workspace=canvas` 應視為無效、路由下探 R4/R5）。

## 請 Codex 回覆

- 結論：**放行** 或 **退回**；退回時每個 blocker 格式：`檔案:行號 → 原因 → 建議修法`。
- 對 last_workspace 約束 a–d 的意見（採納/補充/反對）。
