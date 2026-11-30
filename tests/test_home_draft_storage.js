// D17 簡化方案回歸：hero 草稿的 sessionStorage 暫存／還原／認領機制已移除。
// 新行為：匿名送出 → 401 → showAuth({ onSuccess: retry })；登入成功原地重送（不 reload）。
// 保留：登出清除舊版殘留 key（"reach:hero-idea" 與 "reach:hero-idea:*"）。
//   node --test tests/test_home_draft_storage.js
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const vm = require("vm");

const SOURCE = fs.readFileSync("static/home.js", "utf8");
const SHELL_SOURCE = fs.readFileSync("static/shell.js", "utf8");
// F1-a：shell.js 依賴 project_route.js（瀏覽器先載）；vm 假環境比照先執行
const ROUTE_SOURCE = fs.readFileSync("static/project_route.js", "utf8");

class Element {
  constructor() { this.value = ""; this.handlers = {}; this.children = {}; this.dataset = {}; this.hidden = false; this.textContent = ""; this.innerHTML = ""; }
  addEventListener(k, v) { this.handlers[k] = v; }
  setAttribute() {} focus() {} remove() {} appendChild() {} closest() { return null; }
  querySelector(k) { return (this.children[k] ||= new Element()); }
}

class FormDataStub {
  get(k) { return k === "email" ? "a@b.c" : "pw"; }
}

const mapStorage = () => { const data = new Map(); return { data,
  storage: { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k), key: (i) => [...data.keys()][i] ?? null, get length() { return data.size; } } }; };

const recorder = (impl) => {
  const calls = [];
  const fetchImpl = async (path, options = {}) => {
    calls.push({ path, method: options.method || "GET", body: options.body || null, headers: options.headers || {} });
    return impl(path, options);
  };
  return { calls, fetchImpl };
};
const postedProjects = (calls) => calls.filter((c) => c.path === "/api/projects" && c.method === "POST");

// --- home.js：401 → showAuth({onSuccess}) → 原地重送
function homeHarness(fetchImpl) {
  const els = Object.fromEntries(["#hero-idea", "#hero-start", "#model-strip", "#recent"].map((k) => [k, new Element()]));
  const { data, storage } = mapStorage();
  const authCalls = [];
  const ctx = {
    console, setTimeout() {}, FormData: FormDataStub,
    document: { querySelector: (s) => els[s], querySelectorAll: () => [], getElementById: () => null, createElement: () => new Element(), body: { appendChild() {} } },
    sessionStorage: storage,
    localStorage: { getItem: () => null, setItem() {} },
    location: { pathname: "/", href: "", reload() { ctx.reloaded = true; } },
    window: { REACH: { t: (x) => x, onLang() {}, showAuth: (reg, opts) => authCalls.push({ reg, opts }) } },
    fetch: fetchImpl,
  };
  ctx.reloaded = false;
  vm.createContext(ctx);
  vm.runInContext(SOURCE, ctx);
  return { ctx, els, data, authCalls };
}

const okResp = (body) => ({ status: 200, ok: true, json: async () => body });

test("匿名輸入 → 401 → showAuth 帶 onSuccess；sessionStorage 全程未寫入", async () => {
  const rec = recorder((path) => (path === "/api/projects" ? { status: 401, ok: false, json: async () => ({}) } : okResp({})));
  const h = homeHarness(rec.fetchImpl);
  h.els["#hero-idea"].value = "雨夜紙鶴";
  await h.els["#hero-start"].handlers.click();
  assert.equal(h.authCalls.length, 1, "401 必須開啟登入彈窗");
  assert.equal(typeof h.authCalls[0].opts.onSuccess, "function", "彈窗必須帶 onSuccess 供登入後重送");
  assert.equal(postedProjects(rec.calls).length, 1);
  assert.equal(h.data.size, 0, "sessionStorage 不得寫入任何 hero 文字");
  assert.equal(h.ctx.reloaded, false, "401 當下不得 reload");
});

