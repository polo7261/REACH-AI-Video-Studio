// 外掛登入牆（feat/plugin-login-wall）E2E——匿名側，隔離 server（同 e2e_route_fix.spec.js 規格）。
// 案：
//   1) 外掛入口頁面未登入可瀏覽；生成 API 未登入回 401 login_required（error 字串保留）。
//   2) 未登入在首頁 hero 觸發生成（POST /api/projects）→ 401 → 登入彈窗 → 登入成功 →
//      原地自動重送同一請求一次 → 專案建立成功。
//   3) 未登入 → 彈窗內註冊 → 202 pending → 行內提示「已送出申請…」、不關彈窗、不重送。
// 執行：
//   E2E_BASE_URL=http://127.0.0.1:35352 E2E_DATA_DIR=/tmp/loginwall-e2e-data \
//   REACH_E2E_EMAIL=... REACH_E2E_PASSWORD=... \
//   node_modules/.bin/playwright test --project=loginwall
const { expect } = require("@playwright/test");
const { test } = require("./e2e.fixture.js");
const fs = require("fs");
const path = require("path");

const BASE = process.env.E2E_BASE_URL;
const SHOTS = path.join(process.env.HOME || "/Users/sky", "Pictures", "loginwall-e2e");

test("外掛入口頁面未登入可瀏覽（200），生成 API 未登入回 401 login_required", async ({ request }) => {
  // 頁面本身 public 可瀏覽（/plugin、/plugins/*、/libtv→/plugin）
  for (const p of ["/plugin", "/plugins/blender", "/plugins/each-cli"]) {
    const r = await request.get(p);
    expect(r.status(), `${p} 應 public`).toBe(200);
  }
  // 生成類 API 未登入：401＋結構化 body（error 字串保留，新增 code/login_url）
  const r = await request.post("/api/projects", { data: { idea: "登入牆探測" } });
  expect(r.status()).toBe(401);
  const body = await r.json();
  expect(body.error).toBe("請先登入");           // 既有字串不變（Blender addon 向下相容）
  expect(body.code).toBe("login_required");       // 前端以 code 判斷
  expect(body.login_url).toMatch(/^\/login\?next=/);
});

test("未登入點生成 → 彈窗 → 登入 → 自動重送成功", async ({ page }) => {
  await page.goto(`${BASE}/`);
  await page.fill("#hero-idea", "夜市小吃的 12 秒廣告（登入牆 E2E）");
  const genReq = page.waitForRequest((r) => r.url().includes("/api/projects") && r.method() === "POST");
  await page.click("#hero-start");
  await genReq;
  // 401 → 登入彈窗（不整頁跳轉）
  const pop = page.locator(".auth-pop");
  await expect(pop).toBeVisible();
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, "01-anonymous-generate-modal.png") });
  // 彈窗內登入既有 active 帳號 → onSuccess → 原地重送 POST /api/projects 一次
  const resend = page.waitForRequest((r) => r.url().includes("/api/projects") && r.method() === "POST", { timeout: 15000 });
  await pop.locator('#auth-login input[name="email"]').fill(process.env.REACH_E2E_EMAIL);
  await pop.locator('#auth-login input[name="password"]').fill(process.env.REACH_E2E_PASSWORD);
  await pop.locator('#auth-login button[type="submit"]').click();
  const req2 = await resend;
  expect(req2.headers()["x-expected-user"]).toBeTruthy();  // home.js hero 的重送特徵
  // 重送成功：跳到 /studio?pid=…（專案已建立）
  await page.waitForURL(/\/studio\?pid=/, { timeout: 15000 });
  await page.screenshot({ path: path.join(SHOTS, "02-login-resend-success.png") });
});

test("未登入註冊待核准帳號 → 行內提示、不重送", async ({ page }) => {
  await page.goto(`${BASE}/`);
  await page.fill("#hero-idea", "待核准帳號的生成嘗試（登入牆 E2E）");
  await page.click("#hero-start");
  const pop = page.locator(".auth-pop");
  await expect(pop).toBeVisible();
  // 切到註冊分頁
  await pop.locator('[data-swap="reg"]').click();
  const email = `loginwall-pending+${Date.now()}@example.com`;
  await pop.locator('#auth-reg input[name="display_name"]').fill("Pending E2E");
  await pop.locator('#auth-reg input[name="email"]').fill(email);
  await pop.locator('#auth-reg input[name="password"]').fill("correct-horse-battery-pending");
  await pop.locator('#auth-reg button[type="submit"]').click();
  // 行內提示（.auth-err 顯示 202 的 message）、彈窗仍開、無重送（仍在首頁）
  const err = pop.locator('#auth-reg .auth-err');
  await expect(err).toBeVisible();
  await expect(err).toContainText(/已送出申請|管理員核准/);
  await expect(pop).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`^${BASE.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}/?$`));
  await page.screenshot({ path: path.join(SHOTS, "03-pending-inline-no-resend.png") });
});
