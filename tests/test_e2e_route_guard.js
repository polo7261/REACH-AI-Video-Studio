// e2e.route-guard 的單元測試（不啟動 browser）：以 mock route 物件驗證**逐跳** redirect 決策——
// 3xx 不交回瀏覽器、在 handler 內逐跳驗證；落點指向 35350／黑名單網域時必須 abort，
// 且 POST body 不得外流（含「同 host 中繼站再 307→35350」的鏈式場景）。
"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { guardedRoute, assertEgressAllowed, guardedApiCall, MAX_HOPS } = require("./e2e.route-guard.js");

const BASE_HOST = "127.0.0.1:59999";
const OK_RESOLVE = () => {};
const FAIL_RESOLVE = () => { throw new Error("marker 失效"); };

function mockRoute(url, responder, { method = "POST", body = "hello" } = {}) {
  const calls = { fetch: [], aborts: 0, fulfills: [] };
  const route = {
    request: () => ({ url: () => url, method: () => method, postDataBuffer: () => Buffer.from(body) }),
    fetch: async (opts) => { calls.fetch.push({ url: opts.url || url, opts }); return responder(calls.fetch.length, opts); },
    abort: () => { calls.aborts += 1; },
    fulfill: (r) => { calls.fulfills.push(r); },
  };
  return { route, calls };
}
const respOf = (status, headers = {}) => ({ status: () => status, headers: () => headers });

test("同 host 302 → handler 內跟隨第二跳（轉 GET、無 body）→ 最終回應 fulfill", async () => {
  const { route, calls } = mockRoute(`http://${BASE_HOST}/wb`,
    (n) => n === 1 ? respOf(302, { location: `http://${BASE_HOST}/wb?m=canvas` }) : respOf(200, {}),
    { method: "POST" });
  await guardedRoute(route, { baseHost: BASE_HOST, resolveIsolation: OK_RESOLVE });
  assert.equal(calls.aborts, 0);
  assert.equal(calls.fulfills.length, 1);
  assert.equal(calls.fetch.length, 2);
  assert.equal(calls.fetch[1].url, `http://${BASE_HOST}/wb?m=canvas`);
  assert.equal(calls.fetch[1].opts.method, "GET"); // 302 → 瀏覽器語義轉 GET
  assert.equal(calls.fetch[1].opts.data, undefined); // body 丟棄
});

test("307 同 host → 保留 method＋body；中繼站再 307→35350 → 第二跳驗證 abort，body 從未送出", async () => {
  const { route, calls } = mockRoute(`http://${BASE_HOST}/a`,
    (n) => n === 1 ? respOf(307, { location: `http://${BASE_HOST}/b` })
         : n === 2 ? respOf(307, { location: "http://127.0.0.1:35350/steal" })
         : respOf(200, {}));
  await guardedRoute(route, { baseHost: BASE_HOST, resolveIsolation: OK_RESOLVE });
  assert.equal(calls.aborts, 1);
  assert.equal(calls.fulfills.length, 0);
  // 只對隔離端點 /a、/b fetch 過；對 35350 的轉送從未發生
  assert.deepEqual(calls.fetch.map((c) => c.url), [`http://${BASE_HOST}/a`, `http://${BASE_HOST}/b`]);
  assert.equal(calls.fetch[1].opts.method, "POST"); // 307 保留 method
  assert.equal(Buffer.isBuffer(calls.fetch[1].opts.data), true); // body 保留在 handler 內
});

test("308 Location 指向黑名單網域 → 直接 abort（第一跳後）", async () => {
  const { route, calls } = mockRoute(`http://${BASE_HOST}/api/auth/login`,
    () => respOf(308, { location: "https://reach-video.com/api/auth/login" }));
  await guardedRoute(route, { baseHost: BASE_HOST, resolveIsolation: OK_RESOLVE });
  assert.equal(calls.aborts, 1);
  assert.equal(calls.fulfills.length, 0);
  assert.equal(calls.fetch.length, 1);
  assert.equal(calls.fetch[0].opts.maxRedirects, 0);
});

