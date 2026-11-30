# S2a 程式碼複審焦點（D42：社長要求 Codex 重新複審，opencode r2-verify 不算數）

審查對象：commit 3537dfa（s2a/impl 分支頂）相對 ce15374（main）的全部變更。
設計依據：docs/design/s2-workspace-ownership.md v6（Codex r6-verify 通過）。

## 審查重點
1. authorize helper 與所有路由接線：是否每一路由都有 @ws.requires 宣告、白名單集中、無繞過路徑（D16a）。
2. personal workspace 唯一性（partial unique index + get-or-create 競態）。
3. worker/終態與 job 鎖協定符合設計 §4（JSON 檔鎖內重讀＋tmp+os.replace 原子寫）。
4. 404/403 語義（D34：不存在→404 與 body 一致；角色不足→403）。
5. migration 003 與 rollback 正確性（含 users.reset_notice 的 DROP COLUMN）。
6. 測試正確性與隔離（是否誤打正式 data/；REACH_DATA_DIR 使用）。
7. 明顯安全問題：越權、洩漏、audit-first 是否落實。

## 全部 diff
diff --git a/.scratch/s1.diff.superseded-202611300258 b/.scratch/s1.diff.superseded-202611300258
new file mode 100644
index 0000000..a07b5a6
--- /dev/null
+++ b/.scratch/s1.diff.superseded-202611300258
@@ -0,0 +1,698 @@
+diff --git a/app.py b/app.py
+index edf50de..4c29d26 100644
+--- a/app.py
++++ b/app.py
+@@ -415,7 +415,17 @@ def api_comfy_import():
+ @app.get("/api/voices")
+ def api_voices():
+     data = voices.catalog(refresh=request.args.get("refresh") == "1")
+-    return jsonify(**data, emotions=voices.EMOTIONS)
++    # 公開端點不洩漏私人克隆音色：僅「已登入者」可見 cloned。fail-closed——DB 未設定或登入態無法驗證時一律剝除。
++    # 登入態沿用 gate 已解析的 g.user（gate 內已 try-catch），不得在此二次查詢：
++    # PG 暫時不可用時二次查詢會拋例外使公開端點 500（Codex R2 複審 blocker B4）。
++    if not getattr(g, "user", None):
++        data = {**data, "cloned": []}
++    resp = jsonify(**data, emotions=voices.EMOTIONS)
++    # 快取隔離：登入者回應含 cloned，若上游代理/CDN 依 URL 快取 GET，匿名請求可能直接命中該回應而繞過剝除。
++    # no-store 禁止共用快取；Vary: Cookie 讓快取層依身分分桶。
++    resp.headers["Cache-Control"] = "private, no-store"
++    resp.headers["Vary"] = "Cookie"
++    return resp
+ 
+ 
+ @app.post("/api/voices/clone")
+diff --git a/reach_video/iam/http.py b/reach_video/iam/http.py
+index e207d0d..4dbaf57 100644
+--- a/reach_video/iam/http.py
++++ b/reach_video/iam/http.py
+@@ -6,7 +6,7 @@ import os
+ import re
+ import time
+ from collections import defaultdict, deque
+-from urllib.parse import urlsplit
++from urllib.parse import quote, urlsplit
+ 
+ from flask import Blueprint, Flask, g, jsonify, redirect, render_template, request
+ 
+@@ -14,29 +14,29 @@ from . import db, service
+ from .service import IamError
+ 
+ COOKIE = "reach_session"
+-PUBLIC_PATHS = {"/login", "/api/auth/login", "/api/auth/me", "/api/auth/redeem", "/api/auth/register", "/favicon.ico"}
+-PUBLIC_PREFIXES = ("/static/",)
++# 匿名可存取的「公開」端點（Public Allowlist）：登入／註冊／兌換，以及服務行銷／文件／設定頁需要的唯讀資料。
++# 其餘 /api/* 一律 default-deny（需登入）。
++PUBLIC_PATHS = {
++    "/login",
++    "/favicon.ico",
++    "/api/auth/login",
++    "/api/auth/register",
++    "/api/auth/redeem",
++    "/api/config",           # 公開設定（key_mask 由 redact 移除）
++    "/api/voices",           # 公開聲音目錄
++    "/api/comfy/models",     # 本機 ComfyUI 模型清單
++    "/api/skills",
++    "/api/docs",
++}
++PUBLIC_PREFIXES = ("/static/", "/api/skills/", "/api/docs/")
+ # 僅 admin 以上：供應商金鑰與路由設定
+ ADMIN_ONLY = ("/api/providers", "/api/routing", "/api/config/local", "/api/config/test")
+ ADMIN_ONLY_METHODS = {"/api/routing": {"PUT"}}
+ SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
+-# 需要帳戶的「生成」動作（會呼叫外部付費模型）：出圖、出片、畫布執行、配音、旁白、劇本擴寫、AI 對話、聲音複製／試聽、供應商測試
+-GEN_PATH_RE = re.compile(
+-    r"^/api/(config/test|voices/clone)$"
+-    r"|^/api/projects$"  # 一句話建專案＝自動規劃分鏡，視為生成
+-    r"|/characters$"
+-    r"|/characters/[^/]+/regenerate$"
+-    r"|/shots/[^/]+/(image|video)$"
+-    r"|/canvas/run$"
+-    r"|/canvas/[^/]+/audio-plan$"
+-    r"|/(tts|narration)$"
+-    r"|/voices/preview$"
+-    r"|/script/expand$"
+-    r"|/director/chat$"
+-    r"|/workbench/[^/]+/chat$"
+-)
+-# F08：Adopt／Bind 是會改寫分鏡版本／身份關聯的 mutation，需登入身份（非付費生成，但同樣要求帳戶）。
+-AUTH_MUTATION_RE = re.compile(r"/canvas/[^/]+/(adopt|bind)$")
++# 需登入的應用頁面（匿名 → 302 /login）。其餘頁面（首頁／文件／插件／下載）公開。
++PRIVATE_PAGES = ("/studio", "/assets", "/canvas", "/workbench", "/director")
++# 需登入的資源前綴：專案素材媒體檔依 THREAT_MODEL 僅登入者可讀（專案級授權於 S2 再補）。
++LOGIN_PREFIXES = ("/media/",)
+ LOGIN_WINDOW, LOGIN_MAX = 60.0, 20  # 每 IP 每分鐘最多 20 次登入／兌換嘗試
+ REGISTER_MAX = 5  # 每 IP 每分鐘最多 5 次註冊
+ 
+@@ -96,7 +96,15 @@ def _deny(status: int, message: str):
+     if request.path.startswith("/api/"):
+         return jsonify({"error": message}), status
+     if status == 401:
+-        return redirect("/login?next=" + _safe_next(request.full_path.rstrip("?")))
++        # next 必須做 query encoding：來源路徑含 query（?pid=…&tab=…）時未編碼會被瀏覽器截斷成只剩第一個參數。
++        # 目標以「原始編碼形式」重組：request.path 是 WSGI 解碼後的路徑，須重新編碼，否則路徑中的 %23、%3F
++        # 會在往返後變成 fragment／query 分隔符（Codex S1 複審 r2 finding 4）；query_string 本身即原始位元組，直接保留。
++        # 不可用 rstrip("?")：query 值本身可能以「?」結尾（/studio?idea=why?）會被誤刪，改以 query_string 有無判斷。
++        # quote 後由 login_page 的 request.args 自動解碼一次得到原始編碼形式，再過 _safe_next，open redirect 防護不放寬。
++        # 已知限制：WSGI PATH_INFO 已解碼，路徑中編碼的「/」（%2F）無法與真實斜線區分，往返後會成為路徑分段。
++        path = quote(request.path, safe="/")
++        target = path + "?" + request.query_string.decode("latin-1") if request.query_string else path
++        return redirect("/login?next=" + quote(_safe_next(target), safe="/"))
+     return message, status
+ 
+ 
+@@ -106,12 +114,26 @@ def _secure_cookie() -> bool:
+     return os.environ.get("APP_ENV", "production") != "development" and os.environ.get("COOKIE_SECURE", "true").lower() != "false"
+ 
+ 
++def _private_page(path: str) -> bool:
++    return any(path == p or path.startswith(p + "/") for p in PRIVATE_PAGES)
++
++
+ def gate():
+-    """每個請求必經：匿名可瀏覽；「生成」動作與管理 API 需登入（allowlist 例外）。"""
++    """Default-deny gate：所有 /api/* 預設要求登入，只有 Public Allowlist 例外。
++
++    非 API 頁面：首頁／文件／插件／下載公開可瀏覽；studio/assets/canvas/workbench/director
++    等應用頁面需登入（匿名 → 302 /login）。"""
+     g.user = None
+     g.session_id = None
+     path = request.path
+     if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
++        # 公開端點仍解析有效 Session（僅在 DB 已設定時），讓 redact() 能對 owner/admin 保留 key_mask；
++        # DB 未設定或解析失敗時一律按匿名處理（fail-closed：遮蔽，公開頁不得 500）。
++        if db.configured():
++            try:
++                g.user = service.session_user(request.cookies.get(COOKIE, ""))
++            except Exception:
++                g.user = None
+         return None
+     if _dev_anonymous():
+         return None
+@@ -127,12 +149,10 @@ def gate():
+             return _deny(403, "權限不足：需要管理員")
+         return None
+     if not user:
+-        # 唯一關卡：匿名者可瀏覽頁面與操作資料，但「生成」動作與 Adopt／Bind 需先登入／註冊
+-        if request.method not in SAFE_METHODS:
+-            if AUTH_MUTATION_RE.search(path):
+-                return _deny(401, "請先登入後再採用")
+-            if GEN_PATH_RE.search(path):
+-                return _deny(401, "請先登入後再生成")
++        if path.startswith("/api/"):
++            return _deny(401, "請先登入")
++        if path.startswith(LOGIN_PREFIXES) or _private_page(path):
++            return _deny(401, "請先登入")
+     return None
+ 
+ 
+@@ -181,8 +201,16 @@ def _body() -> dict:
+ 
+ @bp.get("/login")
+ def login_page():
+-    """登入頁已取消：登入／註冊改由右上角帳戶選單的彈出視窗處理。"""
+-    return redirect(_safe_next(request.args.get("next", "/")))
++    """未登入 → 顯示首頁（內含登入彈窗）；已登入 → 回 next。"""
++    user = getattr(g, "user", None)
++    if user is None and db.configured():
++        try:
++            user = service.session_user(request.cookies.get(COOKIE, ""))
++        except Exception:
++            user = None  # DB 異常時按未登入處理；公開頁不得因殘留 cookie 而 500
++    if user:
++        return redirect(_safe_next(request.args.get("next", "/")))
++    return render_template("home.html")
+ 
+ 
+ @bp.post("/api/auth/login")
+diff --git a/static/home.js b/static/home.js
+index ea472b7..ee6c88a 100644
+--- a/static/home.js
++++ b/static/home.js
+@@ -4,6 +4,20 @@
+   const t = (k) => window.REACH.t(k);
+   const STEP_KEY = { script: "tool.script", character: "tool.character", keyframe: "tool.keyframe", video: "tool.video", tts: "tool.tts" };
+   let cfg = null, projects = [];
++  // sessionStorage 可能被瀏覽器禁用（無痕／隱私模式讀寫拋 SecurityError）；草稿暫存是輔助功能，
++  // 任何存取失敗都必須吞掉，不得中斷首頁初始化（Codex R2 複審 blocker B1）。
++  const ideaEl = $("#hero-idea");
++  // 草稿以「帳號 id」為命名空間（key 約定見 shell.js 的 draftKey；uid 由 home.html data-user-id 於
++  // server 端逐請求渲染）。還原只讀自己命名空間：登出換人／session 過期換人後 reload，不會看到
++  // 前一位使用者的輸入（Codex S1 複審 finding 1）。
++  const DRAFT_UID = String(ideaEl?.dataset?.userId || "");
++  const draft = {
++    get: () => { try { return sessionStorage.getItem(window.REACH.draftKey(DRAFT_UID)); } catch { return null; } },
++    set: (v) => { try { sessionStorage.setItem(window.REACH.draftKey(DRAFT_UID), v); } catch {} },
++    clear: () => { try { sessionStorage.removeItem(window.REACH.draftKey(DRAFT_UID)); } catch {} },
++  };
++  // 登入成功會 location.reload()（shell.js 會先把匿名草稿轉給剛登入的帳號），reload 後還原，避免輸入被清掉。
++  if (ideaEl) ideaEl.value = draft.get() || "";
+ 
+   function toast(msg, isErr = false) {
+     const el = document.createElement("div");
+@@ -23,6 +37,7 @@
+       if (res.status === 401) { window.REACH?.showAuth?.(); btn.disabled = false; return; }
+       const body = await res.json();
+       if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
++      draft.clear();
+       location.href = `/studio?pid=${encodeURIComponent(body.plan.id)}`;
+     } catch (err) { toast(err.message, true); btn.disabled = false; }
+   }
+@@ -51,6 +66,7 @@
+       </a>`).join("");
+   }
+ 
++  ideaEl?.addEventListener("input", () => draft.set(ideaEl.value));
+   $("#hero-start").addEventListener("click", start);
+   $("#hero-idea").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) start(); });
+   window.REACH.onLang(() => { renderModels(); renderRecent(); });
+diff --git a/static/shell.js b/static/shell.js
+index c53113b..65ae67d 100644
+--- a/static/shell.js
++++ b/static/shell.js
+@@ -314,8 +314,49 @@
+     const open = menu.hidden;
+     menu.hidden = !open; btn.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open));
+   });
++  // hero 草稿（未送出的想法）以帳號 id 為命名空間：key = "reach:hero-idea:u<id>"，匿名為 "…:anon"
++  // （home.js 透過 REACH.draftKey 取 key）。登出清除「所有」命名空間；登入成功把匿名草稿轉給剛登入的
++  // 帳號（同一分頁的明確登入動作），兼顧 S1-03「登入後輸入不遺失」與「草稿不跨帳號殘留」
++  // （Codex S1 複審 finding 1）。
++  const DRAFT_PREFIX = "reach:hero-idea:";
++  const draftKey = (uid) => DRAFT_PREFIX + (uid ? "u" + uid : "anon");
++  const draftClearAll = () => {
++    try {
++      const doomed = [DRAFT_PREFIX.slice(0, -1)];  // 舊版無命名空間的 key 一併清除
++      for (let i = 0; i < sessionStorage.length; i++) {
++        const k = sessionStorage.key(i);
++        if (k && k.startsWith(DRAFT_PREFIX)) doomed.push(k);
++      }
++      doomed.forEach((k) => { try { sessionStorage.removeItem(k); } catch (e) {} });
++    } catch (e) {}
++  };
++  const draftClaimAnon = (uid) => {
++    if (!uid) return;
++    try {
++      const anon = sessionStorage.getItem(draftKey(""));
++      if (!anon) return;
++      // 帳號命名空間已有草稿（可能是較新的輸入）：丟棄陳舊匿名草稿，不得覆蓋（Codex S1 複審 r2 finding 3）。
++      sessionStorage.removeItem(draftKey(""));
++      if (sessionStorage.getItem(draftKey(uid)) === null) sessionStorage.setItem(draftKey(uid), anon);
++    } catch (e) {}
++  };
++  // 跨分頁身分變更廣播：登入／登出寫入 localStorage；storage 事件只會在「其他」分頁觸發，收到的分頁
++  // 清除草稿並整頁重載（重載後以當下 Cookie 逐請求重新渲染身分）。關閉殘留路徑：其他分頁登出／換人
++  // 登入後，本分頁不得再顯示前一位使用者的草稿、也不得以舊身分把舊內容送出（Codex S1 複審 r2 finding 1、2）。
++  const AUTH_EVENT_KEY = "reach:auth-event";
++  const authBroadcast = (kind) => {
++    try { localStorage.setItem(AUTH_EVENT_KEY, JSON.stringify({ kind, n: `${Date.now()}:${Math.random()}` })); } catch (e) {}
++  };
++  window.addEventListener("storage", (e) => {
++    if (e.key !== AUTH_EVENT_KEY) return;
++    draftClearAll();
++    location.reload();
++  });
+   document.getElementById("logout-btn")?.addEventListener("click", async () => {
+     try { await fetch("/api/auth/logout", { method: "POST", headers: { "X-Requested-With": "fetch" } }); } catch (e) {}
++    // 廣播給其他分頁（storage 事件）→ 清除草稿並重載；本分頁直接清除。
++    authBroadcast("logout");
++    draftClearAll();
+     location.reload();  // 登出後留在此頁（匿名可瀏覽）
+   });
+ 
+@@ -389,7 +430,11 @@
+     });
+     wire("#auth-login", async (fd) => {
+       const res = await authPost("/api/auth/login", { email: fd.get("email"), password: fd.get("password") });
+-      if (res.ok) location.reload();  // 重新載入以套用 g.user 登入態
++      if (res.ok) {
++        draftClaimAnon(String(res.body?.user?.id || ""));  // 匿名草稿轉給剛登入的帳號（S1-03：輸入不遺失）
++        authBroadcast("login");  // 其他分頁清除草稿並重載，以新身分重新渲染
++        location.reload();  // 重新載入以套用 g.user 登入態
++      }
+       return res;
+     });
+     wire("#auth-reg", async (fd) => {
+@@ -405,6 +450,8 @@
+     showAuth(b.dataset.auth === "register");
+   });
+ 
+-  window.REACH = { t, get lang() { return lang; }, onLang(fn) { listeners.push(fn); }, showAuth };
++  window.REACH = { t, get lang() { return lang; }, onLang(fn) { listeners.push(fn); }, showAuth, draftKey, draftClearAll, draftClaimAnon };
+   applyLang();
++  // 由私人頁面 302 到 /login 時直接開啟登入彈窗（登入成功後 login_page 會導回 next）。
++  if (location.pathname === "/login") showAuth();
+ })();
+diff --git a/templates/home.html b/templates/home.html
+index 44acf1f..053de7f 100644
+--- a/templates/home.html
++++ b/templates/home.html
+@@ -6,7 +6,7 @@
+ <section class="hero">
+   <h1 class="hero-title" data-i18n="home.heroTitle">一句話，開始一部片</h1>
+   <div class="hero-box">
+-    <textarea id="hero-idea" rows="2" data-i18n-ph="home.heroPh" placeholder="例：一名少女在雨夜的霓虹街道上追逐一枚飄走的紙鶴"></textarea>
++    <textarea id="hero-idea" rows="2" data-user-id="{{ g.user.id if g.user else '' }}" data-i18n-ph="home.heroPh" placeholder="例：一名少女在雨夜的霓虹街道上追逐一枚飄走的紙鶴"></textarea>
+     <button id="hero-start" class="hero-btn">{{ icon("plus", 18) }}<span data-i18n="home.start">開始創作</span></button>
+   </div>
+ </section>
+diff --git a/tests/test_home_draft_storage.js b/tests/test_home_draft_storage.js
+new file mode 100644
+index 0000000..61b8a9a
+--- /dev/null
++++ b/tests/test_home_draft_storage.js
+@@ -0,0 +1,230 @@
++// S1-R2-B1 回歸：sessionStorage 被瀏覽器禁用時，home.js 不得中斷初始化；
++// 草稿還原／暫存／清除在儲存可用時仍運作。
++// S1-F1 回歸：草稿以帳號 id 為命名空間（Codex S1 複審 finding 1）——
++//   (a) 還原只讀自己命名空間，換帳號後 reload 不得看到前一位的輸入；
++//   (b) 登入成功把匿名草稿轉給剛登入的帳號（S1-03：登入後輸入不遺失）；
++//   (c) 登出清除「所有」命名空間。
++//   node --test tests/test_home_draft_storage.js
++"use strict";
++
++const test = require("node:test");
++const assert = require("node:assert");
++const fs = require("fs");
++const vm = require("vm");
++
++const SOURCE = fs.readFileSync("static/home.js", "utf8");
++const SHELL_SOURCE = fs.readFileSync("static/shell.js", "utf8");
++
++// 與 shell.js 相同的 key 約定（harness 內複製以斷言實際寫入的 key）
++const draftKey = (uid) => "reach:hero-idea:" + (uid ? "u" + uid : "anon");
++
++class Element {
++  constructor() { this.value = ""; this.handlers = {}; this.children = {}; this.dataset = {}; this.hidden = false; this.textContent = ""; this.innerHTML = ""; }
++  addEventListener(k, v) { this.handlers[k] = v; }
++  setAttribute() {} focus() {} remove() {} appendChild() {} closest() { return null; }
++  querySelector(k) { return (this.children[k] ||= new Element()); }
++}
++
++class FormDataStub {
++  get(k) { return k === "email" ? "a@b.c" : "pw"; }
++}
++
++function harness(storage, fetchImpl, heroDataset = {}) {
++  const els = Object.fromEntries(["#hero-idea", "#hero-start", "#model-strip", "#recent"].map((k) => [k, new Element()]));
++  Object.assign(els["#hero-idea"].dataset, heroDataset);
++  const ctx = {
++    console, setTimeout() {}, FormData: FormDataStub,
++    document: { querySelector: (s) => els[s], querySelectorAll: () => [], getElementById: () => null, createElement: () => new Element(), body: { appendChild() {} } },
++    sessionStorage: storage,
++    localStorage: { getItem: () => null, setItem() {} },
++    location: { pathname: "/", href: "", reload() {} },
++    // REACH.draftKey 由 shell.js 提供；此處複製同一約定（home.js 只依賴此函式）
++    window: { REACH: { t: (x) => x, showAuth() {}, onLang() {}, draftKey } },
++    fetch: fetchImpl,
++  };
++  vm.createContext(ctx);
++  vm.runInContext(SOURCE, ctx);
++  return { ctx, els };
++}
++
++test("sessionStorage 禁用（讀寫清除皆拋 SecurityError）→ 初始化完成且事件已註冊", () => {
++  const blocked = { getItem() { throw new Error("SecurityError: storage is disabled"); },
++                    setItem() { throw new Error("SecurityError: storage is disabled"); },
++                    removeItem() { throw new Error("SecurityError: storage is disabled"); } };
++  const h = harness(blocked, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) }));
++  assert.equal(typeof h.els["#hero-start"].handlers.click, "function", "「開始創作」事件必須已註冊");
++  assert.equal(h.els["#hero-idea"].value, "");
++});
++
++test("儲存可用（匿名）→ reload 後草稿還原；建立成功後清除並導向 /studio", async () => {
++  const data = new Map();
++  const storage = { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k) };
++  let h = harness(storage, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) }));
++  h.els["#hero-idea"].value = "unsent draft";
++  h.els["#hero-idea"].handlers.input();
++  assert.equal(data.get(draftKey("")), "unsent draft", "匿名草稿必須寫入匿名命名空間");
++  h = harness(storage, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) })); // 模擬 reload
++  assert.equal(h.els["#hero-idea"].value, "unsent draft", "草稿應被還原");
++  h.els["#hero-idea"].value = "新的想法";
++  h.els["#hero-idea"].handlers.input();
++  h = harness(storage, async (path, options) => {
++    assert.equal(options.headers["X-Requested-With"], "fetch");
++    return { status: 200, ok: true, json: async () => ({ plan: { id: "aaaaaaaaaa" } }) };
++  });
++  await h.els["#hero-start"].handlers.click();
++  assert.equal(h.ctx.location.href, "/studio?pid=aaaaaaaaaa");
++  assert.equal(data.has(draftKey("")), false, "建立成功後應清除草稿");
++});
++
++// --- S1-F1 finding 1：草稿必須綁帳號，換帳號不得看到前一位的輸入
++test("登入者（uid=5）→ 草稿寫入 u5 命名空間，reload 後還原", () => {
++  const data = new Map();
++  const storage = { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k) };
++  let h = harness(storage, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) }), { userId: "5" });
++  h.els["#hero-idea"].value = "A 的想法";
++  h.els["#hero-idea"].handlers.input();
++  assert.equal(data.get(draftKey("5")), "A 的想法", "登入者草稿必須寫入該帳號命名空間");
++  h = harness(storage, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) }), { userId: "5" });
++  assert.equal(h.els["#hero-idea"].value, "A 的想法", "同一帳號 reload 後應還原");
++});
++
++test("換帳號（uid=5 的草稿、uid=9 進入）→ reload 不得還原前一位的草稿", () => {
++  const data = new Map([[draftKey("5"), "A 的未送出想法"]]);
++  const storage = { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k) };
++  const h = harness(storage, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) }), { userId: "9" });
++  assert.equal(h.els["#hero-idea"].value, "", "B 不得看到 A 的草稿");
++});
++
++test("匿名命名空間的草稿不得還原給登入者（未經登入遷移）", () => {
++  const data = new Map([[draftKey(""), "匿名訪客的想法"]]);
++  const storage = { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k) };
++  const h = harness(storage, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) }), { userId: "9" });
++  assert.equal(h.els["#hero-idea"].value, "", "登入者不得讀到匿名草稿");
++});
++
++// --- S1-F1：登出行為（shell.js）
++function shellHarness(storage, fetchImpl) {
++  const handlers = {};
++  const logoutBtn = { addEventListener: (k, v) => { handlers[k] = v; }, hidden: false, dataset: {}, setAttribute() {}, focus() {}, remove() {} };
++  const created = [];
++  const winHandlers = {};
++  const lsdata = new Map();
++  const ctx = {
++    console, setTimeout() {}, FormData: FormDataStub,
++    document: {
++      documentElement: { dataset: {}, lang: "" },
++      getElementById: (id) => (id === "logout-btn" ? logoutBtn : null),
++      querySelectorAll: () => [],
++      addEventListener() {},
++      createElement: () => { const el = new Element(); created.push(el); return el; },
++      body: { appendChild() {} },
++    },
++    sessionStorage: storage,
++    localStorage: { getItem: (k) => lsdata.get(k) ?? null, setItem: (k, v) => lsdata.set(k, v) },
++    location: { pathname: "/studio", href: "", reload() { ctx.reloaded = true; } },
++    // 記錄 window 事件監聽（跨分頁 storage 事件由測試手動觸發——事件派發本身是瀏覽器原生行為）
++    window: { addEventListener: (k, v) => { (winHandlers[k] ||= []).push(v); } },
++    fetch: fetchImpl,
++  };
++  ctx.reloaded = false;
++  ctx.created = created;
++  ctx.winHandlers = winHandlers;
++  ctx.lsdata = lsdata;
++  vm.createContext(ctx);
++  vm.runInContext(SHELL_SOURCE, ctx);
++  return { ctx, handlers };
++}
++
++const okStorage = () => { const data = new Map(); return { data,
++  storage: { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k), key: (i) => [...data.keys()][i] ?? null, get length() { return data.size; } } }; };
++
++test("登出 → 清除所有命名空間的草稿（含舊版無命名空間的 key）", async () => {
++  const { data, storage } = okStorage();
++  data.set(draftKey("5"), "前一位登入者的想法");
++  data.set(draftKey(""), "匿名訪客的想法");
++  data.set("reach:hero-idea", "舊版殘留");
++  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({}) }));
++  assert.equal(typeof h.handlers.click, "function", "登出按鈕必須已綁事件");
++  await h.handlers.click();
++  assert.equal(data.has(draftKey("5")), false, "登出後 u5 草稿必須清除");
++  assert.equal(data.has(draftKey("")), false, "登出後匿名草稿必須清除");
++  assert.equal(data.has("reach:hero-idea"), false, "登出後舊版草稿必須清除");
++  assert.equal(h.ctx.reloaded, true, "登出後仍應 reload");
++});
++
++test("登出且 sessionStorage 被禁用 → 不得拋錯，仍須完成登出流程", async () => {
++  const blocked = { getItem() { throw new Error("SecurityError: storage is disabled"); },
++                    setItem() { throw new Error("SecurityError: storage is disabled"); },
++                    removeItem() { throw new Error("SecurityError: storage is disabled"); } };
++  const h = shellHarness(blocked, async () => ({ status: 200, ok: true, json: async () => ({}) }));
++  await h.handlers.click();
++  assert.equal(h.ctx.reloaded, true, "儲存不可用時登出仍應完成");
++});
++
++// --- S1-F1：登入成功 → 匿名草稿轉給剛登入的帳號（S1-03：登入後輸入不遺失）
++test("登入成功 → 匿名草稿遷移至該帳號命名空間（走真實 #auth-login 提交路徑）", async () => {
++  const { data, storage } = okStorage();
++  data.set(draftKey(""), "匿名時打的未送出想法");
++  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({ user: { id: 9 } }) }));
++  h.ctx.window.REACH.showAuth();  // 開啟登入彈窗（真實 showAuth 路徑）
++  const mask = h.ctx.created.at(-1);
++  const loginForm = mask.querySelector("#auth-login");
++  assert.equal(typeof loginForm.handlers.submit, "function", "登入表單必須已綁 submit 事件");
++  await loginForm.handlers.submit({ preventDefault() {}, target: loginForm });
++  assert.equal(data.get(draftKey("9")), "匿名時打的未送出想法", "匿名草稿必須遷移給剛登入的帳號");
++  assert.equal(data.has(draftKey("")), false, "匿名命名空間必須清空");
++  assert.equal(h.ctx.reloaded, true, "登入成功後應 reload");
++  assert.equal(h.ctx.lsdata.has("reach:auth-event"), true, "登入成功必須廣播身分變更（其他分頁清除草稿並重載）");
++});
++
++test("登入成功但無 user.id → 不得遷移，也不得拋錯", async () => {
++  const { data, storage } = okStorage();
++  data.set(draftKey(""), "匿名想法");
++  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({}) }));
++  h.ctx.window.REACH.showAuth();
++  const mask = h.ctx.created.at(-1);
++  await mask.querySelector("#auth-login").handlers.submit({ preventDefault() {}, target: mask.querySelector("#auth-login") });
++  assert.equal(data.get(draftKey("")), "匿名想法", "無 id 時匿名草稿應保持原位");
++  assert.equal(h.ctx.reloaded, true);
++});
++
++// --- Codex S1 複審 r2 findings 1–3
++test("r2-3：帳號已有草稿時，登入的匿名遷移不得覆蓋較新的帳號草稿", async () => {
++  const { data, storage } = okStorage();
++  data.set(draftKey(""), "陳舊的匿名草稿");
++  data.set(draftKey("9"), "帳號較新的草稿");
++  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({ user: { id: 9 } }) }));
++  h.ctx.window.REACH.showAuth();
++  const mask = h.ctx.created.at(-1);
++  await mask.querySelector("#auth-login").handlers.submit({ preventDefault() {}, target: mask.querySelector("#auth-login") });
++  assert.equal(data.get(draftKey("9")), "帳號較新的草稿", "帳號草稿不得被陳舊匿名草稿覆蓋");
++  assert.equal(data.has(draftKey("")), false, "陳舊匿名草稿應被丟棄");
++  assert.equal(h.ctx.reloaded, true);
++});
++
++test("r2-1/2：收到身分變更廣播（storage 事件）→ 清除草稿並整頁重載", () => {
++  const { data, storage } = okStorage();
++  data.set(draftKey("5"), "前一位使用者的草稿");
++  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({}) }));
++  const listeners = h.ctx.winHandlers.storage || [];
++  assert.equal(listeners.length > 0, true, "shell.js 必須監聽 storage 事件");
++  listeners.forEach((fn) => fn({ key: "reach:auth-event" }));
++  assert.equal(data.has(draftKey("5")), false, "廣播後草稿必須清除");
++  assert.equal(h.ctx.reloaded, true, "廣播後必須重載以重新渲染身分");
++});
++
++test("r2-1：其他 key 的 storage 事件 → 不得誤清草稿、不得重載", () => {
++  const { data, storage } = okStorage();
++  data.set(draftKey("5"), "保留");
++  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({}) }));
++  (h.ctx.winHandlers.storage || []).forEach((fn) => fn({ key: "reach:lang" }));
++  assert.equal(data.get(draftKey("5")), "保留", "非身分事件的草稿必須保留");
++  assert.equal(h.ctx.reloaded, false);
++});
++
++test("r2-1：登出必須寫入身分變更廣播（其他分頁據此清除並重載）", async () => {
++  const { storage } = okStorage();
++  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({}) }));
++  await h.handlers.click();
++  assert.equal(h.ctx.lsdata.has("reach:auth-event"), true, "登出必須廣播身分變更");
++});
+diff --git a/tests/test_iam.py b/tests/test_iam.py
+index 3b8fd9d..600057e 100644
+--- a/tests/test_iam.py
++++ b/tests/test_iam.py
+@@ -1,6 +1,8 @@
+ """IAM Phase 1 測試：需要 Postgres（TEST_DATABASE_URL，預設指向 Docker 的 reach_iam_test）。"""
+ import os
++import tempfile
+ import unittest
++from pathlib import Path
+ from unittest import mock
+ 
+ TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
+@@ -71,6 +73,96 @@ class IamTest(unittest.TestCase):
+         for path in (adopt, bind):
+             self.assertNotEqual(self.c.post(path, json={}, headers=H).status_code, 401, path)
+ 
++    def test_media_requires_login(self):
++        """S1-01／S1-F4：/media/* 僅登入者可讀；登入後必須真的進 handler 取到檔案。
++
++        舊斷言用「登入後 404」當證據，但「路由不存在」同樣回 404，無法證明有過 gate、進 handler。
++        現以暫存目錄放一個真檔案：登入後必須 200 且 body 與寫入 bytes 完全相等。"""
++        import app as appmod
++        payload = b"reach-s1-media-payload-\x00\xff"
++        with tempfile.TemporaryDirectory() as tmp:
++            media_dir = Path(tmp) / "media" / "aaaaaaaaaa"
++            media_dir.mkdir(parents=True)
++            (media_dir / "x.txt").write_bytes(payload)
++            with mock.patch.object(appmod, "DATA", Path(tmp)):
++                r = self.c.get("/media/aaaaaaaaaa/x.txt")
++                self.assertEqual(r.status_code, 302)
++                self.assertIn("/login", r.headers["Location"])
++                self.login(self.c)
++                got = self.c.get("/media/aaaaaaaaaa/x.txt")
++                try:
++                    self.assertEqual(got.status_code, 200)
++                    self.assertEqual(got.get_data(), payload)
++                finally:
++                    got.close()  # send_from_directory 的檔案句柄需關閉，否則 ResourceWarning
++                # 登入後但檔案不存在 → 仍為 404（handler 進得去、只是沒有這個檔）
++                self.assertEqual(self.c.get("/media/aaaaaaaaaa/missing.txt").status_code, 404)
++
++    def test_public_voices_hides_cloned_from_anonymous(self):
++        """S1-02：公開 /api/voices 不洩漏私人克隆音色；登入後才可見 cloned。"""
++        fixture = {"builtin": [{"id": "v1", "name": "系統", "desc": ""}],
++                   "cloned": [{"id": "clone-abc", "name": "私人克隆", "desc": ""}],
++                   "source": "fallback"}
++        with mock.patch("reach_video.voices.catalog", return_value=fixture):
++            anon_resp = self.client_factory().get("/api/voices")
++        anon = anon_resp.get_json()
++        self.assertEqual(anon["cloned"], [])
++        self.assertEqual([v["id"] for v in anon["builtin"]], ["v1"])
++        self.login(self.c)
++        with mock.patch("reach_video.voices.catalog", return_value=fixture):
++            got_resp = self.c.get("/api/voices")
++        got = got_resp.get_json()
++        self.assertEqual([v["id"] for v in got["cloned"]], ["clone-abc"])
++        # S1-F2：兩種身分的回應都不得被共用快取（登入者含 cloned），且快取層須依 Cookie 分桶。
++        for resp in (anon_resp, got_resp):
++            self.assertIn("no-store", resp.headers.get("Cache-Control", ""))
++            self.assertIn("Cookie", resp.headers.get("Vary", ""))
++
++    def test_public_voices_hides_cloned_when_db_unconfigured(self):
++        """S1-02b：DB 未設定時，公開 /api/voices 仍剝除 cloned（fail-closed，不得 fail-open 洩漏）。"""
++        fixture = {"builtin": [{"id": "v1", "name": "系統", "desc": ""}],
++                   "cloned": [{"id": "clone-abc", "name": "私人克隆", "desc": ""}],
++                   "source": "fallback"}
++        with mock.patch("reach_video.voices.catalog", return_value=fixture), \
++                mock.patch.object(self.http.db, "configured", return_value=False):
++            anon = self.client_factory().get("/api/voices").get_json()
++        self.assertEqual(anon["cloned"], [])
++        self.assertEqual([v["id"] for v in anon["builtin"]], ["v1"])
++
++    def test_login_page_without_db_and_stale_cookie_is_200(self):
++        """S1-R2-B2：DB 未設定但瀏覽器殘留 session cookie，公開 /login 不得 500（按未登入處理）。"""
++        with mock.patch.dict(os.environ, {"DATABASE_URL": ""}):
++            c = self.client_factory()
++            c.set_cookie(self.http.COOKIE, "stale-cookie")
++            self.assertEqual(c.get("/login").status_code, 200)
++
++    def test_public_voices_survives_session_resolution_failure(self):
++        """S1-R2-B4：DB 暫時不可用＋帶 session cookie，公開 /api/voices 仍 200 且 cloned=[]（不得 500）。"""
++        fixture = {"builtin": [{"id": "v1", "name": "系統", "desc": ""}],
++                   "cloned": [{"id": "clone-abc", "name": "私人克隆", "desc": ""}],
++                   "source": "fallback"}
++        with mock.patch("reach_video.voices.catalog", return_value=fixture), \
++                mock.patch.object(self.http.service, "session_user", side_effect=RuntimeError("pg down")):
++            c = self.client_factory()
++            c.set_cookie(self.http.COOKIE, "some-cookie")
++            r = c.get("/api/voices")
++        self.assertEqual(r.status_code, 200)
++        self.assertEqual(r.get_json()["cloned"], [])
++        self.assertEqual([v["id"] for v in r.get_json()["builtin"]], ["v1"])
++
++    def test_config_key_mask_owner_sees_member_and_anonymous_hidden(self):
++        """S1-R2-B3：/api/config 已在公開 allowlist，redact 仍須依身分：owner 可見 key_mask、member／匿名剝除。"""
++        import app as appmod
++        with mock.patch.object(appmod, "public_config", return_value={"providers": [{"key_mask": "MASK"}]}):
++            self.login(self.c)
++            owner = self.c.get("/api/config").get_json()
++            self.assertEqual(owner["providers"][0]["key_mask"], "MASK")
++            anon = self.client_factory().get("/api/config").get_json()
++            self.assertNotIn("key_mask", anon["providers"][0])
++        m = self.member()
++        with mock.patch.object(appmod, "public_config", return_value={"providers": [{"key_mask": "MASK"}]}):
++            self.assertNotIn("key_mask", m.get("/api/config").get_json()["providers"][0])
++
+     # --- login
+     def test_bootstrap_only_once_and_no_default_password(self):
+         with self.assertRaises(self.service.IamError):
+@@ -192,6 +284,54 @@ class IamTest(unittest.TestCase):
+             self.assertEqual(self.http._safe_next(bad), "/", bad)
+         self.assertEqual(self.http._safe_next("/studio?x=1"), "/studio?x=1")
+ 
++    # --- S1-F3：next 必須 query encoding，否則來源參數在登入後遺失
++    def test_login_redirect_encodes_next_query(self):
++        """F3：匿名受保護頁 → /login?next=…，next 內的 query 必須編碼（否則只剩第一個參數）。"""
++        r = self.c.get("/studio?pid=aaaaaaaaaa&tab=voices")
++        self.assertEqual(r.status_code, 302)
++        self.assertIn("/login", r.headers["Location"])
++        self.assertIn("next=/studio%3Fpid%3Daaaaaaaaaa%26tab%3Dvoices", r.headers["Location"])
++
++    def test_login_redirect_restores_full_query_after_login(self):
++        """F3：登入後依 next 導回完整來源（含所有 query 參數）。"""
++        r = self.c.get("/studio?pid=aaaaaaaaaa&tab=voices")
++        location = r.headers["Location"]
++        self.login(self.c)
++        back = self.c.get(location)
++        self.assertEqual(back.status_code, 302)
++        self.assertTrue(back.headers["Location"].endswith("/studio?pid=aaaaaaaaaa&tab=voices"),
++                        back.headers["Location"])
++
++    def test_login_redirect_keeps_trailing_question_mark_in_query_value(self):
++        """F3-2：query 值以「?」結尾不可被誤刪（/studio?idea=why? 須原樣保留，Codex finding 2）。"""
++        r = self.c.get("/studio?idea=why?")
++        self.assertEqual(r.status_code, 302)
++        self.assertIn("next=/studio%3Fidea%3Dwhy%3F", r.headers["Location"], r.headers["Location"])
++        self.login(self.c)
++        back = self.c.get(r.headers["Location"])
++        self.assertEqual(back.status_code, 302)
++        self.assertTrue(back.headers["Location"].endswith("/studio?idea=why?"), back.headers["Location"])
++
++    def test_login_redirect_preserves_encoded_path_characters(self):
++        """F3-3：路徑中已編碼字元（%23）往返後不得變成 fragment 分隔符（Codex r2 finding 4）。"""
++        r = self.c.get("/media/aaaaaaaaaa/a%23b.png?download=1")
++        self.assertEqual(r.status_code, 302)
++        self.assertIn("next=/media/aaaaaaaaaa/a%2523b.png%3Fdownload%3D1", r.headers["Location"],
++                      r.headers["Location"])
++        self.login(self.c)
++        back = self.c.get(r.headers["Location"])
++        self.assertEqual(back.status_code, 302)
++        self.assertTrue(back.headers["Location"].endswith("/media/aaaaaaaaaa/a%23b.png?download=1"),
++                        back.headers["Location"])
++
++    def test_login_next_encoded_external_host_still_blocked(self):
++        """F3：編碼過的 //evil.com 登入後仍必須被 _safe_next 擋回 /（open redirect 防護不放寬）。"""
++        self.login(self.c)
++        r = self.c.get("/login?next=%2F%2Fevil.com")
++        self.assertEqual(r.status_code, 302)
++        self.assertNotIn("evil.com", r.headers["Location"])
++        self.assertTrue(r.headers["Location"].endswith("/"), r.headers["Location"])
++
+     def test_reset_token_revoked_when_target_role_changes(self):
+         inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, "a@example.com", "admin")
+         admin = self.service.get_user(self.service.redeem(inv["token"], PW)["id"])
diff --git a/.scratch/s2a-code-r1-findings.md b/.scratch/s2a-code-r1-findings.md
new file mode 100644
index 0000000..92b7ee7
--- /dev/null
+++ b/.scratch/s2a-code-r1-findings.md
@@ -0,0 +1,142 @@
+以下為獨立複審結果（已讀設計文件 §1–§13 再讀實作，並對關鍵項做真實 PostgreSQL + Flask test-client 復現；僅列問題與嚴重度，不修改程式碼）。每條格式：`檔案:行號`、問題、嚴重度、建議修法一句話。若某子項無 finding 標 `PASS`。
+
+---
+
+## Critical
+
+1. **app.py:93-98 / app.py:100-105 / app.py:132-138** — 未標記 `workspace_id` 的專案 `wid is None` 回退請求者 personal，`ws.authorize` 必過；違反 I4/D34/§1/§9 與列表 fail-closed；已實測非成員 `GET 200` 且 `POST narration 200` 落盤。修法：`wid/tws is None → raise ws.not_found()`, 不得回退 `me`.
+2. **app.py:1843-1844** `PUT /api/projects/<pid>/canvas` `project:read` 應 `project:write`. 已實測 viewer→200.
+3. **app.py:2518-2519** `POST /api/projects/<pid>/director` `project:read` 應 `project:write`. viewer→200.
+4. **app.py:2547-2548** `PATCH /api/projects/<pid>/director/<conv_id>` `project:read` 應 `project:write`. viewer→200.
+5. **app.py:2570-2571** `DELETE /api/projects/<pid>/director/<conv_id>` `project:read` 應 `project:write`. viewer→200.
+6. **app.py:2919-2920** `POST /api/projects/<pid>/workbench` `project:read` 應 `project:write`. viewer→200.
+7. **app.py:2946-2947** `PUT /api/projects/<pid>/workbench/<sid>` `project:read` 應 `project:write`. viewer→200.
+8. **app.py:3449-3450** `DELETE /api/projects/<pid>/workbench/<sid>` `project:read` 應 `project:write`. viewer→200.
+9. **app.py:1499-1500** `POST /api/projects/<pid>/uploads` `project:read` 應 `project:write`. viewer 鉴权通過.
+10. **app.py:1454-1455** `POST /api/projects/<pid>/tts` `voice:use` 應 `project:write`; `_ws_enforce`(app.py:80-99)不處理 `voice:use`, 非成員可合成+寫 media+save_project. 改 `project:write` 並 `ws.authorize`.
+11. **app.py:1482-1483** `POST /api/projects/<pid>/narration` `voice:use` 應 `project:write`. 已實測非成員 D→200 且 `narration` 落盤.
+12. **app.py:577-607 / app.py:639-640** `GET/PUT /api/projects/<pid>/voices`, `POST voices/preview`, `POST canvas/<nid>/audio-plan` `voice:use`; 無 workspace auth; 設計 §13 `project:read/write`. 非成員→200 已實測. 改 `project:read/write`.
+13. **app.py:65-105** `_ws_enforce` 鎖外授權、鎖內重讀不重驗（§3.1）. `_project_ws` 不持 `project_lock`, handler `with project_lock`/`_locks_for` 內重讀 `load_project`/`_ws_target_auth` 目標但**來源不重 `authorize`**; `api_project_delete` 同. 改：鎖→鎖內重讀 `workspace_id`→`authorize`→動作.
+14. **app.py:3365-3372** to-project `mode=other` `with _locks_for(pid,target_pid): tplan=load_project(target_pid); _ws_target_auth(...)`. `_locks_for`→`project_lock→_safe` `ValueError`; `load_project` `FileNotFoundError/ValueError` 未轉 `ws.not_found`; `_ws_target_auth` 排在 `load_project` 後. 已實測不存在→500、非法 pid→500. 改：`_safe` 捕捉、`tplan` try→`ws.not_found`, `_ws_target_auth` 先, 鎖內重驗來源.
+15. **reach_video/store.py:114-118** `save_project` 未實作 §3.1：不鎖、不鎖內重讀、不合併、不忽略 caller `workspace_id`、不保留現檔 `workspace_id`、不原子 recheck；`save_job`(store.py:174-176) 同. 改 `with project_lock`, 重讀, `workspace_id` 強制現檔(首次/`ownership` 例外), 原子寫.
+16. **app.py:1225-1266 `_local_wan_worker`** 終態協定不完整 + hard delete. `_ws_enforce` 後長任務無鎖；仅 `providers.download` 前查一次 `fresh`(1244-1252), `download`(1253) 後不重讀；`except (FileNotFoundError,ValueError): fresh=job`(1248-1249); `fresh` 檢查 `("cancelled","cancelling")` 非「不是 queued/running→丢弃」；最終 `save_job(job)`(1266) 寫原始 `job`; 外層 `except Exception: job.update(error); save_job(job)`(1264-1266); `media_dir(plan_id)` recreate + 寫(1255-1256); `load_project` `FileNotFoundError`→`save_job`(1257-1266). 已實測 hard delete→重建 job + 寫 media. 改：`with project_lock`, 鎖內重讀 job+project, 缺→return(不 `fresh=job`/不 `save_job`/不寫 media), `download` 後再重讀, 僅 `state∈{queued,running}` 寫回 + 原子.
+17. **app.py:819-831 `_job_terminal_guard`** `load_job` 失敗 `return None`（未守衛）; `cancelling→cancelled; save_job` 無鎖. 設計「已 cancelled／已隨專案刪除→不再推進」. 改 `load_job` 失敗→已守衛.
+18. **app.py:1377-1449 `api_job_status`** 多處 `save_job` 不重檢終態/hard delete: `ProviderError`(1393-1397), no-url(1401-1405), `download` 失敗(1408-1412), `else`(1442-1446), 末尾(1448); `_job_terminal_guard` 後 `media_dir(...)`mkdir+寫+`save_job`; `_canvas_job_finish`. 改每個 `save_job` 前 `with project_lock` 重讀終態 + project/job 存在; `media_dir`/`save_job` 前查存在.
+19. **app.py:3388-3442 `api_wb_to_project` `mode=="new"`** `new=pipeline.make_plan(...)`(無 `workspace_id`, `pipeline.make_plan` 不設); `save_project(new)`(3441) 無 `ws.authorize`, `workspace_id=None`. 設計 §2.2/§4. 改 `new["workspace_id"]=<server-resolved, ws.authorize>`.
+20. **app.py:774-794 `api_project_delete`** `_ws_enforce`(lock外) + `with project_lock` `load_project` + 刪 jobs/media/project 不**鎖內重 `authorize`**; `_s2_audit`. 設計 §3.1/§4. 改鎖內重讀+重 `authorize`.
+21. **scripts/migrate_workspace_ownership.py `do_rollback`(145-180)** `--rollback` 不完整 + return 0. `TRUNCATE users, audit_logs, schema_migrations RESTART IDENTITY CASCADE`(164) CASCADE 清空 `password_credentials/sessions/invitations/workspaces/workspace_members/workspace_invitations/system_settings`; `BACKUP_TABLES`(29-30) 不含 `password_credentials/sessions/invitations`; `_pg_run` psql 不恢復; sorted `*.sql`(165) 順序 `audit_logs/system_settings/workspace_members/workspace_invitations` before `users/workspaces` FK 違反; `_pg_run`(166-169) `returncode!=0` 仅 print; **先恢復再 `DROP TABLE IF EXISTS workspaces/workspace_members/workspace_invitations/system_settings`**(170-178); `BACKUP_TABLES` 含不存在 `audit_log`. 已實測 rc=0 但 `workspaces` 不存在 + `login` `UndefinedTable`. 設計 §9.4/§9.6. 改：備份+恢復所有被波及表、显式 `TRUNCATE`、正確順序/`session_replication_role`/`--disable-triggers`、失敗 return 1、不 `DROP` 已存在表、僅移除 003、七表回比对.
+
+## High
+
+22. **reach_video/workspace.py:64-71 `authorize`** `getattr(g,"user",{}).get("id")`. `gate` `g.user=None`. `getattr`→`None`. `.get`→**AttributeError 500**; 無 `if user_id is None→NotFound`. 設計 §3 `if user is None: raise NotFound`. `owns_workspace`(86-88) 同. 改 `(getattr(g,"user",None) or {}).get("id")` + `user_id is None→not_found`.
+23. **reach_video/workspace.py:94-124 `@requires`/`POLICIES`/`verify_route_declarations`** 登記 `fn.__name__`, 非 `(rule,method)→(action,resource_kind)`; `verify` 只查 `rule.endpoint not in POLICIES`, 非 per-method; `_ws_enforce` `policy is None: return`, `action.get(policy)`, 未知 policy 不拒; `@requires` no-op. 設計 §7a. 改 `@requires(action,resource_kind)`, `(rule,method)`, valid policy, `_ws_enforce` deny unknown.
+24. **reach_video/workspace.py:23-27 `ROLE_ACTIONS`** owner `{"read","write","delete"}` 缺 `"manage"`. 設計 §3/§4. 加 `manage`.
+25. **app.py:125-139 `_ws_target_auth`** `_project_ws`→`tws`; `tws is None→tws=me.id`; `ws.authorize("write",tws); return tws`. 目標未標記時授权/回**請求者**, 非目標. 改 `tws is None→ws.not_found`, `return tws`.
+26. **app.py:733-752 `_s2_audit`** `INSERT INTO audit_logs`, `except Exception: pass`. 設計 `audit_log('project_delete'...)`; §5 audit-first fail-closed. `service.audit` audit_logs. 改統一 `audit_log` + 不吞（至少 `project_delete` 失敗處理）.
+27. **reach_video/iam/migrations/003_workspaces.sql** vs 設計 §2.1. `workspaces.id BIGSERIAL` vs `TEXT 'w_<hex10>'`; `CREATE TABLE workspaces` vs `IF NOT EXISTS`; `name NOT NULL DEFAULT ''`; `workspace_members.created_at` vs `added_at`, 無 `added_by`; `workspace_invitations.id BIGSERIAL` vs `id TEXT`; `ALTER TABLE audit_logs` vs `CREATE TABLE audit_log(...)`. 代碼 int 型別擴散. 改按設計 schema + 型別.
+28. **app.py:863-875 `api_project_create`** `if isinstance(twid,int)... else me`. `isinstance(True,int)`; 字符串/`w_xxx`/`"5"` 靜默落 personal; `bool`→`workspace_id=true`. 設計 §2.2. 改嚴格 `w_<hex10>`, 不回退, `ws.authorize`, 排除 bool.
+29. **scripts/migrate_workspace_ownership.py** `--legacy-owner` 未實作. 設計 §9.2 必填 + 驗 owner/admin + 多候選停止 + 全部歸該 personal. 現 `--owner-map/--default-owner`, `legacy_owner(plan)`, 無法判定跳過. 已實測未补 `workspace_id`. 改 `--legacy-owner`.
+30. **scripts/migrate_workspace_ownership.py** jobs/voice_clones 不补. `JOBS` 未用; `tag_projects` 只 `PROJECTS`. 設計 §9.1/§9.3/§2.3. 改逐 job 补 `workspace_id`+`created_by`, voice_clones 补 `created_by`, dry-run 报数, rollback 覆回.
+31. **app.py:42-54 `save_job` shadow** 只 `setdefault("created_by",g.user["id"])`; 無 `workspace_id`. `_local_wan_worker/api_job_status/cancel` job 無 `workspace_id`. `_orig_save_job`. 設計 §2.3. `has_app_context`. 改补 `workspace_id`(project 現值), `created_by` 已驗證 id.
+32. **app.py:3640-3646 `_ws_authz_error` + handlers** 404 `{"error":"找不到项目"}`; 成員+資源不存在 → `找不到任务/鏡頭/對話/工作階段/目标项目/项目`; `api_job_cancel` pid 不符 `找不到任务`. 設計 D34/I4/§11 非成員==資源不存在 body 完全相同. 改统一 404 body + `ws.not_found`.
+33. **app.py:498-522 `api_comfy_import`** `out=Path(__file__).parent/"workflows"/"comfyui"`. `config.WORKFLOWS_DIR`(config.py:13)+`comfyui.WORKFLOW_DIR`(comfyui.py:23) 不用; 設計 §7c S2a `config.WORKFLOWS_DIR`. 改 `config.WORKFLOWS_DIR/"comfyui"`, import-time 不綁.
+34. **scripts/check_workspace_consistency.py:77-84** ③ `counts==0` 非 **owner**. 設計 ③「無任何 owner」. 改 `role='owner'`.
+35. **reach_video/iam/service.py `_create_user`/`bootstrap_owner`(108-163) `update_user`(178-207)** 不 `ensure_personal_workspace`. 設計 §2.1 註冊核准/登入. `login` backstop + `redeem` invite. 改核准/建立也 call.
+36. **app.py `_s2_audit`**(733-752) 靜默. 見 26.
+37. **reach_video/store.py `list_jobs`(188-195)** `sorted(...mtime reverse=True)[:30]` **前 30 截斷**; app `api_projects`(751-759) `_project_ws_ok` 過濾**之後**. 設計 §3「先過濾可見性、後排序與截斷——不得先取全系统前 N 等再过滤」. 改先 `_project_ws_ok`/`_visible` 過濾再 `[:30]`.
+38. **app.py `_ws_enforce`(74-78) + `_ws_target_auth`(129-131) `_dev_anonymous`** 無 DB dev 關閉所有 workspace 鉴权. 設計 S1 `_dev_anonymous`. production `APP_ENV=production`+`DATABASE_URL`. 確認. (非 bug 但需保證 production.)
+
+## Medium
+
+39. **reach_video/workspace.py:64 / app.py `_project_ws`,`_ws_target_auth`,`_visible_wids`,`_personal_wid`,`_ws_target_auth`** `workspace_id: int`. 設計 `TEXT 'w_<hex10>'`. 見 27. 改 `str`.
+40. **app.py:80-99 `_ws_enforce` `policy is None: return` + `action.get(policy)`.** 見 23.
+41. **reach_video/workspace.py `_project_ws`(app.py:108-122)** `DATA` + `[\w-]{1,80}` vs `store.PROJECTS`+`_safe [a-f0-9]{10}`; raw read 不 `_migrate`. `_ws_enforce` raw authz; `load_project` `_migrate_plan` 写. 設計 §3 raw + `_migrate` 授权後. 改复用 `store.PROJECTS`+`_safe`.
+42. **app.py `_ws_enforce` `_project_ws(job["project_id"])`.** `/api/projects/<pid>/jobs/<jid>/cancel`, `/api/jobs/<jid>`. `_ws_enforce` 用 job 的 project 授權, `pid` 二次 recheck handler. `_ws_target_auth`. 改一致.
+43. **`_locks_for`(app.py:142-149)** sorted set. to-project `_locks_for(pid,target_pid)`. `_ws_enforce` source outside. `_safe`. 見 13/14.
+44. **`_local_wan_worker` `created_by`.** worker 线程 `has_app_context` False. `save_job`. job retains. 但 `_local_wan_worker` `fresh`... 見 31. 
+45. **`reach_video/iam/service.py clear_reset_notice`(381-406)** M: `mine` read no `FOR UPDATE`, 最終 `UPDATE...WHERE reset_notice->>'id'=%s` CAS rowcount→409; 403(他人 id)+409(本人版本不符) ordering OK; **notice id = `str(invitations.id)`, 非 `audit_log` password_reset id**; `reset_notice` JSONB. `_body` `v if isinstance(v,str) else ""`. 設計 §6 `id 为该次 reset 唯一识别（audit_log password_reset 记录 id 或时间戳）`. 改 notice id 用 audit record id/timestamp. **`id` 非字符串→400** not `""`.
+46. **`reach_video/iam/http.py reset_notice_ack`(290-298) + `_body`(194-199)** `POST /api/auth/reset-notice-ack`, policy `"self"`. gate. `_body` strips non-string. `clear_reset_notice`. `IamError`. D35 本人 only. `_ws_enforce`. **PASS self 403/409**. 
+47. **`reach_video/iam/service.py _set_password`(327-334) `redeem`(409-429)** `_set_password` revokes sessions + reset tokens; **不 `reset_notice=NULL`.** `create_reset` D28. `_set_password` `keep_session_id`. `_set_password` reset redeem `keep=None`. `reset_notice` ack-only. 設計 ack-only. (確認.)
+48. **reach_video/iam/service.py `create_reset`(357-378)** `notice_id`. `reset_notice={id,by,at}`. `audit password_reset`. `DELETE sessions`. `_now`. 見 45. `by`. 
+49. **reach_video/voices.py `_clone_index`(75-81)/`_clone_index_add`(84-92)** `voice_clones.json` **list**; 設計 `{voice_id:{created_by,created_at}}`. checker list. `_clone_index_add` no lock. `tmp=path.with_suffix(".tmp")`. `os.replace`. 改 dict keyed `voice_id` + 鎖.
+50. **app.py `api_voices` + `_voice_guard` + `api_project_tts` + `api_project_voice_preview`** `voices.is_clone` local only; `voices.catalog` cloned from MiniMax `voice_cloning`+`voice_generation`. `not is_clone or owned`; `is_clone and not owned`. 本地未記 clone 不擋. D29. 改 cloned→`clone_owned_by`.
+51. **app.py `_voice_guard`** `_dev_anonymous`/not `g.user` return. D29. `g.user`. 
+52. **app.py `api_project_voices_put` `_voice_guard`...** `voice:use`. 見 12.
+53. **app.py:863-875 `_visible_wids() is not None`.** `_visible_wids` `_dev_anonymous`/not user→None. production. `_dev_anonymous`. 不設 `workspace_id`. 見 10. 
+54. **`scripts/migrate_workspace_ownership.py do_dry_run`** `reach_video.config` import `mkdir`; reads. `untagged`. `do_dry_run` no PG change. `_pg...`. 設計 dry-run 不變基线 + 不改. `reach_video.config` `for p...mkdir`. **`check_workspace_consistency`** read-only but `reach_video.config` `mkdir`. **`config.DATA...mkdir`** on import. 空 dir 建立. (§7b 只读.) `load_project` `_migrate_plan` writes... `check_workspace_consistency` doesn't `load_project`. `scripts/check_workspace_consistency`. But `config`. 
+55. **`scripts/migrate_workspace_ownership.py tag_projects`** atomic `tmp=path.with_suffix(".tmp")`, `os.replace`, no `project_lock`. `_atomic_write`. 
+56. **`scripts/check_workspace_consistency.py`** reads `audit_logs`. 見 26/27. `move_pending`. `detail`. `audit_log`. 
+
+---
+
+## 重點設計核對
+
+### 1) `tests/test_authz_matrix.py` vs §7c/§11
+- `test_team_roles_matrix`: D→404, C read✓ C写→403, B写→✓ B刪→403, A→✓, `test_hard_delete`, `test_to_project...`, job cancel 建立者. **但** C2/C3 實際策略錯，測試未覆蓋。`test_personal_isolation`, `test_not_found_body_matches_missing_resource`. `test_every_nonpublic_route_has_policy len==98`. 
+- **job cancel**: `test_team_roles_matrix` 發起者✓ / owner A 他人→403 / D→404. `api_job_cancel` `created_by`. 
+- **voice**: `/api/voices` + `_voice_guard`. **矩陣無 voice**. §7c. 
+- **self** `test_reset_notice_ack_self_and_version_cas` + IAM. 
+- **to-project**. **C8/C9**. 
+- **PASS 子項**: `test_reset_notice_ack_self_and_version_cas`, `test_personal_isolation`, `test_not_found_body_matches_missing_resource`(僅 `/api/projects/<pid>`), `test_s2_personal_ws`(concurrent), IAM reset tests.
+
+### 2) personal isolation / 404 D34
+- personal auto `ensure_personal_workspace`, no delete/no members (no such APIs); `uq_personal_per_user`. `_visible_wids` + `_ws_enforce`. **C1** untagged. **H11** body. 
+- `_ws_authz_error` `{"error":"找不到项目"}`. native 404 differ. **non-member==not-exist?** project-level PASS; nested not. 
+
+### 3) 建立者維度 job cancel / voice clone created_by D29
+- `api_job_cancel` `job["created_by"]==g.user["id"]`, owner not privileged, member+role... `_ws_enforce write`. `_ws_enforce` job→project. created_by set in `save_job` shadow (`setdefault`) **but no `workspace_id`**, no verify. 
+- `voices.clone created_by=g.user.id`; `clone_owned_by`. **_voice_guard** + tts/preview + `api_voices`. **D29 issues M8** + `is_clone`. 
+- `_ws_enforce`. 
+
+### 4) D28 reset_notice CAS + D35 self
+- `create_reset` + `clear_reset_notice` + `reset_notice_ack`. **a** `audit password_reset`(audit_logs), **b** `DELETE sessions`, **c** `reset_notice={id,by,at}` 未 ack 每次登入, render doesn't clear, `POST reset-notice-ack{id}`, `UPDATE...WHERE reset_notice->>'id'=%s`, 0→409 `notice_superseded`, `id` CAS, `notice_id`. **self** `user["id"]`, 他人 id→403. `_body`. 
+- **issues**: `notice_id` source (45), `audit_log` naming (26), `_body` (45). 
+- **PASS** CAS + D35 self in code + test.
+
+### 5) worker/polling 終態守衛 cancelled/cancelling
+- `api_job_cancel` `queued→cancelled, running→cancelling`, `_atomic_write`. 
+- `_job_terminal_guard`, `_local_wan_worker`, `api_job_status`. **C6/C7/16/17/18**. 
+- `_local_wan_worker`. `_job_terminal_guard`. 
+- `_ws_enforce`. 
+
+### 6) migration `--dry-run` 不變基线 / `--rollback` 完整
+- `do_dry_run`. `--dry-run`. 
+- **C10/21** rollback. `dry-run`. 
+- `_pg_cmd`. 
+
+### 7) `verify_route_declarations` 覆盖
+- app.py:3658. `init_app` before routes. `_ws_enforce`. `POLICIES`. **H2/23** + `_ws_enforce`. `_ws_enforce`... 
+- `EXACT_PUBLIC/PREFIX_PUBLIC/static`. `POLICIES.update(iam)`. 
+
+### 8) concurrency 鎖順序 / to-project 鎖內重讀
+- `project_lock` RLock. `_locks_for sorted`. `save_project`. **C4/13**, `_ws_target_auth` target under `_locks_for` + `project_lock`. to-project target recheck. **C8**, **C9**. source not. `_local_wan_worker`. `api_project_delete`. 
+- `ensure_personal_workspace` concurrency PASS. `clear_reset_notice` CAS. 
+
+---
+
+## `reach_video/iam/service.py` `_s2...` `clear_reset_notice` `_body`
+- `_body`. `_ws_enforce`. 
+
+## `reach_video/store.py` `_safe` `_atomic_write` `_migrate_plan`
+- `_safe [a-f0-9]{10}`; `_atomic_write tmp+os.replace`. `_migrate_plan` under `project_lock` re-read. `list_jobs[:30]`(37). `list_projects`. `save_job`. `load_job`. `JOBS`. 
+- **§3.1 `save_project` PASS? NO** (15). 
+
+## `reach_video/config.py` / `comfyui.py`
+- `DATA/PROJECTS/JOBS/MEDIA mkdir`, `REACH_DATA_DIR`, `WORKFLOWS_DIR`(H12). `load_env`, `set_provider_config`, `key_mask`. `comfyui.WORKFLOW_DIR`. 
+
+---
+
+### 無 finding 子項（PASS）
+- `tests/test_s2_personal_ws.py`: `ensure_personal_workspace` 首建 owner、concurrent→1、idempotent、login. **PASS.**
+- `clear_reset_notice` CAS + D35 self + `test_reset_notice_ack_self_and_version_cas`. **PASS** (除 `notice_id` source M).
+- `create_reset` D28 a/b/c. **PASS** (naming).
+- `_set_password` revoke sessions. **PASS.**
+- `api_job_cancel` created_by + `_ws_enforce`. **PASS** 核心，除鎖/`_ws_enforce`.
+- `_locks_for` sorted. **PASS** (與 `_safe`/source).
+- `ensure_personal_workspace` concurrency. **PASS.**
+- `config.WORKFLOWS_DIR` 已定义. (但 H12.)
+- `_ws_target_auth` target under lock. **PASS** (但 C1/H4/C8).
+- `_local_wan_worker` 本身無 `_ws_enforce` recheck (T6 documented) **但终態协议 C6**.
+
+### 最终判斷
+**S2a 核心授權基础（authorize, personal workspace, `_ws_enforce`, `save_project`, job/voice created_by, D28, worker 终態, verify, migration）存在多项 Critical/High 缺口，不能放行；矩陣測試通過不代表 §7c/§11/§13 真實強制，且遷移 `--rollback` 實際不可逆、`dry-run` 基线/`--legacy-owner`/jobs·voice 補欄不符 §9。** 上述問題僅列出，未改動任何程式碼。
diff --git a/app.py b/app.py
index ee7b405..eaf75fd 100644
--- a/app.py
+++ b/app.py
@@ -21,9 +21,11 @@ from pathlib import Path
 from flask import Flask, abort, g, jsonify, redirect, render_template, request, send_file, send_from_directory
 
 from reach_video import pipeline, providers, voices
+from reach_video import workspace as ws  # S2：工作區授權（D16a 預設拒絕）
 from reach_video.config import DATA, PROJECTS, load_routing, public_config, resolve, save_routing, valid_choice
 from reach_video.providers import ProviderError
 from reach_video.store import (
+    _safe,
     list_jobs,
     list_projects,
     load_job,
@@ -38,6 +40,27 @@ ROOT = Path(__file__).resolve().parent
 DOCS = ROOT / "docs"
 SKILLS = ROOT / "skill"
 
+_orig_save_job = save_job
+
+
+def save_job(job: dict) -> dict:
+    """S2 §2.3：job 檔記錄受理時的實際發起者（created_by）與受理當下專案檔的
+    workspace_id 現值（衍生欄位，僅供顯示／建立者判定，不作授權依據）。"""
+    try:
+        from flask import has_app_context
+
+        if has_app_context() and g.get("user"):
+            job.setdefault("created_by", g.user["id"])
+            pid = job.get("project_id")
+            if pid and not job.get("workspace_id"):
+                try:  # workspace_id 衍生自專案現值；專案已不存在時不阻斷 job 寫入
+                    job["workspace_id"] = _project_ws(pid)
+                except ws.AuthzError:
+                    pass
+    except RuntimeError:
+        pass
+    return _orig_save_job(job)
+
 app = Flask(__name__)
 app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024  # 512 MB（影片上傳）
 app.config["TEMPLATES_AUTO_RELOAD"] = True  # 改模板不必重啟
@@ -47,6 +70,107 @@ from reach_video.iam import http as iam_http  # noqa: E402
 iam_http.init_app(app)  # Default-deny gate：未登入一律拒絕（allowlist 除外）
 
 
+@app.before_request
+def _ws_enforce():
+    """S2：依 @requires 政策類別做集中授權（設計 §3/§7）。
+
+    - project:read/write/delete/list —— 由 view_args 解析 pid（/api/jobs/<jid> 經 job 檔
+      解析專案）→ 授權一律隨專案現值（§2.3）。
+    - to-project —— 來源 read（§4；目標 write 由 handler 鎖內重驗）。
+    - 其餘政策（create/voice/system/self）由 iam gate 與 handler 內檢查。
+    """
+    policy = ws.POLICIES.get(request.endpoint or "")
+    if policy is None:
+        return
+    if iam_http._dev_anonymous():  # 無 DB 開發模式：維持 S1 行為（僅本機）
+        return
+    v = request.view_args or {}
+    # 編號23/40：policy→action 走 workspace.POLICY_ACTIONS；不在表內的政策（system/self/
+    # voice:*/account:*/create/page）由 iam gate 或 handler 檢查；完全未知 → 拒絕，不放行。
+    action = ws.POLICY_ACTIONS.get(policy)
+    if policy not in ws.KNOWN_POLICIES:
+        raise ws.forbidden()
+    if action:
+        wid = None
+        if "jid" in v:  # job 一律解析專案現值（設計 §3 Resource.job）
+            try:
+                job = load_job(v["jid"])
+            except (FileNotFoundError, ValueError):
+                raise ws.not_found()
+            wid = _project_ws(job.get("project_id"))
+        elif "pid" in v:
+            wid = _project_ws(v["pid"])
+        else:
+            return
+        if wid is None:  # C1：未標記 workspace_id＝未遷移 → fail-closed 404（I4/§2.2，不得回退請求者 personal）
+            raise ws.not_found()
+        ws.authorize(action, wid)
+    elif policy == "to-project" and "pid" in v:  # §4：來源 read＋目標 write（handler 鎖內重驗）
+        wid = _project_ws(v["pid"])
+        if wid is None:  # C1：同上，來源未標記 → fail-closed
+            raise ws.not_found()
+        ws.authorize("read", wid)
+
+
+def _project_ws(pid) -> str | None:
+    """專案 → 目前 workspace_id（唯讀：直接讀檔，不觸發惰性遷移落盤——設計 §3）。
+
+    pid 驗證與 store._safe 同規則（編號41：不得比 store 寬鬆）；workspace_id 為不透明
+    字串（§2.1）。走 app 的 DATA（測試以 mock.patch.object(app, "DATA") 隔離時同步生效）。
+    """
+    if not isinstance(pid, str):
+        raise ws.not_found()
+    try:
+        _safe(pid)
+    except ValueError:
+        raise ws.not_found()
+    path = DATA / "projects" / f"{pid}.json"
+    if not path.is_file():
+        raise ws.not_found()
+    try:
+        plan = json.loads(path.read_text(encoding="utf-8"))
+    except (OSError, ValueError):
+        raise ws.not_found()
+    return plan.get("workspace_id")
+
+
+def _ws_target_auth(target_pid: str) -> str | None:
+    """to-project／preview：目標專案 write 授權（§4 契約：非成員 404、viewer 403）。
+
+    回傳目標 workspace_id；目標不存在或未標記 workspace_id → ws.not_found
+    （編號25/C1：不得回退請求者 personal）；無權限直接 raise。
+    """
+    if iam_http._dev_anonymous():  # 無 DB 開發模式：不做 workspace 授權
+        return 0
+    tws = _project_ws(target_pid)
+    if tws is None:
+        raise ws.not_found()
+    ws.authorize("write", tws)
+    return tws
+
+
+def _locks_for(*pids):
+    """§3.1：多鎖以 pid 字典序取得，避免並發交叉等待。"""
+    import contextlib
+
+    stack = contextlib.ExitStack()
+    for p in sorted(set(pids)):
+        stack.enter_context(project_lock(p))
+    return stack
+
+
+def _ws_reverify(action: str, plan: dict) -> None:
+    """§3.1：鎖內重讀專案後重驗授權（編號13/20：鎖外的 _ws_enforce 僅預檢，移轉可能
+    發生在兩者之間 → 授權綁鎖內現值）。workspace_id 未標記 → 404（C1 fail-closed）；
+    dev anon 維持跳過（S1 行為）。"""
+    if iam_http._dev_anonymous():
+        return
+    wid = plan.get("workspace_id")
+    if wid is None:
+        raise ws.not_found()
+    ws.authorize(action, wid)
+
+
 @app.context_processor
 def _asset_helper():
     """/static 檔案加上修改時間當版本號，避免瀏覽器快取舊檔。"""
@@ -305,6 +429,7 @@ def api_config():
 
 
 @app.post("/api/providers")
+@ws.requires("system:admin")
 def api_providers_add():
     """新增自訂供應商（雲端/地端 OpenAI 相容端點）：驗連通→存 json＋.env。"""
     body = request.get_json(silent=True) or {}
@@ -318,6 +443,7 @@ def api_providers_add():
 
 
 @app.delete("/api/providers/<pid>")
+@ws.requires("system:admin")
 def api_providers_delete(pid: str):
     """刪除供應商（自訂→移除 entry；內建→記入 hidden 清單，啟動時跳過）。"""
     from reach_video.config import delete_provider
@@ -330,11 +456,13 @@ def api_providers_delete(pid: str):
 
 
 @app.get("/api/routing")
+@ws.requires("system:admin")
 def api_routing_get():
     return jsonify(routing=load_routing())
 
 
 @app.put("/api/routing")
+@ws.requires("system:admin")
 def api_routing_put():
     body = request.get_json(silent=True) or {}
     try:
@@ -345,26 +473,30 @@ def api_routing_put():
 
 
 @app.put("/api/projects/<pid>/models")
+@ws.requires("project:write")
 def api_project_models(pid: str):
     """專案層級模型覆寫；provider/model 留空 = 沿用全域設定。"""
     body = request.get_json(silent=True) or {}
     step = str(body.get("step", ""))
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    models = plan.setdefault("models", {})
-    if not body.get("provider") and not body.get("model"):
-        models.pop(step, None)
-    elif valid_choice(step, str(body.get("provider")), str(body.get("model"))):
-        models[step] = {"provider": body["provider"], "model": body["model"]}
-    else:
-        return jsonify(error="模型類型與步驟不符或不可用"), 400
-    save_project(plan)
-    return jsonify(models=models)
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        models = plan.setdefault("models", {})
+        if not body.get("provider") and not body.get("model"):
+            models.pop(step, None)
+        elif valid_choice(step, str(body.get("provider")), str(body.get("model"))):
+            models[step] = {"provider": body["provider"], "model": body["model"]}
+        else:
+            return jsonify(error="模型類型與步驟不符或不可用"), 400
+        save_project(plan)
+        return jsonify(models=models)
 
 
 @app.put("/api/config/local")
+@ws.requires("system:admin")
 def api_config_local():
     """Provider 網址／金鑰：存本機 .env（雲端、地端皆可），即時生效。"""
     from reach_video.config import set_provider_config
@@ -388,6 +520,7 @@ def api_comfy_models():
 
 
 @app.post("/api/comfy/workflows")
+@ws.requires("system:admin")
 def api_comfy_import():
     """上傳 ComfyUI「Export (API)」JSON → workflows/comfyui/<id>.json。"""
     import importlib.util
@@ -405,7 +538,9 @@ def api_comfy_import():
         spec, log = mod.build_spec(graph, wid, kind, request.form.get("note", ""))
     except (ValueError, UnicodeDecodeError) as exc:
         return jsonify(error=str(exc)[:300]), 400
-    out = Path(__file__).parent / "workflows" / "comfyui" / f"{wid}.json"
+    from reach_video.config import WORKFLOWS_DIR  # 呼叫時取值（測試可指向暫存資料夾，設計 §7c②；編號33）
+
+    out = WORKFLOWS_DIR / "comfyui" / f"{wid}.json"
     out.parent.mkdir(parents=True, exist_ok=True)
     out.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
     return jsonify(ok=True, id=wid, log=log)
@@ -413,6 +548,7 @@ def api_comfy_import():
 
 # --------------------------------------------------------------------- voices
 @app.get("/api/voices")
+@ws.requires("voice:list")
 def api_voices():
     data = voices.catalog(refresh=request.args.get("refresh") == "1")
     # 公開端點不洩漏私人克隆音色：僅「已登入者」可見 cloned。fail-closed——DB 未設定或登入態無法驗證時一律剝除。
@@ -420,6 +556,11 @@ def api_voices():
     # PG 暫時不可用時二次查詢會拋例外使公開端點 500（Codex R2 複審 blocker B4）。
     if not getattr(g, "user", None):
         data = {**data, "cloned": []}
+    elif not iam_http._dev_anonymous():
+        # D29 §6.1：cloned 清單只見本人的克隆（builtin 公開不受限）
+        uid = g.user["id"]
+        data = {**data, "cloned": [v for v in data.get("cloned") or []
+                                   if not voices.is_clone(str(v.get("id") or "")) or voices.clone_owned_by(str(v.get("id") or ""), uid)]}
     resp = jsonify(**data, emotions=voices.EMOTIONS)
     # 快取隔離：登入者回應含 cloned，若上游代理/CDN 依 URL 快取 GET，匿名請求可能直接命中該回應而繞過剝除。
     # no-store 禁止共用快取；Vary: Cookie 讓快取層依身分分桶。
@@ -429,6 +570,7 @@ def api_voices():
 
 
 @app.post("/api/voices/clone")
+@ws.requires("voice:clone")
 def api_voice_clone():
     f = request.files.get("file")
     if not f:
@@ -438,13 +580,34 @@ def api_voice_clone():
         return jsonify(error="音檔超過 20MB"), 400
     try:
         res = voices.clone(data, f.filename or "voice.mp3", str(request.form.get("voice_id") or "").strip(),
-                           str(request.form.get("preview_text") or ""))
+                           str(request.form.get("preview_text") or ""),
+                           created_by=g.user["id"] if g.get("user") else None)  # D29
     except voices.VoiceError as exc:
         return jsonify(error=str(exc)), 400
     return jsonify(ok=True, **res)
 
 
+def _voice_guard(plan: dict) -> None:
+    """D29 §6.1：plan 綁定的克隆音色僅建立者本人可用——他人 → 404（不得借用）。
+
+    編號51 fail-closed：非 dev anon 而登入態無法驗證 → 404，不得放行。
+    克隆判定（編號50）由 voices.is_clone 涵蓋本地索引＋目錄 cloned。
+    """
+    if iam_http._dev_anonymous():
+        return
+    if not g.get("user"):
+        raise ws.not_found()
+    uid = g.user["id"]
+    for r in (plan.get("voices") or {}).get("roles") or []:
+        if not isinstance(r, dict):
+            continue
+        vid = str(r.get("voice_id") or "")
+        if vid and voices.is_clone(vid) and not voices.clone_owned_by(vid, uid):
+            raise ws.not_found()
+
+
 @app.get("/api/projects/<pid>/voices")
+@ws.requires("project:read")
 def api_project_voices(pid: str):
     try:
         plan = load_project(pid)
@@ -454,23 +617,28 @@ def api_project_voices(pid: str):
 
 
 @app.put("/api/projects/<pid>/voices")
+@ws.requires("project:write")
 def api_project_voices_put(pid: str):
     body = request.get_json(silent=True) or {}
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    roles = [r for r in (voices.clean_role(x) for x in (body.get("roles") or [])[:30] if isinstance(x, dict)) if r]
-    seen, uniq = set(), []
-    for r in roles:
-        if r["id"] not in seen:
-            seen.add(r["id"]); uniq.append(r)
-    plan["voices"] = {"roles": uniq}
-    save_project(plan)
-    return jsonify(roles=uniq)
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        roles = [r for r in (voices.clean_role(x) for x in (body.get("roles") or [])[:30] if isinstance(x, dict)) if r]
+        seen, uniq = set(), []
+        for r in roles:
+            if r["id"] not in seen:
+                seen.add(r["id"]); uniq.append(r)
+        _voice_guard({"voices": {"roles": uniq}})  # D29：他人克隆音色 → 404
+        plan["voices"] = {"roles": uniq}
+        save_project(plan)
+        return jsonify(roles=uniq)
 
 
 @app.post("/api/projects/<pid>/voices/preview")
+@ws.requires("project:write")
 def api_project_voice_preview(pid: str):
     body = request.get_json(silent=True) or {}
     try:
@@ -478,6 +646,7 @@ def api_project_voice_preview(pid: str):
     except (FileNotFoundError, ValueError):
         return jsonify(error="找不到專案"), 404
     role = voices.clean_role(body.get("role") or {}) or voices.clean_role({"id": "narrator"})
+    _voice_guard({"voices": {"roles": [role]}})  # D29：他人克隆 → 404（編號50/51：含遠端克隆判定）
     text = str(body.get("text") or "").strip()[:200] or f"你好，我是{role['name']}。這是我在這部片裡的聲音。"
     prov, model = resolve("tts", plan)
     try:
@@ -500,16 +669,18 @@ AUDIO_PLAN_PROMPT = """你是影片的聲音導演。依劇本與每段畫面，
 
 
 @app.post("/api/projects/<pid>/canvas/<nid>/audio-plan")
+@ws.requires("project:write")
 def api_audio_plan(pid: str, nid: str):
     """AI 依劇本＋場景：配角色音色、寫每段台詞／口白，寫回專案聲音表與合成節點。"""
     try:
         plan = load_project(pid)
     except (FileNotFoundError, ValueError):
         return jsonify(error="找不到專案"), 404
+    _voice_guard(plan)  # D29：專案綁他人的克隆音色 → 404
     canvas = plan.get("canvas") or {}
     node = next((n for n in canvas.get("nodes") or [] if n["id"] == nid and n["kind"] == "compose"), None)
     if not node:
-        return jsonify(error="找不到合成節點"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
     clips = _compose_clips(canvas, node)
     if not clips:
         return jsonify(error="請先把影片節點連到合成節點"), 400
@@ -537,37 +708,51 @@ def api_audio_plan(pid: str, nid: str):
     except ProviderError as exc:
         return jsonify(error=str(exc)[:300]), 502
     data = _wb_json(raw) or {}
-    valid_ids = {v["id"] for v in cat["builtin"] + cat["cloned"]}
-    roles = {r["id"]: r for r in current}
-    for x in data.get("roles") or []:
-        r = voices.clean_role(x if isinstance(x, dict) else {})
-        if not r:
-            continue
-        old = roles.get(r["id"])
-        if old and old.get("locked"):
-            continue
-        if r["voice_id"] not in valid_ids and cat["source"] == "api":
-            r["voice_id"] = (old or {}).get("voice_id") or voices.DEFAULT_ROLE["voice_id"]
-        roles[r["id"]] = r
-    if "narrator" not in roles:
-        roles["narrator"] = voices.roles({})[0]
-    plan["voices"] = {"roles": list(roles.values())}
-    by_node = {x.get("node_id"): x for x in data.get("clips") or [] if isinstance(x, dict)}
-    pc = node.setdefault("params", {}).setdefault("clips", [])
-    for c in clips:
-        x = by_node.get(c["node"]["id"]) or {}
-        ent = next((e for e in pc if e["id"] == c["node"]["id"]), None)
-        if ent is None:
-            ent = {"id": c["node"]["id"], "on": True, "cut_in": 0.0, "cut_out": 0.0}
-            pc.append(ent)
-        ent["lines"] = [{"role": ln.get("role") if ln.get("role") in roles else "narrator", "text": str(ln.get("text") or "")[:500]}
-                        for ln in (x.get("lines") or []) if isinstance(ln, dict) and ln.get("text")][:20]
-        ent["orig"] = x.get("orig") if x.get("orig") in ("keep", "duck", "mute") else ("duck" if ent["lines"] else "keep")
-    save_project(plan)
-    return jsonify(roles=plan["voices"]["roles"], node=node)
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        _voice_guard(plan)  # D29：專案綁他人的克隆音色 → 404
+        canvas = plan.get("canvas") or {}
+        node = next((n for n in canvas.get("nodes") or [] if n["id"] == nid and n["kind"] == "compose"), None)
+        if not node:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        clips = _compose_clips(canvas, node)
+        valid_ids = {v["id"] for v in cat["builtin"] + cat["cloned"]}
+        current = voices.roles(plan)
+        roles = {r["id"]: r for r in current}
+        for x in data.get("roles") or []:
+            r = voices.clean_role(x if isinstance(x, dict) else {})
+            if not r:
+                continue
+            old = roles.get(r["id"])
+            if old and old.get("locked"):
+                continue
+            if r["voice_id"] not in valid_ids and cat["source"] == "api":
+                r["voice_id"] = (old or {}).get("voice_id") or voices.DEFAULT_ROLE["voice_id"]
+            roles[r["id"]] = r
+        if "narrator" not in roles:
+            roles["narrator"] = voices.roles({})[0]
+        plan["voices"] = {"roles": list(roles.values())}
+        by_node = {x.get("node_id"): x for x in data.get("clips") or [] if isinstance(x, dict)}
+        pc = node.setdefault("params", {}).setdefault("clips", [])
+        for c in clips:
+            x = by_node.get(c["node"]["id"]) or {}
+            ent = next((e for e in pc if e["id"] == c["node"]["id"]), None)
+            if ent is None:
+                ent = {"id": c["node"]["id"], "on": True, "cut_in": 0.0, "cut_out": 0.0}
+                pc.append(ent)
+            ent["lines"] = [{"role": ln.get("role") if ln.get("role") in roles else "narrator", "text": str(ln.get("text") or "")[:500]}
+                            for ln in (x.get("lines") or []) if isinstance(ln, dict) and ln.get("text")][:20]
+            ent["orig"] = x.get("orig") if x.get("orig") in ("keep", "duck", "mute") else ("duck" if ent["lines"] else "keep")
+        save_project(plan)
+        return jsonify(roles=plan["voices"]["roles"], node=node)
 
 
 @app.post("/api/config/test")
+@ws.requires("system:admin")
 def api_config_test():
     body = request.get_json(silent=True) or {}
     provider = body.get("provider")
@@ -576,13 +761,156 @@ def api_config_test():
     return jsonify(providers.probe(provider))
 
 
+def _visible_wids() -> set[str] | None:
+    """本人可見 workspace 集合（不透明字串，§2.1）；None = 不過濾（dev anon）。"""
+    if iam_http._dev_anonymous() or not g.get("user"):
+        return None
+    return set(ws._roles_of(g.user["id"]).keys())
+
+
+def _personal_wid() -> str | None:
+    if not g.get("user"):
+        return None
+    me = ws.personal_workspace(g.user["id"])
+    return me["id"] if me else None
+
+
+def _s2_audit(action: str, target: str, detail: dict | None = None) -> None:
+    """S2 稽核（project_delete/job_cancel 等，設計 §5 audit-first）。
+
+    復用 reach_video.iam.service.audit 於交易內寫入（state 沿用欄位預設 'done'，
+    直接記為已完成事件）；dev anon／無使用者 → 靜默略過（S1 行為）。DB 失敗時上拋，
+    由呼叫端 fail-closed 中止操作（F1：不再 except: pass 吞掉）。"""
+    if iam_http._dev_anonymous() or not g.get("user"):
+        return
+    from reach_video.iam import db as iam_db
+    from reach_video.iam import service as iam_service
+
+    with iam_db.tx() as cur:
+        iam_service.audit(cur, action, g.user["id"], target,
+                          request.remote_addr or "", detail or {})
+
+
 # --------------------------------------------------------------------- projects
 @app.get("/api/projects")
+@ws.requires("project:list")
 def api_projects():
-    return jsonify(projects=list_projects(), jobs=list_jobs())
+    wids = _visible_wids()
+    projects = list_projects()
+    if wids is not None:
+        # §3：先過濾可見性、後排序截斷；未標記（遷移前）專案在 DB 模式一律不可見（fail-closed）
+        projects = [p for p in projects if p.get("workspace_id") in wids]
+        jobs = list_jobs(predicate=lambda j: _project_ws_ok(j.get("project_id"), wids))
+    else:
+        jobs = list_jobs()
+    return jsonify(projects=projects, jobs=jobs)
+
+
+def _project_ws_ok(pid, wids: set) -> bool:
+    if not isinstance(pid, str):
+        return False
+    try:
+        return _project_ws(pid) in wids  # 唯讀載入（不觸發惰性遷移落盤，§3）
+    except ws.AuthzError:
+        return False
+
+
+@app.delete("/api/projects/<pid>")
+@ws.requires("project:delete")
+def api_project_delete(pid: str):
+    """§4 新契約：hard delete（不可復原）——鎖內刪專案檔、全部 job 檔、media 目錄。"""
+    from reach_video.store import JOBS
+
+    with project_lock(pid):
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("delete", plan)  # 編號20：鎖內重讀後重驗（§3.1）
+        # F1/§5 audit-first：刪除前先寫稽核；DB 失敗 → 上拋、整體中止，不動專案檔
+        _s2_audit("project_delete", pid, {"project_id": pid})
+        for jf in JOBS.glob("*.json"):
+            try:
+                if json.loads(jf.read_text(encoding="utf-8")).get("project_id") == pid:
+                    jf.unlink(missing_ok=True)
+            except (OSError, ValueError):
+                continue
+        shutil.rmtree(media_dir(pid), ignore_errors=True)
+        (PROJECTS / f"{pid}.json").unlink(missing_ok=True)
+    return jsonify(ok=True)
+
+
+@app.post("/api/projects/<pid>/jobs/<jid>/cancel")
+@ws.requires("project:write")
+def api_job_cancel(pid: str, jid: str):
+    """§4 新契約：僅發起者可取消（owner 亦不可取消他人 job）；未開始→cancelled、執行中→cancelling。"""
+    with project_lock(pid):
+        try:
+            job = load_job(jid)
+        except (FileNotFoundError, ValueError):
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        if job.get("project_id") != pid:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        try:
+            _ws_reverify("write", load_project(pid))  # 編號13：鎖內重讀專案並重驗（§3.1）
+        except (FileNotFoundError, ValueError):
+            raise ws.not_found()  # 專案已刪 → job 一併視為不存在（§10 T4）
+        if job.get("created_by") != (g.user["id"] if g.get("user") else None):
+            return jsonify(error="僅發起者可取消"), 403
+        state = job.get("state")
+        if state in ("succeeded", "error", "cancelled"):
+            return jsonify(error="job_finished"), 409
+        job["state"] = "cancelled" if state == "queued" else "cancelling"
+        from reach_video.store import _atomic_write, JOBS
+
+        # F1/§5 audit-first：寫回前先寫稽核；DB 失敗 → 上拋、整體中止、不寫回
+        _s2_audit("job_cancel", jid, {"project_id": pid})
+        _atomic_write(JOBS / f"{jid}.json", job)
+    return jsonify(job=job)
+
+
+def _job_terminal_guard(jid: str, known: dict | None = None) -> dict | None:
+    """§4 worker 終態協定（polling 側）：已 cancelled／cancelling 或 job 檔已隨專案刪除
+    → 不再推進（不向 Provider 輪詢、不回寫、不重建）；回傳應回覆的 job，None = 未終結。
+
+    編號17：load_job 失敗（hard delete）視為已終結——以最後已知狀態回覆，不重建；
+    cancelling→cancelled 的落盤改在 project_lock 內重讀後寫（§3.1）。"""
+    try:
+        fresh = load_job(jid)
+    except (FileNotFoundError, ValueError):
+        return known
+    if fresh.get("state") in ("cancelled", "cancelling"):
+        if fresh.get("state") == "cancelling":
+            try:
+                with project_lock(fresh.get("project_id")):
+                    latest = load_job(jid)
+                    if latest.get("state") == "cancelling":
+                        latest["state"] = "cancelled"
+                        save_job(latest)
+                        fresh = latest
+            except (FileNotFoundError, ValueError):
+                pass
+        return fresh
+    return None
+
+
+def _job_apply(jid: str, known: dict, updates: dict) -> dict:
+    """§4 終態守衛（polling 寫回，編號18）：鎖內重讀 job 檔；檔案已隨 hard delete 消失
+    或已進終態（取消）→ 丟棄 updates、不重建不覆寫，回傳最後已知狀態。"""
+    try:
+        with project_lock(known.get("project_id")):  # F3：終態判定與寫回一併放鎖內
+            fresh = load_job(jid)
+            if fresh.get("state") not in ("queued", "running"):
+                return fresh  # 已進終態 → 丟棄 updates、不覆寫
+            fresh.update(updates)
+            save_job(fresh)
+            return fresh
+    except (FileNotFoundError, ValueError):
+        return known
 
 
 @app.post("/api/projects")
+@ws.requires("project:create")
 def api_project_create():
     # 登入後原地重送的身分比對（D23，關閉 Codex S1.1 r7 finding 的跨分頁登入競態）：
     # 重送請求帶 X-Expected-User；與目前 session 使用者不符（含空值／非數字）→ 409、
@@ -611,11 +939,28 @@ def api_project_create():
         character=str(body.get("character", "")).strip(),
         location=str(body.get("location", "")).strip(),
     )
-    save_project(plan)
+    # S2 §2.2 初建 ownership：S2a 預設落建立者 personal；body 帶 workspace_id（team）時
+    # 需對該 workspace 有 write 角色（非成員 404／viewer 403）。
+    twid = body.get("workspace_id")
+    if _visible_wids() is not None:
+        if isinstance(twid, str) and re.fullmatch(r"w_[0-9a-f]{10}", twid):
+            # §2.2：body 指定 team workspace → 須對該 workspace 有 write（非成員 404／viewer 403）
+            ws.authorize("write", twid)
+            plan["workspace_id"] = twid
+        elif twid is not None:
+            # 編號28：嚴格格式（排除 bool／"5"／亂值），不靜默回退 personal
+            return jsonify(error="workspace_id 無效"), 400
+        else:
+            me = _personal_wid()
+            if me is None:
+                return jsonify(error="個人工作區尚未建立"), 409
+            plan["workspace_id"] = me
+    save_project(plan, create=True)  # §2.2 入口：首次建立
     return jsonify(plan=plan)
 
 
 @app.get("/api/projects/<pid>")
+@ws.requires("project:read")
 def api_project_get(pid: str):
     try:
         plan = load_project(pid)
@@ -625,32 +970,35 @@ def api_project_get(pid: str):
 
 
 @app.patch("/api/projects/<pid>/shots/<sid>")
+@ws.requires("project:write")
 def api_shot_update(pid: str, sid: str):
     body = request.get_json(silent=True) or {}
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
-    if not shot:
-        return jsonify(error="找不到鏡頭"), 404
-    if "positive_prompt" in body:
-        shot["positive_prompt"] = str(body["positive_prompt"]).strip()[:2000]
-    if "video_provider" in body:
-        allowed = {"volcano", "volcano-plan", "minimax", "local-wan", "local-ltx", "local-comfy"}
-        if body["video_provider"] not in allowed:
-            return jsonify(error="unsupported video_provider"), 400
-        shot["video_provider"] = body["video_provider"]
-    if "camera" in body and body["camera"] in pipeline.CAMERAS:
-        shot["camera"] = body["camera"]
-        shot["camera_zh"] = pipeline.CAMERAS[body["camera"]]["zh"]
-    if "duration_seconds" in body:
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
         try:
-            shot["duration_seconds"] = max(1.0, min(30.0, float(body["duration_seconds"])))
-        except (TypeError, ValueError):
-            pass
-    save_project(plan)
-    return jsonify(shot=shot)
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        shot = next((s for s in plan["shots"] if s["id"] == sid), None)
+        if not shot:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        if "positive_prompt" in body:
+            shot["positive_prompt"] = str(body["positive_prompt"]).strip()[:2000]
+        if "video_provider" in body:
+            allowed = {"volcano", "volcano-plan", "minimax", "local-wan", "local-ltx", "local-comfy"}
+            if body["video_provider"] not in allowed:
+                return jsonify(error="unsupported video_provider"), 400
+            shot["video_provider"] = body["video_provider"]
+        if "camera" in body and body["camera"] in pipeline.CAMERAS:
+            shot["camera"] = body["camera"]
+            shot["camera_zh"] = pipeline.CAMERAS[body["camera"]]["zh"]
+        if "duration_seconds" in body:
+            try:
+                shot["duration_seconds"] = max(1.0, min(30.0, float(body["duration_seconds"])))
+            except (TypeError, ValueError):
+                pass
+        save_project(plan)
+        return jsonify(shot=shot)
 
 
 def _save_generated_image(pid: str, data: bytes, url: str, prefix: str) -> str:
@@ -672,6 +1020,7 @@ def _image_bytes(provider: str, model: str, prompt: str) -> tuple[bytes, str]:
 
 
 @app.post("/api/projects/<pid>/characters")
+@ws.requires("project:write")
 def api_character_add(pid: str):
     """角色階段：產生角色設定圖（turnaround），使用者確認後才進劇本。"""
     body = request.get_json(silent=True) or {}
@@ -694,31 +1043,41 @@ def api_character_add(pid: str):
     except ProviderError as exc:
         return jsonify(error=str(exc)), 502
 
-    cid = f"C{len(plan.get('cast') or []) + 1}"
-    sheet = _save_generated_image(pid, data, url, f"sheet-{cid}")
-    entry = {"id": cid, "name": name, "description": desc, "sheet": sheet,
-             "status": "draft", "provider": provider, "model": model}
-    plan.setdefault("cast", []).append(entry)
-    plan["stage"] = "character"
-    save_project(plan)
-    return jsonify(character=entry, image_url=f"/media/{pid}/{sheet}")
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        cid = f"C{len(plan.get('cast') or []) + 1}"
+        sheet = _save_generated_image(pid, data, url, f"sheet-{cid}")
+        entry = {"id": cid, "name": name, "description": desc, "sheet": sheet,
+                 "status": "draft", "provider": provider, "model": model}
+        plan.setdefault("cast", []).append(entry)
+        plan["stage"] = "character"
+        save_project(plan)
+        return jsonify(character=entry, image_url=f"/media/{pid}/{sheet}")
 
 
 @app.post("/api/projects/<pid>/characters/<cid>/approve")
+@ws.requires("project:write")
 def api_character_approve(pid: str, cid: str):
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    for c in plan.get("cast") or []:
-        if c["id"] == cid:
-            c["status"] = "approved"
-            save_project(plan)
-            return jsonify(character=c)
-    return jsonify(error="找不到角色"), 404
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        for c in plan.get("cast") or []:
+            if c["id"] == cid:
+                c["status"] = "approved"
+                save_project(plan)
+                return jsonify(character=c)
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
 
 
 @app.post("/api/projects/<pid>/characters/<cid>/regenerate")
+@ws.requires("project:write")
 def api_character_regenerate(pid: str, cid: str):
     try:
         plan = load_project(pid)
@@ -726,7 +1085,7 @@ def api_character_regenerate(pid: str, cid: str):
         return jsonify(error="找不到專案"), 404
     target = next((c for c in plan.get("cast") or [] if c["id"] == cid), None)
     if not target:
-        return jsonify(error="找不到角色"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
     prompt = (
         "character design sheet, full body, front / three-quarter / side / back views on a neutral grey background, "
         f"consistent proportions, {target['description']}, {plan.get('style', '')}, clean lighting, no text"
@@ -736,14 +1095,24 @@ def api_character_regenerate(pid: str, cid: str):
                                  target.get("model", "doubao-seedream-5.5"), prompt)
     except ProviderError as exc:
         return jsonify(error=str(exc)), 502
-    sheet = _save_generated_image(pid, data, url, f"sheet-{cid}")
-    target["sheet"] = sheet
-    target["status"] = "draft"
-    save_project(plan)
-    return jsonify(character=target, image_url=f"/media/{pid}/{sheet}")
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        target = next((c for c in plan.get("cast") or [] if c["id"] == cid), None)
+        if not target:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        sheet = _save_generated_image(pid, data, url, f"sheet-{cid}")
+        target["sheet"] = sheet
+        target["status"] = "draft"
+        save_project(plan)
+        return jsonify(character=target, image_url=f"/media/{pid}/{sheet}")
 
 
 @app.post("/api/projects/<pid>/script/expand")
+@ws.requires("project:write")
 def api_script_expand(pid: str):
     """劇本階段：依已確認角色產生劇本節拍與分鏡（LLM），並重置既有影像。"""
     body = request.get_json(silent=True) or {}
@@ -776,34 +1145,41 @@ def api_script_expand(pid: str):
     shots_tpl = data.get("shots") or []
     if not isinstance(shots_tpl, list) or len(shots_tpl) < 2:
         return jsonify(error="LLM 回傳的分鏡格式不正確"), 502
-    per = round(float(plan.get("duration_seconds", 24)) / len(shots_tpl), 2)
-    shots = []
-    for i, item in enumerate(shots_tpl):
-        cam = item.get("camera") if item.get("camera") in pipeline.CAMERAS else "locked"
-        shots.append({
-            "id": f"S{i + 1:02d}",
-            "beat": str(item.get("beat", ""))[:20],
-            "start_seconds": round(i * per, 2),
-            "duration_seconds": per,
-            "framing": str(item.get("framing", ""))[:120],
-            "camera": cam,
-            "camera_zh": pipeline.CAMERAS[cam]["zh"],
-            "action": str(item.get("action", ""))[:400],
-            "lighting": str(item.get("lighting", ""))[:200],
-            "character_ids": item.get("character_ids") or [],
-            "positive_prompt": str(item.get("positive_prompt") or item.get("action") or "")[:2000],
-            "negative_prompt": "blurry, distorted hands, extra limbs, watermark, text overlay",
-            "image": None, "video": None, "video_job": None, "video_provider": resolve("video", plan)[0],
-            "status": "planned",
-        })
-    plan["shots"] = shots
-    plan["script"] = {"beats": data.get("beats") or [], "synopsis": idea}
-    plan["stage"] = "storyboard"
-    save_project(plan)
-    return jsonify(plan=plan, source=f"{provider}/{model}")
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        per = round(float(plan.get("duration_seconds", 24)) / len(shots_tpl), 2)
+        shots = []
+        for i, item in enumerate(shots_tpl):
+            cam = item.get("camera") if item.get("camera") in pipeline.CAMERAS else "locked"
+            shots.append({
+                "id": f"S{i + 1:02d}",
+                "beat": str(item.get("beat", ""))[:20],
+                "start_seconds": round(i * per, 2),
+                "duration_seconds": per,
+                "framing": str(item.get("framing", ""))[:120],
+                "camera": cam,
+                "camera_zh": pipeline.CAMERAS[cam]["zh"],
+                "action": str(item.get("action", ""))[:400],
+                "lighting": str(item.get("lighting", ""))[:200],
+                "character_ids": item.get("character_ids") or [],
+                "positive_prompt": str(item.get("positive_prompt") or item.get("action") or "")[:2000],
+                "negative_prompt": "blurry, distorted hands, extra limbs, watermark, text overlay",
+                "image": None, "video": None, "video_job": None, "video_provider": resolve("video", plan)[0],
+                "status": "planned",
+            })
+        plan["shots"] = shots
+        plan["script"] = {"beats": data.get("beats") or [], "synopsis": idea}
+        plan["stage"] = "storyboard"
+        save_project(plan)
+        return jsonify(plan=plan, source=f"{provider}/{model}")
 
 
 @app.post("/api/projects/<pid>/script")
+@ws.requires("project:write")
 def api_project_script(pid: str):
     """用 LLM 重寫分鏡（六鏡），失敗時原樣保留。"""
     body = request.get_json(silent=True) or {}
@@ -826,6 +1202,14 @@ def api_project_script(pid: str):
         data = json.loads(clean)
         if not isinstance(data, list) or len(data) < 3:
             raise ValueError("LLM 回的 JSON 不是鏡頭陣列")
+    except (ProviderError, ValueError, json.JSONDecodeError) as exc:
+        return jsonify(error=str(exc)[:300]), 502
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
         per = round(plan["duration_seconds"] / len(data), 2)
         shots = []
         for i, item in enumerate(data):
@@ -852,8 +1236,6 @@ def api_project_script(pid: str):
         plan["shots"] = shots
         save_project(plan)
         return jsonify(plan=plan, source=f"{provider}/{model}")
-    except (ProviderError, ValueError, json.JSONDecodeError) as exc:
-        return jsonify(error=str(exc)[:300]), 502
 
 
 # --------------------------------------------------------------------- media gen
@@ -869,6 +1251,7 @@ def _ext_from_bytes(data: bytes, url: str = "") -> str:
 
 
 @app.post("/api/projects/<pid>/shots/<sid>/image")
+@ws.requires("project:write")
 def api_shot_image(pid: str, sid: str):
     body = request.get_json(silent=True) or {}
     try:
@@ -878,7 +1261,7 @@ def api_shot_image(pid: str, sid: str):
     provider, model = resolve("keyframe", plan, body)
     shot = next((s for s in plan["shots"] if s["id"] == sid), None)
     if not shot:
-        return jsonify(error="找不到鏡頭"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
 
     prompt = pipeline.compile_prompt(shot, plan)
     size = {"16:9": "1280x720", "9:16": "720x1280", "1:1": "1024x1024", "4:3": "1024x768"}.get(
@@ -947,10 +1330,28 @@ def api_shot_image(pid: str, sid: str):
 
     name = f"{sid}-{uuid.uuid4().hex[:6]}{_ext_from_bytes(data, url)}"
     (media_dir(pid) / name).write_bytes(data)
-    shot["image"] = name
-    shot["status"] = "image_ready"
-    save_project(plan)
-    return jsonify(shot=shot, image_url=f"/media/{pid}/{name}", provider=provider, model=model)
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        shot = next((s for s in plan["shots"] if s["id"] == sid), None)
+        if not shot:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        shot["image"] = name
+        shot["status"] = "image_ready"
+        save_project(plan)
+        return jsonify(shot=shot, image_url=f"/media/{pid}/{name}", provider=provider, model=model)
+
+
+def _job_still_active(jid: str) -> bool:
+    """§4 worker 終態協定：job 檔仍在且狀態仍是 queued/running 才繼續（取消／隨專案
+    hard delete → False，編號16）。"""
+    try:
+        return load_job(jid).get("state") in ("queued", "running")
+    except (FileNotFoundError, ValueError):
+        return False
 
 
 def _local_wan_worker(job: dict, plan_id: str, sid: str, prompt: str, duration: int, ratio: str, provider: str, steps: int | None = None) -> None:
@@ -973,22 +1374,44 @@ def _local_wan_worker(job: dict, plan_id: str, sid: str, prompt: str, duration:
             prompt, provider=provider, duration=duration, ratio=ratio,
             resolution="720P" if provider == "local-wan" else "720p", steps=steps,
         )
+        # §4 worker 終態協定：download 前重讀 job 檔——已取消或隨專案 hard delete → 丟棄結果
+        if not _job_still_active(job["id"]):
+            return
         data = providers.download(result["url"], timeout=900)
-        name = f"{sid}-{uuid.uuid4().hex[:6]}.mp4"
-        (media_dir(plan_id) / name).write_bytes(data)
-        job.update(state="succeeded", video=name, video_url=f"/media/{plan_id}/{name}", meta=result.get("meta"))
-        plan = load_project(plan_id)
-        shot = next((s for s in plan["shots"] if s["id"] == sid), None)
-        if shot:
-            shot["video"] = name
-            shot["status"] = "video_ready"
-            save_project(plan)
-    except Exception as exc:  # noqa: BLE001 — 任何失敗都要落成 job.error
-        job.update(state="error", message=str(exc)[:300])
-    save_job(job)
+        if not _job_still_active(job["id"]):  # 編號16：download 後再重讀一次終態
+            return
+        with project_lock(plan_id):  # §3.1：寫回前鎖內重讀 job 與 project
+            try:
+                fresh = load_job(job["id"])
+                plan = load_project(plan_id)
+            except (FileNotFoundError, ValueError):
+                return  # hard delete → 不重建 job 檔、不建 media 目錄、不回寫
+            if fresh.get("state") not in ("queued", "running"):
+                return  # 已取消 → 丟棄結果：不覆蓋取消狀態、不寫 media
+            name = f"{sid}-{uuid.uuid4().hex[:6]}.mp4"
+            (media_dir(plan_id) / name).write_bytes(data)
+            fresh.update(state="succeeded", video=name, video_url=f"/media/{plan_id}/{name}", meta=result.get("meta"))
+            save_job(fresh)
+            shot = next((s for s in plan["shots"] if s["id"] == sid), None)
+            if shot:
+                shot["video"] = name
+                shot["status"] = "video_ready"
+                save_project(plan)
+    except Exception as exc:  # noqa: BLE001 — 任何失敗都要落成 job.error（但不重建已刪除的 job）
+        with project_lock(plan_id):  # F2：與成功路徑同守衛——鎖內重讀 job 與 project
+            try:
+                fresh = load_job(job["id"])
+                load_project(plan_id)
+            except (FileNotFoundError, ValueError):
+                return  # hard delete → 不重建 job 檔、不建 media 目錄、不回寫
+            if fresh.get("state") not in ("queued", "running"):
+                return  # 已取消／終態 → 不覆寫
+            fresh.update(state="error", message=str(exc)[:300])
+            save_job(fresh)
 
 
 @app.post("/api/projects/<pid>/shots/<sid>/video")
+@ws.requires("project:write")
 def api_shot_video(pid: str, sid: str):
     body = request.get_json(silent=True) or {}
     provider = body.get("provider")
@@ -998,7 +1421,7 @@ def api_shot_video(pid: str, sid: str):
         return jsonify(error="找不到專案"), 404
     shot = next((s for s in plan["shots"] if s["id"] == sid), None)
     if not shot:
-        return jsonify(error="找不到鏡頭"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
 
     route_provider, route_model = resolve("video", plan)
     provider = provider or shot.get("video_provider") or route_provider
@@ -1030,10 +1453,19 @@ def api_shot_video(pid: str, sid: str):
             "source_asset_version_ids": _shot_image_version_ids(shot),
             "note": "地端同步生成，5s 約 2–4 分鐘",
         }
-        save_job(job)
-        shot["video_job"] = job["id"]
-        shot["status"] = "video_queued"
-        save_project(plan)
+        with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_canvas_put）
+            try:
+                plan = load_project(pid)
+            except (FileNotFoundError, ValueError):
+                return jsonify(error="找不到專案"), 404
+            _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+            shot = next((s for s in plan["shots"] if s["id"] == sid), None)
+            if not shot:
+                raise ws.not_found()  # 編號32：統一 404 body（D34）
+            save_job(job)
+            shot["video_job"] = job["id"]
+            shot["status"] = "video_queued"
+            save_project(plan)
         threading.Thread(
             target=_local_wan_worker,
             args=(job, pid, sid, prompt, duration, plan.get("ratio", "16:9"), provider, steps),
@@ -1087,28 +1519,39 @@ def api_shot_video(pid: str, sid: str):
         "duration": duration,
         "source_asset_version_ids": _shot_image_version_ids(shot),
     }
-    save_job(job)
-    shot["video_job"] = job["id"]
-    shot["status"] = "video_queued"
-    save_project(plan)
-    return jsonify(job=job)
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        shot = next((s for s in plan["shots"] if s["id"] == sid), None)
+        if not shot:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        save_job(job)
+        shot["video_job"] = job["id"]
+        shot["status"] = "video_queued"
+        save_project(plan)
+        return jsonify(job=job)
 
 
 @app.get("/api/jobs/<jid>")
+@ws.requires("project:read")
 def api_job_status(jid: str):
     try:
         job = load_job(jid)
     except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到任務"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
+    guarded = _job_terminal_guard(jid, known=job)  # §4 終態守衛：已取消／檔案已刪 → 不再推進
+    if guarded is not None:
+        return jsonify(job=guarded)
     if job.get("provider") in ("local-wan", "local-ltx"):
         # 背景執行緒直接更新 job 檔；不需要向 Provider 輪詢
         return jsonify(job=job)
     try:
         state = providers.video_poll(job["provider"], job["task_id"], job.get("model"))
     except ProviderError as exc:
-        job["state"] = "error"
-        job["message"] = str(exc)[:300]
-        save_job(job)
+        job = _job_apply(jid, job, {"state": "error", "message": str(exc)[:300]})
         if job.get("node_id"):
             _canvas_job_finish(job)
         return jsonify(job=job)
@@ -1116,56 +1559,71 @@ def api_job_status(jid: str):
     if state["state"] == "succeeded":
         url = state.get("url")
         if not url:
-            job.update(state="error", message="模型回報成功但沒有 URL")
-            save_job(job)
+            job = _job_apply(jid, job, {"state": "error", "message": "模型回報成功但沒有 URL"})
             if job.get("node_id"):
                 _canvas_job_finish(job)
             return jsonify(job=job)
         try:
             data = providers.download(url, timeout=300)
         except ProviderError as exc:
-            job.update(state="error", message=str(exc)[:300])
-            save_job(job)
+            job = _job_apply(jid, job, {"state": "error", "message": str(exc)[:300]})
             if job.get("node_id"):
                 _canvas_job_finish(job)
             return jsonify(job=job)
-        vext = ".webm" if ".webm" in (url or "").lower() else ".mp4"
-        name = f"{job['shot_id']}-{uuid.uuid4().hex[:6]}{vext}"
-        (media_dir(job["project_id"]) / name).write_bytes(data)
-        job.update(state="succeeded", video=name, video_url=f"/media/{job['project_id']}/{name}")
-        try:
-            plan = load_project(job["project_id"])
-            shot = next((s for s in plan["shots"] if s["id"] == job["shot_id"]), None)
-            if shot:
-                shot["video"] = name
-                shot["status"] = "video_ready"
-                shot["video_meta"] = {
-                    "provider": job["provider"],
-                    "model": job.get("model"),
-                    "task_id": job.get("task_id"),
-                    "requested_seconds": job.get("duration"),
-                    "prompt": shot.get("positive_prompt"),
-                    "camera": shot.get("camera"),
-                    "camera_zh": shot.get("camera_zh"),
-                    "character_ids": shot.get("character_ids") or [],
-                    "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
-                    "file": name,
-                    "size_bytes": (media_dir(job["project_id"]) / name).stat().st_size,
-                }
-                save_project(plan)
-        except (FileNotFoundError, ValueError):
-            pass
+        guarded = _job_terminal_guard(jid, known=job)  # 下載期間被取消 → 丟棄、不寫 media（§4）
+        if guarded is not None:
+            return jsonify(job=guarded)
+        job = _job_finish_download(jid, job, url, data)
     else:
-        job["state"] = state["state"]
+        updates = {"state": state["state"]}
         if state.get("message"):
-            job["message"] = str(state["message"])[:300]
-    save_job(job)
+            updates["message"] = str(state["message"])[:300]
+        job = _job_apply(jid, job, updates)
     if job.get("node_id"):
         _canvas_job_finish(job)
     return jsonify(job=job)
 
 
+def _job_finish_download(jid: str, job: dict, url: str, data: bytes) -> dict:
+    """§4 終態協定（succeeded 寫回，編號18）：鎖內重讀 job 與 project；任一已隨 hard
+    delete 消失或 job 已進終態 → 丟棄結果（不重建 job 檔、不建 media 目錄、不回寫專案）。"""
+    pid = job["project_id"]
+    try:
+        with project_lock(pid):
+            fresh = load_job(jid)
+            plan = load_project(pid)
+    except (FileNotFoundError, ValueError):
+        return job
+    if fresh.get("state") not in ("queued", "running"):
+        return fresh
+    vext = ".webm" if ".webm" in (url or "").lower() else ".mp4"
+    name = f"{job['shot_id']}-{uuid.uuid4().hex[:6]}{vext}"
+    (media_dir(pid) / name).write_bytes(data)
+    fresh.update(state="succeeded", video=name, video_url=f"/media/{pid}/{name}")
+    save_job(fresh)
+    shot = next((s for s in plan["shots"] if s["id"] == job["shot_id"]), None)
+    if shot:
+        shot["video"] = name
+        shot["status"] = "video_ready"
+        shot["video_meta"] = {
+            "provider": job["provider"],
+            "model": job.get("model"),
+            "task_id": job.get("task_id"),
+            "requested_seconds": job.get("duration"),
+            "prompt": shot.get("positive_prompt"),
+            "camera": shot.get("camera"),
+            "camera_zh": shot.get("camera_zh"),
+            "character_ids": shot.get("character_ids") or [],
+            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
+            "file": name,
+            "size_bytes": (media_dir(pid) / name).stat().st_size,
+        }
+        save_project(plan)
+    return fresh
+
+
 @app.post("/api/projects/<pid>/tts")
+@ws.requires("project:write")
 def api_project_tts(pid: str):
     body = request.get_json(silent=True) or {}
     voice = body.get("voice", "male-qn-qingse")
@@ -1173,32 +1631,47 @@ def api_project_tts(pid: str):
         plan = load_project(pid)
     except (FileNotFoundError, ValueError):
         return jsonify(error="找不到專案"), 404
+    _voice_guard(plan)  # D29：專案綁他人的克隆音色 → 404
+    if isinstance(voice, str) and voices.is_clone(voice) and not (g.get("user") and voices.clone_owned_by(voice, g.user["id"])):
+        return jsonify(error="找不到專案"), 404  # D29：他人克隆 → 404（is_clone 已含目錄 cloned）
     provider, model = resolve("tts", plan, body)
     text = str(body.get("text") or plan.get("narration") or "").strip()
+    narration_fallback = False
     if not text:
         text = plan["idea"]
-        plan["narration"] = text
+        narration_fallback = True
     try:
         audio = providers.tts(provider, model, text[:2000], voice)
     except ProviderError as exc:
         return jsonify(error=str(exc)), 502
     name = f"narration-{uuid.uuid4().hex[:6]}.mp3"
     (media_dir(pid) / name).write_bytes(audio)
-    plan["narration_audio"] = name
-    save_project(plan)
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        if narration_fallback:
+            plan["narration"] = text
+        plan["narration_audio"] = name
+        save_project(plan)
     return jsonify(audio_url=f"/media/{pid}/{name}", bytes=len(audio))
 
 
 @app.post("/api/projects/<pid>/narration")
+@ws.requires("project:write")
 def api_project_narration(pid: str):
     body = request.get_json(silent=True) or {}
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    plan["narration"] = str(body.get("text", ""))[:2000]
-    save_project(plan)
-    return jsonify(ok=True, narration=plan["narration"])
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        plan["narration"] = str(body.get("text", ""))[:2000]
+        save_project(plan)
+        return jsonify(ok=True, narration=plan["narration"])
 
 
 # --------------------------------------------------------------------- media/docs
@@ -1206,29 +1679,33 @@ ALLOWED_UPLOAD_EXT = {".mp4", ".mov", ".webm", ".png", ".jpg", ".jpeg", ".webp",
 
 
 @app.post("/api/projects/<pid>/uploads")
+@ws.requires("project:write")
 def api_upload(pid: str):
     """上傳素材（影片/圖片/音訊）到專案的 media 目錄，回傳可直接播放的 URL。"""
-    try:
-        load_project(pid)  # 確認專案存在
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    files = request.files.getlist("files") or ([request.files["file"]] if "file" in request.files else [])
-    if not files:
-        return jsonify(error="沒有檔案"), 400
-    saved = []
-    dest_dir = media_dir(pid)
-    for f in files:
-        ext = Path(f.filename or "").suffix.lower()
-        if ext not in ALLOWED_UPLOAD_EXT:
-            return jsonify(error=f"不支援的格式：{ext or '(無副檔名)'}"), 400
-        name = f"upload-{uuid.uuid4().hex[:8]}{ext}"
-        f.save(dest_dir / name)
-        saved.append({"name": name, "url": f"/media/{pid}/{name}",
-                      "size": (dest_dir / name).stat().st_size})
-    return jsonify(uploads=saved)
+    with project_lock(pid):  # §3.1：寫入前鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)  # 確認專案存在
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        files = request.files.getlist("files") or ([request.files["file"]] if "file" in request.files else [])
+        if not files:
+            return jsonify(error="沒有檔案"), 400
+        saved = []
+        dest_dir = media_dir(pid)
+        for f in files:
+            ext = Path(f.filename or "").suffix.lower()
+            if ext not in ALLOWED_UPLOAD_EXT:
+                return jsonify(error=f"不支援的格式：{ext or '(無副檔名)'}"), 400
+            name = f"upload-{uuid.uuid4().hex[:8]}{ext}"
+            f.save(dest_dir / name)
+            saved.append({"name": name, "url": f"/media/{pid}/{name}",
+                          "size": (dest_dir / name).stat().st_size})
+        return jsonify(uploads=saved)
 
 
 @app.get("/api/projects/<pid>/uploads")
+@ws.requires("project:read")
 def api_uploads_list(pid: str):
     try:
         load_project(pid)
@@ -1246,10 +1723,14 @@ ASSET_TYPES = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "ima
 
 
 @app.get("/api/assets")
+@ws.requires("project:list")
 def api_assets():
     """素材庫：彙整所有專案 media 目錄下的圖片／影片／音訊（新到舊）。"""
+    wids = _visible_wids()  # §3：列表先過本人 workspace 集合過濾（fail-closed）
     items = []
     for proj in list_projects():
+        if wids is not None and proj.get("workspace_id") not in wids:
+            continue
         d = media_dir(proj["id"])
         for f in d.iterdir():
             kind = ASSET_TYPES.get(f.suffix.lower())
@@ -1511,6 +1992,7 @@ def _clean_canvas(raw: dict, old: dict) -> dict:
 
 
 @app.get("/api/projects/<pid>/canvas")
+@ws.requires("project:read")
 def api_canvas_get(pid: str):
     try:
         plan = load_project(pid)
@@ -1546,6 +2028,7 @@ def _canvas_text_context(plan: dict) -> str:
 
 
 @app.put("/api/projects/<pid>/canvas")
+@ws.requires("project:write")
 def api_canvas_put(pid: str):
     body = request.get_json(silent=True) or {}
     with project_lock(pid):
@@ -1553,6 +2036,7 @@ def api_canvas_put(pid: str):
             plan = load_project(pid)
         except (FileNotFoundError, ValueError):
             return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
         old = plan.get("canvas") or {}
         canvas = _clean_canvas(body, old)
         _track_diverged(old, canvas)
@@ -1758,6 +2242,7 @@ def _data_uri(path: Path) -> str:
 
 
 @app.post("/api/projects/<pid>/canvas/run")
+@ws.requires("project:write")
 def api_canvas_run(pid: str):
     """執行單一節點：文字／圖片／配音同步完成；影片建立任務後用 /api/jobs/<id> 輪詢。
 
@@ -1772,7 +2257,7 @@ def api_canvas_run(pid: str):
     canvas = plan.get("canvas") or {}
     node = next((n for n in canvas.get("nodes") or [] if n["id"] == nid), None)
     if not node:
-        return jsonify(error="找不到節點（請先儲存畫布）"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
 
     def commit(mutate):
         """F01：鎖內重讀並寫回節點。回傳 (plan, node)；節點消失回傳 (plan, None)。"""
@@ -1781,6 +2266,7 @@ def api_canvas_run(pid: str):
                 p = load_project(pid)
             except (FileNotFoundError, ValueError):
                 return None, None
+            _ws_reverify("write", p)  # 編號13：鎖內重讀後重驗（§3.1）
             n = next((n for n in (p.get("canvas") or {}).get("nodes") or [] if n["id"] == nid), None)
             if n is None:
                 return p, None
@@ -1950,6 +2436,7 @@ def _activate_version(shot: dict, kind: str, version: dict) -> None:
 
 
 @app.post("/api/projects/<pid>/canvas/<nid>/adopt")
+@ws.requires("project:write")
 def api_canvas_adopt(pid: str, nid: str):
     """把 Canvas 節點的生成成果採用為某分鏡的正式版本（image/video/audio）。
 
@@ -1966,11 +2453,12 @@ def api_canvas_adopt(pid: str, nid: str):
             plan = load_project(pid)
         except (FileNotFoundError, ValueError):
             return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
         if isinstance(rev, int) and not isinstance(rev, bool) and rev != int(plan.get("rev") or 0):
             return jsonify(error="專案已在其他分頁更新，請重新載入後再採用", conflict=True), 409
         node = next((n for n in (plan.get("canvas") or {}).get("nodes") or [] if n["id"] == nid), None)
         if not node:
-            return jsonify(error="找不到節點"), 404
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
         shot_id = str(body.get("shot_id") or node.get("shot_id") or "")
         shot = _find_shot(plan, shot_id)
         if not shot:
@@ -2025,6 +2513,7 @@ def api_canvas_adopt(pid: str, nid: str):
 
 
 @app.post("/api/projects/<pid>/canvas/<nid>/bind")
+@ws.requires("project:write")
 def api_canvas_bind(pid: str, nid: str):
     """把節點綁定到目標分鏡（未綁定節點「選擇目標分鏡」），null 解綁。只改節點 shot_id。"""
     body = request.get_json(silent=True) or {}
@@ -2036,9 +2525,10 @@ def api_canvas_bind(pid: str, nid: str):
             plan = load_project(pid)
         except (FileNotFoundError, ValueError):
             return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
         node = next((n for n in (plan.get("canvas") or {}).get("nodes") or [] if n["id"] == nid), None)
         if not node:
-            return jsonify(error="找不到節點"), 404
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
         if shot_id and not _find_shot(plan, shot_id):
             return jsonify(error="找不到目標分鏡"), 400
         node["shot_id"] = shot_id or None
@@ -2202,86 +2692,102 @@ def _canvas_brief(plan: dict) -> str:
 
 
 @app.get("/api/projects/<pid>/director")
+@ws.requires("project:read")
 def api_director_get(pid: str):
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    d = _director(plan)
-    convs = sorted((_director_summary(c) for c in d["conversations"].values()),
-                   key=lambda x: x["updated_at"], reverse=True)
-    active = d.get("active_conversation_id") or (convs[0]["id"] if convs else "")
-    return jsonify(conversations=convs, active_conversation_id=active,
-                   title=plan.get("title"), settings=d.get("settings") or {})
+    with project_lock(pid):  # §3.1：鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("read", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        d = _director(plan)
+        convs = sorted((_director_summary(c) for c in d["conversations"].values()),
+                       key=lambda x: x["updated_at"], reverse=True)
+        active = d.get("active_conversation_id") or (convs[0]["id"] if convs else "")
+        return jsonify(conversations=convs, active_conversation_id=active,
+                       title=plan.get("title"), settings=d.get("settings") or {})
 
 
 @app.post("/api/projects/<pid>/director")
+@ws.requires("project:write")
 def api_director_create(pid: str):
     body = request.get_json(silent=True) or {}
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    d = _director(plan)
-    conv = _director_new_conversation(plan, body.get("title") or "")
-    d["conversations"][conv["id"]] = conv
-    d["active_conversation_id"] = conv["id"]
-    save_project(plan)
-    return jsonify(conversation=conv)
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        d = _director(plan)
+        conv = _director_new_conversation(plan, body.get("title") or "")
+        d["conversations"][conv["id"]] = conv
+        d["active_conversation_id"] = conv["id"]
+        save_project(plan)
+        return jsonify(conversation=conv)
 
 
 @app.get("/api/projects/<pid>/director/<conv_id>")
+@ws.requires("project:read")
 def api_director_conv_get(pid: str, conv_id: str):
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    conv = _director(plan)["conversations"].get(conv_id)
-    if conv is None:
-        return jsonify(error="找不到對話"), 404
-    return jsonify(conversation=conv)
+    with project_lock(pid):  # §3.1：鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("read", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        conv = _director(plan)["conversations"].get(conv_id)
+        if conv is None:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        return jsonify(conversation=conv)
 
 
 @app.patch("/api/projects/<pid>/director/<conv_id>")
+@ws.requires("project:write")
 def api_director_conv_patch(pid: str, conv_id: str):
     """重新命名對話／綁定（或解除）作品 session／切換模式。"""
     body = request.get_json(silent=True) or {}
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    conv = _director(plan)["conversations"].get(conv_id)
-    if conv is None:
-        return jsonify(error="找不到對話"), 404
-    if "title" in body and str(body["title"]).strip():
-        conv["title"] = str(body["title"]).strip()[:60]
-    if "work_id" in body:
-        conv["work_id"] = str(body["work_id"])[:16]
-    if "mode" in body and body["mode"] in DIRECTOR_MODES:
-        conv["mode"] = body["mode"]
-    conv["updated_at"] = _director_now()
-    save_project(plan)
-    return jsonify(conversation=conv)
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        conv = _director(plan)["conversations"].get(conv_id)
+        if conv is None:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        if "title" in body and str(body["title"]).strip():
+            conv["title"] = str(body["title"]).strip()[:60]
+        if "work_id" in body:
+            conv["work_id"] = str(body["work_id"])[:16]
+        if "mode" in body and body["mode"] in DIRECTOR_MODES:
+            conv["mode"] = body["mode"]
+        conv["updated_at"] = _director_now()
+        save_project(plan)
+        return jsonify(conversation=conv)
 
 
 @app.delete("/api/projects/<pid>/director/<conv_id>")
+@ws.requires("project:write")
 def api_director_conv_delete(pid: str, conv_id: str):
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    d = _director(plan)
-    conv = d["conversations"].pop(conv_id, None)
-    if conv is None:
-        return jsonify(error="找不到對話"), 404
-    if d.get("active_conversation_id") == conv_id:
-        remaining = sorted(d["conversations"].values(), key=lambda c: c.get("updated_at", ""), reverse=True)
-        d["active_conversation_id"] = remaining[0]["id"] if remaining else ""
-    save_project(plan)
-    return jsonify(ok=True)
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        d = _director(plan)
+        conv = d["conversations"].pop(conv_id, None)
+        if conv is None:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        if d.get("active_conversation_id") == conv_id:
+            remaining = sorted(d["conversations"].values(), key=lambda c: c.get("updated_at", ""), reverse=True)
+            d["active_conversation_id"] = remaining[0]["id"] if remaining else ""
+        save_project(plan)
+        return jsonify(ok=True)
 
 
 @app.post("/api/projects/<pid>/director/<conv_id>/chat")
+@ws.requires("project:write")
 def api_director_chat(pid: str, conv_id: str):
     body = request.get_json(silent=True) or {}
     text = str(body.get("text", "")).strip()[:8000]
@@ -2297,7 +2803,7 @@ def api_director_chat(pid: str, conv_id: str):
     d = _director(plan)
     conv = d["conversations"].get(conv_id)
     if conv is None:
-        return jsonify(error="找不到對話"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
 
     provider, model = resolve("script", plan)
     if "|" in str(body.get("model", "")):
@@ -2329,23 +2835,34 @@ def api_director_chat(pid: str, conv_id: str):
     except ProviderError as exc:
         return jsonify(error=str(exc)[:300]), 502
 
-    draft = _director_parse(reply, _director_requested_shots(text), _director_requested_duration(text))
-    now = _director_now()
-    shown = text or f"（上傳：{att_name or '故事原文'}）"
-    if attachment:
-        shown += f"\n📎 {att_name or '附件'}（{len(attachment)} 字）"
-    conv["messages"].append({"role": "user", "content": user_content, "display": shown, "mode": mode, "at": now})
-    conv["messages"].append({"role": "assistant", "content": reply, "mode": mode, "at": now,
-                             "model": f"{provider}/{model}", "draft": draft})
-    conv["messages"] = conv["messages"][-40:]
-    conv["mode"] = mode
-    conv["updated_at"] = now
-    d["active_conversation_id"] = conv_id
-    save_project(plan)
-    return jsonify(reply=conv["messages"][-1], user=conv["messages"][-2], settings=settings, draft=draft)
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        d = _director(plan)
+        conv = d["conversations"].get(conv_id)
+        if conv is None:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        draft = _director_parse(reply, _director_requested_shots(text), _director_requested_duration(text))
+        now = _director_now()
+        shown = text or f"（上傳：{att_name or '故事原文'}）"
+        if attachment:
+            shown += f"\n📎 {att_name or '附件'}（{len(attachment)} 字）"
+        conv["messages"].append({"role": "user", "content": user_content, "display": shown, "mode": mode, "at": now})
+        conv["messages"].append({"role": "assistant", "content": reply, "mode": mode, "at": now,
+                                 "model": f"{provider}/{model}", "draft": draft})
+        conv["messages"] = conv["messages"][-40:]
+        conv["mode"] = mode
+        conv["updated_at"] = now
+        d["active_conversation_id"] = conv_id
+        save_project(plan)
+        return jsonify(reply=conv["messages"][-1], user=conv["messages"][-2], settings=settings, draft=draft)
 
 
 @app.post("/api/projects/<pid>/director/<conv_id>/to-workbench")
+@ws.requires("project:write")
 def api_director_to_workbench(pid: str, conv_id: str):
     """把導演對話的最後一份草稿（script/shots）經共享文件服務寫入 Workbench 作品 session（草稿）。
 
@@ -2353,47 +2870,49 @@ def api_director_to_workbench(pid: str, conv_id: str):
     - 內容更新沿用 api_wb_put 語意：已核准版本被內容編輯即退回 DRAFT。
     - 不建立第二份正式劇本／分鏡；正式送出 Canvas 一律走 api_wb_to_project。"""
     body = request.get_json(silent=True) or {}
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    d = _director(plan)
-    conv = d["conversations"].get(conv_id)
-    if conv is None:
-        return jsonify(error="找不到對話"), 404
-
-    script = body.get("script")
-    shots = body.get("shots")
-    if script is None and shots is None:
-        draft = _director_last_draft(conv)
-        script, shots = draft["script"], draft["shots"]
-    shots = _wb_clean_shots(shots) if shots else []
-    if not shots and not str(script or "").strip():
-        return jsonify(error="這份對話還沒有可用的劇本或分鏡草稿"), 400
-
-    wid = conv.get("work_id")
-    ss = _wb(plan)["sessions"].get(wid) if wid else None
-    if ss is None:
-        cfg = d.get("settings") or {}
-        title = body.get("title") or conv.get("title") or (shots[0].get("title") if shots else "") or "AI 導演草稿"
-        wid, ss = _wb_new_session(plan, {"title": title, "skill": cfg.get("skill", ""),
-                                          "models": cfg.get("models", {}), "gen_mode": cfg.get("gen_mode", "manual")})
-        _wb(plan)["sessions"][wid] = ss
-    if script is not None:
-        ss["script"] = str(script)[:60000]
-    if shots:
-        ss["shots"] = shots
-    doc = _wb_document(plan, ss, wid)
-    if doc.get("status") == "APPROVED":
-        doc["status"] = "DRAFT"
-    doc["updated_at"] = _director_now()
-    ss["updated"] = _director_now()
-    ss["rev"] = _wb_rev(ss) + 1
-    conv["work_id"] = wid
-    conv["updated_at"] = _director_now()
-    d["active_conversation_id"] = conv_id
-    save_project(plan)
-    return jsonify(ok=True, session_id=wid, session=ss | {"id": wid})
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        d = _director(plan)
+        conv = d["conversations"].get(conv_id)
+        if conv is None:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+
+        script = body.get("script")
+        shots = body.get("shots")
+        if script is None and shots is None:
+            draft = _director_last_draft(conv)
+            script, shots = draft["script"], draft["shots"]
+        shots = _wb_clean_shots(shots) if shots else []
+        if not shots and not str(script or "").strip():
+            return jsonify(error="這份對話還沒有可用的劇本或分鏡草稿"), 400
+
+        wid = conv.get("work_id")
+        ss = _wb(plan)["sessions"].get(wid) if wid else None
+        if ss is None:
+            cfg = d.get("settings") or {}
+            title = body.get("title") or conv.get("title") or (shots[0].get("title") if shots else "") or "AI 導演草稿"
+            wid, ss = _wb_new_session(plan, {"title": title, "skill": cfg.get("skill", ""),
+                                              "models": cfg.get("models", {}), "gen_mode": cfg.get("gen_mode", "manual")})
+            _wb(plan)["sessions"][wid] = ss
+        if script is not None:
+            ss["script"] = str(script)[:60000]
+        if shots:
+            ss["shots"] = shots
+        doc = _wb_document(plan, ss, wid)
+        if doc.get("status") == "APPROVED":
+            doc["status"] = "DRAFT"
+        doc["updated_at"] = _director_now()
+        ss["updated"] = _director_now()
+        ss["rev"] = _wb_rev(ss) + 1
+        conv["work_id"] = wid
+        conv["updated_at"] = _director_now()
+        d["active_conversation_id"] = conv_id
+        save_project(plan)
+        return jsonify(ok=True, session_id=wid, session=ss | {"id": wid})
 
 
 # --------------------------------------------------------------------- Skill 工作台（劇本＋分鏡）
@@ -2583,6 +3102,7 @@ def _wb_clean_shots(items, old=None) -> list[dict]:
 
 
 @app.get("/api/projects/<pid>/workbench")
+@ws.requires("project:read")
 def api_wb_list(pid: str):
     try:
         plan = load_project(pid)
@@ -2610,31 +3130,38 @@ def _wb_new_session(plan: dict, body: dict) -> tuple[str, dict]:
 
 
 @app.post("/api/projects/<pid>/workbench")
+@ws.requires("project:write")
 def api_wb_create(pid: str):
     body = request.get_json(silent=True) or {}
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    sid, ss = _wb_new_session(plan, body)
-    _wb(plan)["sessions"][sid] = ss
-    save_project(plan)
-    return jsonify(session=ss | {"id": sid})
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        sid, ss = _wb_new_session(plan, body)
+        _wb(plan)["sessions"][sid] = ss
+        save_project(plan)
+        return jsonify(session=ss | {"id": sid})
 
 
 @app.get("/api/projects/<pid>/workbench/<sid>")
+@ws.requires("project:read")
 def api_wb_get(pid: str, sid: str):
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
-    if ss is None:
-        return jsonify(error="找不到工作階段"), 404
-    return jsonify(session=ss | {"id": sid})
+    with project_lock(pid):  # §3.1：鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("read", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
+        if ss is None:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        return jsonify(session=ss | {"id": sid})
 
 
 @app.put("/api/projects/<pid>/workbench/<sid>")
+@ws.requires("project:write")
 def api_wb_put(pid: str, sid: str):
     """手動編輯劇本、分鏡、標題、模型與生成模式。"""
     body = request.get_json(silent=True) or {}
@@ -2643,9 +3170,10 @@ def api_wb_put(pid: str, sid: str):
             plan = load_project(pid)
         except (FileNotFoundError, ValueError):
             return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
         ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
         if ss is None:
-            return jsonify(error="找不到工作階段"), 404
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
         conflict = _wb_conflict(sid, ss, body)
         if conflict:
             return conflict
@@ -2683,6 +3211,7 @@ def api_wb_put(pid: str, sid: str):
 
 
 @app.post("/api/projects/<pid>/workbench/<sid>/shots/<int:index>/image")
+@ws.requires("project:write")
 def api_wb_shot_image(pid: str, sid: str, index: int):
     """工作台分鏡卡「產圖」：為某一鏡產生關鍵影格縮圖（沿用既有生圖核心，不改生成邏輯）。
 
@@ -2694,10 +3223,10 @@ def api_wb_shot_image(pid: str, sid: str, index: int):
         return jsonify(error="找不到專案"), 404
     ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
     if ss is None:
-        return jsonify(error="找不到工作階段"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
     shots = ss.get("shots") or []
     if not (0 <= index < len(shots)):
-        return jsonify(error="找不到鏡頭"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
     shot = shots[index]
     shot_id = shot.get("shot_id")
     prompt = (shot.get("prompt") or shot.get("desc") or "").strip()
@@ -2731,12 +3260,13 @@ def api_wb_shot_image(pid: str, sid: str, index: int):
             plan2 = load_project(pid)
         except (FileNotFoundError, ValueError):
             return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan2)  # 編號13：鎖內重讀後重驗（§3.1）
         ss2 = _wb(plan2)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
         if ss2 is None:
-            return jsonify(error="找不到工作階段"), 404
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
         shot2 = next((s for s in (ss2.get("shots") or []) if s.get("shot_id") == shot_id), None) if shot_id else None
         if shot2 is None:
-            return jsonify(error="找不到鏡頭（可能已刪除）"), 404
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
         version = _shot_version(shot2, "image", file=name, provider=provider, model=model,
                                 prompt=prompt, negative=negative,
                                 params={"ratio": ratio}, generation_id=gid)
@@ -2969,7 +3499,7 @@ def _to_project_preview(pid: str, sid: str, plan: dict, ss: dict, doc: dict, bod
         try:
             tplan = load_project(target_pid)
         except (FileNotFoundError, ValueError):
-            return {"error": "找不到目標專案"}, 404
+            return {"error": "找不到專案"}, 404
         target_title = tplan.get("title") or "—"
         cross = True
         ingested = _ingested(tplan, doc["document_id"], int(doc.get("revision") or 1), target_pid)
@@ -3007,16 +3537,27 @@ def _to_project_preview(pid: str, sid: str, plan: dict, ss: dict, doc: dict, bod
 
 
 @app.post("/api/projects/<pid>/workbench/<sid>/to-project/preview")
+@ws.requires("to-project")
 def api_wb_to_project_preview(pid: str, sid: str):
     """送入 Canvas 前的確認預覽（不 mutate、不呼叫付費 API；成本一律「費用未知」）。"""
     body = request.get_json(silent=True) or {}
+    if (body.get("mode") or "current") == "other":
+        tp = str(body.get("target_project_id") or "")
+        if tp and tp != pid:  # §4：目標 write 授權（read 語義亦不得洩漏目標標題）
+            try:
+                _safe(tp)  # 編號14：非法 pid → 404（不得因 store._safe ValueError 500）
+            except ValueError:
+                return jsonify(error="找不到專案"), 404
+            with project_lock(tp):
+                if _ws_target_auth(tp) is None:
+                    return jsonify(error="找不到專案"), 404
     try:
         plan = load_project(pid)
     except (FileNotFoundError, ValueError):
         return jsonify(error="找不到專案"), 404
     ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
     if ss is None:
-        return jsonify(error="找不到工作階段"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
     if not ss.get("shots"):
         return jsonify(error="還沒有分鏡表"), 400
     doc = _wb_document(plan, ss, sid)
@@ -3027,6 +3568,7 @@ def api_wb_to_project_preview(pid: str, sid: str):
 
 
 @app.post("/api/projects/<pid>/workbench/<sid>/to-project")
+@ws.requires("to-project")
 def api_wb_to_project(pid: str, sid: str):
     """mode=current：加到目前專案畫布；mode=other：複製到另一專案畫布（永不搬移來源）；
     mode=new：建立新專案（預設複製，明確 move=true 才搬移）。冪等：同一文件版本重送會略過。"""
@@ -3037,7 +3579,7 @@ def api_wb_to_project(pid: str, sid: str):
         return jsonify(error="找不到專案"), 404
     ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
     if ss is None:
-        return jsonify(error="找不到工作階段"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
     if not ss.get("shots"):
         return jsonify(error="還沒有分鏡表"), 400
     doc = _wb_document(plan, ss, sid)
@@ -3048,48 +3590,80 @@ def api_wb_to_project(pid: str, sid: str):
         if not target_pid or target_pid == pid:
             return jsonify(error="請選擇與目前專案不同的目標專案"), 400
         try:
-            tplan = load_project(target_pid)
-        except (FileNotFoundError, ValueError):
-            return jsonify(error="找不到目標專案"), 404
-        hit = _ingested(tplan, doc["document_id"], int(doc.get("revision") or 1), target_pid)
-        if hit:
-            if hit.get("content_hash") == _wb_content_hash(ss):
-                return jsonify(ok=True, pid=target_pid, shots=0, created=False, cross_project=True, already=True,
-                               message="此工作階段已送過此專案畫布（同一版本），已略過重複節點。")
-            n = _wb_sync_existing(tplan, hit, ss)
-            hit["content_hash"] = _wb_content_hash(ss)
+            _safe(target_pid)  # 編號14：非法 pid → 404（不得因 store._safe ValueError 500）
+        except ValueError:
+            return jsonify(error="找不到專案"), 404
+        with _locks_for(pid, target_pid):  # §3.1/§4：pid 字典序雙鎖，鎖內重讀並驗證
+            if _ws_target_auth(target_pid) is None:  # 編號14：目標驗證先於 load_project
+                return jsonify(error="找不到專案"), 404
+            try:
+                tplan = load_project(target_pid)  # 鎖內重讀（§4：不信任 hook 時的舊值）
+            except (FileNotFoundError, ValueError):
+                return jsonify(error="找不到專案"), 404
+            try:
+                plan = load_project(pid)  # 編號14：來源鎖內重讀（§4）
+            except (FileNotFoundError, ValueError):
+                return jsonify(error="找不到專案"), 404
+            _ws_reverify("read", plan)
+            ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
+            if ss is None:
+                raise ws.not_found()  # 編號32：統一 404 body（D34）
+            if not ss.get("shots"):
+                return jsonify(error="還沒有分鏡表"), 400
+            doc = _wb_document(plan, ss, sid)
+            hit = _ingested(tplan, doc["document_id"], int(doc.get("revision") or 1), target_pid)
+            if hit:
+                if hit.get("content_hash") == _wb_content_hash(ss):
+                    return jsonify(ok=True, pid=target_pid, shots=0, created=False, cross_project=True, already=True,
+                                   message="此工作階段已送過此專案畫布（同一版本），已略過重複節點。")
+                n = _wb_sync_existing(tplan, hit, ss)
+                hit["content_hash"] = _wb_content_hash(ss)
+                save_project(tplan)
+                return jsonify(ok=True, pid=target_pid, shots=n, created=False, cross_project=True, updated=True,
+                               message=f"分鏡已更新：同步了 {n} 鏡的提示詞到目標畫布既有節點。")
+            # 惰性升級落盤：舊 session 首次 mode=other 時剛補的 document 若只留在記憶體，下次重送會再生成
+            # 新的 document_id，導致 _ingested 永不命中而重複建立節點。這裡把來源 plan 存回，冪等才成立。
+            save_project(plan)
+            canvas = tplan.get("canvas") or _empty_canvas()
+            res = _wb_canvas_nodes(ss, canvas, target_pid)
+            tplan["canvas"] = canvas
+            _record_source(tplan, source_pid=pid, sid=sid, doc=doc, target_pid=target_pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
             save_project(tplan)
-            return jsonify(ok=True, pid=target_pid, shots=n, created=False, cross_project=True, updated=True,
-                           message=f"分鏡已更新：同步了 {n} 鏡的提示詞到目標畫布既有節點。")
-        # 惰性升級落盤：舊 session 首次 mode=other 時剛補的 document 若只留在記憶體，下次重送會再生成
-        # 新的 document_id，導致 _ingested 永不命中而重複建立節點。這裡把來源 plan 存回，冪等才成立。
-        save_project(plan)
-        canvas = tplan.get("canvas") or _empty_canvas()
-        res = _wb_canvas_nodes(ss, canvas, target_pid)
-        tplan["canvas"] = canvas
-        _record_source(tplan, source_pid=pid, sid=sid, doc=doc, target_pid=target_pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
-        save_project(tplan)
-        return jsonify(ok=True, pid=target_pid, shots=res["pairs"], created=False, cross_project=True,
-                       node_ids=res["node_ids"], compose_id=res["compose_id"])
+            return jsonify(ok=True, pid=target_pid, shots=res["pairs"], created=False, cross_project=True,
+                           node_ids=res["node_ids"], compose_id=res["compose_id"])
 
     if mode != "new":
-        hit = _ingested(plan, doc["document_id"], int(doc.get("revision") or 1), pid)
-        if hit:
-            if hit.get("content_hash") == _wb_content_hash(ss):
-                return jsonify(ok=True, pid=pid, shots=0, created=False, already=True,
-                               message="此工作階段已送過此畫布（同一版本），已略過重複節點。")
-            n = _wb_sync_existing(plan, hit, ss)
-            hit["content_hash"] = _wb_content_hash(ss)
+        # F3-a：mode=current 會 mutate 目前專案畫布——必須 project_lock→鎖內重讀→
+        # _ws_reverify("write")（hook 只預檢 read；viewer 不得寫回）→動作→save_project
+        with project_lock(pid):
+            try:
+                plan = load_project(pid)  # 鎖內重讀（§3.1：不信任 hook 時的舊值）
+            except (FileNotFoundError, ValueError):
+                return jsonify(error="找不到專案"), 404
+            _ws_reverify("write", plan)
+            ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
+            if ss is None:
+                raise ws.not_found()  # 編號32：統一 404 body（D34）
+            if not ss.get("shots"):
+                return jsonify(error="還沒有分鏡表"), 400
+            doc = _wb_document(plan, ss, sid)
+            hit = _ingested(plan, doc["document_id"], int(doc.get("revision") or 1), pid)
+            if hit:
+                if hit.get("content_hash") == _wb_content_hash(ss):
+                    return jsonify(ok=True, pid=pid, shots=0, created=False, already=True,
+                                   message="此工作階段已送過此畫布（同一版本），已略過重複節點。")
+                n = _wb_sync_existing(plan, hit, ss)
+                hit["content_hash"] = _wb_content_hash(ss)
+                save_project(plan)
+                return jsonify(ok=True, pid=pid, shots=n, created=False, updated=True,
+                               message=f"分鏡已更新：同步了 {n} 鏡的提示詞到既有節點（不新增節點、保留已生成素材）。")
+            canvas = plan.get("canvas") or _empty_canvas()
+            res = _wb_canvas_nodes(ss, canvas, pid)
+            plan["canvas"] = canvas
+            _record_source(plan, source_pid=pid, sid=sid, doc=doc, target_pid=pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
             save_project(plan)
-            return jsonify(ok=True, pid=pid, shots=n, created=False, updated=True,
-                           message=f"分鏡已更新：同步了 {n} 鏡的提示詞到既有節點（不新增節點、保留已生成素材）。")
-        canvas = plan.get("canvas") or _empty_canvas()
-        res = _wb_canvas_nodes(ss, canvas, pid)
-        plan["canvas"] = canvas
-        _record_source(plan, source_pid=pid, sid=sid, doc=doc, target_pid=pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
-        save_project(plan)
-        return jsonify(ok=True, pid=pid, shots=res["pairs"], created=False,
-                       node_ids=res["node_ids"], compose_id=res["compose_id"])
+            return jsonify(ok=True, pid=pid, shots=res["pairs"], created=False,
+                           node_ids=res["node_ids"], compose_id=res["compose_id"])
 
     vm = (ss.get("models") or {}).get("video") or ""
     vprov = vm.split("|")[0] if "|" in vm else "minimax"
@@ -3119,7 +3693,19 @@ def api_wb_to_project(pid: str, sid: str):
                                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
     _wb(new)["sessions"][sid] = copy_ss
     _record_source(new, source_pid=pid, sid=sid, doc=doc, target_pid=new["id"], node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
-    save_project(new)
+    # §2.2 初建 ownership（編號19）：workspace_id 由伺服器端決定——取來源專案鎖內現值，
+    # 並驗證請求者對該 workspace 的 write（viewer 不得在該 workspace 建立專案）。
+    if not iam_http._dev_anonymous():  # S1 dev anon：不標記 workspace_id
+        try:
+            with project_lock(pid):
+                src = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", src)
+        new["workspace_id"] = src.get("workspace_id")
+        if new["workspace_id"] is None:
+            raise ws.not_found()  # C1：來源未標記 → fail-closed
+    save_project(new, create=True)  # mode=new：新專案首次建立
     if moved:
         _wb(plan)["sessions"].pop(sid, None)
         save_project(plan)
@@ -3128,17 +3714,21 @@ def api_wb_to_project(pid: str, sid: str):
 
 
 @app.delete("/api/projects/<pid>/workbench/<sid>")
+@ws.requires("project:write")
 def api_wb_delete(pid: str, sid: str):
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    _wb(plan)["sessions"].pop(sid, None)
-    save_project(plan)
-    return jsonify(ok=True)
+    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        _wb(plan)["sessions"].pop(sid, None)
+        save_project(plan)
+        return jsonify(ok=True)
 
 
 @app.post("/api/projects/<pid>/workbench/<sid>/chat")
+@ws.requires("project:write")
 def api_wb_chat(pid: str, sid: str):
     body = request.get_json(silent=True) or {}
     text = str(body.get("text", "")).strip()[:8000]
@@ -3150,7 +3740,7 @@ def api_wb_chat(pid: str, sid: str):
         return jsonify(error="找不到專案"), 404
     ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
     if ss is None:
-        return jsonify(error="找不到工作階段"), 404
+        raise ws.not_found()  # 編號32：統一 404 body（D34）
     conflict = _wb_conflict(sid, ss, body)
     if conflict:
         return conflict
@@ -3196,34 +3786,37 @@ def api_wb_chat(pid: str, sid: str):
             updated.append("shots")
     now = time.strftime("%Y-%m-%d %H:%M:%S")
     # 生成耗時可能達數分鐘，寫入前重新載入並再驗一次 rev，避免覆寫生成期間其他分頁的編輯
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
-    ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
-    if ss is None:
-        return jsonify(error="找不到工作階段"), 404
-    conflict = _wb_conflict(sid, ss, body)
-    if conflict:
-        return conflict
-    if parts.get("script"):
-        ss["script"] = parts["script"][:60000]
-    if parts.get("shots"):
-        data = _wb_json(parts["shots"])
-        shots = _wb_clean_shots((data or {}).get("shots") if isinstance(data, dict) else data)
-        if shots:
-            ss["shots"] = shots
-    ss["messages"].append({"role": "user", "content": text, "at": now})
-    ss["messages"].append({"role": "assistant", "content": reply, "text": parts["text"], "questions": questions,
-                           "updated": updated, "at": now, "model": f"{provider}/{model}"})
-    ss["messages"] = ss["messages"][-60:]
-    ss["updated"] = now
-    ss["rev"] = _wb_rev(ss) + 1
-    save_project(plan)
-    return jsonify(session=ss | {"id": sid})
+    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
+        try:
+            plan = load_project(pid)
+        except (FileNotFoundError, ValueError):
+            return jsonify(error="找不到專案"), 404
+        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
+        ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
+        if ss is None:
+            raise ws.not_found()  # 編號32：統一 404 body（D34）
+        conflict = _wb_conflict(sid, ss, body)
+        if conflict:
+            return conflict
+        if parts.get("script"):
+            ss["script"] = parts["script"][:60000]
+        if parts.get("shots"):
+            data = _wb_json(parts["shots"])
+            shots = _wb_clean_shots((data or {}).get("shots") if isinstance(data, dict) else data)
+            if shots:
+                ss["shots"] = shots
+        ss["messages"].append({"role": "user", "content": text, "at": now})
+        ss["messages"].append({"role": "assistant", "content": reply, "text": parts["text"], "questions": questions,
+                               "updated": updated, "at": now, "model": f"{provider}/{model}"})
+        ss["messages"] = ss["messages"][-60:]
+        ss["updated"] = now
+        ss["rev"] = _wb_rev(ss) + 1
+        save_project(plan)
+        return jsonify(session=ss | {"id": sid})
 
 
 @app.get("/api/projects/<pid>/report")
+@ws.requires("project:read")
 def api_project_report(pid: str):
     """每支影片／每個角色的製作說明（Markdown）。"""
     try:
@@ -3265,12 +3858,14 @@ def api_project_report(pid: str):
 
 
 @app.get("/media/<pid>/<name>")
+@ws.requires("project:read")
 def media_file(pid: str, name: str):
+    # D34（編號32）：非成員與「檔案不存在」的 404 body 須完全一致 → 統一走 ws.not_found
     if not re.fullmatch(r"[a-f0-9]{10}", pid) or "/" in name or ".." in name:
-        abort(404)
+        raise ws.not_found()
     directory = DATA / "media" / pid
-    if not directory.is_dir():
-        abort(404)
+    if not directory.is_dir() or not (directory / name).is_file():
+        raise ws.not_found()
     return send_from_directory(directory, name)
 
 
@@ -3293,6 +3888,38 @@ def api_doc(slug: str):
     return jsonify(slug=slug, markdown=path.read_text(encoding="utf-8"))
 
 
+# ------------------------------------------------------------------ S2 啟動檢查（D16a，設計 §7a）
+# 必須在全部路由註冊完成之後（模組尾端）：python app.py／waitress/WSGI import／
+# app.test_client() 三種載入都會執行此處 → 缺政策宣告的啟動即失敗。
+ws.EXACT_PUBLIC.update({
+    "/", "/docs", "/docs/", "/skills", "/skills/", "/api/skills", "/api/docs",
+    "/api/config", "/api/comfy/models", "/studio", "/assets", "/canvas", "/workbench",
+    "/director", "/plugins", "/plugin", "/libtv", "/api-page",
+    "/login", "/api/auth/login", "/api/auth/register", "/api/auth/redeem",
+})
+ws.PREFIX_PUBLIC = ws.PREFIX_PUBLIC + ("/download/", "/api/skills/", "/api/docs/", "/plugins/")
+
+# IAM bp 端點政策（請求時由 iam gate 執行登入/admin 檢查；此處為 D16a 宣告，§7c/§13）
+ws.POLICIES.update({
+    "iam.logout": "self", "iam.me": "self", "iam.change_password": "self",
+    "iam.sessions": "self", "iam.revoke": "self", "iam.reset_notice_ack": "self",
+    "iam.admin_users": "account:admin", "iam.admin_user_update": "account:admin",
+    "iam.admin_invite": "account:admin", "iam.admin_reset": "account:admin",
+    "iam.admin_audit": "account:admin",
+})
+
+
+@app.errorhandler(ws.AuthzError)
+def _ws_authz_error(exc: ws.AuthzError):
+    """I4：404 走既有統一錯誤語義；403 同格式（D34：僅保證狀態碼與 body 一致）。"""
+    if exc.status == 404:
+        return jsonify(error="找不到專案"), 404
+    return jsonify(error="權限不足"), 403
+
+
+ws.verify_route_declarations(app)
+
+
 if __name__ == "__main__":
     import os
     import waitress
diff --git a/codex-audits/s2a-code-r1-opencode-2026-11-30.md b/codex-audits/s2a-code-r1-opencode-2026-11-30.md
new file mode 100644
index 0000000..65436b0
--- /dev/null
+++ b/codex-audits/s2a-code-r1-opencode-2026-11-30.md
@@ -0,0 +1,150 @@
+# S2a 程式碼複審 r1（opencode 代替 codex，2026-11-30）
+
+- 審查者：opencode（codex 額度用罄，社長指示改用）
+- 結論：**不能放行**——Critical 21 項、High 17 項、Medium 3 項（含同因分組）
+- 修復：4 個 agent 按檔案分工完成（AppFix/IamFix/StoreFix/ScriptsFix）
+- 修後驗證：IAM 系 67 綠、全庫 discover 192 綠（skipped=2）、遷移全循環（TEXT schema）重驗通過
+- 原始輸出：/tmp/opencode_s2a_r1.log
+
+以下為獨立複審結果（已讀設計文件 §1–§13 再讀實作，並對關鍵項做真實 PostgreSQL + Flask test-client 復現；僅列問題與嚴重度，不修改程式碼）。每條格式：`檔案:行號`、問題、嚴重度、建議修法一句話。若某子項無 finding 標 `PASS`。
+
+---
+
+## Critical
+
+1. **app.py:93-98 / app.py:100-105 / app.py:132-138** — 未標記 `workspace_id` 的專案 `wid is None` 回退請求者 personal，`ws.authorize` 必過；違反 I4/D34/§1/§9 與列表 fail-closed；已實測非成員 `GET 200` 且 `POST narration 200` 落盤。修法：`wid/tws is None → raise ws.not_found()`, 不得回退 `me`.
+2. **app.py:1843-1844** `PUT /api/projects/<pid>/canvas` `project:read` 應 `project:write`. 已實測 viewer→200.
+3. **app.py:2518-2519** `POST /api/projects/<pid>/director` `project:read` 應 `project:write`. viewer→200.
+4. **app.py:2547-2548** `PATCH /api/projects/<pid>/director/<conv_id>` `project:read` 應 `project:write`. viewer→200.
+5. **app.py:2570-2571** `DELETE /api/projects/<pid>/director/<conv_id>` `project:read` 應 `project:write`. viewer→200.
+6. **app.py:2919-2920** `POST /api/projects/<pid>/workbench` `project:read` 應 `project:write`. viewer→200.
+7. **app.py:2946-2947** `PUT /api/projects/<pid>/workbench/<sid>` `project:read` 應 `project:write`. viewer→200.
+8. **app.py:3449-3450** `DELETE /api/projects/<pid>/workbench/<sid>` `project:read` 應 `project:write`. viewer→200.
+9. **app.py:1499-1500** `POST /api/projects/<pid>/uploads` `project:read` 應 `project:write`. viewer 鉴权通過.
+10. **app.py:1454-1455** `POST /api/projects/<pid>/tts` `voice:use` 應 `project:write`; `_ws_enforce`(app.py:80-99)不處理 `voice:use`, 非成員可合成+寫 media+save_project. 改 `project:write` 並 `ws.authorize`.
+11. **app.py:1482-1483** `POST /api/projects/<pid>/narration` `voice:use` 應 `project:write`. 已實測非成員 D→200 且 `narration` 落盤.
+12. **app.py:577-607 / app.py:639-640** `GET/PUT /api/projects/<pid>/voices`, `POST voices/preview`, `POST canvas/<nid>/audio-plan` `voice:use`; 無 workspace auth; 設計 §13 `project:read/write`. 非成員→200 已實測. 改 `project:read/write`.
+13. **app.py:65-105** `_ws_enforce` 鎖外授權、鎖內重讀不重驗（§3.1）. `_project_ws` 不持 `project_lock`, handler `with project_lock`/`_locks_for` 內重讀 `load_project`/`_ws_target_auth` 目標但**來源不重 `authorize`**; `api_project_delete` 同. 改：鎖→鎖內重讀 `workspace_id`→`authorize`→動作.
+14. **app.py:3365-3372** to-project `mode=other` `with _locks_for(pid,target_pid): tplan=load_project(target_pid); _ws_target_auth(...)`. `_locks_for`→`project_lock→_safe` `ValueError`; `load_project` `FileNotFoundError/ValueError` 未轉 `ws.not_found`; `_ws_target_auth` 排在 `load_project` 後. 已實測不存在→500、非法 pid→500. 改：`_safe` 捕捉、`tplan` try→`ws.not_found`, `_ws_target_auth` 先, 鎖內重驗來源.
+15. **reach_video/store.py:114-118** `save_project` 未實作 §3.1：不鎖、不鎖內重讀、不合併、不忽略 caller `workspace_id`、不保留現檔 `workspace_id`、不原子 recheck；`save_job`(store.py:174-176) 同. 改 `with project_lock`, 重讀, `workspace_id` 強制現檔(首次/`ownership` 例外), 原子寫.
+16. **app.py:1225-1266 `_local_wan_worker`** 終態協定不完整 + hard delete. `_ws_enforce` 後長任務無鎖；仅 `providers.download` 前查一次 `fresh`(1244-1252), `download`(1253) 後不重讀；`except (FileNotFoundError,ValueError): fresh=job`(1248-1249); `fresh` 檢查 `("cancelled","cancelling")` 非「不是 queued/running→丢弃」；最終 `save_job(job)`(1266) 寫原始 `job`; 外層 `except Exception: job.update(error); save_job(job)`(1264-1266); `media_dir(plan_id)` recreate + 寫(1255-1256); `load_project` `FileNotFoundError`→`save_job`(1257-1266). 已實測 hard delete→重建 job + 寫 media. 改：`with project_lock`, 鎖內重讀 job+project, 缺→return(不 `fresh=job`/不 `save_job`/不寫 media), `download` 後再重讀, 僅 `state∈{queued,running}` 寫回 + 原子.
+17. **app.py:819-831 `_job_terminal_guard`** `load_job` 失敗 `return None`（未守衛）; `cancelling→cancelled; save_job` 無鎖. 設計「已 cancelled／已隨專案刪除→不再推進」. 改 `load_job` 失敗→已守衛.
+18. **app.py:1377-1449 `api_job_status`** 多處 `save_job` 不重檢終態/hard delete: `ProviderError`(1393-1397), no-url(1401-1405), `download` 失敗(1408-1412), `else`(1442-1446), 末尾(1448); `_job_terminal_guard` 後 `media_dir(...)`mkdir+寫+`save_job`; `_canvas_job_finish`. 改每個 `save_job` 前 `with project_lock` 重讀終態 + project/job 存在; `media_dir`/`save_job` 前查存在.
+19. **app.py:3388-3442 `api_wb_to_project` `mode=="new"`** `new=pipeline.make_plan(...)`(無 `workspace_id`, `pipeline.make_plan` 不設); `save_project(new)`(3441) 無 `ws.authorize`, `workspace_id=None`. 設計 §2.2/§4. 改 `new["workspace_id"]=<server-resolved, ws.authorize>`.
+20. **app.py:774-794 `api_project_delete`** `_ws_enforce`(lock外) + `with project_lock` `load_project` + 刪 jobs/media/project 不**鎖內重 `authorize`**; `_s2_audit`. 設計 §3.1/§4. 改鎖內重讀+重 `authorize`.
+21. **scripts/migrate_workspace_ownership.py `do_rollback`(145-180)** `--rollback` 不完整 + return 0. `TRUNCATE users, audit_logs, schema_migrations RESTART IDENTITY CASCADE`(164) CASCADE 清空 `password_credentials/sessions/invitations/workspaces/workspace_members/workspace_invitations/system_settings`; `BACKUP_TABLES`(29-30) 不含 `password_credentials/sessions/invitations`; `_pg_run` psql 不恢復; sorted `*.sql`(165) 順序 `audit_logs/system_settings/workspace_members/workspace_invitations` before `users/workspaces` FK 違反; `_pg_run`(166-169) `returncode!=0` 仅 print; **先恢復再 `DROP TABLE IF EXISTS workspaces/workspace_members/workspace_invitations/system_settings`**(170-178); `BACKUP_TABLES` 含不存在 `audit_log`. 已實測 rc=0 但 `workspaces` 不存在 + `login` `UndefinedTable`. 設計 §9.4/§9.6. 改：備份+恢復所有被波及表、显式 `TRUNCATE`、正確順序/`session_replication_role`/`--disable-triggers`、失敗 return 1、不 `DROP` 已存在表、僅移除 003、七表回比对.
+
+## High
+
+22. **reach_video/workspace.py:64-71 `authorize`** `getattr(g,"user",{}).get("id")`. `gate` `g.user=None`. `getattr`→`None`. `.get`→**AttributeError 500**; 無 `if user_id is None→NotFound`. 設計 §3 `if user is None: raise NotFound`. `owns_workspace`(86-88) 同. 改 `(getattr(g,"user",None) or {}).get("id")` + `user_id is None→not_found`.
+23. **reach_video/workspace.py:94-124 `@requires`/`POLICIES`/`verify_route_declarations`** 登記 `fn.__name__`, 非 `(rule,method)→(action,resource_kind)`; `verify` 只查 `rule.endpoint not in POLICIES`, 非 per-method; `_ws_enforce` `policy is None: return`, `action.get(policy)`, 未知 policy 不拒; `@requires` no-op. 設計 §7a. 改 `@requires(action,resource_kind)`, `(rule,method)`, valid policy, `_ws_enforce` deny unknown.
+24. **reach_video/workspace.py:23-27 `ROLE_ACTIONS`** owner `{"read","write","delete"}` 缺 `"manage"`. 設計 §3/§4. 加 `manage`.
+25. **app.py:125-139 `_ws_target_auth`** `_project_ws`→`tws`; `tws is None→tws=me.id`; `ws.authorize("write",tws); return tws`. 目標未標記時授权/回**請求者**, 非目標. 改 `tws is None→ws.not_found`, `return tws`.
+26. **app.py:733-752 `_s2_audit`** `INSERT INTO audit_logs`, `except Exception: pass`. 設計 `audit_log('project_delete'...)`; §5 audit-first fail-closed. `service.audit` audit_logs. 改統一 `audit_log` + 不吞（至少 `project_delete` 失敗處理）.
+27. **reach_video/iam/migrations/003_workspaces.sql** vs 設計 §2.1. `workspaces.id BIGSERIAL` vs `TEXT 'w_<hex10>'`; `CREATE TABLE workspaces` vs `IF NOT EXISTS`; `name NOT NULL DEFAULT ''`; `workspace_members.created_at` vs `added_at`, 無 `added_by`; `workspace_invitations.id BIGSERIAL` vs `id TEXT`; `ALTER TABLE audit_logs` vs `CREATE TABLE audit_log(...)`. 代碼 int 型別擴散. 改按設計 schema + 型別.
+28. **app.py:863-875 `api_project_create`** `if isinstance(twid,int)... else me`. `isinstance(True,int)`; 字符串/`w_xxx`/`"5"` 靜默落 personal; `bool`→`workspace_id=true`. 設計 §2.2. 改嚴格 `w_<hex10>`, 不回退, `ws.authorize`, 排除 bool.
+29. **scripts/migrate_workspace_ownership.py** `--legacy-owner` 未實作. 設計 §9.2 必填 + 驗 owner/admin + 多候選停止 + 全部歸該 personal. 現 `--owner-map/--default-owner`, `legacy_owner(plan)`, 無法判定跳過. 已實測未补 `workspace_id`. 改 `--legacy-owner`.
+30. **scripts/migrate_workspace_ownership.py** jobs/voice_clones 不补. `JOBS` 未用; `tag_projects` 只 `PROJECTS`. 設計 §9.1/§9.3/§2.3. 改逐 job 补 `workspace_id`+`created_by`, voice_clones 补 `created_by`, dry-run 报数, rollback 覆回.
+31. **app.py:42-54 `save_job` shadow** 只 `setdefault("created_by",g.user["id"])`; 無 `workspace_id`. `_local_wan_worker/api_job_status/cancel` job 無 `workspace_id`. `_orig_save_job`. 設計 §2.3. `has_app_context`. 改补 `workspace_id`(project 現值), `created_by` 已驗證 id.
+32. **app.py:3640-3646 `_ws_authz_error` + handlers** 404 `{"error":"找不到项目"}`; 成員+資源不存在 → `找不到任务/鏡頭/對話/工作階段/目标项目/项目`; `api_job_cancel` pid 不符 `找不到任务`. 設計 D34/I4/§11 非成員==資源不存在 body 完全相同. 改统一 404 body + `ws.not_found`.
+33. **app.py:498-522 `api_comfy_import`** `out=Path(__file__).parent/"workflows"/"comfyui"`. `config.WORKFLOWS_DIR`(config.py:13)+`comfyui.WORKFLOW_DIR`(comfyui.py:23) 不用; 設計 §7c S2a `config.WORKFLOWS_DIR`. 改 `config.WORKFLOWS_DIR/"comfyui"`, import-time 不綁.
+34. **scripts/check_workspace_consistency.py:77-84** ③ `counts==0` 非 **owner**. 設計 ③「無任何 owner」. 改 `role='owner'`.
+35. **reach_video/iam/service.py `_create_user`/`bootstrap_owner`(108-163) `update_user`(178-207)** 不 `ensure_personal_workspace`. 設計 §2.1 註冊核准/登入. `login` backstop + `redeem` invite. 改核准/建立也 call.
+36. **app.py `_s2_audit`**(733-752) 靜默. 見 26.
+37. **reach_video/store.py `list_jobs`(188-195)** `sorted(...mtime reverse=True)[:30]` **前 30 截斷**; app `api_projects`(751-759) `_project_ws_ok` 過濾**之後**. 設計 §3「先過濾可見性、後排序與截斷——不得先取全系统前 N 等再过滤」. 改先 `_project_ws_ok`/`_visible` 過濾再 `[:30]`.
+38. **app.py `_ws_enforce`(74-78) + `_ws_target_auth`(129-131) `_dev_anonymous`** 無 DB dev 關閉所有 workspace 鉴权. 設計 S1 `_dev_anonymous`. production `APP_ENV=production`+`DATABASE_URL`. 確認. (非 bug 但需保證 production.)
+
+## Medium
+
+39. **reach_video/workspace.py:64 / app.py `_project_ws`,`_ws_target_auth`,`_visible_wids`,`_personal_wid`,`_ws_target_auth`** `workspace_id: int`. 設計 `TEXT 'w_<hex10>'`. 見 27. 改 `str`.
+40. **app.py:80-99 `_ws_enforce` `policy is None: return` + `action.get(policy)`.** 見 23.
+41. **reach_video/workspace.py `_project_ws`(app.py:108-122)** `DATA` + `[\w-]{1,80}` vs `store.PROJECTS`+`_safe [a-f0-9]{10}`; raw read 不 `_migrate`. `_ws_enforce` raw authz; `load_project` `_migrate_plan` 写. 設計 §3 raw + `_migrate` 授权後. 改复用 `store.PROJECTS`+`_safe`.
+42. **app.py `_ws_enforce` `_project_ws(job["project_id"])`.** `/api/projects/<pid>/jobs/<jid>/cancel`, `/api/jobs/<jid>`. `_ws_enforce` 用 job 的 project 授權, `pid` 二次 recheck handler. `_ws_target_auth`. 改一致.
+43. **`_locks_for`(app.py:142-149)** sorted set. to-project `_locks_for(pid,target_pid)`. `_ws_enforce` source outside. `_safe`. 見 13/14.
+44. **`_local_wan_worker` `created_by`.** worker 线程 `has_app_context` False. `save_job`. job retains. 但 `_local_wan_worker` `fresh`... 見 31. 
+45. **`reach_video/iam/service.py clear_reset_notice`(381-406)** M: `mine` read no `FOR UPDATE`, 最終 `UPDATE...WHERE reset_notice->>'id'=%s` CAS rowcount→409; 403(他人 id)+409(本人版本不符) ordering OK; **notice id = `str(invitations.id)`, 非 `audit_log` password_reset id**; `reset_notice` JSONB. `_body` `v if isinstance(v,str) else ""`. 設計 §6 `id 为该次 reset 唯一识别（audit_log password_reset 记录 id 或时间戳）`. 改 notice id 用 audit record id/timestamp. **`id` 非字符串→400** not `""`.
+46. **`reach_video/iam/http.py reset_notice_ack`(290-298) + `_body`(194-199)** `POST /api/auth/reset-notice-ack`, policy `"self"`. gate. `_body` strips non-string. `clear_reset_notice`. `IamError`. D35 本人 only. `_ws_enforce`. **PASS self 403/409**. 
+47. **`reach_video/iam/service.py _set_password`(327-334) `redeem`(409-429)** `_set_password` revokes sessions + reset tokens; **不 `reset_notice=NULL`.** `create_reset` D28. `_set_password` `keep_session_id`. `_set_password` reset redeem `keep=None`. `reset_notice` ack-only. 設計 ack-only. (確認.)
+48. **reach_video/iam/service.py `create_reset`(357-378)** `notice_id`. `reset_notice={id,by,at}`. `audit password_reset`. `DELETE sessions`. `_now`. 見 45. `by`. 
+49. **reach_video/voices.py `_clone_index`(75-81)/`_clone_index_add`(84-92)** `voice_clones.json` **list**; 設計 `{voice_id:{created_by,created_at}}`. checker list. `_clone_index_add` no lock. `tmp=path.with_suffix(".tmp")`. `os.replace`. 改 dict keyed `voice_id` + 鎖.
+50. **app.py `api_voices` + `_voice_guard` + `api_project_tts` + `api_project_voice_preview`** `voices.is_clone` local only; `voices.catalog` cloned from MiniMax `voice_cloning`+`voice_generation`. `not is_clone or owned`; `is_clone and not owned`. 本地未記 clone 不擋. D29. 改 cloned→`clone_owned_by`.
+51. **app.py `_voice_guard`** `_dev_anonymous`/not `g.user` return. D29. `g.user`. 
+52. **app.py `api_project_voices_put` `_voice_guard`...** `voice:use`. 見 12.
+53. **app.py:863-875 `_visible_wids() is not None`.** `_visible_wids` `_dev_anonymous`/not user→None. production. `_dev_anonymous`. 不設 `workspace_id`. 見 10. 
+54. **`scripts/migrate_workspace_ownership.py do_dry_run`** `reach_video.config` import `mkdir`; reads. `untagged`. `do_dry_run` no PG change. `_pg...`. 設計 dry-run 不變基线 + 不改. `reach_video.config` `for p...mkdir`. **`check_workspace_consistency`** read-only but `reach_video.config` `mkdir`. **`config.DATA...mkdir`** on import. 空 dir 建立. (§7b 只读.) `load_project` `_migrate_plan` writes... `check_workspace_consistency` doesn't `load_project`. `scripts/check_workspace_consistency`. But `config`. 
+55. **`scripts/migrate_workspace_ownership.py tag_projects`** atomic `tmp=path.with_suffix(".tmp")`, `os.replace`, no `project_lock`. `_atomic_write`. 
+56. **`scripts/check_workspace_consistency.py`** reads `audit_logs`. 見 26/27. `move_pending`. `detail`. `audit_log`. 
+
+---
+
+## 重點設計核對
+
+### 1) `tests/test_authz_matrix.py` vs §7c/§11
+- `test_team_roles_matrix`: D→404, C read✓ C写→403, B写→✓ B刪→403, A→✓, `test_hard_delete`, `test_to_project...`, job cancel 建立者. **但** C2/C3 實際策略錯，測試未覆蓋。`test_personal_isolation`, `test_not_found_body_matches_missing_resource`. `test_every_nonpublic_route_has_policy len==98`. 
+- **job cancel**: `test_team_roles_matrix` 發起者✓ / owner A 他人→403 / D→404. `api_job_cancel` `created_by`. 
+- **voice**: `/api/voices` + `_voice_guard`. **矩陣無 voice**. §7c. 
+- **self** `test_reset_notice_ack_self_and_version_cas` + IAM. 
+- **to-project**. **C8/C9**. 
+- **PASS 子項**: `test_reset_notice_ack_self_and_version_cas`, `test_personal_isolation`, `test_not_found_body_matches_missing_resource`(僅 `/api/projects/<pid>`), `test_s2_personal_ws`(concurrent), IAM reset tests.
+
+### 2) personal isolation / 404 D34
+- personal auto `ensure_personal_workspace`, no delete/no members (no such APIs); `uq_personal_per_user`. `_visible_wids` + `_ws_enforce`. **C1** untagged. **H11** body. 
+- `_ws_authz_error` `{"error":"找不到项目"}`. native 404 differ. **non-member==not-exist?** project-level PASS; nested not. 
+
+### 3) 建立者維度 job cancel / voice clone created_by D29
+- `api_job_cancel` `job["created_by"]==g.user["id"]`, owner not privileged, member+role... `_ws_enforce write`. `_ws_enforce` job→project. created_by set in `save_job` shadow (`setdefault`) **but no `workspace_id`**, no verify. 
+- `voices.clone created_by=g.user.id`; `clone_owned_by`. **_voice_guard** + tts/preview + `api_voices`. **D29 issues M8** + `is_clone`. 
+- `_ws_enforce`. 
+
+### 4) D28 reset_notice CAS + D35 self
+- `create_reset` + `clear_reset_notice` + `reset_notice_ack`. **a** `audit password_reset`(audit_logs), **b** `DELETE sessions`, **c** `reset_notice={id,by,at}` 未 ack 每次登入, render doesn't clear, `POST reset-notice-ack{id}`, `UPDATE...WHERE reset_notice->>'id'=%s`, 0→409 `notice_superseded`, `id` CAS, `notice_id`. **self** `user["id"]`, 他人 id→403. `_body`. 
+- **issues**: `notice_id` source (45), `audit_log` naming (26), `_body` (45). 
+- **PASS** CAS + D35 self in code + test.
+
+### 5) worker/polling 終態守衛 cancelled/cancelling
+- `api_job_cancel` `queued→cancelled, running→cancelling`, `_atomic_write`. 
+- `_job_terminal_guard`, `_local_wan_worker`, `api_job_status`. **C6/C7/16/17/18**. 
+- `_local_wan_worker`. `_job_terminal_guard`. 
+- `_ws_enforce`. 
+
+### 6) migration `--dry-run` 不變基线 / `--rollback` 完整
+- `do_dry_run`. `--dry-run`. 
+- **C10/21** rollback. `dry-run`. 
+- `_pg_cmd`. 
+
+### 7) `verify_route_declarations` 覆盖
+- app.py:3658. `init_app` before routes. `_ws_enforce`. `POLICIES`. **H2/23** + `_ws_enforce`. `_ws_enforce`... 
+- `EXACT_PUBLIC/PREFIX_PUBLIC/static`. `POLICIES.update(iam)`. 
+
+### 8) concurrency 鎖順序 / to-project 鎖內重讀
+- `project_lock` RLock. `_locks_for sorted`. `save_project`. **C4/13**, `_ws_target_auth` target under `_locks_for` + `project_lock`. to-project target recheck. **C8**, **C9**. source not. `_local_wan_worker`. `api_project_delete`. 
+- `ensure_personal_workspace` concurrency PASS. `clear_reset_notice` CAS. 
+
+---
+
+## `reach_video/iam/service.py` `_s2...` `clear_reset_notice` `_body`
+- `_body`. `_ws_enforce`. 
+
+## `reach_video/store.py` `_safe` `_atomic_write` `_migrate_plan`
+- `_safe [a-f0-9]{10}`; `_atomic_write tmp+os.replace`. `_migrate_plan` under `project_lock` re-read. `list_jobs[:30]`(37). `list_projects`. `save_job`. `load_job`. `JOBS`. 
+- **§3.1 `save_project` PASS? NO** (15). 
+
+## `reach_video/config.py` / `comfyui.py`
+- `DATA/PROJECTS/JOBS/MEDIA mkdir`, `REACH_DATA_DIR`, `WORKFLOWS_DIR`(H12). `load_env`, `set_provider_config`, `key_mask`. `comfyui.WORKFLOW_DIR`. 
+
+---
+
+### 無 finding 子項（PASS）
+- `tests/test_s2_personal_ws.py`: `ensure_personal_workspace` 首建 owner、concurrent→1、idempotent、login. **PASS.**
+- `clear_reset_notice` CAS + D35 self + `test_reset_notice_ack_self_and_version_cas`. **PASS** (除 `notice_id` source M).
+- `create_reset` D28 a/b/c. **PASS** (naming).
+- `_set_password` revoke sessions. **PASS.**
+- `api_job_cancel` created_by + `_ws_enforce`. **PASS** 核心，除鎖/`_ws_enforce`.
+- `_locks_for` sorted. **PASS** (與 `_safe`/source).
+- `ensure_personal_workspace` concurrency. **PASS.**
+- `config.WORKFLOWS_DIR` 已定义. (但 H12.)
+- `_ws_target_auth` target under lock. **PASS** (但 C1/H4/C8).
+- `_local_wan_worker` 本身無 `_ws_enforce` recheck (T6 documented) **但终態协议 C6**.
+
+### 最终判斷
+**S2a 核心授權基础（authorize, personal workspace, `_ws_enforce`, `save_project`, job/voice created_by, D28, worker 终態, verify, migration）存在多项 Critical/High 缺口，不能放行；矩陣測試通過不代表 §7c/§11/§13 真實強制，且遷移 `--rollback` 實際不可逆、`dry-run` 基线/`--legacy-owner`/jobs·voice 補欄不符 §9。** 上述問題僅列出，未改動任何程式碼。
diff --git a/codex-audits/s2a-code-r2-opencode-2026-11-30.md b/codex-audits/s2a-code-r2-opencode-2026-11-30.md
new file mode 100644
index 0000000..b017152
--- /dev/null
+++ b/codex-audits/s2a-code-r2-opencode-2026-11-30.md
@@ -0,0 +1,115 @@
+# S2a 程式碼複審 r2（opencode，2026-11-30）
+
+- 結論：核心全數 PASS（fail-closed 404、鎖序、save_project/save_job 鎖內合併、未知政策拒絕、404 body 統一、RESTORE_ORDER 拓撲）；不放行殘留 F1（audit-first）、F2（worker 錯誤路徑）High，F3（鎖內重驗覆蓋）、F4（save_project 重建）Medium，F5（rollback atomicity）、F6/F7 Low
+- 修復：AppFix2（F1/F2/F3）、StoreFix2（F4 ProjectMissingError+create 參數）、整合者（F5 ON_ERROR_STOP+失敗即中止+僅還原 pre-existing 表；3 個建立端點補 create=True；測試 fixture 補參數）
+- 修後驗證：全庫 discover 192 全綠（skipped=2）；rollback 全循環重驗（users/invitations 逐列一致、003 可重套）
+- 原始輸出：/tmp/opencode_s2a_r2.log
+
+## 1) 你明列的具名檢查
+
+### 鎖序（lock ordering）
+- `_locks_for(*pids)` `sorted(set(pids))`（app.py:152-159）；to-project `_locks_for(pid,target_pid)`（app.py:3478）；move 類操作 pid 字典序 ✓。
+- 鎖次序 `project_lock(pid)` → `job_lock(jid)`，全 repo 不反轉；`save_project`/`save_job` 重入 `RLock` 且 key 域分離（`pid` vs `job:<jid>`）（store.py:33-43,194-203）✓；`_clone_index` 獨立 `_CLONE_LOCK` ✓。
+- **`_job_apply`**（app.py:879-891）、`_job_finish_download`（app.py:1512-1524）、`_job_terminal_guard`（app.py:864-875）、`_local_wan_worker` 成功路徑（app.py:1325-1341）皆 `project→job` ✓。
+- **殘留**：`_local_wan_worker` **錯誤路徑** `save_job(fresh)` 不在 `project_lock`/`job_lock` 內（app.py:1342-1349）→ 見 finding F2；`api_job_cancel` `_atomic_write` 不取 `job_lock`（app.py:847-849，但持 `project_lock` 與 `_job_apply`/`_local_wan_worker` 互斥，次要）。
+
+### save_project / save_job 鎖內合併語義
+- `save_project`（store.py:114-138）：`project_lock` → 鎖內重讀 `current` → caller `workspace_id` **一律丟棄、以現檔為準**；例外「現檔不存在（首次建立）」＋`ownership=True`；`plan==current` 不寫、不推進 rev；`_atomic_write` tmp+`os.replace`；`rev+1`。round-1 C4/#15 **大致到位**。
+- `save_job`（store.py:210-233）：`job_lock` → 鎖內重讀 → 現狀態 `JOB_TERMINAL_STATES` → 丟棄；`cancelling` 僅允許寫 `cancelled`；`_atomic_write`。round-1 #15 **到位**，但見 F2/F4。
+- **殘留**：`save_project` `current is None`（檔案缺失**或 JSON 損毀**）→ 視同首次建立**重寫**（store.py:126-137），無「專案已被 hard-delete」封鎖；合併僅覆寫 `workspace_id`，非完整 field-merge → 見 F4。`JOB_TERMINAL_STATES={"cancelled","done","failed"}`（store.py:207）與 app 終態 `succeeded`/`error` 字面不符，但 app 層 `_job_apply`/`_job_finish_download`/`_local_wan_worker`/`_job_terminal_guard`/`api_job_cancel` 已以 `not in queued/running` 收斂，`save_job` 最後一道僅缺 `succeeded/error`（次要）。
+
+### 未知政策拒絕（D16a）
+- `@requires` 未知政策 → `RuntimeError`（workspace.py:134-151）；`verify_route_declarations(app)` 每 method 驗 `policy not in KNOWN_POLICIES` + `policy is None` → `RuntimeError`，啟動即敗，於 app.py 模組尾端呼叫（workspace.py:154-174；app.py:3784）；`POLICIES` 直填亦過 `KNOWN_POLICIES` ✓。
+- `_ws_enforce`（app.py:74-112）：`policy not in KNOWN_POLICIES → raise ws.forbidden()`；`POLICY_ACTIONS` 對映 `project:read→read/project:write→write/project:delete→delete/project:list→read`；`to-project` 來源 `read`；`policy is None → return` 僅對白名單公開路由，非公開缺宣告已被 `verify` 攔（app.py:82-92）✓。round-1 H7/#23/#40 **到位**。
+- §13 `POLICIES.update` IAM 宣告齊全（app.py:3767-3773）；`test_every_nonpublic_route_has_policy` 98 條 ✓。
+
+### 404 body 統一（D34/I4）
+- `ws.not_found()` → `_ws_authz_error`（app.py:3776-3781）**`{"error":"找不到專案"}` 404**；handler `jsonify(error="找不到專案"),404` 與之逐 byte 相同（含 `_ws_enforce` `_project_ws` `_ws_target_auth` `_ws_reverify` `_voice_guard` `api_job_cancel` `api_job_status` `_job_apply`/`_job_finish_download` hard-delete、`media_file`、nested shot/nid/conv_id/sid/target_pid `ws.not_found`）。403 `{"error":"權限不足"}` ✓。round-1 H11/#32 **到位**。
+- 非成員與資源不存在同 body；deny 路徑不落盤（`_project_ws` 唯讀、`_ws_enforce` 先於 handler）✓。**`_ws_authz_error` 404 與 `jsonify(找不到專案),404` 一致，無混用 `找不到任務/鏡頭/對話…`**。
+- **僅保證 status+body，不保證時序/IO**，與 §10 T1/D34 一致 ✓。
+
+### migration rollback 拓撲順序
+- `RESTORE_ORDER`（scripts/migrate_workspace_ownership.py:45-47）= `users → password_credentials → sessions → invitations → audit_logs → system_settings → workspaces → workspace_members → workspace_invitations → schema_migrations`，對齊 001/002/003 FK（users 先於所有引用它的表；`workspaces` 先於 `workspace_members`/`workspace_invitations`；無 FK 的 `schema_migrations` 最後）✓ round-1 C10/#21 **部分到位**。
+- **殘留**：restore-then-`DROP TABLE IF EXISTS`、`psql` 無 `ON_ERROR_STOP=1`、schema 逆操作先於 `failed` 檢查、`schema_migrations` 僅刪 003 → 見 **F5**。
+
+### 未標記 `workspace_id` → fail-closed 404（§9/§2.2/I4，運行期不猜）
+- `_ws_enforce`：`wid is None → ws.not_found()`（app.py:105-106,110-111）；project 缺檔/壞 JSON → `_project_ws` `ws.not_found()`（app.py:128-133）；`_ws_reverify`：`wid is None → ws.not_found()`（app.py:168-171）；`_ws_target_auth`：`tws is None → ws.not_found()`（app.py:145-149）；`_project_ws` 回 `plan.get("workspace_id")`（None→上層攔）✓。
+- **無 `wid→me`/`tws→me`/`workspace_id or _personal`/`setdefault` 回退**；唯一 `me` 落點 `api_project_create` `plan["workspace_id"]=me`（app.py:935-939）是「**首次建立**預設本人 personal + `ws.authorize("write",...)` + `me is None→409`」，非未標記救援。`mode=new` `new["workspace_id"]=src...; None→ws.not_found()`（app.py:3572-3575）✓。
+- **列表**：`api_projects` `p.get("workspace_id") in wids`（app.py:785-786）、`_project_ws_ok`（app.py:793-799）、`_visible_wids`（app.py:747-751）未標記→不可見 ✓；`?workspace_id=` 只收自己所屬（設計 §3，policy `project:list` + `wids`）✓。
+- `save_project` 對現檔強制 `workspace_id`、首次由伺服器授權、`ownership=True` 唯二入口；唯一設定入口 `api_project_create`(app.py:924-940) + `mode=new` + §5 `ownership=True`（**但 `ownership=True` 無呼叫點；無 `POST /move`**，S2a 範圍，不列 finding）✓。
+- `_migrate_plan` 不觸及 `workspace_id`；`_project_ws` **唯讀、不落盤**；惰性遷移落盤僅在授權後（§3）✓。
+- **殘留**：`_dev_anonymous()`（app.py:47-48；`not db.configured() AND APP_ENV=development`）時 `_ws_enforce`/`_ws_reverify`/`_ws_target_auth`/`_voice_guard` 跳過 + `_ws_target_auth return 0`（app.py:143-144）+ 未設 `workspace_id`。round-1 H9/#38 明列。`.env.example` `APP_ENV=production` + `DATABASE_URL`，**production `_dev_anonymous` 恆 false**，未標記→404 成立；詳見 F6（低）。**生產部署須保證 `APP_ENV=production` 且 `DATABASE_URL` 設定**（否則 `gate` 503，不放行匿名）。
+
+---
+
+## 2) 第 1 輪 finding 逐條核對（摘要）
+
+**Critical（C1–C10 / 編號1–21）**：C1/編號1 unmarked→404 ✓；編號2 `PUT canvas`→`project:write` app.py:1939 ✓；編號3 `POST director`→write app.py:2618 ✓；編號4 PATCH→write app.py:2647 ✓；編號5 DELETE→write app.py:2670 ✓；編號6 `POST workbench`→write app.py:3019 ✓；編號7 `PUT workbench/<sid>`→write app.py:3046 ✓；編號8 `DELETE workbench/<sid>`→write app.py:3585 ✓；編號9 `POST uploads`→write app.py:1592 ✓；編號10 `POST tts`→`project:write`+`ws.authorize`+`_voice_guard` app.py:1546-1557 ✓；編號11 `POST narration`→write app.py:1574-1575 ✓；編號12 voices GET/PUT/preview/audio-plan→`project:read`/`project:write` app.py:607-668 + `_voice_guard` ✓（不再 `voice:use`）；編號13 `_ws_reverify` app.py:162-171 + `_locks_for` + `_ws_target_auth` + `_ws_reverify("delete"...)` ✓ **但僅套部分 handler→F3**；編號14 `_safe` 捕捉 + `_ws_target_auth` 先於 `load_project` + `tplan`→`ws.not_found` + 鎖內雙驗 app.py:3429-3492 ✓（少數回 `jsonify(找不到專案),404` 與 `ws.not_found` body 相同；見 404 段）；編號15 `save_project`/`save_job` ✓→**F4**；編號16 `_local_wan_worker`→**F2**；編號17 `_job_terminal_guard` `load_job` 失敗→已守衛 app.py:860-863 ✓；編號18 `_job_apply`/`_job_finish_download` + `_canvas_job_finish` app.py:879-905,1508-1543,2300-2331 ✓→**F3 註**；編號19 `mode=new new["workspace_id"]=server + ws.authorize` app.py:3564-3576 ✓；編號20 `api_project_delete` 鎖內重讀+`_ws_reverify("delete")`+audit app.py:802-823 ✓→**F1 註**；編號21 `do_rollback`→**F5**。
+
+**High（H1–H12 / 編號22–38）**：編號22 `_current_user_id` `(getattr(g,"user",None) or {}).get("id")`+`user_id is None→not_found` workspace.py:68-87 ✓ `owns_workspace` ✓；編號23/40 `@requires`+`KNOWN_POLICIES`+`(rule,method) REQUIREMENTS`+`_ws_enforce` deny unknown workspace.py:112-174 + app.py:82-112 ✓；編號24 `ROLE_ACTIONS["owner"]={read,write,delete,manage}` workspace.py:24-28 ✓；編號25 `_ws_target_auth tws None→not_found`+`return tws` app.py:137-149 ✓（→**F6**）；編號26/36 `_s2_audit`→**F1**；編號27 migration 003 schema vs §2.1：`id TEXT 'w_<hex10>'`、`name NOT NULL`、`added_by`+`added_at`、`workspace_invitations id TEXT`、`uq_personal_per_user`、`audit_logs`(+`state`) 既有映射（003 註明對應 `audit_log`→`audit_logs`）、`system_settings`、`users.reset_notice`、`workspaces.created_by→users`、CASCADE ✓（**`created_by ON DELETE CASCADE` 未在設計明文但符合意圖；設計命名 `audit_log` 實作 `audit_logs` 已註明映射**，不列 finding）；編號28 `workspace_id` 嚴格 `w_[0-9a-f]{10}`、排除 bool、非法→400 不回退 personal app.py:924-939 ✓；編號29 `--legacy-owner` 必填+驗 owner/admin+多候選列出+全歸 personal scripts…:118-151,329-343 ✓（**「多候選而未以參數指定直接停止」設計文字 vs 實作列出候選但已要求必填 `--legacy-owner`**，不列）；編號30 jobs 逐檔補 `workspace_id`+`created_by`、voice_clones 補 `created_by`、dry-run 計數、rollback 覆回 scripts…:176-235 + 311-316 ✓；編號31 `save_job` shadow 補 `workspace_id`(project 現值)+`created_by`(已驗證 id)+`has_app_context` app.py:46-62 ✓；編號32 統一 404 body ✓；編號33 `config.WORKFLOWS_DIR` + import-time 不綁 app.py:539-543 + `reach_video/config.py` `WORKFLOWS_DIR` ✓；編號34 `check_workspace_consistency` ③ `role='owner'` scripts…:95-101 ✓；編號35 `_create_user`+`bootstrap_owner`+`update_user`(active)+login backstop+`_create_user`(redeem) `ensure_personal_workspace` 交易式 service.py:78-134,218-219,259,451-453 ✓（pending `register` 不建，核准時建，§2.1）；編號37 `list_jobs` predicate 後截斷 + 排序後過濾 store.py:245-264 + app.py:787 + api_assets app.py:1637-1651 ✓；編號38 `_dev_anonymous` →**F6**。
+
+**Medium（M1–M9 / 編號39–56）**：編號39 workspace_id `str`（`TEXT`）+`_roles_of` 不假設型別 workspace.py:53-65 + app.py `_project_ws` `str` ✓；編號41 `_project_ws` `_safe`→**F7**；編號42 `_ws_enforce` jid→job.project_id + handler `pid` recheck→`not_found` app.py:95-104,827-851 ✓；編號43 `_locks_for` sorted + `_safe`→**F3**；編號44 `_local_wan_worker` `created_by` 保留 + app `save_job` shadow `has_app_context`→**F2/F3**；編號45 `clear_reset_notice` CAS + notice id=`audit_logs.password_reset.id`(string) + 非字串→400 + `FOR`…（`mine` 無 `FOR UPDATE` 但 CAS `WHERE reset_notice->>'id'`+`rowcount`）service.py:411-438 ✓；編號46 self D35 `_ws_enforce` `self`+gate+`g.user`+403/409+`_body`→**400** http.py:290-302 + service.py:419-438 ✓；編號47 `_set_password` revoke + reset token + **不清 `reset_notice`（ack-only）** service.py:344-358,451-460 ✓；編號48 `create_reset` audit+revoke+`reset_notice`+notice id service.py:380-408 ✓；編號49 `voice_clones.json` `{voice_id:{created_by,created_at}}`+dict keyed+lock+atomic+舊 list 相容 voices.py:80-110 ✓；編號50 cloned→`is_clone`(本地+目錄)+`clone_owned_by` fail-closed voices.py:113-130 + app `_voice_guard`+tts app.py:588-604,1555-1557 ✓；編號51 `_voice_guard` `g.user` fail-closed app.py:594-604 ✓；編號53 `_visible_wids` `_dev_anonymous`→None production→filter ✓；編號54 `migrate_workspace_ownership`/`check_workspace_consistency` 不 import `reach_video.config`（避 mkdir）✓；編號55 `tag_projects` atomic tmp+os.replace（**未取 `project_lock`**——設計停機窗口，不列）；編號56 checker reads `audit_logs` `state='pending'` `project_move` scripts…:74-90 ✓。
+
+---
+
+## 3) Findings（僅列問題與嚴重度）
+
+### F1 — `_s2_audit` 稽核吞掉所有異常、非 `service.audit`、非 audit-first；`project_delete` 先刪後記且失敗不阻斷　**High**
+- `app.py:761-775`：`try: ... INSERT INTO audit_logs ... except Exception: pass`（註記 `fail-closed 議題留複審`）。不復用 `reach_video.iam.service.audit`（service.py:60-70）。
+- `app.py:814-822`（`api_project_delete`）：先 `unlink` jobs/media/project **再** `_s2_audit("project_delete", pid)`，且 `_s2_audit` `except: pass` → 專案已不可逆刪除但 `audit_logs` 可缺 `project_delete`。`app.py:850`（`api_job_cancel`）同。
+- 違反 round-1 H5/H10/#26/#36 與設計 **§4**（`audit_log('project_delete', actor, pid)`）、**§5 audit-first fail-closed**（PG 失敗→整體中止，不動專案檔；`project_move` ①②③ 狀態機，`state` pending/done）。`_s2_audit` 記的 `job_cancel`/`project_delete` 無 `state` 機、不回傳 id、`detail` 無 `from/to/pid`。建議（不改碼，僅描述）：統一走 `service.audit(cur,...)`；至少 `project_delete` 在**刪除前** `INSERT`（fail-closed），失敗不刪；不再 `pass`。
+
+### F2 — `_local_wan_worker` 錯誤路徑 `save_job` 不在鎖內、不驗存在，hard-delete 後可重建 job　**High**
+- `app.py:1342-1349`：`except Exception: try: fresh=load_job(...); except: return; if fresh.state in ("queued","running"): fresh.update(state="error",...); save_job(fresh)`。**不 `with project_lock(plan_id)`**、不重讀 `project`、不查 `PROJECTS/<pid>.json`、不持 `job_lock` 重驗。
+- 成功路徑 `app.py:1325-1341` 已修 `with project_lock + 鎖內重讀 + 缺→return + state∈{queued,running}`（round-1 C6/#16），**錯誤路徑未同步**。`save_job`（store.py:210-233）檔案不存在→`_atomic_write` **重建** job（docstring 明說 hard-delete 不重建由呼叫端重讀守衞，但此呼叫端未守衛）；`_atomic_write` `tmp.parent.mkdir`。
+- `api_project_delete`（app.py:802-823，`project_lock` + `unlink` jobs）與此錯誤路徑 `save_job`（僅 `job_lock`）**不互斥**。違反 round-1 C6/#16 與設計 **§4 worker 終態協定**（hard delete → 丟棄、**不重建目錄/job**、僅 `state∈{queued,running}` 寫回）。建議：錯誤路徑 `with project_lock` → 鎖內重讀 job+project → 任一缺→`return` → `state∈{queued,running}` → 原子寫，不 `mkdir` 不重建。
+
+### F3 — `_ws_reverify`（§3.1 鎖內重驗）只套用部分 `project:write` handler；其餘仍「`_ws_enforce` 鎖外 + `load_project` + `save_project`、無 `project_lock`」　**High（邊界；production 無 `/move` 時較緩）**
+- `_ws_reverify` app.py:162-171（`wid is None→not_found` + `ws.authorize`）。已套用：`api_project_delete`813、`api_job_cancel`838、`api_canvas_put`1947、`api_canvas_adopt`2364、`api_canvas_bind`2436、`api_canvas_run`2177、`_canvas_job_finish`…2364…、director/wb to-project 等 app.py:2436,2657,3055,3108,3111,3145,3148,3151,3489,3572…。
+- **未套用**（`_ws_enforce` 先 `_project_ws` 授權→handler `load_project`→mutate→`save_project`，**不持 `project_lock`、不重 `authorize`**）：`api_project_models`477、`api_character_add`1004、`api_character_approve`1038、`api_character_regenerate`1053、`api_script_expand`1079、`api_project_script`1140、`api_shot_update`956、`api_shot_image`1206、`api_shot_video`1354、`api_project_tts`1548、`api_project_narration`1576、`api_upload`1593、`api_project_voices_put`619、`api_audio_plan`669、`api_director_*`（create 2619/patch 2648/delete 2671/chat 2689/to-workbench 2754/get 2604…）、`api_wb_*`（create 3020/put 3047/shot-image 3097/chat 3598/delete 3586…）、`api_project_create`（新建，無需重驗）、`_job_apply`（app.py:879-891，持 `project_lock` 重讀 job 但**不 `load_project`/不重 `authorize`**，設計已 `_ws_enforce`+硬刪互斥，次要）。
+- 違反 round-1 C4/#13 與設計 **§3.1「所有專案層操作 `project_lock` → 鎖內重讀 `workspace_id` → `authorize` → 動作」**。無 `POST /move` 時 `workspace_id` 不會併發改變（`save_project` 保留現檔），但**鎖外授權 + 鎖內不重讀**仍使「`_ws_enforce` 通過後、`save_project` 前被 hard-delete / 重建」等競態未被綁定（→F4）。建議對齊 `api_canvas_put` 模式統一套 `_ws_reverify`。
+
+### F4 — `save_project` `current is None` → 視同首次建立重寫，hard-delete 後可重建專案；合併僅覆寫 `workspace_id`　**Medium**
+- `reach_video/store.py:126-137`：`if path.is_file(): try... except: current=None`；`if current is not None and not ownership: plan["workspace_id"]=current...`；**`if current is not None and plan==current: return`**；`_atomic_write(path, plan)`。`current is None`（缺檔**或 JSON 損毀**）**不阻斷寫入**；`_atomic_write` `mkdir`。
+- §3.1 唯一「現檔不存在→寫入」例外是**首次建立**；其餘 `current` 缺失應拒。配合 F3，`_ws_reverify` 通過的 `plan` 在 `save_project` 前被刪→`current=None`→重建。合併**僅** `workspace_id`（§3.1 ownership 防覆寫）已滿足；「值未變不寫」`plan==current` 但 `rev`…`plan["rev"]=...+1` 在比較後 ✓。**`save_project` 不 `_migrate_plan(current)` 比較**，但 `load_project` 已先遷移落盤（次要）。
+
+### F5 — `do_rollback`：`RESTORE_ORDER` 拓撲正確，但 restore-then-`DROP TABLE`、無 `ON_ERROR_STOP`、schema 逆操作先於 `failed` 檢查　**Medium**
+- `scripts/migrate_workspace_ownership.py:298-319`：`TRUNCATE ... CASCADE`（296，僅 `BACKUP_TABLES` 存在者，已補 `password_credentials/sessions/invitations`、無 `audit_log`，round-1 #21 部分）→ 依 `RESTORE_ORDER` `psql -q -f -` → `with db.tx` schema 逆操作 → `if failed return 1`。
+- `_pg_run`（94-96）`subprocess.run` `psql` **無 `-v ON_ERROR_STOP=1`**；僅 `returncode !=0` `failed.append`，但 `psql` 對 script 內 SQL 錯誤預設 `ON_ERROR_STOP=off` **仍回 0** → restore 失敗可能未被記入 `failed`（`_pg_run returncode!=0 仅 print` 殘留）。restore `workspaces`/`workspace_members`/`workspace_invitations`/`system_settings` **之後** `DROP TABLE IF EXISTS`（310-315）→ 該 restore 無效。設計 §9.4②「**若表在 003 之前已存在，回存原始内容而非 DROP**」；round-1 #21「不 `DROP` 已存在表、僅移除 003」。
+- `ALTER TABLE users DROP COLUMN reset_notice`、`DROP TABLE…`、`ALTER TABLE audit_logs DROP COLUMN state`、`DELETE FROM schema_migrations WHERE name='003_workspaces.sql'`（309-316，**`users` reset_notice 已 restore 再 drop**，`state` 已 restore 再 drop）**即使 `failed` 非空仍執行**；非單一交易。schema 逆操作本身 §9.4③④⑤ `ALTER TABLE users DROP COLUMN IF EXISTS reset_notice` + 刪 003 + `\d users` 驗收正確。**`RESTORE_ORDER` 拓撲順序本身 PASS**；殘留為上述 atomicity/`ON_ERROR_STOP`/pre-existing-DROP。（user 註明 validated full cycle on test DB；獨立判斷仍列出。）
+
+### F6 — `_ws_target_auth` `_dev_anonymous` `return 0`；`_dev_anonymous` 全面繞過 workspace 授權　**Low**
+- `app.py:143-144`：`if iam_http._dev_anonymous(): return 0`，但型別 `-> str | None`（app.py:137）；呼叫端 `if _ws_target_auth(...) is None`（app.py:3434,3479）。`0` 非 `None`、非合法 `w_<hex10>`。**非「未標記→請求者」fallback**，round-1 H9/#38/#25 已補 `tws None→not_found`。**production `_dev_anonymous` 恆 false**（`reach_video/iam/http.py:47-48` + `APP_ENV=production`+`DATABASE_URL`，`.env.example`；無 DB→`gate` 503 app.py http.py:140-141）。仍列：dev-anon 下 `_ws_enforce`/`_ws_reverify`/`_ws_target_auth`/`_voice_guard` 跳過、`_ws_target_auth` 回 `0`、`mode=new` 不寫 `workspace_id`（app.py:3566-3576 `if not _dev_anonymous`）、`_visible_wids`→`None`（app.py:749-750），**production 設定不當可降為未標記 404 失效**。建議 `_ws_target_auth` `_dev_anonymous` 與 `_ws_reverify` 一致，或 `return` 不污染 `workspace_id`。
+
+### F7 — `_project_ws` 讀 `app.DATA/"projects"` 而非 `store.PROJECTS`，與 `save_project`/`api_project_delete` 對齊僅靠部署相等　**Low**
+- `app.py:115-134`：`_safe(pid)`（app.py `_safe` → `store._safe [a-f0-9]{10}`）+ `DATA / "projects" / f"{pid}.json"`；`save_project` 寫 `store.PROJECTS`（store.py:123-124）；`api_project_delete` `PROJECTS`（app.py `PROJECTS`, `_safe` via `project_lock`+`load_project`）。`app.DATA`=`config.DATA`，`app.PROJECTS`=`config.PROJECTS`，`store.PROJECTS`=`config.PROJECTS`；production `app.DATA/projects==store.PROJECTS` ✓。round-1 M11/#41「復用 `store.PROJECTS`+`_safe`」**部分**：用 `DATA/projects` 非 `store.PROJECTS`；`_safe` ✓、`_migrate` **不觸發** ✓。測試 patch `appmod.DATA`+`PROJECTS`+`store.*` 同步。生產無問題，列為一致性殘留。
+
+---
+
+## 4) 明列具名檢查結論
+
+- **鎖序**：**PASS**（`_locks_for` sorted、`project→job`、RLock、key 分離）；殘留 F2（錯誤路徑無鎖）、F3（部分 handler 無 `project_lock`）、`api_job_cancel` `_atomic_write` 不 `job_lock`（次要）。
+- **save_project/save_job 鎖內合併**：`save_project`/`save_job` 本身**PASS**；殘留 F4（`current=None` 重建）、F2、`JOB_TERMINAL_STATES` 字面（次要）。
+- **未知政策拒絕**：**PASS**。
+- **404 body 統一**：**PASS**（`ws.not_found`→`_ws_authz_error`↔`jsonify(找不到專案),404` 同 body；nested `ws.not_found`；`_ws_target_auth`；無 `jsonify(找不到任務…),404` 殘留）。
+- **migration rollback 拓撲順序**：`RESTORE_ORDER` **PASS**；殘留 F5。
+- **未標記 `workspace_id` → fail-closed 404（§9 migration 補標、運行期不猜）**：**PASS**（production；`_ws_enforce`/`_ws_reverify`/`_ws_target_auth`/`_project_ws` `None→not_found`；列表過濾；`_migrate_plan` 不碰 `workspace_id`；無 `wid→me`/`tws→me`/`workspace_id or _personal` 殘留；`save_project` 現檔強制）；**前提 `_dev_anonymous` production 不成立**（F6）。
+- **`_s2_audit`/audit-first**：**F1**（round-1 H5/#26/#36 未完整修復）。
+
+## 5) PASS（無 finding 子項）
+
+- Round-1 C1–C10 主授權/鎖/save_job/to-project/`_ws_target_auth`/`api_project_delete`/migration `--legacy-owner`…除 F1–F5 註明者，核對已修。
+- `@requires`+`verify_route_declarations`+`KNOWN_POLICIES`+`POLICY_ACTIONS`+§13；`ROLE_ACTIONS` owner `manage`；`_current_user_id`/`authorize` `user None→NotFound`；`_ws_reverify` `wid None→not_found`；`_dev_anonymous` production。
+- `api_job_cancel` created_by + `_ws_enforce` + 僅發起者 + `job_finished` 409 + `_ws_reverify("write")` + `ws.not_found` 404 + `_atomic_write`；`_job_terminal_guard` `load_job`失敗→已守衛 + cancelling→cancelled 鎖內；`_job_apply`/`_job_finish_download`/`_canvas_job_finish` 終態/硬刪守衛（F3 註）；`_local_wan_worker` **成功路徑**終態協定（F2 註）；`save_job` shadow `created_by`+`workspace_id`+`has_app_context`（F3 註）。
+- `_voice_guard` + `is_clone`+`clone_owned_by` fail-closed + `api_voices` 過濾+no-store + `voice_clones.json` dict keyed+lock+atomic（編號49/50/51）；voices GET/PUT/preview/audio-plan/tts/narration 政策。
+- D28 `create_reset`+`_set_password` revoke+ack-only + `clear_reset_notice` CAS+notice id+D35 self + `_body` + http `reset_notice_ack`（編號45–48）。
+- `ensure_personal_workspace` 交易式 get-or-create + `uq_personal_per_user` + `_create_user`/`bootstrap_owner`/`update_user`/`login` backstop/`redeem`（編號35）。
+- 003 schema vs §2.1（含 `audit_logs` 映射、`state`、`system_settings`、`reset_notice`、CASCADE、`uq_personal_per_user`）。
+- `check_workspace_consistency` ①–⑥ owner + pending `project_move` + 只讀不 import `reach_video.config` + `audit_logs`；`migrate_workspace_ownership` `BACKUP_TABLES`+`RESTORE_ORDER`+`atomic_write`+`_atomic`+`pg_dump` 七表+**不 import `reach_video.config`**（F5 註）；`--legacy-owner`+`owner_map`+jobs/voice（編號29/30/54/55）。
+- `config.WORKFLOWS_DIR` + `api_comfy_import` 呼叫時取值（編號33）；`_project_ws` `_safe`+唯讀（F7 註）。
+- `list_jobs` predicate→sort→truncate + `api_projects`/`api_assets` 過濾後截斷（編號37）。
+- `_locks_for` sorted；`api_wb_to_project` to-project `_ws_target_auth`+`_ws_reverify`+`_locks_for`+`_safe`+`mode=new` `workspace_id` server + `_ws_reverify("write")`（編號14/19/43）。
+- `_ws_enforce` `_dev_anonymous`/`_ws_reverify`/`_ws_target_auth`/`_voice_guard`/`_visible_wids`/`_s2_audit` dev-anon（F6 註）。
+- tests `test_authz_matrix` / `test_iam` / `test_s2_personal_ws`：192 green skipped=2。
+
+**整體**：production fail-closed 未標記→404、鎖序、`save_project`/`save_job` 鎖內 `workspace_id` 保留、未知政策拒絕、404 body 統一、migration `RESTORE_ORDER` 拓撲**均成立**；**不放行的殘留為 F1（audit-first 未落實）、F2（`_local_wan_worker` 錯誤路徑 hard-delete 重建 job）**，輔以 F3/F4（§3.1 鎖內重驗覆蓋不全 + `save_project` `current=None` 重建）、F5（rollback atomicity/`ON_ERROR_STOP`/pre-existing `DROP`）、F6/F7（dev-anon/`return 0`/`PROJECTS` 一致性，低）。**未改任何程式碼。**
diff --git a/reach_mcp.py b/reach_mcp.py
index 45f962c..92ea73c 100644
--- a/reach_mcp.py
+++ b/reach_mcp.py
@@ -60,7 +60,7 @@ def tool_create_project(args: dict) -> dict:
         character=str(args.get("character", "")).strip(),
         location=str(args.get("location", "")).strip(),
     )
-    save_project(plan)
+    save_project(plan, create=True)  # §2.2 入口：MCP 建新專案
     return {"project_id": plan.get("id"), "title": plan.get("title"), "shots": len(plan.get("shots", [])), "plan": plan}
 
 
diff --git a/reach_video/comfyui.py b/reach_video/comfyui.py
index 87eb616..6379e71 100644
--- a/reach_video/comfyui.py
+++ b/reach_video/comfyui.py
@@ -18,9 +18,9 @@ from urllib.parse import urlencode
 
 import requests
 
-from .config import ROOT, env
+from .config import ROOT, WORKFLOWS_DIR, env
 
-WORKFLOW_DIR = ROOT / "workflows" / "comfyui"
+WORKFLOW_DIR = WORKFLOWS_DIR / "comfyui"
 CLIENT_ID = f"reach-{uuid.uuid4().hex[:8]}"
 _FULL = re.compile(r"^\{\{(\w+)\}\}$")
 _ANY = re.compile(r"\{\{(\w+)\}\}")
diff --git a/reach_video/config.py b/reach_video/config.py
index 02a7ec2..c8d42e3 100644
--- a/reach_video/config.py
+++ b/reach_video/config.py
@@ -10,6 +10,7 @@ from pathlib import Path
 ROOT = Path(__file__).resolve().parents[1]
 ENV_PATH = ROOT / ".env"
 DATA = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()  # E2E 隔離 server 以 REACH_DATA_DIR 指定獨立 data 目錄
+WORKFLOWS_DIR = Path(os.environ.get("REACH_WORKFLOWS_DIR") or ROOT / "workflows").expanduser().resolve()  # S2：ComfyUI workflow 匯入目錄（測試隔離可指向暫存；設計 §7c）
 PROJECTS = DATA / "projects"
 JOBS = DATA / "jobs"
 MEDIA = DATA / "media"
diff --git a/reach_video/iam/http.py b/reach_video/iam/http.py
index 4dbaf57..b4e0c21 100644
--- a/reach_video/iam/http.py
+++ b/reach_video/iam/http.py
@@ -287,6 +287,21 @@ def redeem():
     return jsonify({"user": user})
 
 
+@bp.post("/api/auth/reset-notice-ack")
+def reset_notice_ack():
+    """D28 c／D35（self）：本人點擊「我知道了」後清除重設提示；版本 CAS，0 列 → 409。
+
+    notice id 為該次 reset 的 audit_logs password_reset 記錄 id（設計 §6）；
+    非字串欄位經 _body 正規化為空字串 → service 以 400 拒絕。
+    """
+    body = _body()
+    try:
+        service.clear_reset_notice(g.user, body.get("id", ""))
+    except service.IamError as exc:
+        return jsonify({"error": exc.message}), exc.status
+    return jsonify({"ok": True})
+
+
 # ---- 管理 API（admin 以上）
 def _need_admin():
     return None if _is_admin(g.user) else (jsonify({"error": "權限不足：需要管理員"}), 403)
diff --git a/reach_video/iam/migrations/003_workspaces.sql b/reach_video/iam/migrations/003_workspaces.sql
new file mode 100644
index 0000000..5b57019
--- /dev/null
+++ b/reach_video/iam/migrations/003_workspaces.sql
@@ -0,0 +1,63 @@
+-- S2：工作區擁有權（個人隔離＋團隊工作區）。
+-- 設計：docs/design/s2-workspace-ownership.md §2.1（v6，Codex r6-verify 放行）。
+--
+-- id 型別：workspace.id / workspace_invitations.id 皆為不透明 TEXT
+-- （'w_<hex10>' 等），由伺服器端（service.ensure_personal_workspace）產生；
+-- DEFAULT 僅作為直接 SQL 插入（測試／遷移腳本）時的後備產生器，
+-- 呼叫端不得對其格式做 int 或其他假設。
+
+CREATE TABLE IF NOT EXISTS workspaces (
+    id          TEXT PRIMARY KEY DEFAULT 'w_' || left(md5(random()::text || clock_timestamp()::text), 10),
+    type        TEXT NOT NULL CHECK (type IN ('personal', 'team')),
+    name        TEXT NOT NULL,
+    created_by  BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
+    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
+    archived_at TIMESTAMPTZ
+);
+
+-- personal：每使用者至多一個未封存個人工作區（partial unique index；
+-- get-or-create 以 ON CONFLICT (created_by) WHERE ... 索引推斷，設計 §2.1 r4 P1-1 修正）。
+CREATE UNIQUE INDEX IF NOT EXISTS uq_personal_per_user ON workspaces (created_by)
+    WHERE type = 'personal' AND archived_at IS NULL;
+CREATE INDEX IF NOT EXISTS workspaces_created_by_idx ON workspaces (created_by);
+
+CREATE TABLE IF NOT EXISTS workspace_members (
+    workspace_id TEXT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
+    user_id      BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
+    role         TEXT NOT NULL CHECK (role IN ('owner', 'editor', 'viewer')),
+    added_by     BIGINT REFERENCES users (id),
+    added_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
+    PRIMARY KEY (workspace_id, user_id)
+);
+CREATE INDEX IF NOT EXISTS workspace_members_user_idx ON workspace_members (user_id);
+
+CREATE TABLE IF NOT EXISTS workspace_invitations (
+    id           TEXT PRIMARY KEY DEFAULT left(md5(random()::text || clock_timestamp()::text), 16),
+    workspace_id TEXT NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
+    email        TEXT NOT NULL,
+    role         TEXT NOT NULL CHECK (role IN ('editor', 'viewer')),
+    token_hash   TEXT NOT NULL UNIQUE,
+    invited_by   BIGINT NOT NULL REFERENCES users (id),
+    expires_at   TIMESTAMPTZ NOT NULL,
+    accepted_at  TIMESTAMPTZ,
+    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
+);
+CREATE INDEX IF NOT EXISTS idx_inv_email ON workspace_invitations (email);
+
+-- 稽核狀態機（設計 §5 audit-first）：沿用 001 的 audit_logs（action/target/detail JSONB），
+-- 補 state 欄；既有列視為已完成。（已定案的實作映射：設計 §2.1 的 audit_log 對應本系統既有 audit_logs。）
+ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS state TEXT NOT NULL DEFAULT 'done'
+    CHECK (state IN ('pending', 'done', 'failed'));
+CREATE INDEX IF NOT EXISTS audit_logs_action_state_idx ON audit_logs (action, state);
+
+-- 系統層設定（D13 稽核唯讀開關 audit_readonly_enabled 等）。
+CREATE TABLE IF NOT EXISTS system_settings (
+    key        TEXT PRIMARY KEY,
+    value      JSONB NOT NULL DEFAULT '{}',
+    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
+    updated_by BIGINT REFERENCES users (id) ON DELETE SET NULL
+);
+
+-- D28 c：admin 重設密碼後的強制提示（登入回應帶出、ack 後清空；設計 §6）。
+-- reset_notice.id 取該次 reset 的 audit_logs password_reset 記錄 id（設計 §6）。
+ALTER TABLE users ADD COLUMN IF NOT EXISTS reset_notice JSONB;
diff --git a/reach_video/iam/service.py b/reach_video/iam/service.py
index 4ba0b11..8e242ca 100644
--- a/reach_video/iam/service.py
+++ b/reach_video/iam/service.py
@@ -57,19 +57,66 @@ def check_password_policy(password: str) -> None:
         raise IamError(f"密碼不可超過 {MAX_PASSWORD} 個字元")
 
 
-def audit(cur, action: str, actor_id: int | None = None, target: str = "", ip: str = "", detail: dict | None = None) -> None:
+def audit(cur, action: str, actor_id: int | None = None, target: str = "", ip: str = "", detail: dict | None = None) -> int:
+    """寫入稽核記錄（audit_logs，設計 §5 audit-first）並回傳記錄 id。
+
+    回傳的 id 供需要「事件唯一識別」的呼叫端使用（如 D28 的 reset_notice.id，
+    設計 §6：notice id 取該次 password_reset 稽核記錄的 id）。
+    """
     cur.execute(
-        "INSERT INTO audit_logs (actor_id, action, target, ip, detail) VALUES (%s, %s, %s, %s, %s)",
+        "INSERT INTO audit_logs (actor_id, action, target, ip, detail) VALUES (%s, %s, %s, %s, %s) RETURNING id",
         (actor_id, action, target, ip, json.dumps(detail or {}, ensure_ascii=False)),
     )
+    return cur.fetchone()["id"]
 
 
 def public_user(row: dict) -> dict:
     return {k: row[k] for k in ("id", "email", "display_name", "system_role", "status")}
 
 
+# ------------------------------------------------------------------ workspaces（S2）
+def ensure_personal_workspace(cur, user: dict) -> dict:
+    """交易式 get-or-create 個人工作區（設計 §2.1：冪等、併發安全）。
+
+    必須在呼叫方的交易/游標內執行：workspace.id 為不透明 TEXT 'w_<hex10>'，
+    由伺服器端以 secrets.token_hex(5) 產生（設計 §2.1；呼叫端不得假設其為整數）。
+    衝突以 partial unique index uq_personal_per_user 的「索引推斷」吸收
+    （ON CONFLICT (created_by) WHERE ...），併發下兩個首登只會有一個 INSERT 生效，
+    兩者取回同一列。
+    """
+    wid = "w_" + secrets.token_hex(5)  # 'w_' + 10 hex（設計 §2.1）
+    cur.execute(
+        "SELECT * FROM workspaces WHERE created_by = %s AND type = 'personal' "
+        "AND archived_at IS NULL ORDER BY id LIMIT 1",
+        (user["id"],),
+    )
+    ws = cur.fetchone()
+    if ws:
+        return ws
+    cur.execute(
+        "INSERT INTO workspaces (id, type, name, created_by) VALUES (%s, 'personal', %s, %s) "
+        "ON CONFLICT (created_by) WHERE type = 'personal' AND archived_at IS NULL DO NOTHING",
+        (wid, (user.get("display_name") or user.get("email") or "").strip()[:60], user["id"]),
+    )
+    cur.execute(
+        "SELECT * FROM workspaces WHERE created_by = %s AND type = 'personal' "
+        "AND archived_at IS NULL ORDER BY id LIMIT 1",
+        (user["id"],),
+    )
+    ws = cur.fetchone()
+    cur.execute(
+        "INSERT INTO workspace_members (workspace_id, user_id, role, added_by) VALUES (%s, %s, 'owner', %s) "
+        "ON CONFLICT (workspace_id, user_id) DO NOTHING",
+        (ws["id"], user["id"], user["id"]),
+    )
+    audit(cur, "personal_workspace_ensure", user["id"], ws["id"])
+    return ws
+
+
 # ------------------------------------------------------------------ users
 def _create_user(cur, email: str, password: str, role: str, display_name: str) -> dict:
+    """建立帳號（密碼需先通過檢核），並於**同一交易內**建立其個人工作區
+    （S2 設計 §2.1/§2.2：註冊核准／邀請兌換／bootstrap 即建立，不得只靠登入 backstop）。"""
     check_password_policy(password)
     cur.execute("SELECT 1 FROM users WHERE email = %s", (email,))
     if cur.fetchone():
@@ -83,6 +130,7 @@ def _create_user(cur, email: str, password: str, role: str, display_name: str) -
         raise IamError("此 Email 已被使用或格式不支援", 409) from None
     user = cur.fetchone()
     cur.execute("INSERT INTO password_credentials (user_id, password_hash) VALUES (%s, %s)", (user["id"], _hasher.hash(password)))
+    ensure_personal_workspace(cur, user)  # S2：建立即保證個人工作區存在（冪等）
     return user
 
 
@@ -140,7 +188,10 @@ def list_users() -> list[dict]:
 
 
 def update_user(actor: dict, user_id: int, status: str | None, role: str | None, display_name: str | None, ip: str = "") -> dict:
-    """Admin 只能管理 member；Owner 才能指派 admin。最後一位 Owner 不可被停用或降級。"""
+    """Admin 只能管理 member；Owner 才能指派 admin。最後一位 Owner 不可被停用或降級。
+
+    核准（status → 'active'）時於同一交易內 ensure_personal_workspace（S2 設計 §2.1/§2.2）。
+    """
     status, role = status or None, role or None
     display_name = display_name if display_name else None
     if status not in (None, "active", "disabled") or role not in (None, "admin", "member"):
@@ -164,6 +215,8 @@ def update_user(actor: dict, user_id: int, status: str | None, role: str | None,
             (status, role, display_name.strip()[:60] if display_name is not None else None, user_id),
         )
         updated = cur.fetchone()
+        if updated["status"] == "active" and status == "active":
+            ensure_personal_workspace(cur, updated)  # S2 §2.2：核准（啟用）即建立個人工作區（同交易內）
         if status == "disabled" or role:  # 停用或權限變更：立即撤銷既有 Session
             cur.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
             cur.execute("DELETE FROM invitations WHERE user_id = %s AND purpose = 'reset' AND used_at IS NULL", (user_id,))
@@ -203,9 +256,12 @@ def login(email: str, password: str, ip: str = "", user_agent: str = "") -> tupl
                 audit(cur, "login_fail", row["id"], email, ip, {"reason": reason})
             else:
                 cur.execute("UPDATE password_credentials SET failed_count = 0, locked_until = NULL WHERE user_id = %s", (row["id"],))
+                ensure_personal_workspace(cur, row)  # S2：登入即保證個人工作區存在（冪等）
                 session_token = _new_session(cur, row["id"], ip, user_agent)
                 audit(cur, "login_ok", row["id"], email, ip)
                 user = public_user(row)
+                if row.get("reset_notice"):  # D28 c：未 ack 前每次登入都帶提示
+                    user["reset_notice"] = row["reset_notice"]
     if not user:  # 失敗紀錄須先提交，再回報錯誤（避免 rollback 吞掉計數與稽核）
         raise IamError("帳號待管理員核准後才能登入", 403) if pending else generic
     return session_token, user
@@ -286,6 +342,12 @@ def change_password(user: dict, current: str, new: str, keep_session_id: int | N
 
 
 def _set_password(cur, user_id: int, new: str, keep_session_id: int | None) -> None:
+    """設定密碼並撤銷其他 Session 與未使用的 reset token（設計 §6 D28 b）。
+
+    **ack-only 契約（已確認，勿改）**：本函式**不動 reset_notice**——提示僅能由本人
+    POST /api/auth/reset-notice-ack（clear_reset_notice 的版本 CAS）清除；
+    變更密碼本身不清除提示。
+    """
     cur.execute(
         "UPDATE password_credentials SET password_hash = %s, failed_count = 0, locked_until = NULL, changed_at = now() WHERE user_id = %s",
         (_hasher.hash(new), user_id),
@@ -316,6 +378,12 @@ def create_invitation(actor: dict, email: str, role: str, ip: str = "") -> dict:
 
 
 def create_reset(actor: dict, user_id: int, ip: str = "") -> dict:
+    """Admin 重設密碼（D28 方案 A 加強）：a) 寫 password_reset 稽核；b) 撤銷目標全部
+    Session；c) 寫 reset_notice 強制提示（未 ack 前每次登入重現）。
+
+    reset_notice.id 取**同一交易內**該次 password_reset 稽核記錄的 id
+    （audit_logs.id；設計 §6：notice id 為該次 reset 的唯一識別）。
+    """
     with db.tx() as cur:
         cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (user_id,))
         target = cur.fetchone()
@@ -328,10 +396,48 @@ def create_reset(actor: dict, user_id: int, ip: str = "") -> dict:
             "INSERT INTO invitations (purpose, token_hash, email, user_id, created_by, expires_at) VALUES ('reset', %s, %s, %s, %s, %s)",
             (digest(token), target["email"], user_id, actor["id"], _now() + timedelta(hours=1)),
         )
-        audit(cur, "reset_create", actor["id"], target["email"], ip)
+        reset_at = _now().isoformat()
+        # D28 方案 A 加強：a) audit log（其記錄 id 即 notice id）；b) 即時撤銷目標全部 session；
+        # c) 強制提示（未 ack 每次登入重現）
+        notice_id = str(audit(cur, "password_reset", actor["id"], target["email"], ip, {"at": reset_at}))
+        cur.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
+        cur.execute(
+            "UPDATE users SET reset_notice = %s WHERE id = %s",
+            (json.dumps({"id": notice_id, "by": actor.get("display_name") or actor.get("email", ""), "at": reset_at}, ensure_ascii=False), user_id),
+        )
     return {"email": target["email"], "token": token, "expires_in_minutes": 60}
 
 
+def clear_reset_notice(user: dict, notice_id: str) -> None:
+    """D28 c／D35（self 動作）：ack 綁通知版本——CAS 清除。
+
+    - notice id 來源為該次 reset 的 audit_logs password_reset 記錄 id（設計 §6）；
+      非字串／空值／過長 → 400；
+    - 通知存在但 id 屬於**他人** → 403（ack 為本人動作，不可代確認）；
+    - 本人但版本不符／已無通知 → 409 notice_superseded（舊版延遲 ack 不清除新通知）。
+    """
+    if not isinstance(notice_id, str) or not notice_id or len(notice_id) > 64:
+        raise IamError("notice id 格式不正確", 400)
+    with db.tx() as cur:
+        cur.execute("SELECT reset_notice FROM users WHERE id = %s", (user["id"],))
+        row = cur.fetchone()
+        mine = (row or {}).get("reset_notice") or {}
+        if mine.get("id") != notice_id:
+            cur.execute(
+                "SELECT 1 FROM users WHERE reset_notice->>'id' = %s AND id <> %s LIMIT 1",
+                (notice_id, user["id"]),
+            )
+            if cur.fetchone():
+                raise IamError("權限不足：僅本人可確認此通知", 403)
+            raise IamError("notice_superseded", 409)
+        cur.execute(
+            "UPDATE users SET reset_notice = NULL WHERE id = %s AND reset_notice->>'id' = %s",
+            (user["id"], notice_id),
+        )
+        if cur.rowcount == 0:
+            raise IamError("notice_superseded", 409)
+
+
 def redeem(token: str, password: str, display_name: str = "", ip: str = "") -> dict:
     """invite → 建立帳號；reset → 設定新密碼。Token 單次使用且有期限。"""
     bad = IamError("連結無效或已過期", 400)
@@ -344,6 +450,7 @@ def redeem(token: str, password: str, display_name: str = "", ip: str = "") -> d
             raise bad
         if inv["purpose"] == "invite":
             user = _create_user(cur, inv["email"], password, inv["system_role"], display_name)
+            # S2 §2.2：兌換即建立個人工作區——由 _create_user 內的 ensure_personal_workspace 涵蓋
         else:
             check_password_policy(password)
             cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (inv["user_id"],))
diff --git a/reach_video/store.py b/reach_video/store.py
index a9e6bdb..8e05e67 100644
--- a/reach_video/store.py
+++ b/reach_video/store.py
@@ -10,11 +10,20 @@ import threading
 import uuid
 from datetime import datetime, timezone
 from pathlib import Path
-from typing import Any, Iterator
+from typing import Any, Callable, Iterator
 
 from .config import JOBS, MEDIA, PROJECTS
 
 
+class ProjectMissingError(ValueError):
+    """save_project：非首次建立（create=False）時鎖內重讀不到現檔（不存在或 JSON 損毀）。
+
+    繼承 ValueError，與 load_project 的 FileNotFoundError 同被 app 端
+    ``except (FileNotFoundError, ValueError)`` → 404 慣例涵蓋；語義是「不得藉寫回
+    重建已 hard-delete／損毀的專案」（設計 §3.1：唯一「現檔不存在→寫入」例外是首次建立）。
+    """
+
+
 def _safe(pid: str) -> str:
     if not re.fullmatch(r"[a-f0-9]{10}", pid or ""):
         raise ValueError("invalid project id")
@@ -111,10 +120,36 @@ def _migrate_plan(plan: dict) -> bool:
     return changed
 
 
-def save_project(plan: dict) -> dict:
+def save_project(plan: dict, ownership: bool = False, create: bool = False) -> dict:
+    """§3.1 ownership 防覆寫：鎖內重讀、合併後原子寫。
+
+    - caller 傳入的 ``workspace_id`` 一律忽略，以鎖內重讀的現檔值為準（ownership 的唯一
+      設定入口是首次建立與 §5 移轉，不經一般更新路徑覆寫）。
+    - 例外：首次建立（``create=True``——現檔不存在，workspace_id 由伺服器端授權決定後
+      寫入，§2.2）與 ``ownership=True``（§5 移轉）。
+    - 現檔不存在或 JSON 損毀（鎖內重讀得 ``None``）且非 ``create=True`` → raise
+      ``ProjectMissingError``：§3.1 唯一「現檔不存在→寫入」例外是首次建立，其餘呼叫端
+      不得藉寫回重建 hard-delete 後的專案（``create=True`` 時視同首次建立，含覆寫損毀檔）。
+    - 合併後與現檔完全相同（值未變）→ 不寫、不推進 rev。
+    """
     pid = _safe(plan["id"])
-    plan["rev"] = int(plan.get("rev") or 0) + 1
-    _atomic_write(PROJECTS / f"{pid}.json", plan)
+    path = PROJECTS / f"{pid}.json"
+    with project_lock(pid):
+        current: dict | None = None
+        if path.is_file():
+            try:
+                current = json.loads(path.read_text(encoding="utf-8"))
+            except (OSError, ValueError):
+                current = None  # 檔案損毀：視同缺失
+        if current is None and not create:
+            raise ProjectMissingError(
+                f"project {pid}: 現檔不存在或損毀，非首次建立不得寫入（§3.1 防 hard-delete 後重建）")
+        if current is not None and not ownership:
+            plan["workspace_id"] = current.get("workspace_id")
+        if current is not None and plan == current:
+            return plan  # 值未變不寫
+        plan["rev"] = int(plan.get("rev") or 0) + 1
+        _atomic_write(path, plan)
     return plan
 
 
@@ -148,6 +183,7 @@ def list_projects() -> list[dict]:
             {
                 "id": plan.get("id"),
                 "title": plan.get("title"),
+                "workspace_id": plan.get("workspace_id"),  # S2：列表過濾用（§3）
                 "style": plan.get("style"),
                 "ratio": plan.get("ratio"),
                 "duration_seconds": plan.get("duration_seconds"),
@@ -170,8 +206,45 @@ def media_dir(pid: str) -> Path:
     return d
 
 
+@contextlib.contextmanager
+def job_lock(jid: str) -> Iterator[None]:
+    """job 檔寫入鎖（§4 worker 終態協定①；與 project_lock 同型，key 不同域）。"""
+    if not re.fullmatch(r"[a-f0-9]{12}", jid or ""):
+        raise ValueError("invalid job id")
+    with _LOCKS_GUARD:
+        lock = _LOCKS.setdefault(f"job:{jid}", threading.RLock())
+    with lock:
+        yield
+
+
+# job 生命週期（設計 §4）：queued/running 可推進；cancelling 僅能推進到 cancelled；
+# cancelled/done/failed 為終態——任何寫回一律丟棄（不覆寫取消／完成狀態）。
+JOB_TERMINAL_STATES = frozenset({"cancelled", "done", "failed"})
+
+
 def save_job(job: dict) -> dict:
-    _atomic_write(JOBS / f"{job['id']}.json", job)
+    """§4 worker 終態協定的最後一道防線：鎖內重讀 job 檔再原子寫。
+
+    - 鎖內重讀後，現狀態已終態（cancelled/done/failed）→ 丟棄本次寫回（設計 §4③：
+      不覆寫取消狀態）；回傳磁碟上的現行 job，caller 應以其為權威狀態。
+    - 現狀態 cancelling → 僅允許寫入 cancelled（取消流程推進），其餘丟棄。
+    - 檔案不存在 → 視為首次受理建立，照寫；hard delete 後的「不重建」由呼叫端在
+      save_job 前自行重讀守衛（設計 §4）。
+    """
+    jid = str(job.get("id") or "")
+    if not re.fullmatch(r"[a-f0-9]{12}", jid):
+        raise ValueError("invalid job id")
+    path = JOBS / f"{jid}.json"
+    with job_lock(jid):
+        if path.is_file():
+            try:
+                current = json.loads(path.read_text(encoding="utf-8"))
+            except (OSError, ValueError):
+                current = None
+            state = (current or {}).get("state")
+            if state in JOB_TERMINAL_STATES or (state == "cancelling" and job.get("state") != "cancelled"):
+                return current or job  # 丟棄結果、不寫回
+        _atomic_write(path, job)
     return job
 
 
@@ -184,11 +257,23 @@ def load_job(jid: str) -> dict:
     return json.loads(path.read_text(encoding="utf-8"))
 
 
-def list_jobs() -> list[dict]:
-    out = []
-    for path in sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
+def list_jobs(predicate: Callable[[dict], bool] | None = None, limit: int = 30) -> list[dict]:
+    """列出 job 檔（mtime 新→舊）。設計 §3：**先過濾可見性（predicate）、後排序與截斷**
+    ——不得先取全系統前 N 筆再過濾，否則他人新增會擠掉本人清單。
+
+    - ``predicate``：可見性鉤子，收 job dict、回傳是否可見（例：app 端以專案現值
+      解析 workspace 後判斷）。None = 不過濾。
+    - ``limit``：過濾後截斷筆數。
+    """
+    out: list[dict] = []
+    for path in sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
         try:
-            out.append(json.loads(path.read_text(encoding="utf-8")))
+            job = json.loads(path.read_text(encoding="utf-8"))
         except (OSError, ValueError):
             continue
+        if predicate is not None and not predicate(job):
+            continue
+        out.append(job)
+        if len(out) >= limit:
+            break
     return out
diff --git a/reach_video/voices.py b/reach_video/voices.py
index 4236310..0cf130d 100644
--- a/reach_video/voices.py
+++ b/reach_video/voices.py
@@ -2,12 +2,15 @@
 
 from __future__ import annotations
 
+import json
+import os
 import re
+import threading
 import time
 
 import requests
 
-from .config import PROVIDERS, key_for
+from .config import DATA, PROVIDERS, key_for
 
 # 取不到 /get_voice 時的備用清單（MiniMax 常用系統音色）
 FALLBACK = [
@@ -66,11 +69,68 @@ def catalog(refresh: bool = False) -> dict:
         data["source"] = "api"
     except (requests.RequestException, ValueError, VoiceError) as exc:
         data["error"] = str(exc)[:200]
+    # D29 §6.1：cloned 條目附上本地索引的 created_by（未記錄 → None；呼叫端 fail-closed 過濾）
+    idx = _clone_index()
+    data["cloned"] = [{**v, "created_by": (idx.get(str(v.get("id"))) or {}).get("created_by")}
+                      for v in data.get("cloned") or []]
     _CACHE.update(at=time.time(), data=data)
     return data
 
 
-def clone(data: bytes, filename: str, voice_id: str, preview_text: str = "", model: str = "speech-2.5-hd-preview") -> dict:
+_CLONE_LOCK = threading.Lock()
+
+
+def _clone_index() -> dict[str, dict]:
+    """D29：voice_clones.json 本地索引——``{voice_id: {created_by, created_at}}``（設計
+    §2.3，只記 created_by、不記 workspace_id）。相容讀取舊 list 格式並正規化為 dict。
+    """
+    path = DATA / "voice_clones.json"
+    try:
+        raw = json.loads(path.read_text(encoding="utf-8"))
+    except (OSError, ValueError):
+        return {}
+    if isinstance(raw, dict):
+        return {str(k): v for k, v in raw.items() if isinstance(v, dict)}
+    if isinstance(raw, list):  # 舊格式：[{voice_id, created_by, created_at}, ...]
+        return {str(x.get("voice_id")): {"created_by": x.get("created_by"),
+                                         "created_at": x.get("created_at")}
+                for x in raw if isinstance(x, dict) and x.get("voice_id")}
+    return {}
+
+
+def _clone_index_add(voice_id: str, created_by: int | None) -> None:
+    path = DATA / "voice_clones.json"
+    with _CLONE_LOCK:  # 併發 clone 不得互相覆寫索引
+        idx = _clone_index()
+        idx[str(voice_id)] = {"created_by": created_by,
+                              "created_at": time.strftime("%Y-%m-%d %H:%M:%S")}
+        path.parent.mkdir(parents=True, exist_ok=True)
+        tmp = path.with_suffix(".tmp")
+        tmp.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
+        os.replace(tmp, path)
+
+
+def clone_owned_by(voice_id: str, user_id: int) -> bool:
+    """D29：v1 克隆音色僅建立者本人可用（設計 §6.1）。本地索引無紀錄 → False（fail-closed）。"""
+    entry = _clone_index().get(str(voice_id or ""))
+    return entry is not None and entry.get("created_by") == user_id
+
+
+def is_clone(voice_id: str) -> bool:
+    """D29 判定強化：本地索引**或** MiniMax 目錄的 cloned 清單（catalog，含 1h 快取）皆視
+    為克隆——索引漏記（遷移前克隆、索引遺失）不得當 builtin 放行（fail-closed，§6.1）。
+    """
+    vid = str(voice_id or "")
+    if vid in _clone_index():
+        return True
+    try:
+        cat = catalog()
+    except Exception:  # noqa: BLE001 — 目錄取得失敗 → 僅以本地索引判定
+        return False
+    return any(str(v.get("id") or "") == vid for v in cat.get("cloned") or [])
+
+
+def clone(data: bytes, filename: str, voice_id: str, preview_text: str = "", model: str = "speech-2.5-hd-preview", created_by: int | None = None) -> dict:
     """上傳音檔 → 建立克隆音色。MiniMax：音檔 10 秒～5 分鐘、mp3/m4a/wav；首次使用該音色時計費。"""
     if not VOICE_ID.fullmatch(voice_id or ""):
         raise VoiceError("音色 ID 需英文字母開頭、至少 8 碼，只能含英數、- 或 _")
@@ -92,6 +152,7 @@ def clone(data: bytes, filename: str, voice_id: str, preview_text: str = "", mod
     except ValueError as exc:
         raise VoiceError("回應不是 JSON") from exc
     _CACHE["at"] = 0  # 讓目錄重新整理
+    _clone_index_add(voice_id, created_by)  # D29：只記 created_by
     return {"voice_id": voice_id, "demo_audio": res.get("demo_audio") or "", "input_sensitive": res.get("input_sensitive")}
 
 
diff --git a/reach_video/workspace.py b/reach_video/workspace.py
new file mode 100644
index 0000000..6688fd3
--- /dev/null
+++ b/reach_video/workspace.py
@@ -0,0 +1,174 @@
+"""S2 工作區授權核心（設計 docs/design/s2-workspace-ownership.md §2.2/§3/§7）。
+
+- `authorize(action, workspace_id)`：每請求即時查 PG（I3 無快取）；非成員一律 404（I4
+  嚴格隔離語義；D34：僅保證狀態碼與 body 一致，時序側通道為接受風險）。
+- `@requires(policy)`（D16a 預設拒絕）：路由必須宣告 §13 政策類別；實際資源檢查在
+  handler 內解析 pid/jid 後呼叫 `authorize()`（資源得先解析）。未宣告的路由在啟動
+  檢查與矩陣測試直接失敗。
+- `verify_route_declarations(app)`（D16a）：比對 `app.url_map` 全部規則與政策登記
+  ＋白名單；缺宣告 → raise。由 `app.py` 模組尾端呼叫（`python app.py`、waitress/WSGI
+  import、`app.test_client()` 三種載入都會執行模組層程式碼，設計 §7a）。
+"""
+from __future__ import annotations
+
+from functools import wraps
+from typing import Callable
+
+from flask import g
+
+from reach_video.iam import db
+
+# 角色可執行的動作（設計 §3/§4 權限矩陣：owner 另有 manage——邀請／移除成員、改角色、
+# 改名、封存 workspace、專案移轉來源端）。D13：admin 不因系統角色取得 workspace
+# 資源；稽核唯讀走 §6 開關（唯讀檢視路徑）。
+ROLE_ACTIONS: dict[str, set[str]] = {
+    "owner": {"read", "write", "delete", "manage"},
+    "editor": {"read", "write"},
+    "viewer": {"read"},
+}
+
+# D16a 啟動檢查白名單：
+# - PREFIX_PUBLIC：前綴比對（static/Skill 庫/文件；與 iam/http.PUBLIC_PREFIXES 同源概念）。
+# - EXACT_PUBLIC：精確 rule（頁面、auth、遮蔽設定等「登入即可、無 workspace 語義」者），
+#   由 app.py 於路由註冊後填入；verify_route_declarations 對兩者放行。
+PREFIX_PUBLIC = ("/static/", "/api/skills/", "/api/docs/")
+EXACT_PUBLIC: set[str] = set()
+
+
+class AuthzError(Exception):
+    def __init__(self, status: int, code: str):
+        super().__init__(code)
+        self.status, self.code = status, code
+
+
+def not_found() -> AuthzError:
+    """I4：非成員＝不存在；body 由 app 統一 404 handler 輸出（與「檔案不存在」一致）。"""
+    return AuthzError(404, "not_found")
+
+
+def forbidden() -> AuthzError:
+    return AuthzError(403, "forbidden")
+
+
+def _roles_of(user_id: int | None) -> dict[str, str]:
+    """本人所屬 workspace → role（一次查詢；設計 §3：無快取、每請求即時）。
+
+    workspace_id 為不透明字串（設計 §2.1 TEXT 'w_<hex10>'），不做型別假設。
+    """
+    if user_id is None or not db.configured():
+        return {}
+    with db.tx() as cur:
+        cur.execute(
+            "SELECT workspace_id, role FROM workspace_members WHERE user_id = %s",
+            (user_id,),
+        )
+        return {r["workspace_id"]: r["role"] for r in cur.fetchall()}
+
+
+def _current_user_id() -> int | None:
+    """g.user 為 None／缺 id／無 app context（worker 執行緒）時回 None，不得 AttributeError
+    或 RuntimeError（設計 §3：user is None → 404 fail-closed）。"""
+    try:
+        return (getattr(g, "user", None) or {}).get("id")
+    except RuntimeError:  # Working outside of application context
+        return None
+
+
+def authorize(action: str, workspace_id: str | None, user_id: int | None = None) -> None:
+    """檢查 user 對 workspace 的 action。非成員 → 404；角色不足 → 403（設計 §5 分流）。
+
+    未登入（user_id 為 None）→ 404（fail-closed 防禦，設計 §3 authorize 原文）。
+    """
+    user_id = user_id if user_id is not None else _current_user_id()
+    role = _roles_of(user_id).get(workspace_id)
+    if role is None:
+        raise not_found()
+    if action not in ROLE_ACTIONS[role]:
+        raise forbidden()
+
+
+def personal_workspace(user_id: int) -> dict | None:
+    if not db.configured():
+        return None
+    with db.tx() as cur:
+        cur.execute(
+            "SELECT * FROM workspaces WHERE created_by = %s AND type = 'personal' "
+            "AND archived_at IS NULL ORDER BY id LIMIT 1",
+            (user_id,),
+        )
+        return cur.fetchone()
+
+
+def owns_workspace(workspace_id: str | None, user_id: int | None = None) -> bool:
+    user_id = user_id if user_id is not None else _current_user_id()
+    if user_id is None or workspace_id is None:
+        return False
+    return _roles_of(user_id).get(workspace_id) == "owner"
+
+
+# ------------------------------------------------------------------ D16a
+# endpoint 名稱 → §13 政策類別標籤（例："project:write"、"system:admin"、"self"）。
+# 由 @requires 於 import 時登記；verify_route_declarations 經 url_map 的 endpoint 對映。
+POLICIES: dict[str, str] = {}
+
+# (rule, method) → 政策標籤：由 verify_route_declarations 自 url_map × POLICIES 逐
+# method 產生（設計 §7a）。矩陣測試／稽核可用；非空代表啟動檢查已通過。
+REQUIREMENTS: dict[tuple[str, str], str] = {}
+
+# §13 政策類別全集合：@requires／POLICIES 直填值必須屬於其中；未知政策一律拒絕
+# （設計 D16a 預設拒絕——打錯字在啟動即敗，不得静默放行）。
+KNOWN_POLICIES: frozenset[str] = frozenset({
+    "project:list", "project:create", "project:read", "project:write", "project:delete",
+    "to-project", "voice:list", "voice:clone", "voice:use",
+    "system:admin", "account:admin", "self", "page",
+})
+
+# 政策 → project action 對映（設計 §4）；_ws_enforce 對不在表內的政策（如 system/self/
+# voice:*/account:*）走各自檢查，對完全未知的政策必須拒絕而非放行。
+POLICY_ACTIONS: dict[str, str] = {
+    "project:read": "read", "project:write": "write",
+    "project:delete": "delete", "project:list": "read",
+}
+
+
+def requires(policy: str) -> Callable:
+    """政策宣告裝飾器（D16a）。@bp.route 之下直接套在 view function 上（import 時登記）。
+
+    未知政策 → RuntimeError（import 即敗）：保證 _ws_enforce 不會收到未知標籤而静默放行。
+    """
+    if policy not in KNOWN_POLICIES:
+        raise RuntimeError(f"D16a：未知政策「{policy}」（須為 KNOWN_POLICIES 之一）")
+
+    def deco(fn: Callable) -> Callable:
+        POLICIES[fn.__name__] = policy
+
+        @wraps(fn)
+        def wrapper(*args, **kwargs):
+            return fn(*args, **kwargs)
+
+        return wrapper
+
+    return deco
+
+
+def verify_route_declarations(app) -> None:
+    """D16a 啟動檢查：每條非白名單規則的**每個 method** 必須有政策宣告，缺/未知 →
+    RuntimeError（啟動即敗）。同時產生 (rule, method) → policy 的 REQUIREMENTS 登記。
+    """
+    REQUIREMENTS.clear()
+    for rule in app.url_map.iter_rules():
+        if rule.endpoint == "static":
+            continue
+        if any(rule.rule.startswith(p) for p in PREFIX_PUBLIC) or rule.rule in EXACT_PUBLIC:
+            continue
+        policy = POLICIES.get(rule.endpoint)
+        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
+            if policy is None:
+                raise RuntimeError(
+                    f"D16a：路由缺政策宣告（預設拒絕）—— {method} {rule.rule} ({rule.endpoint})"
+                )
+            if policy not in KNOWN_POLICIES:
+                raise RuntimeError(
+                    f"D16a：路由宣告未知政策「{policy}」—— {method} {rule.rule} ({rule.endpoint})"
+                )
+            REQUIREMENTS[(rule.rule, method)] = policy
diff --git a/scripts/check_workspace_consistency.py b/scripts/check_workspace_consistency.py
new file mode 100755
index 0000000..dba05e5
--- /dev/null
+++ b/scripts/check_workspace_consistency.py
@@ -0,0 +1,119 @@
+#!/usr/bin/env python3
+"""D16b：工作區一致性檢查（只讀；設計 docs/design/s2-workspace-ownership.md §7b）。
+
+檢查（任一發現 → 結束碼 1；無發現 → 0）：
+  ①孤兒專案——專案檔缺 workspace_id 欄
+  ②無效 workspace_id——不存在於 PG workspaces
+  ③PG workspace 無任何 owner 成員
+  ④workspace_members 引用不存在的 user（FK 應擋，仍列出）
+  ⑤voice_clones 索引的 created_by 不存在於 users
+  ⑥移轉 audit 殘留——project_move 停在 state='pending'（現值已等於／不等於 meta 目標都回報）
+
+環境：DATABASE_URL（正式或測試）、REACH_DATA_DIR（預設 ./data）。只讀，不寫任何資料。
+"""
+from __future__ import annotations
+
+import json
+import os
+import sys
+from pathlib import Path
+
+ROOT = Path(__file__).resolve().parent.parent
+sys.path.insert(0, str(ROOT))
+
+# 與 reach_video/config 相同的推導（env 優先），但不 import config——其 import 會 mkdir
+# data/projects/jobs/media（設計 §7b：本腳本只讀，不得觸發寫入）。
+DATA_DIR = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()
+
+ISSUES: list[str] = []
+
+
+def issue(msg: str) -> None:
+    ISSUES.append(msg)
+    print("✗", msg)
+
+
+def main() -> int:
+    # ---- 檔案側
+    projects: dict[str, dict] = {}
+    for path in sorted((DATA_DIR / "projects").glob("*.json")):
+        try:
+            plan = json.loads(path.read_text(encoding="utf-8"))
+        except (OSError, ValueError) as exc:
+            issue(f"①專案檔無法解析：{path.name}（{exc}）")
+            continue
+        projects[plan.get("id") or path.stem] = plan
+        if not plan.get("workspace_id"):
+            issue(f"①孤兒專案（缺 workspace_id）：{plan.get('id') or path.stem}")
+
+    voice_index_path = DATA_DIR / "voice_clones.json"
+    # 索引格式：dict {voice_id: {created_by, created_at}}；相容讀舊 list（設計 §2.3）
+    voice_index: list[tuple] = []  # (voice_id, entry)
+    if voice_index_path.is_file():
+        try:
+            raw_index = json.loads(voice_index_path.read_text(encoding="utf-8"))
+            if isinstance(raw_index, dict):
+                voice_index = [(vid, e) for vid, e in raw_index.items() if isinstance(e, dict)]
+            else:
+                voice_index = [(v.get("voice_id"), v) for v in raw_index if isinstance(v, dict)]
+        except (OSError, ValueError) as exc:
+            issue(f"⑤voice_clones.json 無法解析：{exc}")
+
+    # ---- PG 側
+    pg_ws: dict[int, dict] = {}
+    pg_members: list[dict] = []
+    pg_users: set[int] = set()
+    move_pending: list[dict] = []
+    db_ok = bool(os.environ.get("DATABASE_URL", "").strip())
+    if db_ok:
+        from reach_video.iam import db
+
+        with db.tx() as cur:
+            pg_ws = {r["id"]: r for r in cur.execute("SELECT * FROM workspaces").fetchall()}
+            pg_members = cur.execute(
+                "SELECT workspace_id, user_id, role FROM workspace_members").fetchall()
+            pg_users = {r["id"] for r in cur.execute("SELECT id FROM users").fetchall()}
+            move_pending = cur.execute(
+                "SELECT id, actor_id, detail, at FROM audit_logs "
+                "WHERE action='project_move' AND state='pending' ORDER BY id").fetchall()
+
+        for pid, plan in projects.items():
+            wid = plan.get("workspace_id")
+            if wid and wid not in pg_ws:
+                issue(f"②無效 workspace_id：專案 {pid} → {wid}（不存在於 workspaces）")
+        counts: dict[int, int] = {}
+        for m in pg_members:
+            if m["role"] == "owner":  # ③：以 owner 成員計（personal 建立時必帶 owner，同樣檢查）
+                counts[m["workspace_id"]] = counts.get(m["workspace_id"], 0) + 1
+            if m["user_id"] not in pg_users:
+                issue(f"④成員引用不存在的 user：workspace {m['workspace_id']} → user {m['user_id']}")
+        for wid in pg_ws:
+            if counts.get(wid, 0) == 0:
+                issue(f"③workspace 無任何 owner 成員：{wid}（type={pg_ws[wid]['type']}）")
+        user_ids = {m["user_id"] for m in pg_members}
+        for vid, v in voice_index:
+            cb = v.get("created_by")
+            if db_ok and cb is not None and cb not in pg_users:
+                issue(f"⑤voice clone {vid} 的 created_by={cb} 不存在於 users")
+
+    # ---- 檔案↔PG 交叉（DB 不可用時只檢檔案側）
+    if db_ok:
+        for row in move_pending:
+            detail = row.get("detail") or {}
+            pid = str(detail.get("pid") or detail.get("resource_id") or "")
+            to = detail.get("to") or detail.get("target_workspace_id")
+            plan = projects.get(pid)
+            if plan is None:
+                issue(f"⑥移轉殘留：audit #{row['id']} 指向不存在的專案 {pid}（state=pending）")
+            elif to is not None and plan.get("workspace_id") == to:
+                issue(f"⑥移轉殘留（②完成③崩潰——move 已生效僅缺 done）：audit #{row['id']} pid={pid}")
+            else:
+                issue(f"⑥移轉殘留（②前崩潰——move 未生效）：audit #{row['id']} pid={pid} to={to}")
+
+    print(f"\n檢查完成：專案 {len(projects)}、workspaces {len(pg_ws) if db_ok else '（DB 未設定）'}、"
+          f"發現 {len(ISSUES)} 項")
+    return 1 if ISSUES else 0
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())
diff --git a/scripts/migrate_workspace_ownership.py b/scripts/migrate_workspace_ownership.py
new file mode 100755
index 0000000..d7c2a5b
--- /dev/null
+++ b/scripts/migrate_workspace_ownership.py
@@ -0,0 +1,392 @@
+#!/usr/bin/env python3
+"""S2 migration：既有專案補 workspace_id ＋ 每位使用者建 personal workspace（設計 §9）。
+
+用法：
+  --dry-run --legacy-owner <uid>   只列出將做的異動（含 jobs/voice_clones 補欄數量），不改任何資料
+  （無旗標）--legacy-owner <uid>   實跑：備份 → PG 003 → 建 personal → 補欄（冪等，可重跑）
+  --rollback --from data.bak-<ts>/ 還原 data/ 與 PG、DROP users.reset_notice、移除 003 記錄
+
+--legacy-owner（設計 §9.2）：必填（rollback 除外）；該 user 必須存在且為 owner/admin；
+既有專案、jobs、voice_clones 全部歸到該帳號的 personal workspace。
+
+驗收（設計 §9.6）：dry-run 前後專案檔 hash＋PG 表 dump 不變；rollback 後逐檔 hash、
+PG 各表 row count/hash 與備份一致，且 users 無 reset_notice 欄。
+只允許在測試 DB＋REACH_DATA_DIR 暫存驗證；正式資料先自行備份。
+
+注意：dry-run／rollback 路徑不 import reach_video.config——其 import 有 mkdir 副作用
+（設計 §7b 只讀／不變基線）；路徑由 REACH_DATA_DIR 環境變數本地推導（語意與 config 相同）。
+"""
+from __future__ import annotations
+
+import argparse
+import hashlib
+import json
+import os
+import shutil
+import subprocess
+import sys
+import time
+from pathlib import Path
+
+ROOT = Path(__file__).resolve().parent.parent
+sys.path.insert(0, str(ROOT))
+
+# 與 reach_video/config 相同的推導（env 優先），但不 import config 以避免 mkdir 副作用
+DATA_DIR = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()
+PROJECTS = DATA_DIR / "projects"
+JOBS = DATA_DIR / "jobs"
+
+# 備份涵蓋全部會被 003/移轉影響的表（r1 #21：補 password_credentials/sessions/invitations，
+# 移除不存在的 audit_log）。
+BACKUP_TABLES = ("users", "password_credentials", "sessions", "invitations",
+                 "audit_logs", "system_settings", "schema_migrations",
+                 "workspaces", "workspace_members", "workspace_invitations")
+# 還原順序依 FK 拓撲：users 先於所有引用它的表；schema_migrations 無 FK 放最後。
+# （F5：僅還原 003 之前存在的表；003 新建表由 schema 逆操作 DROP。）
+RESTORE_ORDER = ("users", "password_credentials", "sessions", "invitations",
+                 "audit_logs", "schema_migrations")
+
+
+def sha(path: Path) -> str:
+    return hashlib.sha256(path.read_bytes()).hexdigest()
+
+
+def plan_files() -> list[Path]:
+    return sorted(PROJECTS.glob("*.json"))
+
+
+def job_files() -> list[Path]:
+    return sorted(JOBS.glob("*.json")) if JOBS.is_dir() else []
+
+
+def load(path: Path) -> dict | None:
+    try:
+        return json.loads(path.read_text(encoding="utf-8"))
+    except (OSError, ValueError):
+        return None
+
+
+def atomic_write_json(path: Path, obj: dict) -> None:
+    """原子寫（沿續 tag_projects 既有做法）：tmp + os.replace。"""
+    tmp = path.with_suffix(".tmp")
+    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
+    os.replace(tmp, path)
+
+
+def _plan_owner_hint(plan: dict):
+    """舊制擁有者線索：plan 內無 ownership 欄 → 回 None（交由 --legacy-owner 決定）。"""
+    return plan.get("owner_id") or plan.get("created_by")
+
+
+def _pg_cmd(url: str) -> tuple[str, list[str]]:
+    """回傳 (url, cmd 前綴)。本機同時有 pg_dump 與 psql → (url, [])；否則 docker exec（旗標在二進位後）→ ("", [...])。"""
+    import shutil as _sh
+    from urllib.parse import urlparse
+
+    if _sh.which("pg_dump") and _sh.which("psql"):  # F5-a：兩個二進位都存在才走本機
+        return url, []
+    parsed = urlparse(url)
+    dbn = parsed.path.lstrip("/")
+    # docker exec -i CONTAINER <pg_dump|psql> -U user -d db ...（-i：psql 還原走 stdin）
+    return "", ["docker", "exec", "-i", "reach-iam-postgres", "__BIN__", "-U", parsed.username, "-d", dbn]
+
+
+def _pg_run(prefix: list[str], binary: str, args: list[str], **kw) -> subprocess.CompletedProcess:
+    # F5-a：local 模式（prefix=[]）需自行補 binary；docker 模式以 __BIN__ 佔位替換
+    if prefix:
+        cmd = [binary if a == "__BIN__" else a for a in prefix]
+    else:
+        cmd = [binary]
+    cmd += [a for a in args if a]
+    if binary == "psql":
+        # F5：script 內 SQL 錯誤預設不中止且 rc=0——必須 ON_ERROR_STOP 才能可靠偵測還原失敗
+        idx = cmd.index("psql")
+        cmd[idx + 1:idx + 1] = ["-v", "ON_ERROR_STOP=1"]
+    return subprocess.run(cmd, **kw)
+
+
+def backup(pg_dump_dir: Path) -> None:
+    from reach_video.iam import db
+    url, prefix = _pg_cmd(db.url())
+    pg_dump_dir.mkdir(parents=True, exist_ok=True)
+    for table in BACKUP_TABLES:
+        r = _pg_run(prefix, "pg_dump", ["--data-only", "--table", table, url],
+                    capture_output=True, text=True)
+        if r.returncode == 0:
+            (pg_dump_dir / f"{table}.sql").write_text(r.stdout, encoding="utf-8")
+        else:
+            print(f"⚠ pg_dump {table} 失敗：{r.stderr.strip()[:200]}")
+    print(f"備份 PG 完成：{pg_dump_dir}")
+
+
+def apply_003() -> None:
+    from reach_video.iam import db
+    db.migrate()
+
+
+def resolve_legacy_owner(uid: int) -> dict:
+    """--legacy-owner 驗證（設計 §9.2）：user 存在、active、role 為 owner/admin。"""
+    from reach_video.iam import db
+
+    with db.tx() as cur:
+        user = cur.execute("SELECT * FROM users WHERE id = %s", (uid,)).fetchone()
+        candidates = cur.execute(
+            "SELECT id, email, system_role FROM users "
+            "WHERE system_role IN ('owner', 'admin') AND status = 'active' ORDER BY id"
+        ).fetchall()
+    if user is None:
+        raise SystemExit(f"--legacy-owner：user {uid} 不存在")
+    if user["status"] != "active":
+        raise SystemExit(f"--legacy-owner：user {uid}（{user['email']}）非 active")
+    if user["system_role"] not in ("owner", "admin"):
+        raise SystemExit(f"--legacy-owner：user {uid}（{user['email']}）role={user['system_role']}，須為 owner/admin")
+    print(f"承接者：user {uid}（{user['email']}，{user['system_role']}）；"
+          f"owner/admin 候選共 {len(candidates)} 人：{[(c['id'], c['email']) for c in candidates]}")
+    return user
+
+
+def ensure_personal_for_all() -> dict:
+    """為每位 active 使用者建 personal workspace；回傳 user_id → workspace_id（wid 為不透明字串）。"""
+    from reach_video.iam import db, service
+
+    mapping: dict = {}
+    with db.tx() as cur:
+        users = cur.execute("SELECT * FROM users WHERE status = 'active'").fetchall()
+        for u in users:
+            ws = service.ensure_personal_workspace(cur, u)
+            mapping[u["id"]] = ws["id"]
+    return mapping
+
+
+def tag_projects(mapping: dict, owner_map: dict, legacy_uid: int | None) -> list[tuple[Path, object]]:
+    changed: list[tuple[Path, object]] = []
+    for path in plan_files():
+        plan = load(path)
+        if plan is None:
+            continue
+        if plan.get("workspace_id"):
+            continue  # 已標記 → 冪等略過
+        pid = str(plan.get("id") or path.stem)
+        uid = owner_map.get(pid) if owner_map else None
+        if uid is None:
+            uid = _plan_owner_hint(plan)
+        if uid is None:
+            uid = legacy_uid  # 設計 §9.2：全部歸承接者的 personal
+        wid = mapping.get(uid) if uid is not None else None
+        if wid is None:
+            print(f"  ⚠ 無法判定擁有者：{pid}（未標記，留給人工；可用 --owner-map/--legacy-owner）")
+            continue
+        plan["workspace_id"] = wid
+        atomic_write_json(path, plan)
+        changed.append((path, wid))
+    return changed
+
+
+def tag_jobs(mapping: dict, legacy_uid: int | None) -> tuple[int, int]:
+    """jobs 補 workspace_id（job→project→workspace）＋ created_by（設計 §2.3/§9.2）。
+
+    回傳 (補 workspace_id 數, 補 created_by 數)。
+    """
+    plans_by_pid: dict[str, dict] = {}
+    for path in plan_files():
+        plan = load(path)
+        if plan is not None and plan.get("workspace_id"):
+            plans_by_pid[str(plan.get("id") or path.stem)] = plan
+    n_ws = n_cb = 0
+    for path in job_files():
+        job = load(path)
+        if job is None:
+            continue
+        touched = False
+        if not job.get("workspace_id"):
+            plan = plans_by_pid.get(str(job.get("project_id") or ""))
+            wid = plan.get("workspace_id") if plan else mapping.get(legacy_uid) if legacy_uid is not None else None
+            if wid is not None:
+                job["workspace_id"] = wid
+                n_ws += 1
+                touched = True
+            else:
+                print(f"  ⚠ job {path.stem} 無法解析所屬專案的 workspace（未補 workspace_id）")
+        if not job.get("created_by"):
+            if legacy_uid is not None:
+                job["created_by"] = legacy_uid
+                n_cb += 1
+                touched = True
+        if touched:
+            atomic_write_json(path, job)
+    return n_ws, n_cb
+
+
+def tag_voice_clones(legacy_uid: int | None) -> int:
+    """voice_clones.json 補 created_by（設計 §2.3：只記建立者，不記 workspace_id）。
+
+    索引格式：dict {voice_id: {created_by, created_at}}；相容讀舊 list。
+    """
+    path = DATA_DIR / "voice_clones.json"
+    if not path.is_file() or legacy_uid is None:
+        return 0
+    try:
+        index = json.loads(path.read_text(encoding="utf-8"))
+    except (OSError, ValueError):
+        return 0
+    n = 0
+    changed = False
+    entries = index.values() if isinstance(index, dict) else index
+    for v in entries:
+        if isinstance(v, dict) and not v.get("created_by"):
+            v["created_by"] = legacy_uid
+            n += 1
+            changed = True
+    if changed:
+        tmp = path.with_suffix(".tmp")
+        tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
+        os.replace(tmp, path)
+    return n
+
+
+def do_dry_run(legacy_uid: int | None) -> int:
+    files = plan_files()
+    untagged = [p for p in files if (load(p) or {}).get("workspace_id") is None]
+    jobs_missing_ws = jobs_missing_cb = 0
+    for path in job_files():
+        job = load(path) or {}
+        if not job.get("workspace_id"):
+            jobs_missing_ws += 1
+        if not job.get("created_by"):
+            jobs_missing_cb += 1
+    vc_missing_cb = 0
+    vc_path = DATA_DIR / "voice_clones.json"
+    if vc_path.is_file():
+        try:
+            raw_index = json.loads(vc_path.read_text(encoding="utf-8"))
+            entries = raw_index.values() if isinstance(raw_index, dict) else raw_index
+            vc_missing_cb = sum(1 for v in entries
+                                if isinstance(v, dict) and not v.get("created_by"))
+        except (OSError, ValueError):
+            pass
+    users = 0
+    if os.environ.get("DATABASE_URL", "").strip():
+        from reach_video.iam import db
+
+        with db.tx() as cur:
+            users = cur.execute("SELECT count(*) AS n FROM users WHERE status='active'").fetchone()["n"]
+    print(f"dry-run：將建 personal workspace × {users}；將補欄專案檔 × {len(untagged)}、"
+          f"jobs（workspace_id × {jobs_missing_ws}、created_by × {jobs_missing_cb}）、"
+          f"voice_clones（created_by × {vc_missing_cb}）：")
+    for p in untagged:
+        print(f"  - {p.name} → 承接者（user {legacy_uid}）personal")
+    print("（不改任何資料）")
+    return 0
+
+
+def do_rollback(from_dir: Path) -> int:
+    if not from_dir.is_dir():
+        print(f"找不到備份目錄：{from_dir}", file=sys.stderr)
+        return 2
+    # ① data/ 整體覆回（projects/jobs/media/voice_clones——含 jobs/voice_clones 補欄的逆操作）
+    for sub in ("projects", "jobs", "media", "voice_clones.json"):
+        src = from_dir / sub
+        dst = DATA_DIR / sub
+        if src.is_dir():
+            if dst.is_dir():
+                shutil.rmtree(dst)
+            shutil.copytree(src, dst)
+        elif src.is_file():
+            shutil.copy2(src, dst)
+    # ②③ PG：清空→依 FK 拓撲還原→移除 003 schema 變更（先還原、後 DROP，順序不破壞還原）
+    dump_dir = from_dir / "pg" if (from_dir / "pg").is_dir() else from_dir
+    from reach_video.iam import db
+    url, prefix = _pg_cmd(db.url())
+    with db.tx() as cur:  # 遷移可能改動過這些表的內容 → 全部清空後還原
+        existing = {r["tablename"] for r in cur.execute(
+            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()}
+        targets = [t for t in BACKUP_TABLES if t in existing]
+        if targets:
+            cur.execute(f"TRUNCATE {', '.join(targets)} RESTART IDENTITY CASCADE")
+    failed: list[str] = []
+    # F5：只還原 003 之前就存在的表（RESTORE_ORDER）；003 新建的表（workspaces/members/
+    # invitations/system_settings）由下方 schema 逆操作 DROP，還原它們沒有意義。
+    for table in RESTORE_ORDER:
+        sql = dump_dir / f"{table}.sql"
+        if not sql.is_file():
+            print(f"  · {table}：備份目錄無 dump，略過")
+            continue
+        r = _pg_run(prefix, "psql", ["-q", "-f", "-", url],
+                    input=sql.read_text(encoding="utf-8"), capture_output=True, text=True)
+        if r.returncode != 0:
+            failed.append(table)
+            print(f"✗ 還原 {table} 失敗（rc={r.returncode}）：{r.stderr.strip()[:300]}")
+    if failed:
+        # F5：schema 逆操作不可在還原不完整時執行（失敗即中止，保留現場供檢查/重跑）
+        print(f"rollback 中止：{len(failed)} 個表還原失敗（{', '.join(failed)}）——"
+              f"schema 逆操作未執行；檢查備份後重跑", file=sys.stderr)
+        return 1
+    with db.tx() as cur:
+        cur.execute("ALTER TABLE users DROP COLUMN IF EXISTS reset_notice")  # 003 逆操作（D36 定案）
+        cur.execute("DROP TABLE IF EXISTS workspace_invitations")
+        cur.execute("DROP TABLE IF EXISTS workspace_members")
+        cur.execute("DROP INDEX IF EXISTS uq_personal_per_user")
+        cur.execute("DROP TABLE IF EXISTS workspaces")
+        cur.execute("ALTER TABLE audit_logs DROP COLUMN IF EXISTS state")
+        cur.execute("DROP TABLE IF EXISTS system_settings")
+        cur.execute("DELETE FROM schema_migrations WHERE name = '003_workspaces.sql'")
+    print("rollback 完成：data/ 與 PG 已還原；重跑 003 可行")
+    return 0
+
+
+def main() -> int:
+    ap = argparse.ArgumentParser()
+    ap.add_argument("--dry-run", action="store_true")
+    ap.add_argument("--rollback", action="store_true")
+    ap.add_argument("--from", dest="from_dir")
+    ap.add_argument("--legacy-owner", type=int, dest="legacy_owner",
+                    help="承接者 user_id（設計 §9.2：必填——須存在且為 owner/admin；rollback 除外）")
+    ap.add_argument("--owner-map", help="JSON 檔：{\"project_id\": user_id}，逐專案覆寫承接者")
+    args = ap.parse_args()
+
+    if args.rollback:
+        if not args.from_dir:
+            print("--rollback 需 --from <備份目錄>", file=sys.stderr)
+            return 2
+        return do_rollback(Path(args.from_dir))
+
+    if args.legacy_owner is None:
+        print("--legacy-owner <user_id> 必填（設計 §9.2：既有專案與資源全部歸該帳號的 personal workspace）",
+              file=sys.stderr)
+        return 2
+
+    has_db = bool(os.environ.get("DATABASE_URL", "").strip())
+    if has_db:
+        resolve_legacy_owner(args.legacy_owner)
+
+    if args.dry_run:
+        return do_dry_run(args.legacy_owner)
+
+    owner_map: dict = {}
+    if args.owner_map:
+        owner_map = {str(k): v for k, v in json.loads(Path(args.owner_map).read_text()).items()}
+
+    bak = DATA_DIR.parent / f"data.bak-{time.strftime('%Y%m%d-%H%M%S')}"
+    # ① 備份 data/（受 REACH_DATA_DIR 邊界）＋ PG
+    shutil.copytree(DATA_DIR, bak, dirs_exist_ok=True)
+    if has_db:
+        backup(bak / "pg")
+    # ② PG 003（冪等）＋ personal workspaces
+    if has_db:
+        apply_003()
+        mapping = ensure_personal_for_all()
+    else:
+        mapping = {}
+        print("⚠ DATABASE_URL 未設定：無法建 personal workspace／驗證承接者，僅能補 created_by")
+    # ③ 專案檔／jobs／voice_clones 補欄（冪等）
+    changed = tag_projects(mapping, owner_map, args.legacy_owner)
+    n_job_ws, n_job_cb = tag_jobs(mapping, args.legacy_owner)
+    n_vc = tag_voice_clones(args.legacy_owner)
+    print(f"完成：建立 personal × {len(mapping)}、補欄專案 × {len(changed)}、"
+          f"jobs（workspace_id × {n_job_ws}、created_by × {n_job_cb}）、"
+          f"voice_clones（created_by × {n_vc}）；備份於 {bak}")
+    return 0
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())
diff --git a/tests/test_adopt.py b/tests/test_adopt.py
index 2d049e7..b0871a8 100644
--- a/tests/test_adopt.py
+++ b/tests/test_adopt.py
@@ -88,7 +88,7 @@ class AdoptTest(unittest.TestCase):
         node["output"] = {"type": kind, "file": file, "url": f"/media/{pid}/{file}", "generation_id": gid}
         node["ran"] = {"provider": "volcano", "model": "m", "generation_id": gid}
         node["status"] = "done"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         (self.store.media_dir(pid) / file).write_bytes(b"\x89PNG-fake")  # F07：媒體需實體存在
 
     def _rev(self, pid):
@@ -113,7 +113,7 @@ class AdoptTest(unittest.TestCase):
         img["prompt"] = "canvas-edited-prompt"
         img["model"] = "volcano|doubao"
         img["_diverged_fields"] = ["prompt", "model"]
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
 
         ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
         shots = ss["shots"]
@@ -163,7 +163,7 @@ class AdoptTest(unittest.TestCase):
         node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
         node["output"] = {"type": "image", "file": "a.png", "url": f"/media/{pid}/a.png"}
         node["ran"] = {"generation_id": "gA"}
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         self._adopt(pid, nid, "image", shot_id, self._rev(pid))
         shot = self._shot_by_id(pid, shot_id)
         self.assertEqual(len(shot["image_versions"]), 2, "再採用歷史版不應新增版本")
@@ -250,7 +250,7 @@ class AdoptTest(unittest.TestCase):
         node["output"] = {"type": "image", "file": "x.png", "url": "/media/aaaaaaaaaa/x.png"}
         node["ran"] = {"generation_id": "g1"}
         node["status"] = "done"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         r = self._adopt(pid, nid, "image", shot_id, self._rev(pid))
         self.assertEqual(r.status_code, 400)
         self.assertIn("不屬於", r.get_json()["error"])
@@ -267,7 +267,7 @@ class AdoptTest(unittest.TestCase):
                   "params": {}, "output": None, "status": "idle"}
         plan["canvas"]["nodes"].append(custom)
         before_nodes = len(plan["canvas"]["nodes"])
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
 
         ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
         shots = ss["shots"]
@@ -308,7 +308,7 @@ class AdoptTest(unittest.TestCase):
         vid["mode"] = "i2v"
         vid["model"] = "minimax|MiniMax-H3"
         vid["prompt"] = "影片提示"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         (self.store.media_dir(pid) / "up.png").write_bytes(b"\x89PNG-fake")
 
         with mock.patch.object(self.appmod.providers, "video_create", return_value={"task_id": "t1"}) as vc:
@@ -330,7 +330,7 @@ class AdoptTest(unittest.TestCase):
                 {"asset_version_id": "av_active", "file": "active.png"},
             ],
         }]
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
 
         with mock.patch.object(self.appmod.providers, "video_create", return_value={"task_id": "t1"}) as vc:
             r = self.client.post(f"/api/projects/{pid}/shots/S01/video", json={}, headers=H)
@@ -472,7 +472,7 @@ class AdoptTest(unittest.TestCase):
         node["job_id"] = "job_new"
         node["ran"] = {"generation_id": "g_new"}
         node["status"] = "running"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         self.appmod._canvas_job_finish({
             "id": "job_old", "project_id": pid, "node_id": nid,
             "generation_id": "g_old", "state": "succeeded",
@@ -491,7 +491,7 @@ class AdoptTest(unittest.TestCase):
         node["job_id"] = "job_x"
         node["ran"] = {"generation_id": "g_new"}
         node["status"] = "running"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         self.appmod._canvas_job_finish({
             "id": "job_x", "project_id": pid, "node_id": nid,
             "generation_id": "g_old", "state": "succeeded",
@@ -509,7 +509,7 @@ class AdoptTest(unittest.TestCase):
         node["job_id"] = "job_x"
         node["ran"] = {"generation_id": "g_x"}
         node["status"] = "running"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         self.appmod._canvas_job_finish({
             "id": "job_x", "project_id": pid, "node_id": nid,
             "generation_id": "g_x", "state": "succeeded",
@@ -529,7 +529,7 @@ class AdoptTest(unittest.TestCase):
         node["job_id"] = "job_x"
         node["ran"] = {"generation_id": "g_x"}
         node["status"] = "running"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         gen = {"provider": "minimax", "model": "h3", "prompt": "vid-prompt", "negative": "",
                "params": {}, "source_asset_version_ids": ["g_first"], "source_job_id": "job_x"}
         self.appmod._canvas_job_finish({
@@ -564,7 +564,7 @@ class AdoptTest(unittest.TestCase):
                            "source_job_id": None},
         }
         node["ran"] = {"provider": "volcano", "model": "m", "generation_id": "g1"}
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         r = self._adopt(pid, nid, "image", shot["shot_id"], self._rev(pid))
         self.assertEqual(r.status_code, 200, r.get_json())
         v = self._shot_by_id(pid, shot["shot_id"])["image_versions"][0]
@@ -582,7 +582,7 @@ class AdoptTest(unittest.TestCase):
         node["output"] = {"type": "image", "file": "x.png", "url": f"/media/{pid}/x.png"}
         node["ran"] = {"generation_id": "g1"}
         node["status"] = "error"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         r = self._adopt(pid, nid, "image", shot["shot_id"], self._rev(pid))
         self.assertEqual(r.status_code, 400)
         self.assertIn("尚未成功", r.get_json()["error"])
@@ -596,7 +596,7 @@ class AdoptTest(unittest.TestCase):
         node["output"] = {"type": "image", "file": "x.png", "url": f"/media/{pid}/x.png"}
         node["ran"] = {"provider": "volcano", "model": "m"}  # 無 generation_id
         node["status"] = "done"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         r = self._adopt(pid, nid, "image", shot["shot_id"], self._rev(pid))
         self.assertEqual(r.status_code, 400)
         self.assertIn("生成來源", r.get_json()["error"])
@@ -609,7 +609,7 @@ class AdoptTest(unittest.TestCase):
         node["output"] = {"type": "image", "file": "ghost.png", "url": f"/media/{pid}/ghost.png"}
         node["ran"] = {"generation_id": "g1"}
         node["status"] = "done"
-        self.store.save_project(plan)  # 不寫檔案
+        self.store.save_project(plan, create=True)  # 不寫檔案
         r = self._adopt(pid, nid, "image", shot["shot_id"], self._rev(pid))
         self.assertEqual(r.status_code, 400)
         self.assertIn("素材不屬於", r.get_json()["error"])
diff --git a/tests/test_authz_matrix.py b/tests/test_authz_matrix.py
new file mode 100644
index 0000000..11eba58
--- /dev/null
+++ b/tests/test_authz_matrix.py
@@ -0,0 +1,263 @@
+"""D16c：S2 授權矩陣測試（設計 docs/design/s2-workspace-ownership.md §7c/§11）。
+
+四帳號：A=owner（T1 團隊）、B=editor、C=viewer、D=非成員；A/B 各有 personal。
+涵蓋：嚴格 404（D34：狀態碼＋body 一致）、角色分流 403、建立者維度（job cancel／
+voice 使用）、hard delete、to-project 目標授權、reset-notice ack（self、版本 CAS）。
+環境：隔離 PG（TEST_DATABASE_URL）；不啟真 server、不碰 35350。
+"""
+import json
+import os
+import unittest
+from pathlib import Path
+from unittest import mock
+
+TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
+H = {"X-Requested-With": "fetch"}
+PW = "correct-horse-battery"
+
+
+def _tmp_data():
+    import tempfile
+
+    d = Path(tempfile.mkdtemp(prefix="reach-matrix-"))
+    (d / "projects").mkdir()
+    (d / "jobs").mkdir()
+    (d / "media").mkdir()
+    return d
+
+
+@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
+class AuthzMatrixTest(unittest.TestCase):
+    @classmethod
+    def setUpClass(cls):
+        cls._data = _tmp_data()
+        cls._env = mock.patch.dict(os.environ, {
+            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
+            "REACH_DATA_DIR": str(cls._data),
+        })
+        cls._env.start()
+        from reach_video.iam import db
+        import app as appmod
+        from reach_video import config, store, voices
+
+        cls.db = db
+        cls.appmod = appmod
+        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
+        cls.wsmod = __import__("reach_video.workspace", fromlist=["x"])
+        # config.DATA 是 import 時綁定；discover 中 app 可能先被其他模組以預設 data/ import
+        # → 直接 patch 各模組的指名綁定（與 test_adopt 的 store patch 同手法）
+        cls._paths = mock.patch.multiple(
+            appmod, DATA=cls._data, PROJECTS=cls._data / "projects")
+        cls._paths.start()
+        cls._store_paths = mock.patch.multiple(
+            store, PROJECTS=cls._data / "projects",
+            JOBS=cls._data / "jobs", MEDIA=cls._data / "media")
+        cls._store_paths.start()
+        cls._voice_paths = mock.patch.object(voices, "DATA", cls._data)
+        cls._voice_paths.start()
+        db.migrate()
+        # 缺政策宣告 → 直接失敗（D16a）
+        appmod.ws.verify_route_declarations(appmod.app)
+        # D16a：每條非白名單路由都必須有政策（verify 已驗）；統計未覆蓋工廠的路由
+        cls.declared = dict(appmod.ws.POLICIES)
+
+    @classmethod
+    def tearDownClass(cls):
+        cls._voice_paths.stop()
+        cls._store_paths.stop()
+        cls._paths.stop()
+        cls._env.stop()
+
+    def setUp(self):
+        with self.db.tx() as cur:
+            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
+        for p in (self._data / "projects").glob("*.json"):
+            p.unlink()
+        for p in (self._data / "jobs").glob("*.json"):
+            p.unlink()
+        self.http = self.appmod.iam_http
+        self.http._attempts.clear()
+        self.c = self.appmod.app.test_client()
+        # A：owner（有 T1 團隊）；B：editor；C：viewer；D：非成員（僅 personal）
+        self.a = self.service.bootstrap_owner("a@example.com", PW)
+        self.uid = {"A": self.a["id"]}
+        self.personal = {}
+        for name, email in (("B", "b@example.com"), ("C", "c@example.com"), ("D", "d@example.com")):
+            inv = self.service.create_invitation(self.a | {"system_role": "owner"}, email, "member")
+            u = self.service.redeem(inv["token"], PW)
+            self.uid[name] = u["id"]
+        # 登入（同時確保 personal workspace）
+        self.clients = {}
+        for name, email in (("A", "a@example.com"), ("B", "b@example.com"),
+                            ("C", "c@example.com"), ("D", "d@example.com")):
+            c = self.appmod.app.test_client()
+            r = c.post("/api/auth/login", json={"email": email, "password": PW}, headers=H)
+            assert r.status_code == 200, r.get_json()
+            self.clients[name] = c
+            with self.db.tx() as cur:
+                cur.execute(
+                    "SELECT w.id FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id "
+                    "WHERE m.user_id=%s AND w.type='personal'", (self.uid[name],))
+                row = cur.fetchone()
+                self.personal[name] = row["id"]
+        # T1 團隊：A=owner、B=editor、C=viewer、D 非成員（S2b 前先以 fixture 直接建）
+        with self.db.tx() as cur:
+            cur.execute(
+                "INSERT INTO workspaces (type, name, created_by) VALUES ('team', 'T1', %s) RETURNING id",
+                (self.uid["A"],))
+            self.team = cur.fetchone()["id"]
+            for name, role in (("A", "owner"), ("B", "editor"), ("C", "viewer")):
+                cur.execute(
+                    "INSERT INTO workspace_members (workspace_id, user_id, role) VALUES (%s, %s, %s)",
+                    (self.team, self.uid[name], role))
+
+    # ------------------------------------------------------------- helpers
+    def login_as(self, name):
+        c = self.clients[name]
+        return c
+
+    def mk_project(self, name, wid=None):
+        c = self.clients[name]
+        body = {"idea": "雨夜紙鶴", "title": f"P-{name}"}
+        if wid:
+            body["workspace_id"] = wid
+        r = c.post("/api/projects", json=body, headers=H)
+        assert r.status_code == 200, r.get_json()
+        return r.get_json()["plan"]
+
+    def team_project(self):
+        """A 建立 team 專案（直接寫檔指 workspace，模擬 S2b 後的狀態）。"""
+        c = self.clients["A"]
+        r = c.post("/api/projects", json={"idea": "團隊專案", "workspace_id": self.team}, headers=H)
+        assert r.status_code == 200, r.get_json()
+        return r.get_json()["plan"]
+
+    # ------------------------------------------------------------- personal 隔離
+    def test_personal_isolation_between_users(self):
+        pa = self.mk_project("A")  # A personal
+        for name in ("B", "C", "D"):
+            r = self.clients[name].get(f"/api/projects/{pa['id']}", headers=H)
+            self.assertEqual(r.status_code, 404, name)
+            body = r.get_json()
+            self.assertEqual(body, {"error": "找不到專案"}, f"404 body 須一致（{name}）")
+        lists = {n: self.clients[n].get("/api/projects", headers=H).get_json()["projects"]
+                 for n in ("A", "B")}
+        self.assertEqual([p["id"] for p in lists["A"]], [pa["id"]])
+        self.assertEqual(lists["B"], [], "B 不可見 A 的 personal 專案")
+
+    def test_not_found_body_matches_missing_resource(self):
+        """D34：非成員 404 與「資源不存在」的狀態碼＋body 完全一致。"""
+        mk = self.mk_project("A")
+        r_member_denied = self.clients["B"].get(f"/api/projects/{mk['id']}", headers=H)
+        r_missing = self.clients["B"].get("/api/projects/000000000000", headers=H)
+        self.assertEqual(r_member_denied.status_code, r_missing.status_code)
+        self.assertEqual(r_member_denied.get_json(), r_missing.get_json())
+
+    # ------------------------------------------------------------- team 角色
+    def test_team_roles_matrix(self):
+        tp = self.team_project()
+        pid = tp["id"]
+        # D（非成員）→ 404；C（viewer）讀 ✓ 寫 403；B（editor）寫 ✓ 刪 403；A 全 ✓
+        self.assertEqual(self.clients["D"].get(f"/api/projects/{pid}", headers=H).status_code, 404)
+        self.assertEqual(self.clients["C"].get(f"/api/projects/{pid}", headers=H).status_code, 200)
+        w = self.clients["C"].patch(f"/api/projects/{pid}/shots/S01",
+                                    json={"desc": "x"}, headers=H)
+        self.assertEqual(w.status_code, 403, "viewer 寫 → 403")
+        w = self.clients["B"].patch(f"/api/projects/{pid}/shots/S01",
+                                    json={"desc": "editor 改"}, headers=H)
+        self.assertEqual(w.status_code, 200, "editor 寫 → ✓")
+        d = self.clients["B"].delete(f"/api/projects/{pid}", headers=H)
+        self.assertEqual(d.status_code, 403, "editor 刪 → 403")
+        # 建立者維度（§7c）：job cancel——發起者本人 ✓、同 workspace 他人 403
+        job = {"id": "abcd1234ef01", "kind": "video", "provider": "volcano",
+               "project_id": pid, "shot_id": "S01", "task_id": "t-1",
+               "state": "queued", "created_at": "2026-11-30 00:00:00",
+               "created_by": self.uid["B"]}
+        (self._data / "jobs" / f"{job['id']}.json").write_text(json.dumps(job), encoding="utf-8")
+        cancel_by_a = self.clients["A"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
+        self.assertEqual(cancel_by_a.status_code, 403, "owner 取消他人 job → 403")
+        cancel_by_b = self.clients["B"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
+        self.assertEqual(cancel_by_b.status_code, 200, "發起者取消 → ✓")
+        self.assertEqual(cancel_by_b.get_json()["job"]["state"], "cancelled")
+        cancel_by_d = self.clients["D"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
+        self.assertEqual(cancel_by_d.status_code, 404, "非成員 → 404")
+
+    # ------------------------------------------------------------- hard delete
+    def test_hard_delete_removes_project_jobs_media(self):
+        tp = self.team_project()
+        pid = tp["id"]
+        job = {"id": "abcd1234ef02", "kind": "video", "provider": "volcano",
+               "project_id": pid, "shot_id": "S01", "task_id": "t-2",
+               "state": "queued", "created_at": "2026-11-30 00:00:00",
+               "created_by": self.uid["A"]}
+        (self._data / "jobs" / f"{job['id']}.json").write_text(json.dumps(job), encoding="utf-8")
+        d = self.clients["B"].delete(f"/api/projects/{pid}", headers=H)
+        self.assertEqual(d.status_code, 403, "editor 刪 → 403")
+        d = self.clients["D"].delete(f"/api/projects/{pid}", headers=H)
+        self.assertEqual(d.status_code, 404, "非成員刪 → 404")
+        d = self.clients["A"].delete(f"/api/projects/{pid}", headers=H)
+        self.assertEqual(d.status_code, 200, "owner 刪 → ✓")
+        self.assertFalse((self._data / "projects" / f"{pid}.json").exists(), "專案檔已刪")
+        self.assertFalse((self._data / "jobs" / f"{job['id']}.json").exists(), "job 檔一併刪")
+        # 刪後 job 一併 404（含對原成員）
+        self.assertEqual(self.clients["A"].get(f"/api/jobs/{job['id']}", headers=H).status_code, 404)
+
+    # ------------------------------------------------------------- to-project 目標授權
+    def test_to_project_target_authorization(self):
+        src = self.team_project()  # 來源在 T1：C（viewer）可 read、D 不可
+        sid = self.clients["A"].post(f"/api/projects/{src['id']}/workbench",
+                                     json={"title": "s"}, headers=H).get_json()["session"]["id"]
+        tp = self.team_project()
+        # D（來源非成員）→ 404；C（來源 viewer 可讀、對目標僅 viewer）→ 403
+        r = self.clients["D"].post(f"/api/projects/{src['id']}/workbench/{sid}/to-project/preview",
+                                   json={"mode": "other", "target_project_id": tp["id"]}, headers=H)
+        self.assertEqual(r.status_code, 404, "來源非成員 → 404")
+        r = self.clients["C"].post(f"/api/projects/{src['id']}/workbench/{sid}/to-project/preview",
+                                   json={"mode": "other", "target_project_id": tp["id"]}, headers=H)
+        self.assertEqual(r.status_code, 403, "來源 read ✓＋目標 write ✗（viewer）→ 403")
+
+    # ------------------------------------------------------------- D28 reset-notice
+    def test_reset_notice_ack_self_and_version_cas(self):
+        m = self.uid["B"]
+        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "n1@example.com", "member")
+        self.service.create_reset(self.a | {"system_role": "owner"}, m)
+        # B 原本 session 已被撤銷 → 重新登入帶 reset_notice
+        c = self.appmod.app.test_client()
+        r = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
+        user = r.get_json()["user"]
+        self.assertIn("reset_notice", user, "重設後登入必須帶提示")
+        nid = user["reset_notice"]["id"]
+        # 未 ack 前重複登入仍帶
+        r2 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
+        self.assertIn("reset_notice", r2.get_json()["user"])
+        # R2 reset 覆寫並撤銷 B 的全部 session（D28 b）→ B 須重新登入
+        self.service.create_reset(self.a | {"system_role": "owner"}, m)
+        c = self.appmod.app.test_client()
+        r3 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
+        self.assertEqual(r3.status_code, 200)
+        cur_notice = r3.get_json()["user"]["reset_notice"]
+        # R1 的延遲 ack（用舊 id）→ 409、不清除 R2
+        stale = c.post("/api/auth/reset-notice-ack", json={"id": nid}, headers=H)
+        self.assertEqual(stale.status_code, 409, "舊版本 ack → 409 notice_superseded")
+        # 他人（A，admin）不可替 B ack → 403；未登入 → 401
+        ra = self.clients["A"].post("/api/auth/reset-notice-ack", json={"id": cur_notice["id"]}, headers=H)
+        self.assertEqual(ra.status_code, 403, "ack 為 self 動作（D35）：非本人 → 403")
+        # 本體 ack → 清除、且不再出現
+        ok = c.post("/api/auth/reset-notice-ack", json={"id": cur_notice["id"]}, headers=H)
+        self.assertEqual(ok.status_code, 200)
+        r4 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
+        self.assertNotIn("reset_notice", r4.get_json()["user"])
+
+    # ------------------------------------------------------------- D16a 覆蓋統計
+    def test_every_nonpublic_route_has_policy(self):
+        """矩陣健全性：REQUIREMENTS 非空、白名單路由數符合 §13（95 條含 static）。"""
+        app = self.appmod.app
+        rules = list(app.url_map.iter_rules())
+        self.assertEqual(len(rules), 98, "路由總數（95＋DELETE/cancel/reset-ack 3 條新契約）")
+        policies = set(self.declared.values())
+        for need in ("project:read", "project:write", "project:delete", "system:admin", "self"):
+            self.assertIn(need, policies)
+
+
+if __name__ == "__main__":
+    unittest.main()
diff --git a/tests/test_iam.py b/tests/test_iam.py
index e36c118..3c65693 100644
--- a/tests/test_iam.py
+++ b/tests/test_iam.py
@@ -1,4 +1,5 @@
 """IAM Phase 1 測試：需要 Postgres（TEST_DATABASE_URL，預設指向 Docker 的 reach_iam_test）。"""
+import json
 import os
 import tempfile
 import unittest
@@ -84,6 +85,17 @@ class IamTest(unittest.TestCase):
             media_dir = Path(tmp) / "media" / "aaaaaaaaaa"
             media_dir.mkdir(parents=True)
             (media_dir / "x.txt").write_bytes(payload)
+            projects = Path(tmp) / "projects"
+            projects.mkdir()
+            # S2 語義：/media/<pid>/* 需專案存在且標記 workspace_id（§9 migration 補標後無未標記專案；
+            # 未標記 → fail-closed 404）。此處標記為登入者（owner）的 personal workspace。
+            with self.db.tx() as cur:
+                cur.execute(
+                    "SELECT w.id FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id "
+                    "WHERE m.user_id=%s AND w.type='personal'", (self.owner["id"],))
+                ws_id = cur.fetchone()["id"]
+            (projects / "aaaaaaaaaa.json").write_text(
+                json.dumps({"id": "aaaaaaaaaa", "workspace_id": ws_id}), encoding="utf-8")
             with mock.patch.object(appmod, "DATA", Path(tmp)):
                 r = self.c.get("/media/aaaaaaaaaa/x.txt")
                 self.assertEqual(r.status_code, 302)
@@ -103,16 +115,25 @@ class IamTest(unittest.TestCase):
         fixture = {"builtin": [{"id": "v1", "name": "系統", "desc": ""}],
                    "cloned": [{"id": "clone-abc", "name": "私人克隆", "desc": ""}],
                    "source": "fallback"}
-        with mock.patch("reach_video.voices.catalog", return_value=fixture):
-            anon_resp = self.client_factory().get("/api/voices")
-        anon = anon_resp.get_json()
-        self.assertEqual(anon["cloned"], [])
-        self.assertEqual([v["id"] for v in anon["builtin"]], ["v1"])
-        self.login(self.c)
-        with mock.patch("reach_video.voices.catalog", return_value=fixture):
-            got_resp = self.c.get("/api/voices")
-        got = got_resp.get_json()
-        self.assertEqual([v["id"] for v in got["cloned"]], ["clone-abc"])
+        # S2/D29：cloned 可見性＝本人克隆才可見。克隆判定含本地索引（fail-closed）——
+        # 無索引紀錄的 catalog cloned 視為他人/不明克隆，登入者也看不到。此處把 clone-abc
+        # 登記為登入者（owner）的克隆，驗證「匿名剝除、本人可見」的 S1 契約。
+        import reach_video.voices as _voices
+        clone_uid = self.owner["id"]
+        with tempfile.TemporaryDirectory() as vtmp:
+            (Path(vtmp) / "voice_clones.json").write_text(
+                json.dumps({"clone-abc": {"created_by": clone_uid, "created_at": "2026-11-30T00:00:00Z"}}),
+                encoding="utf-8")
+            with mock.patch("reach_video.voices.catalog", return_value=fixture), \
+                 mock.patch.object(_voices, "DATA", Path(vtmp)):
+                anon_resp = self.client_factory().get("/api/voices")
+                anon = anon_resp.get_json()
+                self.assertEqual(anon["cloned"], [])
+                self.assertEqual([v["id"] for v in anon["builtin"]], ["v1"])
+                self.login(self.c)
+                got_resp = self.c.get("/api/voices")
+                got = got_resp.get_json()
+                self.assertEqual([v["id"] for v in got["cloned"]], ["clone-abc"])
         # S1-F2：兩種身分的回應都不得被共用快取（登入者含 cloned），且快取層須依 Cookie 分桶。
         for resp in (anon_resp, got_resp):
             self.assertIn("no-store", resp.headers.get("Cache-Control", ""))
diff --git a/tests/test_s2_personal_ws.py b/tests/test_s2_personal_ws.py
new file mode 100644
index 0000000..5c793e1
--- /dev/null
+++ b/tests/test_s2_personal_ws.py
@@ -0,0 +1,108 @@
+"""S2：personal workspace 交易式 get-or-create（設計 §2.1 r4 P1-1 修正）。
+
+需要 Postgres（TEST_DATABASE_URL，預設指向隔離的 reach_iam_test @ 127.0.0.1:55440）。
+驗收（設計 §11）：首次建立成功且帶 owner 成員列；兩連線併發 → 只 1 列、同一 workspace；
+既有使用者重複呼叫冪等。
+"""
+import os
+import threading
+import unittest
+from unittest import mock
+
+TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
+PW = "correct-horse-battery"
+
+
+@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
+class PersonalWorkspaceTest(unittest.TestCase):
+    @classmethod
+    def setUpClass(cls):
+        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_URL, "APP_ENV": "production"})
+        cls.env.start()
+        from reach_video.iam import db, service
+
+        cls.db, cls.service = db, service
+        db.migrate()
+
+    @classmethod
+    def tearDownClass(cls):
+        cls.env.stop()
+
+    def setUp(self):
+        with self.db.tx() as cur:
+            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
+
+    def _make_user(self, email="ws@example.com"):
+        with self.db.tx() as cur:
+            return self.service._create_user(cur, email, PW, "member", "Ws User")
+
+    def test_first_create_succeeds_with_owner_member(self):
+        user = self._make_user()
+        with self.db.tx() as cur:
+            ws = self.service.ensure_personal_workspace(cur, user)
+        self.assertEqual(ws["type"], "personal")
+        self.assertIsNone(ws["archived_at"])
+        with self.db.tx() as cur:
+            cur.execute("SELECT * FROM workspaces WHERE id = %s", (ws["id"],))
+            row = cur.fetchone()
+            cur.execute(
+                "SELECT * FROM workspace_members WHERE workspace_id = %s AND user_id = %s",
+                (ws["id"], user["id"]),
+            )
+            member = cur.fetchone()
+        self.assertEqual(row["created_by"], user["id"])
+        self.assertEqual(member["role"], "owner")
+
+    def test_concurrent_creates_make_single_row(self):
+        """兩個連線同時 get-or-create → 只 1 列、兩者取回同一 workspace_id。"""
+        user = self._make_user()
+        results, errors = [], []
+
+        def worker():
+            try:
+                with self.db.tx() as cur:  # 每個執行緒自己的連線/交易
+                    ws = self.service.ensure_personal_workspace(cur, user)
+                results.append(ws["id"])
+            except Exception as exc:  # pragma: no cover - 僅在失敗時觸發
+                errors.append(repr(exc))
+
+        threads = [threading.Thread(target=worker) for _ in range(2)]
+        for t in threads:
+            t.start()
+        for t in threads:
+            t.join(10)
+        self.assertEqual(errors, [])
+        self.assertEqual(len(results), 2, "兩個併發呼叫都應成功返回")
+        self.assertEqual(len(set(results)), 1, "兩者必須取得同一 workspace_id")
+        with self.db.tx() as cur:
+            cur.execute("SELECT count(*) AS n FROM workspaces WHERE type = 'personal'")
+            self.assertEqual(cur.fetchone()["n"], 1)
+
+    def test_repeated_calls_idempotent(self):
+        user = self._make_user()
+        with self.db.tx() as cur:
+            first = self.service.ensure_personal_workspace(cur, user)
+        for _ in range(2):
+            with self.db.tx() as cur:
+                again = self.service.ensure_personal_workspace(cur, user)
+            self.assertEqual(again["id"], first["id"])
+        with self.db.tx() as cur:
+            cur.execute("SELECT count(*) AS n FROM workspaces WHERE type = 'personal'")
+            self.assertEqual(cur.fetchone()["n"], 1)
+
+    def test_login_creates_personal_workspace(self):
+        """登入成功路徑會自動確保個人工作區存在（設計 §2.2 初建入口）。"""
+        self._make_user("login-ws@example.com")
+        with mock.patch.dict(os.environ, {"APP_ENV": "production"}):
+            self.service.login("login-ws@example.com", PW)
+        with self.db.tx() as cur:
+            cur.execute(
+                "SELECT w.id FROM workspaces w JOIN users u ON u.id = w.created_by "
+                "WHERE u.email = %s AND w.type = 'personal'",
+                ("login-ws@example.com",),
+            )
+            self.assertEqual(len(cur.fetchall()), 1)
+
+
+if __name__ == "__main__":
+    unittest.main()
diff --git a/tests/test_wb_resync.py b/tests/test_wb_resync.py
index 65ecbfa..e2ea77f 100644
--- a/tests/test_wb_resync.py
+++ b/tests/test_wb_resync.py
@@ -111,7 +111,7 @@ class WbResyncTest(unittest.TestCase):
         img = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "image")
         img.update(output={"type": "image", "file": "x.png", "url": "/media/x/x.png"},
                    status="done", ran={"provider": "t", "model": "m", "at": "now"})
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
 
         ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
         shots = ss["shots"]
@@ -139,7 +139,7 @@ class WbResyncTest(unittest.TestCase):
         # 使用者在畫布上複製一個實驗副本，綁定同 shot，但不在 record node_ids 內
         copy = {**img, "id": "N50", "title": "分鏡 1・畫面（副本）", "prompt": "canvas-copy", "x": 999, "y": 999}
         plan["canvas"]["nodes"].append(copy)
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
 
         ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
         shots = ss["shots"]
@@ -189,7 +189,7 @@ class WbResyncTest(unittest.TestCase):
         sid = self._session(pid, [self._shot(1, "wb-prompt")])
         plan = self.store.load_project(pid)
         plan["workbench"]["sessions"][sid]["models"] = {"image": "volcano|doubao", "video": "minimax|h3"}
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         self._to_project(pid, sid)
 
         plan = self.store.load_project(pid)
@@ -197,13 +197,13 @@ class WbResyncTest(unittest.TestCase):
         self.assertEqual(img["model"], "volcano|doubao")
         img["prompt"] = "canvas-draft-prompt"
         img["_diverged_fields"] = ["prompt"]
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
 
         # 來源改 model（同 shot 內容也改以觸發重送）
         plan = self.store.load_project(pid)
         plan["workbench"]["sessions"][sid]["models"]["image"] = "volcano|seedream"
         plan["workbench"]["sessions"][sid]["shots"][0]["motion"] = "運鏡改"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
 
         ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
         r = self._to_project(pid, sid)
@@ -257,7 +257,7 @@ class WorkbenchImageCarryTest(unittest.TestCase):
                         json={"script": "s", "shots": shots, "rev": rev}, headers=H)
         plan = self.store.load_project(pid)
         plan["workbench"]["sessions"][sid]["shots"][0]["image"] = "wb-x-0.png"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         return pid, sid
 
     def test_ingest_carries_workbench_image(self):
@@ -276,13 +276,13 @@ class WorkbenchImageCarryTest(unittest.TestCase):
         pid, sid = self._setup()
         plan = self.store.load_project(pid)
         plan["workbench"]["sessions"][sid]["shots"][0].pop("image")  # 先無圖
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "current"}, headers=H)
 
         # 工坊產圖（模擬）
         plan = self.store.load_project(pid)
         plan["workbench"]["sessions"][sid]["shots"][0]["image"] = "wb-y-0.png"
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         # 觸發同步：改分鏡內容指紋（否則 already）
         ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
         shots = ss["shots"]
@@ -303,7 +303,7 @@ class WorkbenchImageCarryTest(unittest.TestCase):
         plan = self.store.load_project(pid)
         img = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "image")
         img.update(output={"type": "image", "file": "canvas-new.png", "url": f"/media/{pid}/canvas-new.png"}, status="done")
-        self.store.save_project(plan)
+        self.store.save_project(plan, create=True)
         ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
         shots = ss["shots"]; shots[0]["camera"] = "c3"
         self.client.put(f"/api/projects/{pid}/workbench/{sid}",
