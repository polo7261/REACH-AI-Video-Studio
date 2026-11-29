// S1-R2-B1 回歸：sessionStorage 被瀏覽器禁用時，home.js 不得中斷初始化；
// 草稿還原／暫存／清除在儲存可用時仍運作。
// S1-F1 回歸：登出必須清除未送出的 hero 草稿（草稿不綁使用者，不清除會跨帳號殘留）。
//   node --test tests/test_home_draft_storage.js
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const vm = require("vm");

const SOURCE = fs.readFileSync("static/home.js", "utf8");
const SHELL_SOURCE = fs.readFileSync("static/shell.js", "utf8");

class Element {
  constructor() { this.value = ""; this.handlers = {}; this.children = {}; }
  addEventListener(k, v) { this.handlers[k] = v; }
  setAttribute() {} focus() {} remove() {} appendChild() {}
  querySelector(k) { return (this.children[k] ||= new Element()); }
}

function harness(storage, fetchImpl) {
  const els = Object.fromEntries(["#hero-idea", "#hero-start", "#model-strip", "#recent"].map((k) => [k, new Element()]));
  const ctx = {
    console, setTimeout() {},
    document: { querySelector: (s) => els[s], querySelectorAll: () => [], getElementById: () => null, createElement: () => new Element(), body: { appendChild() {} } },
    sessionStorage: storage,
    localStorage: { getItem: () => null, setItem() {} },
    location: { pathname: "/", href: "", reload() {} },
    window: { REACH: { t: (x) => x, showAuth() {}, onLang() {} } },
    fetch: fetchImpl,
  };
  vm.createContext(ctx);
  vm.runInContext(SOURCE, ctx);
  return { ctx, els };
}

test("sessionStorage 禁用（讀寫清除皆拋 SecurityError）→ 初始化完成且事件已註冊", () => {
  const blocked = { getItem() { throw new Error("SecurityError: storage is disabled"); },
                    setItem() { throw new Error("SecurityError: storage is disabled"); },
                    removeItem() { throw new Error("SecurityError: storage is disabled"); } };
  const h = harness(blocked, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) }));
  assert.equal(typeof h.els["#hero-start"].handlers.click, "function", "「開始創作」事件必須已註冊");
  assert.equal(h.els["#hero-idea"].value, "");
});

test("儲存可用 → reload 後草稿還原；建立成功後清除並導向 /studio", async () => {
  const data = new Map();
  const storage = { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k) };
  let h = harness(storage, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) }));
  h.els["#hero-idea"].value = "unsent draft";
  h.els["#hero-idea"].handlers.input();
  assert.equal(data.get("reach:hero-idea"), "unsent draft");
  h = harness(storage, async () => ({ status: 200, ok: true, json: async () => ({ projects: [] }) })); // 模擬 reload
  assert.equal(h.els["#hero-idea"].value, "unsent draft", "草稿應被還原");
  h.els["#hero-idea"].value = "新的想法";
  h.els["#hero-idea"].handlers.input();
  h = harness(storage, async (path, options) => {
    assert.equal(options.headers["X-Requested-With"], "fetch");
    return { status: 200, ok: true, json: async () => ({ plan: { id: "aaaaaaaaaa" } }) };
  });
  await h.els["#hero-start"].handlers.click();
  assert.equal(h.ctx.location.href, "/studio?pid=aaaaaaaaaa");
  assert.equal(data.has("reach:hero-idea"), false, "建立成功後應清除草稿");
});

// --- S1-F1：登出必須清除 hero 草稿（草稿不綁使用者；不清除會讓下一位登入者看到前一位的輸入）
function shellHarness(storage, fetchImpl) {
  const handlers = {};
  const logoutBtn = { addEventListener: (k, v) => { handlers[k] = v; }, hidden: false, dataset: {}, setAttribute() {}, focus() {}, remove() {} };
  const ctx = {
    console, setTimeout() {},
    document: {
      documentElement: { dataset: {}, lang: "" },
      getElementById: (id) => (id === "logout-btn" ? logoutBtn : null),
      querySelectorAll: () => [],
      addEventListener() {},
      createElement: () => ({ style: {}, setAttribute() {}, appendChild() {}, addEventListener() {}, querySelector: () => null, remove() {} }),
      body: { appendChild() {} },
    },
    sessionStorage: storage,
    localStorage: { getItem: () => null, setItem() {} },
    location: { pathname: "/studio", href: "", reload() { ctx.reloaded = true; } },
    window: {},
    fetch: fetchImpl,
  };
  ctx.reloaded = false;
  vm.createContext(ctx);
  vm.runInContext(SHELL_SOURCE, ctx);
  return { ctx, handlers };
}

test("登出 → 清除 reach:hero-idea 草稿（下一位登入者不得看到前一位的未送出輸入）", async () => {
  const data = new Map([["reach:hero-idea", "前一位使用者的未送出想法"]]);
  const storage = { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k) };
  const h = shellHarness(storage, async () => ({ status: 200, ok: true, json: async () => ({}) }));
  assert.equal(typeof h.handlers.click, "function", "登出按鈕必須已綁事件");
  await h.handlers.click();
  assert.equal(data.has("reach:hero-idea"), false, "登出後草稿必須清除");
  assert.equal(h.ctx.reloaded, true, "登出後仍應 reload");
});

test("登出且 sessionStorage 被禁用 → 不得拋錯，仍須完成登出流程", async () => {
  const blocked = { getItem() { throw new Error("SecurityError: storage is disabled"); },
                    setItem() { throw new Error("SecurityError: storage is disabled"); },
                    removeItem() { throw new Error("SecurityError: storage is disabled"); } };
  const h = shellHarness(blocked, async () => ({ status: 200, ok: true, json: async () => ({}) }));
  await h.handlers.click();
  assert.equal(h.ctx.reloaded, true, "儲存不可用時登出仍應完成");
});
