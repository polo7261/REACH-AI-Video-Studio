# S1 Security 線 — Codex 複審送審說明（2026-11-30）

## S1.1 送審（對外第 8 輪，最後一輪）：r7 finding 改由伺服器端身分比對關閉（社長 D23）；finding 1 維持接受的殘餘風險（不重審）

送審 diff：`docs/audit/2026-11-30_s1_1.diff`（**基準 `45dc604`**，7 檔，同前輪）。

**r7 finding 修法（跨分頁登入競態 → 伺服器端身分比對，D23）**：不做跨分頁鎖（社長裁定），改為「登入後重送」路徑加伺服器端驗證：

1. `static/shell.js:437-444`：登入成功（`res.body.user.id` 存在）→ `onSuccess(uid)` 帶著回應裡的 user.id；缺少 user.id → 保守 `location.reload()`。註冊回應為 202（待審核、無 user、無 session），維持 close+alert、不呼叫 onSuccess。
2. `static/home.js:20-38`：`start(expectedUid)` 重送 POST `/api/projects` 時帶 `X-Expected-User: <uid>` header（只在有 uid 時帶；首頁一般送出無 header、行為不變）；收到 **409** → `toast(t("auth.identityChanged"))`（新增 i18n key，三語：`static/shell.js:9,90,171`）＋ `location.reload()`（textarea 不保留）、不導向 /studio。
3. `app.py:586-595`（`api_project_create` 最前端）：有 `X-Expected-User` header 時，與 `g.user["id"]` 字串比對 — 不相等（含空值、非數字、無法解析 session）→ `409 {"error":"identity_changed"}`、**不建立任何東西**；沒有 header → 行為完全不變。

**為何關閉 r7 finding**：r7 的攻擊是「B 的 callback 執行時 cookie 已是 A」— 現在 B 的 callback 重送時帶 `X-Expected-User: <B 的 uid>`，伺服器發現 session 是 A ≠ B → 409，**專案不會落在 A 名下**，前端 toast + reload 回到乾淨狀態。跨分頁鎖不做（D23）；不恢復 creator_uid 欄位、不新增 /api/auth/me 比對（header 是單請求宣告，伺服器以當下 session 為準，無狀態、無儲存）。

**r8 焦點請特別檢查 — X-Expected-User 會不會被利用**：
- CSRF：重送 POST 仍帶 `X-Requested-With: fetch`（`_csrf_ok()` 既有路徑），新增自訂 header 不放寬任何檢查；攻擊者網頁無法讀 session user id，也無法偽造出「比對通過」的效果（比對基準是伺服器端 session）。
- 繞過：攻擊者省略 header → 行為與現狀完全相同（本來就允許）；帶錯誤值 → 409（fail-closed）。
- 列舉帳號：409 回應固定 `{"error":"identity_changed"}`，不含任何 uid 資訊；比對失敗與成功皆不洩漏使用者存在與否。

**新測試**：
- Python（`tests/test_iam.py`，51 → **56**，全過）：`test_project_create_expected_user_match_creates`（相符 → 200、專案 +1）、`..._mismatch_409_no_create`（409 `identity_changed`、專案數不變）、`..._other_login_uid_409`（**r7 時序模擬**：cookie=member uid 2、header=uid 1 → 409、無專案）、`..._without_expected_user_unchanged`（無 header → 照舊 +1）、`..._empty_or_nonnumeric_409`（""、"abc" → 409、無專案）。
- JS（`tests/test_home_draft_storage.js`，13 → **14**，全過）：既有重送案例加斷言「重送必須帶 `X-Expected-User`」；新增 `r8-D23：重送收到 409（帳號已變更）→ toast、reload、不導向 /studio`（登入回應 uid 9、伺服器回 409 → reload=true、href 未指向 /studio）。

**回歸（隔離 DB `reach_iam_test @ 127.0.0.1:55440`）**：`tests.test_iam` **Ran 56 / OK**；全庫 discover **Ran 177 / OK (skipped=2)**；`node --test` 三檔（draft storage 14、isolation guard 16、route guard 10）= **40 pass / 0 fail**；`node --check static/*.js` 全過。

**請 Codex 回覆（r8 焦點）**：
- (a) r7 finding（跨分頁登入競態 → callback 以他人 session 重送）是否已關閉；
- (b) `X-Expected-User` 是否可被利用（CSRF 放寬、繞過、帳號列舉）；
- (c) **除 finding 1（D20 已裁定接受的殘餘風險，不重審）之外，還有沒有其他跨帳號路徑**；
- (d) 修補是否引入新回歸（無 header 路徑、i18n、彈窗生命週期、導航）。
- 結論「放行」或「退回」（退回格式：`檔案:行號 -> 原因 -> 建議修法`）。

