// M3 UI hotfix：行為斷言（不只靠截圖）——
//   1. /director 列表頁：工作區 toBeHidden；有專案時空狀態 toBeHidden。
//   2. /director/<dp_id>：列表 toBeHidden、工作區 toBeVisible；每個 tab 只有該 pane 可見。
//   3. 卡片標題 color 與卡片 background 不同（按鈕樣式不得蓋掉文字色）。
//   4. 頂部列（.topbar）背景不透明（捲動時內容不得透出）。
// 執行：export E2E_BASE_URL=... E2E_DATA_DIR=... && npx playwright test --project=directorv3vis
"use strict";
const { test, expect } = require("@playwright/test");

const DESKTOP = { width: 1280, height: 800 };

let shared = null;
async function seedProject(request) {
  if (shared) return shared;
  const lr = await request.get("/api/director/projects");
  expect(lr.ok()).toBeTruthy();
  for (const p of ((await lr.json()).projects || [])) {
    if (p.title === "V3 E2E 導演專案") { shared = p; return shared; }
  }
  const r = await request.post("/api/director/projects", { data: { title: "V3 E2E 導演專案" } });
  expect(r.ok()).toBeTruthy();
  shared = (await r.json()).project;
  return shared;
}

test.describe.serial("director v3 可見性行為（M3 UI hotfix）", () => {
  test("列表頁：工作區隱藏、空狀態隱藏、卡片文字與背景對比、頂部列不透明", async ({ page, request }) => {
    const dp = await seedProject(request);
    await page.setViewportSize(DESKTOP);
    await page.goto("/director");
    await expect(page.locator("#dv3-list")).toBeVisible();
    await expect(page.locator("#dv3-ws")).toBeHidden();
    await expect(page.locator("#dv3-cards .dv3-card").first()).toBeVisible();
    // 有專案 → 空狀態必須隱藏（修正前 .hidden 無規則 → 永遠顯示）
    await expect(page.locator("#dv3-empty")).toBeHidden();

    // 卡片標題 color ≠ 卡片背景（修正前按鈕樣式蓋掉：白字＋accent 底）
    const contrast = await page.locator(".dv3-card").first().evaluate((el) => {
      const cardBg = getComputedStyle(el).backgroundColor;
      const h3Color = getComputedStyle(el.querySelector("h3")).color;
      const parse = (c) => {
        const v = (c.match(/\d+(\.\d+)?/g) || ["0", "0", "0", "1"]).map(Number);
        return [v[0] || 0, v[1] || 0, v[2] || 0, v.length > 3 ? v[3] : 1];
      };
      const [r1, g1, b1, a1] = parse(h3Color);
      const [r2, g2, b2, a2] = parse(cardBg);
      const dist = Math.abs(r1 - r2) + Math.abs(g1 - g2) + Math.abs(b1 - b2);
      return { cardBg, h3Color, dist, opaque: a1 >= 0.99 };
    });
    expect(contrast.opaque, `標題色須不透明：${contrast.h3Color}`).toBe(true);
    expect(contrast.dist, `標題色(${contrast.h3Color})與卡片底(${contrast.cardBg})須有對比`).toBeGreaterThan(60);

    // 頂部列背景不透明（修正前 color-mix 88% → 捲動透出）
    const topbarBg = await page.locator(".topbar").evaluate(
      (el) => getComputedStyle(el).backgroundColor);
    const am = topbarBg.match(/\/\s*([\d.]+)\s*\)/);  // color()/rgba 的 alpha；rgb() 無 → 不透明
    const alpha = am ? Number(am[1]) : 1;
    expect(alpha, `topbar 背景須不透明：${topbarBg}`).toBe(1);

    // 進工作區：列表隱藏、工作區可見
    await page.goto(`/director/${dp.id}`);
    await expect(page.locator("#dv3-ws")).toBeVisible();
    await expect(page.locator("#dv3-list")).toBeHidden();
  });

  test("工作區 tabs 互斥：每個 tab 只有該 pane 可見、其餘隱藏", async ({ page, request }) => {
    const dp = await seedProject(request);
    await page.setViewportSize(DESKTOP);
    await page.goto(`/director/${dp.id}`);
    await expect(page.locator("#dv3-ws")).toBeVisible();
    const tabs = ["chat", "script", "shots", "cast", "preview", "import", "diff"];
    for (const tab of tabs) {
      await page.click(`[data-tab="${tab}"]`);
      await expect(page.locator(`#dv3-pane-${tab}`)).toBeVisible();
      const others = tabs.filter((t) => t !== tab);
      for (const t of others) {
        await expect(page.locator(`#dv3-pane-${t}`)).toBeHidden();
      }
    }
  });
});
