// 登入／註冊彈窗互動修正 E2E（fix/auth-modal-interaction）——隔離 server（同 e2e_loginwall.spec.js 規格）。
// 驗收對應：
//   1) 點外部遮罩 10 次與按 ESC → 彈窗保持開啟（桌機＋行動）。
//   2) 誤觸背景 → 已輸入的 Email／密碼不消失。
//   3) 登入失敗 → 錯誤提示＋輸入保留＋按鈕恢復，可直接重新提交成功。
//   4) 登入成功 → 彈窗自動關閉並恢復既有流程（hero 原地重送 → /studio?pid=）。
//   5) 「稍後再說」→ 正常關窗（不得取得未授權功能：無重送、無登入態）；密碼不殘留 storage。
//   6) 開啟期間鎖定背景捲動；關閉後恢復。
//   7) 焦點陷阱：Tab／Shift+Tab 循環不出彈窗。
//   8) Google OAuth 失敗回跳（auth_error）→ 登入彈窗恢復（隔離 server 未設定 Google＝失敗路徑）。
// 執行：
//   E2E_BASE_URL=http://127.0.0.1:<隔離port> E2E_DATA_DIR=<隔離data目錄> \
//   REACH_E2E_EMAIL=... REACH_E2E_PASSWORD=... \
//   node_modules/.bin/playwright test --project=auth-modal --project=auth-modal-mobile
"use strict";
const { expect } = require("@playwright/test");
const { test } = require("./e2e.fixture.js");

const BASE = process.env.E2E_BASE_URL;

// 開彈窗：匿名在首頁 hero 觸發生成 → 401 → 登入彈窗（外掛登入牆既有流程）
async function openAuthModal(page, idea) {
  await page.goto(`${BASE}/`);
  await page.waitForLoadState("networkidle");  // 等 home.js 掛好 hero 事件再點
  await page.fill("#hero-idea", idea);
  await page.click("#hero-start");
  const pop = page.locator(".auth-pop");
  await expect(pop).toBeVisible();
  return pop;
}

test("點遮罩 10 次與按 ESC 皆不關彈窗，誤觸背景輸入不消失，焦點困在彈窗內", async ({ page }) => {
  const pop = await openAuthModal(page, "夜市小吃的 12 秒廣告（auth modal E2E）");
  // 遮罩左上角（彈窗外）連點 10 次
  for (let i = 0; i < 10; i++) await page.mouse.click(8, 8);
  await expect(pop).toBeVisible();
  // 先輸入帳密再誤觸背景 → 輸入保留
  await pop.locator('#auth-login input[name="email"]').fill("keep@example.com");
  await pop.locator('#auth-login input[name="password"]').fill("keep-password-123");
  await page.mouse.click(8, 8);
  await expect(pop).toBeVisible();
  await expect(pop.locator('#auth-login input[name="email"]')).toHaveValue("keep@example.com");
  await expect(pop.locator('#auth-login input[name="password"]')).toHaveValue("keep-password-123");
  // ESC 數次 → 仍開
  for (let i = 0; i < 3; i++) await page.keyboard.press("Escape");
  await expect(pop).toBeVisible();
  // 焦點陷阱：Tab 12 次仍在彈窗內
  await pop.locator('#auth-login input[name="email"]').focus();
  for (let i = 0; i < 12; i++) await page.keyboard.press("Tab");
  expect(await page.evaluate(() => !!document.activeElement.closest(".auth-pop"))).toBeTruthy();
  // 註冊分頁：遮罩／ESC 同樣不關（同一彈窗實例）
  await pop.locator('[data-swap="reg"]').click();
  for (let i = 0; i < 5; i++) await page.mouse.click(8, 8);
  await page.keyboard.press("Escape");
  await expect(pop).toBeVisible();
});

test("彈窗開啟期間鎖定背景捲動，「稍後再說」關窗後恢復捲動與未授權狀態", async ({ page }) => {
  await page.goto(`${BASE}/`);
  await page.waitForLoadState("networkidle");  // 等內容渲染完，頁面高度才穩定
  // 前置：頁面可捲動（要在開彈窗前驗——body position:fixed 會壓掉 document 高度）
  expect(await page.evaluate(() => document.documentElement.scrollHeight > window.innerHeight + 100)).toBeTruthy();
  await page.fill("#hero-idea", "捲動鎖定測試（auth modal E2E）");
  await page.click("#hero-start");
  const pop = page.locator(".auth-pop");
  await expect(pop).toBeVisible();
  await page.mouse.wheel(0, 600);
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => window.scrollY)).toBe(0);  // 背景捲動被鎖
  expect(await page.evaluate(() => document.body.style.position)).toBe("fixed");
  await pop.locator("#auth-later").click();
  await expect(pop).toHaveCount(0);  // 彈窗關閉
  expect(await page.evaluate(() => document.body.style.position)).not.toBe("fixed");
  await page.mouse.wheel(0, 600);
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);  // 捲動恢復
  // 未授權：無重送、未建立專案（稍後再說＝明確取消）
  const url = page.url();
  expect(url).not.toMatch(/\/studio\?pid=/);
});