**r8 結果（Codex `codex-audits/s1-gate-2026-11-30-r8-2026-11-30.md`）：退回 — 1 個 medium（blocker），其餘指定範圍全部 no finding**。blocker：`static/home.js` 原本 `addEventListener("click", start)` 把 Event 物件當 `expectedUid` 傳入 → 已登入者一般送出帶了 `X-Expected-User: [object PointerEvent]` → 409。**已修復**：`static/home.js:69` 改為 `addEventListener("click", () => start())`（明確無參數；keydown 綁定本就無參數呼叫，不受影響），並新增測試 `r8-f1：一般送出（click 傳入 Event 物件）不得帶 X-Expected-User、正常建立`（`tests/test_home_draft_storage.js`，15 案例）。**社長 D25 追加防呆**：`static/home.js:29` 條件改為 `typeof expectedUid === "string" || typeof expectedUid === "number"`（任何非字串／數字型別一律不帶 header），補測試 `D25：start 收到 Event 物件（防呆）→ 不得帶 X-Expected-User`（16 案例）。修復後回歸：draft storage **16 pass**、三檔合計 **42 pass / 0 fail**；`tests.test_iam` **Ran 56 / OK**；全庫 **Ran 177 / OK (skipped=2)**；`node --check static/*.js` 全過；`docs/audit/2026-11-30_s1_1.diff` 已重產（762 行）。D24 裁定 r8 為最後一輪（無 r9）：本 blocker 修復與測試已就地驗證，由社長裁定是否放行 commit D。

---

## S1.1 送審（對外第 7 輪）：修補 r6 finding（跨彈窗登入序列化）；finding 1 維持社長裁定接受的殘餘風險（不重審）

送審 diff：`docs/audit/2026-11-30_s1_1.diff`（**基準 `45dc604`**，7 檔，同前兩輪）。

**r6 finding 修法（跨彈窗登入序列化）**：`static/shell.js:342`（模組級 `loginChain`）與 `static/shell.js:424-444`（login handler 佇列化）—

1. 每次 login submit 先在跨彈窗共用的 `loginChain` 上排隊：`await prev` 之後才呼叫 `authPost`，即**前一個登入完整結束（回應落地、Set-Cookie 套用完畢）後，下一個登入請求才送出**。鎖為 module 層級，彈窗關閉／被取代時保留，由 `finally { release(); }` 釋放（請求拋錯也會釋放）。
2. 排到佇列時若該彈窗已被關閉／取代（`token !== currentMaskToken`）→ **直接不送出請求**（`static/shell.js:433`），避免對已關閉的表單發出登入並套用其 cookie。
3. 成功路徑維持 r5-3 的 token 檢查（`static/shell.js:435`）：callback 只在「該彈窗仍是 current」時執行一次。

修補後時序：A 登入在途 → 關閉 A → 開 B → B 送出（排隊）→ A 回應完成（Set-Cookie 套用）→ B 的請求送出 → B 回應完成（Set-Cookie 以 B 覆寫）→ B 的 callback 以 B 的 session 執行。r6 的「B 的 callback 以 A 的 session 重送」不再可能。

**新測試**（`tests/test_home_draft_storage.js`，11 → **13 案例**，`node --test` 13 pass / 0 fail；回應時序由測試控制的 deferred fetch）：
- `r7-f6：跨彈窗登入序列化 — 前一個登入完整結束前，後到的登入不得送出`（斷言 A 未完成前 `pending.length === 1`、A 完成後才變 2；A 的 callback 0 次、B 的 callback 1 次）
- `r7-f6：排隊中的登入在其彈窗被關閉後 → 請求不送出、無 callback`（斷言只有 1 個請求、0 callback、0 reload）

**回歸（修補後，隔離 DB `reach_iam_test @ 127.0.0.1:55440`）**：`tests.test_iam` **Ran 51 / OK**；全庫 discover **Ran 172 / OK (skipped=2)**；`node --test` 三檔（draft storage 13、isolation guard 16、route guard 10）全過；`node --check static/*.js` 全過。

**請 Codex 回覆（r7 焦點）**：
- (a) r6 finding（跨 modal 登入重疊、舊 Set-Cookie 覆寫）是否已關閉；
- (b) **除 finding 1（D20 已裁定接受的殘餘風險，不重審）之外，還有沒有其他跨帳號路徑**；
- (c) 序列化修補是否引入新回歸（佇列卡死、錯誤處理、彈窗生命週期、註冊流程）。
- 結論「放行」或「退回」（退回格式：`檔案:行號 -> 原因 -> 建議修法`）。

