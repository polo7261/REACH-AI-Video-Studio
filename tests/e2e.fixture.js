// e2e fixtures（WB-R01 finding 4 / 第四輪 P1-b）：所有 e2e spec 共用的 test 物件。
// isolationGuard 為**獨立命名**的 auto fixture——正確 tuple 形式 `[async fn, { auto: true }]`
// （`[{}, fn, { auto: true }]` 三元素會被 FixturePool 解析成普通陣列值、handler 不執行）。
// 每個測試的 context 一律先註冊 egress guard；marker 在 fixture 執行期重新解析（隨時失效隨時擋）。
"use strict";
const { test: base, expect } = require("@playwright/test");
const { resolveIsolation } = require("./e2e.isolation-guard.js");
const { guardedRoute } = require("./e2e.route-guard.js");

const test = base.extend({
  isolationGuard: [async ({ context }, use) => {
    const iso = resolveIsolation(); // 執行期驗證：位址合法、非正式服務、marker 存在且一致
    await context.route("**/*", (route) => guardedRoute(route, { baseHost: new URL(iso.url).host }));
    await use();
  }, { auto: true }],
});

module.exports = { test, expect };