test("「稍後再說」關窗後重新開啟：表單為空，密碼不殘留 storage", async ({ page }) => {
  const pop = await openAuthModal(page, "敏感欄位清除測試（auth modal E2E）");
  await pop.locator('#auth-login input[name="email"]').fill("later@example.com");
  await pop.locator('#auth-login input[name="password"]').fill("super-secret-never-store");
  await pop.locator("#auth-later").click();
  await expect(pop).toHaveCount(0);
  const leaked = await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]));
  expect(leaked).not.toContain("super-secret-never-store");
  expect(leaked).not.toContain("later@example.com");
  // 重新觸發 401 彈窗 → 全新空表單
  await page.click("#hero-start");
  const pop2 = page.locator(".auth-pop");
  await expect(pop2).toBeVisible();
  await expect(pop2.locator('#auth-login input[name="email"]')).toHaveValue("");
  await expect(pop2.locator('#auth-login input[name="password"]')).toHaveValue("");
});

test("登入失敗保留輸入與錯誤提示，可直接重新提交並成功關窗恢復流程", async ({ page }) => {
  const pop = await openAuthModal(page, "登入失敗重試測試（auth modal E2E）");
  await pop.locator('#auth-login input[name="email"]').fill(process.env.REACH_E2E_EMAIL);
  await pop.locator('#auth-login input[name="password"]').fill("definitely-wrong-password");
  await pop.locator('#auth-login button[type="submit"]').click();
  const err = pop.locator('#auth-login .auth-err');
  await expect(err).toBeVisible();  // 錯誤提示
  // 輸入保留（不因失敗清空）
  await expect(pop.locator('#auth-login input[name="email"]')).toHaveValue(process.env.REACH_E2E_EMAIL);
  // 按鈕恢復可用（Loading 結束），可直接重新提交
  const btn = pop.locator('#auth-login button[type="submit"]');
  await expect(btn).toBeEnabled();
  const resend = page.waitForRequest((r) => r.url().includes("/api/projects") && r.method() === "POST", { timeout: 15000 });
  await pop.locator('#auth-login input[name="password"]').fill(process.env.REACH_E2E_PASSWORD);
  await btn.click();
  await resend;  // onSuccess 原地重送（既有流程）
  await page.waitForURL(/\/studio\?pid=/, { timeout: 15000 });
  await expect(page.locator(".auth-pop")).toHaveCount(0);  // 登入成功自動關窗
});

test("Google OAuth 失敗回跳 → 登入彈窗恢復（隔離 server 未設定 Google＝失敗路徑）", async ({ page }) => {
  const pop = await openAuthModal(page, "OAuth 失敗恢復測試（auth modal E2E）");
  // 1) 按鈕觸發 /oauth/login/google/web；未設定 GOOGLE_CLIENT_ID → 302（伺服器契約，
  //    pytest test_google_web_login.py 亦覆蓋）。注意：egress guard 會在 route handler
  //    內逐跳消化 302（fulfill 最終回應、瀏覽器 URL 不變），故前端恢復契約改以回跳網址直接驗。
  const [resp] = await Promise.all([
    page.waitForResponse((r) => r.url().includes("/oauth/login/google/web"), { timeout: 15000 }),
    pop.locator("[data-google]").click(),
  ]);
  expect(resp.url()).toContain("/oauth/login/google/web");
  expect(resp.ok()).toBeTruthy();  // guard 已在 handler 內消化 302 並 fulfill 最終回應；
                                   // 302 契約由 pytest test_google_web_login.py 覆蓋
  // 2) 回跳頁（?auth_error=…）→ toast 提示＋登入彈窗恢復（可重試或改 Email 登入）
  await page.goto(`${BASE}/?auth_error=google_cancelled`);
  await expect(page.locator('[role="status"]')).toContainText(/Google/, { timeout: 15000 });  // 錯誤提示 toast
  await expect(page.locator(".auth-pop")).toBeVisible();  // 彈窗恢復
  // 3) 成功回跳（?auth=google_ok）→ 只顯示 toast、不開彈窗（使用者已登入）
  await page.goto(`${BASE}/?auth=google_ok`);
  await expect(page.locator('[role="status"]')).toContainText(/已用 Google 帳號登入/, { timeout: 15000 });
  await expect(page.locator(".auth-pop")).toHaveCount(0);
});