---

## S1.1 送審（對外第 6 輪）：修補 r5 findings 2、3；finding 1 已由社長裁定為接受的殘餘風險（r6 不重審此項）

送審 diff：`docs/audit/2026-11-30_s1_1.diff`（**基準 `45dc604`**，7 檔，同第 5 輪）。

**finding 1（r5-1：分頁一 DOM 殘留 A 的文字、分頁二換帳號 B 後送出，專案以 B 身分建立）— 已由社長裁定為接受的殘餘風險（2026-11-30，D20），r6 不重審此項**。理由（詳 `docs/audit/2026-11-29_s1_remediation.md`「殘餘風險」段）：(1) 共用瀏覽器上未送出表單內容的固有 stale-tab 行為，任何網站的任何輸入框都一樣，非本專案缺陷；(2) 文字本來就顯示在分頁一畫面上，送出者是當下操作者，伺服器端無跨帳號資料洩漏（B 只以自己身分收下被貼上的文字）；(3) 歷輪替代方案（sessionStorage 命名空間＋認領、me 送出前比對、creator_uid）r2–r4 皆被退回，D17 已裁示移除整條草稿機制。**不加回 creator_uid、不加任何身分比對。**

**r5-2 修法（提交鎖）**：`static/shell.js:405-423` — `showAuth` 內 `let busy = false;`（per-彈窗），`wire()` 的 submit handler 進入即 `if (busy) return; busy = true;`，並將送出按鈕 `btn.disabled = true`（`btn = e.target.querySelector("[type=submit]")`，即 `.auth-cta`），`finally` 解鎖＋恢復按鈕。因此雙擊只發 1 次登入請求；成功路徑 `close()` 設 `currentMaskToken = null`，第二次（在途）回應被 token 檢查丟棄 → **onSuccess 每個彈窗生命週期最多執行 1 次**（= 最多建立 1 個專案）。

**r5-3 修法（callback 綁定單一彈窗實例 token）**：`static/shell.js:340-341,348-355,387,417,426,437` — 移除共用變數 `authOnSuccess`，改為模組級 `currentMaskToken`：`showAuth()` 每次產生新 token（`currentMaskToken = {}`），callback（`onSuccess`）以閉包綁定該次呼叫；`close()` 將 `currentMaskToken` 設為 `null`，開新彈窗取代舊彋窗時 token 也換新。wire 與 login/reg 成功路徑一律檢查 `token === currentMaskToken`，不符即丟棄回應：**已關閉的彈窗其登入回應不觸發建立/reload；舊彈窗的回應不會誤用新彈窗的 callback**。

**新測試**（`tests/test_home_draft_storage.js`，8 → 11 案例，`node --test` 11 pass / 0 fail）：
- `r6-f2：雙擊登入 → 只送 1 次登入、只呼叫 1 次 onSuccess（=只建 1 個專案）`
- `r6-f3：開彈窗 → 關閉 → 在途登入回應才回來 → 不觸發 callback、不 reload`
- `r6-f3：開第二個彈窗 → 第一個彈窗的回應不得觸發第二個的 callback`

**回歸（修補後，隔離 DB `reach_iam_test @ 127.0.0.1:55440`）**：`tests.test_iam` **Ran 51 / OK**；全庫 discover **Ran 172 / OK (skipped=2)**；`node --test` 三檔（draft storage 11、isolation guard 16、route guard 10）全過；`node --check static/*.js` 全過。

**請 Codex 回覆（r6 焦點）**：
- (a) finding 2（提交鎖）與 finding 3（token 隔離）是否已關閉；
- (b) **除 finding 1（已裁定接受）之外，還有沒有其他跨帳號路徑**；
- (c) 修補是否引入新的回歸（錯誤處理、彈窗生命週期、導航）。
- 結論「放行」或「退回」（退回格式：`檔案:行號 -> 原因 -> 建議修法`）。

---

## S1.1 送審（對外第 5 輪）：改採簡化方案（社長 D17），r2–r4 草稿類 findings 因機制移除而關閉

送審 diff：`docs/audit/2026-11-30_s1_1.diff`（**基準 `45dc604`**，7 檔：`app.py`、`reach_video/iam/http.py`、`static/home.js`、`static/shell.js`、`templates/home.html`、`tests/test_iam.py`、`tests/test_home_draft_storage.js`）。