test("登入成功 → onSuccess 原地重送：以同一段文字再送 1 次建立請求、不 reload", async () => {
  let projectCount = 0;
  const rec = recorder((path, options) => {
    if (path === "/api/projects" && options?.method === "POST" && projectCount++ === 0) {
      return { status: 401, ok: false, json: async () => ({}) };
    }
    return okResp({ plan: { id: "aaaaaaaaaa" } });
  });
  const h = homeHarness(rec.fetchImpl);
  h.els["#hero-idea"].value = "雨夜紙鶴";
  await h.els["#hero-start"].handlers.click();          // 第一次：401 → 開彈窗
  assert.equal(h.authCalls.length, 1);
  await h.authCalls[0].opts.onSuccess(7);               // 模擬 shell.js 登入成功後帶 uid 呼叫 onSuccess
  const posts = postedProjects(rec.calls);
  assert.equal(posts.length, 2, "整個流程只送 2 次建立請求：1 次 401 + 登入後 1 次重送");
  assert.equal(JSON.parse(posts[1].body).idea, "雨夜紙鶴", "重送必須用 textarea 目前的值");
  assert.equal(posts[1].headers["X-Expected-User"], "7", "重送必須帶 X-Expected-User（D23）");
  assert.equal(h.ctx.location.href, "/studio?pid=aaaaaaaaaa", "建立成功導向 /studio");
  assert.equal(h.ctx.reloaded, false, "登入後原地重送，不得 reload");
  assert.equal(h.data.size, 0, "sessionStorage 不得寫入 hero 文字");
});

test("r8-D23：重送收到 409（帳號已變更）→ toast、reload、不導向 /studio", async () => {
  let projectCount = 0;
  const rec = recorder((path, options) => {
    if (path === "/api/projects" && options?.method === "POST" && projectCount++ === 0) {
      return { status: 401, ok: false, json: async () => ({}) };
    }
    return { status: 409, ok: false, json: async () => ({ error: "identity_changed" }) };
  });
  const h = homeHarness(rec.fetchImpl);
  h.els["#hero-idea"].value = "雨夜紙鶴";
  await h.els["#hero-start"].handlers.click();
  await h.authCalls[0].opts.onSuccess(9);   // r7 時序：登入回應宣稱 uid 9，但伺服器 session 已是別人
  const posts = postedProjects(rec.calls);
  assert.equal(posts.length, 2);
  assert.equal(posts[1].headers["X-Expected-User"], "9", "重送必須帶 X-Expected-User");
  assert.equal(h.ctx.reloaded, true, "409 必須 reload（textarea 不保留）");
  assert.notEqual(h.ctx.location.href, "/studio?pid=aaaaaaaaaa", "409 不得導向 /studio");
});

test("r8-f1：一般送出（click 傳入 Event 物件）不得帶 X-Expected-User、正常建立", async () => {
  const rec = recorder((path) => (path === "/api/projects" ? okResp({ plan: { id: "aaaaaaaaaa" } }) : okResp({})));
  const h = homeHarness(rec.fetchImpl);
  h.els["#hero-idea"].value = "雨夜紙鶴";
  await h.els["#hero-start"].handlers.click({ type: "click" });  // 瀏覽器會把 Event 傳給 handler
  const posts = postedProjects(rec.calls);
  assert.equal(posts.length, 1);
  assert.equal("X-Expected-User" in posts[0].headers, false, "一般送出不得帶 X-Expected-User");
  assert.equal(h.ctx.location.href, "/studio?pid=aaaaaaaaaa", "已登入者一般送出必須正常導向 /studio");
  assert.equal(h.ctx.reloaded, false, "不得誤觸 409 reload");
});

test("D25：start 收到 Event 物件（防呆）→ 不得帶 X-Expected-User", async () => {
  let projectCount = 0;
  const rec = recorder((path, options) => {
    if (path === "/api/projects" && options?.method === "POST" && projectCount++ === 0) {
      return { status: 401, ok: false, json: async () => ({}) };
    }
    return okResp({ plan: { id: "aaaaaaaaaa" } });
  });
  const h = homeHarness(rec.fetchImpl);
  h.els["#hero-idea"].value = "雨夜紙鶴";
  await h.els["#hero-start"].handlers.click(new Event("click"));  // 綁定已改為無參數呼叫 start
  assert.equal("X-Expected-User" in postedProjects(rec.calls)[0].headers, false);
  await h.authCalls[0].opts.onSuccess(new Event("x"));            // Event 直接傳入 start（防呆路徑）
  const posts = postedProjects(rec.calls);
  assert.equal(posts.length, 2);
  assert.equal("X-Expected-User" in posts[1].headers, false, "Event 物件不得被當成 X-Expected-User");
  assert.equal(h.ctx.location.href, "/studio?pid=aaaaaaaaaa", "防呆不得影響正常重送流程");
});

