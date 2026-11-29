// fixture 執行的回歸測試（第五輪 P1-b：Codex 要求驗證 auto fixture 真的會執行）。
// 不連任何 server：導覽 35350 會被 context.route 攔截（guard 直接 abort、無網路封包），
// goto 應拋 net::ERR_FAILED。若 fixture tuple 寫錯（不執行），此測試會真的連 35350 並回 200 → 失敗。
"use strict";
const { test, expect } = require("./e2e.fixture.js");

test("fixture probe：isolationGuard auto fixture 生效——非隔離 host 導覽被攔截", async ({ page }) => {
  await expect(page.goto("http://127.0.0.1:35350/")).rejects.toThrow(/net::ERR_FAILED/);
});