**方案變更（D17）**：放棄「草稿暫存＋還原」整條路線（命名空間、認領、跨分頁廣播、me 送出前比對、creator_uid 前後端比對、`data-user-id` 全數移除）。新行為：

1. `static/home.js:14-32` `start()`：匿名 POST `/api/projects` 收到 **401** → `showAuth(false, { onSuccess: () => start() })`；登入成功後 shell.js 呼叫 `onSuccess`，以 **textarea 目前的值**原地重送（只重送 1 次、不 reload）。
2. `static/shell.js:340-341,347-348,407-413`：`showAuth(reg, opts)` 記錄 `authOnSuccess`；登入成功 `close()` 後有 `onSuccess` 就呼叫（不 reload），沒有（選單登入、/login 頁自動開啟）照舊 `location.reload()`。
3. `static/shell.js:317-334`：登出保留 `draftClearAll()`，清除舊版殘留 key（`"reach:hero-idea"` 與命名空間方案的 `"reach:hero-idea:*"`）。
4. `reach_video/iam/http.py:99-107`（F4，保留）：`_deny` 的 next 以原始編碼形式重組（`quote(request.path, safe="/")` + 原始 `query_string`），`%23`/`%3F`/尾端 `?` 往返原樣保留；`%2F` 為 WSGI 既有限制（已揭露）。
5. `templates/home.html:9`：移除 `data-user-id`；`app.py:585-590`：`api_project_create` 移除 creator_uid 檢查（回到原始 body 解析）。

**CSRF（社長指定先確認）**：`_csrf_ok()`（`reach_video/iam/http.py:81-85`）對非 SAFE 方法要求 `Origin` 同 host **或** `X-Requested-With` header。原地重送的 POST 與原本流程完全相同：同源 fetch 自帶 `X-Requested-With: fetch`，登入回應已設 session cookie（HttpOnly、SameSite），**不需任何 token、未放寬任何 CSRF 規則**。

**r2–r4 findings 因機制移除而關閉**：草稿跨帳號曝光（r2-1、r3-1）、未重載分頁顯示/送出舊內容（r2-2、r3-2 競態、r4-2）、陳舊匿名草稿遷移覆蓋（r2-3、r3-3、r4-1）、廣播漏收與同帳號誤清（r3-5、r4-5）— 這些 findings 的攻擊面（sessionStorage 中的草稿、遷移、廣播）已不存在：**hero 文字只存在於 textarea（DOM），不落地任何儲存**。r4-3（dev-anonymous 阻斷）、r4-4（測試假通過）隨 creator_uid/me 檢查移除一併消失。F4 與其測試保留不變。

**測試（刪減清單）**：`tests/test_home_draft_storage.js` 21 → **8 案例**（刪 19、新增 6、保留改寫 2：登出清除舊版 key、登出 storage 禁用不拋錯）。刪除類別：草稿暫存/還原 5、遷移 4、跨分頁廣播 3、me 送出前比對與 creator_uid 6、登出寫廣播 1。新增：401→showAuth 帶 onSuccess 且 sessionStorage 全程未寫入；登入成功原地重送（同一段文字、只重送 1 次、不 reload）；401 後未登入→不送出、文字留在 textarea；登入成功有/無 onSuccess 分流；登入失敗→不呼叫 onSuccess、不 reload、顯示錯誤。`tests/test_iam.py` 53 → **51**（刪 creator_uid 409/相符 2 案例）；F4 的 5 個 next 往返測試全數保留。

修補後回歸（隔離 DB `reach_iam_test @ 127.0.0.1:55440`）：`tests.test_iam` **Ran 51 / OK**；全庫 `discover -s tests` **Ran 172 / OK (skipped=2)**；`node --check static/*.js` 全過；`node --test tests/test_home_draft_storage.js` 8 pass、`tests/test_e2e_isolation_guard.js` 16 pass、`tests/test_e2e_route_guard.js` 10 pass。

**請 Codex 回覆（r5 焦點）**：
- (a) 還有沒有任何路徑會讓他人的文字出現在別人的畫面或請求裡（textarea 文字僅存於 DOM、登入後原地重送為同一分頁同一使用者動作）；
- (b) retry 是否繞過 CSRF（主張：X-Requested-With 路徑與既有寫入請求相同，未放寬）；
- (c) F4（`reach_video/iam/http.py:99-107`）是否正確。
- 結論「放行」或「退回」（退回格式：`檔案:行號 -> 原因 -> 建議修法`）。

---

## （前輪送審原文，保留供對照）

## S1.1 送審（對外第 4 輪）：r3 findings 1–5 修補