test("401 後未登入（關閉彈窗）→ 不再送出、文字留在 textarea、按鈕復原", async () => {
  const rec = recorder((path) => (path === "/api/projects" ? { status: 401, ok: false, json: async () => ({}) } : okResp({})));
  const h = homeHarness(rec.fetchImpl);
  h.els["#hero-idea"].value = "還沒登入的想法";
  await h.els["#hero-start"].handlers.click();
  await new Promise((r) => setTimeout(r, 0));           // 給任何意外重送機會
  assert.equal(postedProjects(rec.calls).length, 1, "未登入不得重送");
  assert.equal(h.els["#hero-idea"].value, "還沒登入的想法", "文字必須留在 textarea");
  assert.equal(h.els["#hero-start"].disabled, false, "按鈕必須復原");
  assert.equal(h.ctx.reloaded, false);
});

// --- shell.js：登出行為與登入 onSuccess 分流
function shellHarness(storage, fetchImpl) {
  const handlers = {};
  const logoutBtn = { addEventListener: (k, v) => { handlers[k] = v; }, hidden: false, dataset: {}, setAttribute() {}, focus() {}, remove() {} };
  const created = [];
  const winHandlers = {};
  const lsdata = new Map();
  const ctx = {
    console, setTimeout() {}, FormData: FormDataStub,
    document: {
      documentElement: { dataset: {}, lang: "" },
      getElementById: (id) => (id === "logout-btn" ? logoutBtn : null),
      querySelectorAll: () => [],
      addEventListener() {},
      createElement: () => { const el = new Element(); created.push(el); return el; },
      body: { appendChild() {} },
    },
    sessionStorage: storage,
    localStorage: { getItem: (k) => lsdata.get(k) ?? null, setItem: (k, v) => lsdata.set(k, v) },
    location: { pathname: "/studio", href: "", reload() { ctx.reloaded = true; } },
    window: { addEventListener: (k, v) => { (winHandlers[k] ||= []).push(v); } },
    fetch: fetchImpl,
  };
  ctx.reloaded = false;
  ctx.created = created;
  vm.createContext(ctx);
  vm.runInContext(ROUTE_SOURCE, ctx);  // F1-a：比照 base.html 載入順序
  vm.runInContext(SHELL_SOURCE, ctx);
  return { ctx, handlers };
}

const loginVia = async (mask) => {
  await mask.querySelector("#auth-login").handlers.submit({ preventDefault() {}, target: mask.querySelector("#auth-login") });
};

test("登出 → 清除舊版殘留 key（reach:hero-idea 與 reach:hero-idea:*）", async () => {
  const { data, storage } = mapStorage();
  data.set("reach:hero-idea", "舊版殘留");
  data.set("reach:hero-idea:anon", "命名空間方案殘留");
  data.set("reach:hero-idea:u5", "命名空間方案殘留");
  data.set("reach:other", "不得誤刪");
  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({}) }));
  assert.equal(typeof h.handlers.click, "function", "登出按鈕必須已綁事件");
  await h.handlers.click();
  assert.equal(data.has("reach:hero-idea"), false, "舊版 key 必須清除");
  assert.equal(data.has("reach:hero-idea:anon"), false, "舊命名空間 key 必須清除");
  assert.equal(data.has("reach:hero-idea:u5"), false, "舊命名空間 key 必須清除");
  assert.equal(data.get("reach:other"), "不得誤刪", "無關 key 不得誤刪");
  assert.equal(h.ctx.reloaded, true, "登出後仍應 reload");
});

