# feat/plugin-login-wall 審查（Codex）——外掛登入牆

分支 `feat/plugin-login-wall`（base=origin/main f178a03）。
**需求**：未登入／未註冊用戶在外掛入口（/plugin、/plugins、/libtv 等）觸發生成時，要求登入／註冊。
**社長裁定**：①MCP（reach_mcp.py）繞過 IAM 這件事「不納入本任務」——只寫文件＋確認無網路監聽；②401 body
保留既有 `"error":"請先登入"` 字串（Blender addon 向下相容），新增 `"code":"login_required"` 與
`"login_url"`；③前端以 code 判斷、不以 error 字串判斷。頁面本身維持 public 可瀏覽。

## 變更點

1. **後端** `reach_video/iam/http.py` `_deny()`（L95-106）：`/api/*` 的 401 body 從
   `{"error": m}` 擴為 `{"error": m, "code": "login_required", "login_url": "/login?next=…"}`；
   `login_url` 的重組與編碼同既有 302 分支（`quote(request.path)`＋query_string 保留＋`_safe_next`
   open-redirect 防護）。**不改 gate 的擋截範圍、不動任何 `@ws.requires` 政策**。
2. **前端** `static/{studio,canvas,workbench,director,api}.js`：各頁 `api()` helper 統一改——
   401 且 `body.code === "login_required"` 且未重試（`_retried` 參數防循環）→
   `window.REACH.showAuth(false, { onSuccess: () => api(path, options, true) })`：登入成功後
   **原地自動重送同一請求一次**，呼叫者拿到重送結果；其他 401 照舊 `showAuth()`（reload）。
   `static/canvas.js` 音色克隆與 `static/api.js` provider 測試從手動 fetch 改走同一 `api()`。
   `static/home.js` hero 既有 onSuccess 重送（`start(uid)`＋X-Expected-User）不動。
3. **註冊待核准** `static/shell.js` `wire("#auth-reg")`（L463-473）：註冊成功（202 pending）從
   `close(); alert(...)` 改為**彈窗內行內提示**（`.auth-err` 顯示 `res.body.message` 或 i18n
   `auth.pending`）、不關彈窗、不重送（pending 帳號 login 被 service 拒 403「帳號待管理員核准後才能登入」，
   onSuccess 不會觸發）。
4. **i18n**：`auth.pending`／`auth.reqBody` 三語（繁/簡/英）既有齊備（`shell.js:9/95/181`），
   本分支未新增文案；彈窗沿用既有 `auth-pop` 暗色主題樣式。
5. **文件** `docs/design/mcp-local-boundary.md`（新）：reach_mcp.py 繞過 IAM、僅限本機 stdio、
   不得對外暴露、後續任務另開；含啟動方式與「無網路監聽」事實（僅 import json/sys/reach_video，
   無 socket/bind/listen/Flask/port）。

## 驗收點

1. **向下相容**：401 body 的 `error` 字串與狀態碼完全不變（既有用戶端不受影響）；新增欄位僅增不減。
2. **不放寬授權**：gate default-deny 範圍不變；生成類 API 仍需登入＋`@ws.requires("project:write")`；
   `_dev_anonymous()` 語義不變（無 DB＋development 才放行）。
3. **重送恰一次**：`_retried` 保證重送鏈最多一層；重送又 401 → 走既有 showAuth（無限彈）但不遞迴重送。
4. **待核准不重送**：註冊 202 → 行內提示；登入 403 → 不觸發 onSuccess。
5. **頁面 public**：/plugin、/plugins/*、/libtv 維持可瀏覽；/studio 等私密頁 302 /login?next= 不變。

## 測試事實（本分支已跑）

- Python 全庫 **240 tests OK**（skipped=2；reach_iam_test_s2a）。
- node tests **61/61 pass**。
- 隔離 Playwright（35352＋/tmp/loginwall-e2e-data＋e2e-isolation.json 標記＋REGISTRATION_ENABLED=true）：
  **5/5**——setup 登入；匿名側：外掛頁 200 探測＋401 body 結構斷言、未登入 hero 生成→彈窗→登入→
  自動重送（X-Expected-User 特徵）→ /studio?pid=、註冊 pending→行內提示不重送；登入側：已登入生成
  直接成功且 `.auth-pop` 不出現。截圖存 ~/Pictures/loginwall-e2e/（4 張）。
- `ws.verify_route_declarations(app)` 啟動檢查通過（隔離 server 正常啟動即為證）。

## 輸出格式

- 逐點標示「**通過／不通過**」＋證據（file:line）。
- 非阻塞備註（P3 以下）允許，不改變判定。
- 最後一行：`VERDICT: PASS` 或 `VERDICT: FAIL`。

---

## r1 P2（重送恰一次）→ 修法（本輪只驗這項關閉與否）

**r1 finding**：五個 helper 的等待 Promise 只靠 `onSuccess` 完成；兩個並發受保護請求都 401 時，
`showAuth()` 取代舊彈窗與 callback，前一個請求的 Promise 永遠 pending；取消登入（關窗）也沒通知等待者。

**修法**：
1. `static/shell.js` `showAuth` 契約擴充：`opts.onClose`——使用者取消（關窗 `close(false)`／彈窗被新
   `showAuth` 取代）時呼叫；登入成功的 `close(true)` 不觸發。`activeOpts` 記住當前 opts。
2. 五個前端 helper（studio/canvas/workbench/director/api.js）改為**共享登入等待**：模組級 `loginWait`
   Promise——首個 401（code=login_required、未重試）呼叫 `showAuth(false,{onSuccess,onClose})` 建立等待；
   並發的 401 直接 `await` 同一 `loginWait`（不再重開彈窗）。登入成功 → 所有等待者各自重送一次
   （`api(path,opt,true)`）；取消/取代 → `loginWait` reject「登入已取消」→ 呼叫端 catch（按鈕恢復）。
   `loginWait` 在 `finally` 清空（下次 401 重新開彈窗）。

**驗證要求**：VM/程式閱讀驗證——兩個並發 401 只開一次彈窗、兩個呼叫者登入後都恰重送一次、取消時兩者都
reject 而非 pending；`home.js` hero 的既有 onSuccess 重送（X-Expected-User）未變。