送審 diff：`docs/audit/2026-11-30_s1_1.diff`（**基準 `45dc604`**，7 檔：`app.py`、`reach_video/iam/http.py`、`static/home.js`、`static/shell.js`、`templates/home.html`、`tests/test_iam.py`、`tests/test_home_draft_storage.js`）。設計總覽：草稿 key 以帳號 id 命名空間（server 端逐請求渲染 `data-user-id`）；登出清所有命名空間並廣播（附 kind+uid）；登入僅在「hero 401 流程開啟的彈窗」把匿名草稿遷移給新帳號（不覆蓋既有）；其他分頁收到廣播：登出／換帳號 → 清草稿+重載、同帳號 → 保留草稿僅重載；**送出前** `GET /api/auth/me` 核對身分，且 POST 攜帶 `creator_uid` 由後端在同一請求內比對（競態防線）。

| # | r3 finding（`codex-audits/s1-gate-2026-11-30-r3-2026-11-30.md`） | 修法（file:line） | 測試 |
|---|---|---|---|
| 1 | 廣播漏收時跨分頁匿名草稿仍被遷移給另一帳號（medium） | `static/shell.js:374-375` `showAuth(reg, opts)` 記錄 `claimDraftOnLogin`（僅 hero 401 流程以 `{claimDraft:true}` 開啟）；`static/shell.js:436-438` 登入成功僅在 `claimDraftOnLogin` 時 `draftClaimAnon(uid)`。一般登入（nav／/login 頁）**不遷移** → 陳舊匿名草稿無任何繼承路徑；hero 401 流程中打字者必為登入者（輸入時 `input` 事件已把 `:anon` 覆寫為本人文字） | test_home_draft_storage.js：「一般登入（非 hero 401 流程）→ 不得遷移陳舊匿名草稿」「登入成功（hero 401 流程）→ 匿名草稿遷移至該帳號命名空間」 |
| 2 | me 比對通過後、POST 前身分切換的競態；建立請求未攜帶預期帳號、後端未核對（medium） | 前端：`static/home.js:48-53` POST body 攜帶 `creator_uid`（頁面渲染帳號，匿名 0；僅接受純數字 `DRAFT_UID`）。後端：`app.py:587-597` `api_project_create` 於同一請求內比對 `creator_uid` 與 `g.user.id`（匿名 0），不符 → **409**「登入身分已變更，請重新整理頁面」；欄位非數字 → 400；未帶此欄位 → 跳過（舊客戶端相容） | JS：「r3-2：登入者送出 → POST body 必須攜帶 creator_uid=頁面渲染帳號」「r3-2：匿名送出 → creator_uid=0」；Python：`tests/test_iam.py:328` `test_project_create_rejects_identity_mismatch`（409）、`:337` `test_project_create_accepts_matching_creator_uid`（相符以空 idea 回 400，證明通過身分核對且無副作用） |
| 3 | 開發模式（無 DB）`me` 回 `200 {user:null, anonymous_dev:true}`，新檢查拋「no user id」永遠不送出（medium） | `static/home.js:36-38` `currentUserId()`：`b.anonymous_dev === true` → 回 `""`（server 確認匿名）；其餘無 `user.id` 仍 fail-closed throw | JS：「r3-3：開發模式匿名（me 回 user:null + anonymous_dev:true）→ 照常送出」；r2-2 fail-closed 三案例保留（401→匿名、500→不送出、200 無 user.id 且非 dev→不送出） |
| 4 | 三項「不得送出」測試假通過：callback 漏接 `options`，ReferenceError 使 recorder 恆 false（medium） | `tests/test_home_draft_storage.js:268-276` `recorder()` 包裝 fetch：記錄每次呼叫的 path/method/body，`postedProjects()` 過濾 POST 斷言 | 同檔全部「不得送出」案例改用 recorder；新增「必須送出」正向案例（r3-2/r3-3）證明 recorder 看得到 POST（防假通過） |
| 5 | 同帳號於其他分頁重新登入 → 原分頁草稿被廣播清除（low） | `static/shell.js:347-358` 廣播附 `kind`+`uid`；接收端：`kind==="login"` 且與本分頁渲染的 `data-user-id` 相同 → 保留草稿僅重載；登出／換帳號 → 清除+重載 | JS：「r3-5：同帳號於其他分頁重新登入 → 本分頁草稿保留，僅重載」「r2-1/2：收到身分變更廣播（換帳號登入）→ 清除草稿並整頁重載」 |

