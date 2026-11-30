// 外掛登入牆（feat/plugin-login-wall）——已登入側。
// 已登入（storageState）在首頁 hero 觸發生成 → 直接成功跳 /studio，全程不出現 auth 彈窗。
const { expect } = require("@playwright/test");
const { test } = require("./e2e.fixture.js");
const fs = require("fs");
const path = require("path");

const BASE = process.env.E2E_BASE_URL;
const SHOTS = path.join(process.env.HOME || "/Users/sky", "Pictures", "loginwall-e2e");

test("已登入點生成 → 直接成功、不出現彈窗", async ({ page }) => {
  await page.goto(`${BASE}/`);
  await page.fill("#hero-idea", "已登入直接生成（登入牆 E2E）");
  await page.click("#hero-start");
  await page.waitForURL(/\/studio\?pid=/, { timeout: 15000 });
  await expect(page.locator(".auth-pop")).toHaveCount(0);
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, "04-Already-logged-in-no-popup.png") });
});
