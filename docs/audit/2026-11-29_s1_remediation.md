# S1 Authentication Gate — 退回修補與複審證據

- 基準版本：`9578c51`
- 範圍：Security P0（S1 Gate），僅 REACH-AI-Video-Studio
- 狀態：**修補完成＋Codex 第二意見 blocker 已修，自我驗證通過（43 IAM／160 全庫）**；待 Codex 複審放行；未 commit／push／merge，未做資料遷移／部署。

Codex 上輪複審結論「S1 Gate：FAIL」退回三類問題，本文件逐項記錄修補與測試證據。

## 1. S1-01 — `/media/*` 匿名可讀（THREAT_MODEL 已知限制 3 的登入門檻未落地）

- 根因：`/media/<pid>/<name>` 不在 gate 的登入需求集合，匿名請求直接穿過 gate 進 handler（`send_from_directory`）。
- 修補：
  - `reach_video/iam/http.py:39` 新增 `LOGIN_PREFIXES = ("/media/",)`。
  - `reach_video/iam/http.py:139` 匿名分支加入 `path.startswith(LOGIN_PREFIXES)` → 回 `302 /login`。
- 行為：匿名 → 302（非 API 401 轉導）；登入後才進 handler。專案級授權（誰能讀誰的媒體）依 THREAT_MODEL 延後至 S2。

## 2. S1-02 — 公開 `/api/voices` 洩漏私人克隆音色

- 根因：`/api/voices` 在 Public Allowlist，gate 早退（`g.user` 為 None）；handler 直接回傳 `voices.catalog()` 的完整 `cloned` 列表。
- 修補：`app.py:419` 對匿名者剝除 `cloned`（`data = {**data, "cloned": []}`）；登入態由 cookie 即時解析（`iam_http.service.session_user(request.cookies.get(iam_http.COOKIE, ""))`），因為不能仰賴 `g.user`。

## 3. 登入相容性（Codex browser 失敗兩項）

- **`/login` 未自動開彈窗** → `static/shell.js:411`：`location.pathname === "/login"` 時直接 `showAuth()`（`login_page` 登入成功後會導回 `next`）。
- **登入 `location.reload()` 清掉未送出的 hero 想法** → `static/home.js:10-11` 還原、`static/home.js:61` 輸入時暫存、`static/home.js:32` 建立成功後清除（`sessionStorage["reach:hero-idea"]`）。

## 測試證據（隔離測試資料庫 `reach_iam_test` @ 127.0.0.1:55440）

- 新增回歸測試：
  - `tests/test_iam.py:74` `test_media_requires_login` — 匿名 302／login；登入後 404（過 gate）。
  - `tests/test_iam.py:83` `test_public_voices_hides_cloned_from_anonymous` — 匿名 `cloned=[]`；登入後可見。
- 執行結果（`python3 -W error`）：
  - `tests.test_iam`：**42 passed**。
  - `discover -s tests -p 'test_*.py'`：**159 passed, 0 fail, 0 skip**（原 157 → +2）。
- JS 語法：`node --check static/home.js`、`node --check static/shell.js` 均通過。

## 未做（依約束停止）

- 未 commit／push／merge。
- 未進 S2（Project Ownership + ACL）；未做正式資料遷移／部署。

## 4. Codex 第二意見複審（2026-11-29）— FAIL → 修補 → 通過

Codex 獨立複審（read-only）裁決 **FAIL**，一條 HIGH blocker，其餘為非阻擋或證據不足：

### S1-02b — `/api/voices` 在 DB 未設定時 fail-open（blocker）

- 根因：原條件 `db.configured() and not session_user(...)` 在 `db.configured()` 為 False 時短路跳過剝除；而 `/api/voices` 在 PUBLIC_PATHS 使 gate 早退，正式環境「未設 DB → 503」防線不作用於此端點，故 production、DB 未設定、匿名 GET 時 `cloned` 原樣回傳（`refresh=1` 亦同）。
- 修補：`app.py:419-424` 改為 fail-closed——先解出 `user`（DB 未設定則 `None`），`if not user` 一律剝除 `cloned`。
  ```python
  user = None
  if iam_http.db.configured():
      user = iam_http.service.session_user(request.cookies.get(iam_http.COOKIE, ""))
  if not user:
      data = {**data, "cloned": []}
  ```