r3 已判定關閉不再重測：原 finding 3（遷移不覆蓋）、4（`%23`/`%3F`/尾端 `?` 往返，`reach_video/iam/http.py:99-107`）；殘餘風險 1（同分頁匿名草稿繼承）、2（`%2F` WSGI 限制）Codex 已接受。本輪遷移語意調整後，**同分頁匿名草稿的繼承路徑也已關閉**（僅 hero 401 流程遷移，且打字者必為登入者）；匿名草稿對該分頁的匿名訪客可見（S1-03 固有語意）維持不變。

修補後回歸（隔離 DB `reach_iam_test @ 127.0.0.1:55440`）：全庫 `discover -s tests` **Ran 174 / OK (skipped=2)**；`node --test tests/test_home_draft_storage.js` → **21 pass**／0 fail；`node --check static/home.js`、`static/shell.js` 通過。

**請 Codex 回覆**：r3 findings 1–5 是否全數關閉；結論「放行」或「退回」（退回格式：`檔案:行號 -> 原因 -> 建議修法`）。

---

## （前輪送審原文，保留供對照）

## S1.1 送審（對外第 3 輪）：r2 findings 1–4 修補 + finding 2 送出前補強

送審 diff：`docs/audit/2026-11-30_s1_1.diff`（**基準 `45dc604`**，6 檔：`reach_video/iam/http.py`、`static/home.js`、`static/shell.js`、`templates/home.html`、`tests/test_iam.py`、`tests/test_home_draft_storage.js`）。設計總覽：草稿 key 以帳號 id 命名空間（server 端逐請求渲染 `data-user-id`）；登出清所有命名空間並廣播；登入把匿名草稿遷移給新帳號（不覆蓋既有）；其他分頁收到身分變更廣播 → 清草稿 + 整頁重載；**送出前**再以 `GET /api/auth/me` 核對身分（廣播可能漏收的第二道防線）。

| # | r2 finding（`codex-audits/s1-gate-2026-11-30-r2-2026-11-30.md`） | 修法（file:line） | 測試 |
|---|---|---|---|
| 1 | 跨分頁殘留匿名草稿：分頁二登出只清分頁二，B 於分頁一登入時遷移顯示（medium） | `static/shell.js:343-354` 身分變更廣播：登入／登出寫 `localStorage["reach:auth-event"]`（storage 事件只對其他分頁觸發），收到分頁 `draftClearAll()` + `location.reload()`；`shell.js:358` 登出、`shell.js:435` 登入皆廣播 | test_home_draft_storage.js：「收到身分變更廣播 → 清除草稿並整頁重載」「非身分 key 事件不得誤清／重載」「登出必須寫入廣播」「登入成功必須寫入廣播」 |
| 2 | 帳號切換後未重載分頁仍顯示並可送出前一帳號草稿（medium） | (a) 同上廣播 → 舊分頁重載重渲染；(b) **送出前核對（社長 D9 補強）**：`static/home.js:31-38` `currentUserId()` — `GET /api/auth/me`（`me.status===401` → 匿名 `""`；非 401 且非 ok、或 200 但無 `user.id` → **throw fail-closed**）；`static/home.js:46` `meId !== DRAFT_UID` → `draftClearAll()` + `location.reload()`，不送出 | 同檔 r2-2 三案例：「Cookie 已換成 B（me id=9）但頁面渲染 A（uid=5）→ 不得送出、草稿清除、重載」「端點 500 → fail-closed：不送出、不重載、草稿保留、按鈕復原」「200 但無 user.id → fail-closed」；匿名流程以 me 401 → 送出照常（「儲存可用（匿名）→ …」案例） |
| 3 | 重新登入時陳舊匿名草稿覆蓋帳號較新草稿（low） | `static/shell.js:333-342` `draftClaimAnon` 不覆蓋：帳號命名空間已有草稿 → 丟棄匿名草稿、保留原值 | 同檔「帳號已有草稿時，登入的匿名遷移不得覆蓋較新的帳號草稿」 |
| 4 | `request.full_path` 用解碼 path，`%23`／`%3F` 往返後變 fragment／query 分隔符（low） | `reach_video/iam/http.py:99-107` 以原始編碼形式重組：`quote(request.path, safe="/")`（WSGI 已解碼 path 重新編碼）＋ `request.query_string`（原始位元組）；不 rstrip（query 值尾端 `?` 保留） | tests/test_iam.py：`test_login_redirect_preserves_encoded_path_characters`（`%23` 往返原樣）、`test_login_redirect_keeps_trailing_question_mark_in_query_value`（尾端 `?` 保留）、`test_login_redirect_encodes_next_query` / `test_login_redirect_restores_full_query_after_login` / `test_login_next_encoded_external_host_still_blocked`（既有回歸） |