test("登出且 sessionStorage 被禁用 → 不得拋錯，仍須完成登出流程", async () => {
  const blocked = { getItem() { throw new Error("SecurityError"); }, setItem() { throw new Error("SecurityError"); },
                    removeItem() { throw new Error("SecurityError"); } };
  const h = shellHarness(blocked, async () => ({ status: 200, ok: true, json: async () => ({}) }));
  await h.handlers.click();
  assert.equal(h.ctx.reloaded, true, "儲存不可用時登出仍應完成");
});

test("登入成功（無 onSuccess，選單／/login 頁）→ 照舊 location.reload", async () => {
  const { storage } = mapStorage();
  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({ user: { id: 5 } }) }));
  h.ctx.window.REACH.showAuth();  // 無 opts
  const mask = h.ctx.created.at(-1);
  await loginVia(mask);
  assert.equal(h.ctx.reloaded, true, "無 onSuccess 時登入後必須 reload");
});

test("登入成功（有 onSuccess）→ 呼叫 onSuccess 一次、不 reload、彈窗關閉", async () => {
  const { storage } = mapStorage();
  let called = 0;
  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({ user: { id: 5 } }) }));
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called++; } });
  const mask = h.ctx.created.at(-1);
  await loginVia(mask);
  assert.equal(called, 1, "登入成功必須呼叫 onSuccess");
  assert.equal(h.ctx.reloaded, false, "有 onSuccess 時不得 reload");
});

test("登入失敗 → 不呼叫 onSuccess、不 reload、顯示錯誤、文字流程不受影響", async () => {
  const { storage } = mapStorage();
  let called = 0;
  const h = shellHarness(storage, async () => ({ status: 401, ok: false, json: async () => ({ error: "帳號或密碼錯誤" }) }));
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called++; } });
  const mask = h.ctx.created.at(-1);
  await loginVia(mask);
  assert.equal(called, 0, "登入失敗不得呼叫 onSuccess");
  assert.equal(h.ctx.reloaded, false, "登入失敗不得 reload");
  const err = mask.querySelector("#auth-login").children[".auth-err"];
  assert.equal(err.hidden, false, "必須顯示錯誤訊息");
  assert.match(err.textContent, /帳號或密碼錯誤/);
});

// --- Codex S1.1 r5 finding 2：提交鎖；finding 3：token 隔離
const submitEv = (form) => ({ preventDefault() {}, target: form });

test("r6-f2：雙擊登入 → 只送 1 次登入、只呼叫 1 次 onSuccess（=只建 1 個專案）", async () => {
  const { storage } = mapStorage();
  let logins = 0, called = 0;
  const h = shellHarness(storage, async (path) => {
    if (path === "/api/auth/login") { logins++; return { status: 200, ok: true, json: async () => ({ user: { id: 5 } }) }; }
    return { status: 200, ok: true, json: async () => ({}) };
  });
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called++; } });  // onSuccess 模擬 start() 重送建立專案
  const mask = h.ctx.created.at(-1);
  const form = mask.querySelector("#auth-login");
  await Promise.all([form.handlers.submit(submitEv(form)), form.handlers.submit(submitEv(form))]);  // 雙擊
  assert.equal(logins, 1, "提交鎖必須讓雙擊只送 1 次登入");
  assert.equal(called, 1, "onSuccess 每個彈窗生命週期最多執行 1 次（=只建 1 個專案）");
  assert.equal(h.ctx.reloaded, false);
});

test("r6-f3：開彈窗 → 關閉 → 在途登入回應才回來 → 不觸發 callback、不 reload", async () => {
  const { storage } = mapStorage();
  let called = 0;
  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({ user: { id: 5 } }) }));
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called++; } });
  const mask = h.ctx.created.at(-1);
  const form = mask.querySelector("#auth-login");
  const pending = form.handlers.submit(submitEv(form));  // 送出中（在途回應）
  mask.handlers.click({ target: mask, id: "" });         // 使用者關閉彈窗
  await pending;                                          // 在途回應此時才回來
  assert.equal(called, 0, "已關閉彈窗的回應不得觸發建立專案");
  assert.equal(h.ctx.reloaded, false, "已關閉彈窗的回應不得 reload");
});

