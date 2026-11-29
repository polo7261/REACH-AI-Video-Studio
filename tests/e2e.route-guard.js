// e2e egress 決策（WB-R01 finding 4 browser 層）：browser 與 APIRequestContext 共用同一套把關。
//
// 緩衝＋逐跳模式（第五輪 P1-a）：ctx.route 內**不**使用 route.continue()，也**不把 3xx 交回瀏覽器**
// —— Playwright 1.65 的 Chromium 對 redirected request 一律直接 Fetch.continueRequest、不會再進
// route handler（fulfill 307 也一樣），因此 redirect 必須在 handler 內逐跳處理：
//   - 每一跳：URL 合法 → host 屬隔離 server → marker 仍有效 → 才 route.fetch({ maxRedirects: 0 })；
//   - 3xx：解析 Location 重驗（非隔離 host → abort，POST body 從未外流）；
//     307/308 保留 method＋body，301/302/303 依瀏覽器語義轉 GET；
//   - 非 3xx 的最終回應才 fulfill({ response }) 交回頁面。
"use strict";

const { resolveIsolation } = require("./e2e.isolation-guard.js");

const MAX_HOPS = 6;

/**
 * 請求前的 egress 檢查：URL 合法、host 屬隔離 server、隔離標記仍有效。
 * 不合格 throw（呼叫端決定 abort / fail）。
 */
function assertEgressAllowed(rawUrl, baseHost, resolve = resolveIsolation) {
  let u;
  try {
    u = new URL(rawUrl);
  } catch {
    throw new Error(`[E2E] 非合法 URL：${rawUrl}`);
  }
  if (baseHost && u.host !== baseHost) throw new Error(`[E2E] 非隔離 host：${u.host}（基準 ${baseHost}）`);
  resolve();
  return u;
}

/**
 * BrowserContext route handler（緩衝＋逐跳）。opts：{ baseHost, resolveIsolation? }。
 */
async function guardedRoute(route, opts = {}) {
  const baseHost = opts.baseHost;
  const resolve = opts.resolveIsolation || resolveIsolation;
  let url = route.request().url();
  let method = route.request().method();
  let body = null;
  if (method !== "GET" && method !== "HEAD") body = route.request().postDataBuffer() ?? null;
  for (let hop = 0; hop < MAX_HOPS; hop++) {
    let u;
    try { u = new URL(url); } catch { return route.abort(); }
    try { assertEgressAllowed(u.href, baseHost, resolve); } catch { return route.abort(); }
    let resp;
    try {
      resp = await route.fetch({ url, method, maxRedirects: 0, ...(body ? { data: body } : {}) });
    } catch {
      return route.abort();
    }
    const status = resp.status();
    if (status < 300 || status >= 400) return route.fulfill({ response: resp });
    // 3xx：在 handler 內逐跳處理，不交回瀏覽器（redirected request 不會再進 handler）
    let target;
    try { target = new URL(resp.headers()["location"] || "", u); } catch { return route.abort(); }
    try { assertEgressAllowed(target.href, baseHost, resolve); } catch { return route.abort(); }
    if (status === 301 || status === 302 || status === 303) {
      method = "GET";
      body = null;
    }
    url = target.href;
  }
  return route.abort(); // redirect 迴圈／超過上限：fail-closed
}

/**
 * APIRequestContext（auth-setup / spec 的 api() helper）版本：同套檢查＋maxRedirects:0。
 * opts：{ baseHost?, resolveIsolation?, ...requestOptions }。
 */
async function guardedApiCall(request, method, rawUrl, opts = {}) {
  const { baseHost, resolveIsolation: resolve, ...rest } = opts;
  assertEgressAllowed(rawUrl, baseHost, resolve || resolveIsolation);
  return request.fetch(rawUrl, { method, maxRedirects: 0, ...rest });
}

module.exports = { assertEgressAllowed, guardedRoute, guardedApiCall, MAX_HOPS };