**已知限制與殘餘風險（請 Codex 判斷是否接受）**：
1. 同一分頁的**匿名**草稿由下一位登入者繼承：匿名者輸入後未登入即離開，同一分頁稍後另一人登入 → 匿名草稿被遷移給該帳號。且匿名草稿對該分頁任何匿名訪客本來就可見（S1-03「登入後輸入不遺失」的固有代價，遷移沒有使其更差）。**帳號草稿（登入後輸入）無任何跨帳號路徑**。
2. 路徑中編碼的 `/`（`%2F`）無法與真實斜線區分（WSGI `PATH_INFO` 已解碼，既有限制），往返後成為路徑分段。
3. 身分變更廣播依賴 `localStorage`＋`storage` 事件（瀏覽器原生；隱私模式可能不派發）→ 已有送出前 `me` 比對作為第二道防線；廣播失效的最壞情況是舊分頁**顯示**自己命名空間的畫面，送出仍被 (b) 擋下。

修補後回歸（隔離 DB `reach_iam_test @ 127.0.0.1:55440`）：`tests.test_iam` **Ran 51 / OK**；全庫 `discover -s tests` **Ran 172 / OK (skipped=2)**；`node --check static/*.js` 全過；`node --test tests/test_home_draft_storage.js` → **16 pass**／0 fail、`tests/test_e2e_isolation_guard.js` 16 pass、`tests/test_e2e_route_guard.js` 10 pass。

**請 Codex 回覆**：r2 findings 1–4 是否全數關閉；上述殘餘風險 1–3 是否接受；結論「放行」或「退回」（退回格式：`檔案:行號 -> 原因 -> 建議修法`）。

---

## （前輪送審原文，保留供對照）

## 本次為第五輪送審：2026-11-30 複審 findings 1–2 已修補

送審 diff 已重新產出：`docs/audit/2026-11-30_s1.diff`（**基準 `9578c51` 累計 diff**，7 檔：`app.py`、`reach_video/iam/http.py`、`static/home.js`、`static/shell.js`、`templates/home.html`、`tests/test_iam.py`、`tests/test_home_draft_storage.js`；含已提交的 `35f3b12` 與本次未提交修正）。`templates/home.html` 為本輪新增範圍：草稿綁帳號需要 server 端逐請求渲染使用者 id，詳見下表 F1-1。

| # | Codex finding（2026-11-30 `codex-audits/s1-gate-2026-11-30.md`） | 修法（file:line） | 新增／改寫回歸測試 |
|---|---|---|---|
| F1-1 | 草稿仍可能跨帳號曝光：還原未核對使用者；登出只清當前分頁，分頁一留下草稿、分頁二登出後重載分頁一仍可見；session 過期換人同理（medium） | 草稿 key 改為以**帳號 id 命名空間**：`static/shell.js:321-322` `draftKey(uid)`（`reach:hero-idea:u<id>`，匿名 `…:anon`）；`static/home.js:9-20` `DRAFT_UID` 取自 `templates/home.html:9` 新增的 `data-user-id="{{ g.user.id if g.user else '' }}"`（server 端逐請求渲染，跨分頁 reload 亦正確），還原只讀自己命名空間。`static/shell.js:340-345` 登出改呼叫 `draftClearAll()`（`shell.js:323-332`）清除**所有**命名空間＋舊版無命名空間 key；`static/shell.js:415-422` 登入成功呼叫 `draftClaimAnon(uid)`（`shell.js:333-339`）把匿名草稿轉給剛登入的帳號（保留 S1-03「登入後輸入不遺失」；遷移僅發生在同一分頁的明確登入動作）。還原不 fallback 讀舊版/他人 key（fail-closed） | `tests/test_home_draft_storage.js` 重寫為 9 案例（node:test）：登入者草稿寫入 `u5` 並 reload 還原；**uid=9 進入不得還原 uid=5 草稿**；匿名草稿不得還原給登入者；登出清除所有命名空間＋舊版 key；登出且 storage 禁用不拋錯；**走真實 `showAuth`→`#auth-login` submit 路徑**驗證登入成功將匿名草稿遷移至 `u9`；無 `user.id` 時不遷移不拋錯 |
| F1-2 | `rstrip("?")` 會誤刪 query 值末尾合法的 `?`（`/studio?idea=why?` → `idea=why`）（low） | `reach_video/iam/http.py:99-103` `_deny` 改為 `target = request.full_path if request.query_string else request.path`（以 query_string 有無判斷，不再 rstrip）；quote＋解碼後再過 `_safe_next` 的 open redirect 防護不變 | `tests/test_iam.py:305` `test_login_redirect_keeps_trailing_question_mark_in_query_value` — `GET /studio?idea=why?` → `Location` 含 `next=/studio%3Fidea%3Dwhy%3F`；登入後導回 `…/studio?idea=why?`（尾端 `?` 原樣保留） |