test("r6-f3：開第二個彈窗 → 第一個彈窗的回應不得觸發第二個的 callback", async () => {
  const { storage } = mapStorage();
  let called1 = 0, called2 = 0;
  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({ user: { id: 5 } }) }));
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called1++; } });
  const mask1 = h.ctx.created.at(-1);
  const form1 = mask1.querySelector("#auth-login");
  const pending1 = form1.handlers.submit(submitEv(form1));  // 彈窗一：送出中（在途回應）
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called2++; } });  // 開啟彈窗二（取代一）
  await pending1;  // 彈窗一的在途回應回來
  assert.equal(called1, 0, "舊彈窗回應不得觸發舊 callback");
  assert.equal(called2, 0, "舊彈窗回應不得誤用新彈窗的 callback");
  assert.equal(h.ctx.reloaded, false);
});

// --- Codex S1.1 r6 finding：跨彈窗登入序列化（D22）
test("r7-f6：跨彈窗登入序列化 — 前一個登入完整結束前，後到的登入不得送出", async () => {
  const { storage } = mapStorage();
  let called1 = 0, called2 = 0;
  const pending = [];  // 每個送出的登入請求一個 resolver，由測試控制回應時序
  const h = shellHarness(storage, () => new Promise((res) => pending.push(res)));
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called1++; } });
  const mask1 = h.ctx.created.at(-1);
  const form1 = mask1.querySelector("#auth-login");
  const p1 = form1.handlers.submit(submitEv(form1));           // A 登入送出（在途）
  await Promise.resolve();
  assert.equal(pending.length, 1, "A 的登入請求已送出");
  mask1.handlers.click({ target: mask1, id: "" });             // 關閉 A
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called2++; } });  // 開 B
  const mask2 = h.ctx.created.at(-1);
  const form2 = mask2.querySelector("#auth-login");
  const p2 = form2.handlers.submit(submitEv(form2));           // B 送出 → 必須排隊
  await Promise.resolve();
  assert.equal(pending.length, 1, "A 未完整結束前，B 的登入請求不得送出");
  pending[0]({ status: 200, ok: true, json: async () => ({ user: { id: 6 } }) });  // A 回應完成
  await p1;
  for (let i = 0; i < 5; i++) await Promise.resolve();         // 讓 B 的佇列接續執行
  assert.equal(pending.length, 2, "A 完整結束後，B 的登入請求才送出");
  pending[1]({ status: 200, ok: true, json: async () => ({ user: { id: 7 } }) });  // B 回應完成
  await p2;
  assert.equal(called1, 0, "A 的回應不得觸發 A 的 callback（彈窗已關閉）");
  assert.equal(called2, 1, "B 的 callback 在 B 自己的 session 下執行一次");
  assert.equal(h.ctx.reloaded, false);
});

test("r7-f6：排隊中的登入在其彈窗被關閉後 → 請求不送出、無 callback", async () => {
  const { storage } = mapStorage();
  let called = 0;
  const pending = [];
  const h = shellHarness(storage, () => new Promise((res) => pending.push(res)));
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called++; } });
  const mask1 = h.ctx.created.at(-1);
  const form1 = mask1.querySelector("#auth-login");
  const p1 = form1.handlers.submit(submitEv(form1));           // A 登入送出
  await Promise.resolve();                                     // 讓 A 的請求實際送出
  mask1.handlers.click({ target: mask1, id: "" });             // 關閉 A
  h.ctx.window.REACH.showAuth(false, { onSuccess: () => { called++; } });  // 開 B
  const mask2 = h.ctx.created.at(-1);
  const form2 = mask2.querySelector("#auth-login");
  const p2 = form2.handlers.submit(submitEv(form2));           // B 排隊中
  mask2.handlers.click({ target: mask2, id: "" });             // 關閉 B
  pending[0]({ status: 200, ok: true, json: async () => ({ user: { id: 6 } }) });  // A 完成
  await p1; await p2;
  for (let i = 0; i < 10; i++) await Promise.resolve();
  assert.equal(pending.length, 1, "B 已關閉 → B 的登入請求不送出");
  assert.equal(called, 0, "無任何 callback");
  assert.equal(h.ctx.reloaded, false);
});