- 回歸測試：`tests/test_iam.py` `test_public_voices_hides_cloned_when_db_unconfigured`（mock `db.configured()`→False，斷言 `cloned=[]`）。

### Codex 其餘意見（非本輪 blocker，列記）

- `http.py:99` `_deny` 的 `next` 未做 query encoding，帶 query 的來源路徑可能丟參數（非 open redirect、非登入繞過；屬既有程式，非 S1 引入）。
- `/api/voices` 回應未加 `Cache-Control: no-store`，若代理/CDN 快取可能跨身分回送（缺部署證據，未判為 blocker）。
- 公開 allowlist（`/api/config`、`/api/comfy/models`、`/api/skills`、`/api/docs`）handler 未提供，Codex 無法完成該範圍安全簽核（證據不足，非已證漏洞）。

### 修補後測試證據

- `tests.test_iam`：**43 passed**（+1 fail-closed 回歸）。
- 全庫 `discover -s tests -p 'test_*.py'`：**160 passed, 0 fail, 0 skip**。
- 未 commit／push／merge。


---

## 附錄：複審更正（2026-11-30；Codex `codex-audits/s1-gate-2026-11-29.md` findings 1–7 回應）

本段為**追加更正**，上文原文不改寫。

### 更正：F4「media 測試證據不足」（原 §1 與測試證據段）

- 原文宣稱 `tests/test_iam.py:74` `test_media_requires_login` 的「登入後 404（過 gate）」證明**有過 gate、進 handler**。此說法**證據不足**：路由不存在同樣回 404（Codex 以未註冊任何 media 路由的隔離 app 執行該測試方法仍通過）。
- 現況（`tests/test_iam.py:76` `test_media_requires_login`）：改以 `tempfile.TemporaryDirectory()` 建立暫存 `media/aaaaaaaaaa/x.txt`（寫入已知 bytes），用 `mock.patch.object(appmod, "DATA", Path(tmp))` 指向暫存目錄；斷言匿名 → 302 至 `/login`，登入 → **200 且 body 與寫入 bytes 完全相等**。**不碰真實 data 目錄。**

### F1 — hero 草稿跨帳號殘留（修補）

- 修補：`static/shell.js:317-322` 登出 handler 於 `location.reload()` 前加入 `try { sessionStorage.removeItem("reach:hero-idea"); } catch (e) {}`。
- 對應測試：`tests/test_home_draft_storage.js`
  - 「登出 → 清除 reach:hero-idea 草稿（下一位登入者不得看到前一位的未送出輸入）」
  - 「登出且 sessionStorage 被禁用 → 不得拋錯，仍須完成登出流程」
- 語法驗證：`node --check static/shell.js`、`node --check static/home.js` 通過。

### F2 — `/api/voices` 快取隔離（修補）

- 修補：`app.py:415-428` `api_voices` 回傳改為先建 `resp = jsonify(...)`，再加 `resp.headers["Cache-Control"] = "private, no-store"` 與 `resp.headers["Vary"] = "Cookie"` 後回傳。剝除 `cloned` 的邏輯不變（fail-closed，`app.py:421-422`）。
- 對應測試：`tests/test_iam.py:99` `test_public_voices_hides_cloned_from_anonymous` — 匿名與登入兩種回應都斷言 `Cache-Control` 含 `no-store`、`Vary` 含 `Cookie`。

### F3 — 登入重新導向遺失來源 query（修補）