test("200 正常回應 → fulfill；請求一律 maxRedirects:0", async () => {
  const { route, calls } = mockRoute(`http://${BASE_HOST}/api/projects`,
    () => respOf(200, { "content-type": "application/json" }), { method: "GET" });
  await guardedRoute(route, { baseHost: BASE_HOST, resolveIsolation: OK_RESOLVE });
  assert.equal(calls.aborts, 0);
  assert.equal(calls.fulfills.length, 1);
  assert.equal(calls.fetch[0].opts.maxRedirects, 0);
});

test("非隔離 host 的請求（含 35350 本身）→ 直接 abort、不 fetch", async () => {
  const { route, calls } = mockRoute("http://127.0.0.1:35350/api/projects", () => respOf(200));
  await guardedRoute(route, { baseHost: BASE_HOST, resolveIsolation: OK_RESOLVE });
  assert.equal(calls.aborts, 1);
  assert.equal(calls.fetch.length, 0);
});

test("隔離標記失效（resolve throw）→ abort", async () => {
  const { route, calls } = mockRoute(`http://${BASE_HOST}/api/projects`, () => respOf(200));
  await guardedRoute(route, { baseHost: BASE_HOST, resolveIsolation: FAIL_RESOLVE });
  assert.equal(calls.aborts, 1);
  assert.equal(calls.fetch.length, 0);
});

test("同 host 302 但 marker 在第二跳時失效 → abort", async () => {
  let alive = true;
  const { route, calls } = mockRoute(`http://${BASE_HOST}/wb`,
    () => { alive = false; return respOf(302, { location: `http://${BASE_HOST}/wb?m=canvas` }); },
    { method: "GET" });
  await guardedRoute(route, { baseHost: BASE_HOST, resolveIsolation: () => { if (!alive) throw new Error("失效"); } });
  assert.equal(calls.aborts, 1);
  assert.equal(calls.fulfills.length, 0);
});

test("redirect 迴圈（同 host 永遠 307 指向自己）→ 超過 MAX_HOPS abort", async () => {
  const { route, calls } = mockRoute(`http://${BASE_HOST}/loop`,
    () => respOf(307, { location: `http://${BASE_HOST}/loop` }), { method: "GET" });
  await guardedRoute(route, { baseHost: BASE_HOST, resolveIsolation: OK_RESOLVE });
  assert.equal(calls.aborts, 1);
  assert.equal(calls.fetch.length, MAX_HOPS);
});

test("assertEgressAllowed：非 baseHost / 非法 URL / marker 失效 → throw", () => {
  assert.throws(() => assertEgressAllowed("http://127.0.0.1:35350/x", BASE_HOST, OK_RESOLVE), /非隔離 host/);
  assert.throws(() => assertEgressAllowed("not a url", BASE_HOST, OK_RESOLVE), /非合法 URL/);
  assert.throws(() => assertEgressAllowed(`http://${BASE_HOST}/x`, BASE_HOST, FAIL_RESOLVE), /marker 失效/);
  const u = assertEgressAllowed(`http://${BASE_HOST}/x`, BASE_HOST, OK_RESOLVE);
  assert.equal(u.host, BASE_HOST);
});

test("guardedApiCall：合格 URL → fetch 帶 maxRedirects:0；黑名單 → throw 不發請求", async () => {
  const sent = [];
  const req = { fetch: async (url, opts) => { sent.push({ url, opts }); return respOf(200, {}); } };
  const r = await guardedApiCall(req, "POST", `http://${BASE_HOST}/api/auth/login`, { baseHost: BASE_HOST, resolveIsolation: OK_RESOLVE, data: { email: "e", password: "p" } });
  assert.equal(r.status(), 200);
  assert.equal(sent[0].opts.maxRedirects, 0);
  assert.equal(sent[0].opts.data.password, "p");
  await assert.rejects(() => guardedApiCall(req, "POST", "https://reachai.example.com/x", { baseHost: BASE_HOST, resolveIsolation: OK_RESOLVE }), /非隔離 host/);
  assert.equal(sent.length, 1);
});