修補後回歸（隔離 DB `reach_iam_test @ 127.0.0.1:55440`）：`tests.test_iam` **Ran 50 / OK**；全庫 `discover -s tests` **Ran 171 / OK (skipped=2)**（2 skip ＝ `tests/test_router_contract.py` 的 S2 契約前置）。JS：`node --test tests/test_home_draft_storage.js` → **9 pass**／0 fail（`node --check static/home.js`、`static/shell.js` 亦通過）。

**請複審確認**：F1-1 的命名空間設計是否關閉所有跨帳號路徑（登出換人、session 過期換人、跨分頁、匿名→登入遷移）；F1-2 是否仍有 query 值被改寫的其他情形。

### r2 複審結果（2026-11-30，`codex-audits/s1-gate-2026-11-30-r2-2026-11-30.md`）：退回（4 findings）→ 已修補，未送第 3 輪

| # | r2 finding（file:line） | 修法（file:line） | 回歸測試 |
|---|---|---|---|
| 1 | 跨分頁殘留匿名草稿仍可曝光：A 分頁一留匿名草稿、分頁二登入再登出（只清分頁二），B 於分頁一登入時被遷移顯示（medium） | `static/shell.js:343-354` 新增跨分頁身分變更廣播：登入／登出寫 `localStorage["reach:auth-event"]`（storage 事件只對其他分頁觸發），收到分頁 `draftClearAll()` + `location.reload()`（以當下 Cookie 重新渲染身分）；`shell.js:358` 登出、`shell.js:435` 登入皆廣播 | `tests/test_home_draft_storage.js`「收到身分變更廣播 → 清除草稿並整頁重載」「非身分 key 事件不得誤清／重載」「登出必須寫入廣播」「登入成功必須寫入廣播」 |
| 2 | 帳號切換後未重載分頁仍顯示並可送出前一帳號草稿（textarea 與 DRAFT_UID 均為 A，請求卻用 B 的 Cookie）（medium） | 同上廣播：另一分頁登入／登出 → 本分頁整頁重載，textarea 與身分重新渲染 | 同上（廣播後 reload 即為 finding 2 的關閉路徑） |
| 3 | 重新登入時陳舊匿名草稿無條件遷移，覆蓋帳號較新草稿（low） | `static/shell.js:333-342` `draftClaimAnon` 改為不覆蓋：帳號命名空間已有草稿時丟棄匿名草稿、保留原值 | 同檔「帳號已有草稿時，登入的匿名遷移不得覆蓋較新的帳號草稿」 |
| 4 | `request.full_path` 用解碼 path：`/media/…/a%23b.png?download=1` 往返後 `%23` 變 fragment 分隔符、`%3F` 變 query 分隔符（low） | `reach_video/iam/http.py:99-107` `_deny` 改以原始編碼形式重組：`quote(request.path, safe="/")`（WSGI 已解碼 path 重新編碼）＋ `request.query_string`（原始位元組）保留；已知限制：路徑中 `%2F` 無法與真實斜線區分（WSGI PATH_INFO 已解碼，既有限制） | `tests/test_iam.py:315` `test_login_redirect_preserves_encoded_path_characters` — `next=/media/…/a%2523b.png%3Fdownload%3D1`，登入後 Location 原樣 `…/a%23b.png?download=1` |

**殘餘風險（如實記錄）**：匿名者在分頁輸入草稿後**未登入即離開**，同一分頁稍後由另一人登入 → 匿名草稿仍會被遷移給該帳號；且匿名草稿對該分頁的任何匿名訪客本來就可見（S1-03「登入後輸入不遺失」的固有代價，遷移沒有使其更差）。帳號草稿本身已無任何跨帳號路徑。

修補後回歸（隔離 DB `reach_iam_test @ 127.0.0.1:55440`）：全庫 `discover -s tests` **Ran 172 / OK (skipped=2)**；`node --test tests/test_home_draft_storage.js` → **13 pass**／0 fail；`node --check static/home.js`、`static/shell.js` 通過。重產 `docs/audit/2026-11-30_s1.diff`（基準 `9578c51` 累計，698 行）。**第 2 輪複審上限已用畢，r2 修補未送審；commit 待社長決定（放行第 3 輪複審或直接指示）。**

---

## （第四輪送審原文，保留供對照）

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