- 修補：`reach_video/iam/http.py:9` 加入 `from urllib.parse import quote, urlsplit`；`reach_video/iam/http.py:95-102` `_deny` 的 redirect 改為 `redirect("/login?next=" + quote(_safe_next(request.full_path.rstrip("?")), safe="/"))`。
- `safe="/"` 保留路徑分隔符，其餘（`?`、`&`、`=`）編碼；`login_page` 以 `request.args` 取值會自動解碼，解碼後仍過 `_safe_next` → open redirect 防護不放寬。
- 對應測試（`tests/test_iam.py`）：
  - `:286` `test_login_redirect_encodes_next_query` — 匿名 `GET /studio?pid=aaaaaaaaaa&tab=voices` → `Location` 含 `next=/studio%3Fpid%3Daaaaaaaaaa%26tab%3Dvoices`。
  - `:293` `test_login_redirect_restores_full_query_after_login` — 登入後 GET 該 Location → 導回 `/studio?pid=aaaaaaaaaa&tab=voices`。
  - `:303` `test_login_next_encoded_external_host_still_blocked` — `/login?next=%2F%2Fevil.com` 登入後仍被 `_safe_next` 擋回 `/`。

### 修補後測試證據（2026-11-30，實際輸出）

- `tests.test_iam`（隔離 DB `reach_iam_test @ 127.0.0.1:55440`，`python3 -W error`）：**Ran 49 / OK**（0 fail）。
- 全庫 `python3 -m unittest discover -s tests -p 'test_*.py'`：**Ran 170 / OK (skipped=2)**（2 skip ＝ `tests/test_router_contract.py` 的 S2 契約前置）。
- JS：`node --test tests/test_home_draft_storage.js` → **4 pass / 0 fail**；`node --test tests/test_e2e_isolation_guard.js` → **14 pass / 0 fail**。
- Playwright（僅 `--list`，隔離 marker baseUrl `http://127.0.0.1:59999`）：**23 tests in 2 files**（未對 35350 執行任何 E2E）。

### 更正：上文 §2 對登入態解析方式的描述已過期

- 上文 §2 寫「登入態由 cookie 即時解析（`iam_http.service.session_user(...)`），因為不能仰賴 `g.user`」。該說法已被後續修補取代：gate 的 Public 分支（`reach_video/iam/http.py:120-128`）在 DB 已設定時會解析有效 session 填入 `g.user`（解析失敗一律按匿名、fail-closed），因此 handler 改沿用 gate 已解析的 `g.user`（`app.py:421`），避免二次查詢在 PG 暫時不可用時拋例外使公開端點 500（Codex R2 複審 blocker B4）。
- 本次 F2 只加 `Cache-Control`／`Vary` 標頭，剝除 `cloned` 的判斷基準不變。

## 殘餘風險（社長裁定）

### R1 — 舊分頁 DOM 殘留文字，換帳號後送出（Codex S1.1 r5 finding 1）— 接受

- **情境**：使用者在分頁一於 hero textarea 輸入文字後閒置；同一瀏覽器的分頁二登出並登入另一個帳號 B。分頁一的 textarea 仍殘留前一位使用者（A）輸入的文字（DOM 狀態，不落地任何儲存）；此時在分頁一點「開始創作」，專案會以 B 的身分建立，內容為 A 的文字。
- **為什麼接受**：
  1. 這是共用瀏覽器上「未送出表單內容」的固有問題——任何網站的任何輸入框（登入表單、留言框）都存在同樣的 stale-tab 行為，非本專案的程式碼缺陷。
  2. 文字本來就顯示在分頁一的畫面上，點下送出的是當下操作該分頁的人；伺服器端沒有任何跨帳號資料洩漏（A 的已建立專案不會被 B 看到，B 只是以自己身分收下一段被貼上的文字）。
  3. 歷輪替代方案（sessionStorage 命名空間＋認領、me 送出前比對、creator_uid 前後端比對）在 Codex r2–r4 皆被退回（遷移覆蓋、競態、繞過），複雜度換不來封閉性；D17 已裁示移除整條草稿機制，改為登入後原地重送 textarea 現值。
- **裁定**：接受的殘餘風險。不加回 creator_uid、不加任何新的身分比對機制。
- **裁定日期**：2026-11-30（社長 D20）。
