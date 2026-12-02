// AI Director V3（M3）E2E：Desktop 1280×800／Mobile 390×844 × Light/Dark 截圖比對。
//
// 前置（同 e2e_workbench）：隔離 server（獨立 data 目錄＋reach_iam_test）＋ e2e 測試帳號；
//   export E2E_BASE_URL=http://127.0.0.1:<port> E2E_DATA_DIR=<隔離data目錄>
//   npx playwright test tests/e2e_director_v3.spec.js --project=directorv3
// 截圖基線更新：npx playwright test tests/e2e_director_v3.spec.js --update-snapshots
//
// 不打付費模型；內容由 API 佈建。workers=1＋單一共用專案（固定標題）＋遮罩隨機 id／時間戳，
// 讓 toHaveScreenshot 基線穩定。
const { test, expect } = require("@playwright/test");

const DESKTOP = { width: 1280, height: 800 };
const MOBILE = { width: 390, height: 844 };
const SHOT_OPTS = { animations: "disabled", caret: "hide", maxDiffPixelRatio: 0.02 };

let shared = null;
async function seedProject(request) {
  if (shared) return shared;
  // 冪等：先找同名專案重用（data dir 殘留不會無限累積卡片）
  const lr = await request.get("/api/director/projects");
  expect(lr.ok()).toBeTruthy();
  for (const p of ((await lr.json()).projects || [])) {
    if (p.title === "V3 E2E 導演專案") { shared = p; return shared; }
  }
  const r = await request.post("/api/director/projects", {
    data: { title: "V3 E2E 導演專案" },
  });
  expect(r.ok()).toBeTruthy();
  const dp = (await r.json()).project;
  const rr = await request.put(`/api/director/projects/${dp.id}/entities/shots/new`, {
    data: { title: "開場鏡", description: "雨夜街道，紙鶴飛過鏡頭前", duration_estimate: "5/1" },
  });
  expect(rr.ok()).toBeTruthy();
  const rc = await request.put(`/api/director/projects/${dp.id}/entities/characters/new`, {
    data: { name: "小方", description: "25 歲編劇，夜貓子" },
  });
  expect(rc.ok()).toBeTruthy();
  shared = dp;
  return dp;
}

async function setTheme(page, theme) {
  await page.evaluate((t) => {
    localStorage.setItem("reach.theme", t);
    document.documentElement.dataset.theme = t;
  }, theme);
}

test.describe.serial("director v3 screenshots", () => {
  for (const theme of ["dark", "light"]) {
    test(`desktop 1280×800 ${theme}：列表＋工作區截圖`, async ({ page, request }) => {
      const dp = await seedProject(request);
      await page.setViewportSize(DESKTOP);
      await page.goto("/director");
      await setTheme(page, theme);
      await page.reload({ waitUntil: "load" });
      await expect(page.locator(".dv3-cards .dv3-card").first()).toBeVisible();
      // 遮罩卡片格整塊（卡片數依 data dir 狀態而異）與卡內時間戳／計數
      await expect(page).toHaveScreenshot(`desktop-list-${theme}.png`,
        { ...SHOT_OPTS, mask: [page.locator(".dv3-cards"), page.locator(".dv3-empty")] });

      await page.goto(`/director/${dp.id}`);
      await expect(page.locator("#dv3-msgs")).toBeVisible();
      await expect(page.locator(".dv3-proj-info h2")).toContainText("V3 E2E 導演專案");
      await page.click('[data-tab="shots"]');
      await expect(page.locator(".dv3-shot").first()).toBeVisible();
      await expect(page).toHaveScreenshot(`desktop-ws-shots-${theme}.png`,
        { ...SHOT_OPTS, mask: [page.locator(".dv3-shot-head"), page.locator("#dv3-proj-info")] });
      await page.click('[data-tab="script"]');
      await expect(page.locator("#dv3-script-body")).toBeVisible();
      await expect(page).toHaveScreenshot(`desktop-ws-script-${theme}.png`,
        { ...SHOT_OPTS, mask: [page.locator("#dv3-proj-info")] });
    });
  }

  for (const theme of ["dark", "light"]) {
    test(`mobile 390×844 ${theme}：抽屜導覽截圖`, async ({ page, request }) => {
      const dp = await seedProject(request);
      await page.setViewportSize(MOBILE);
      await page.goto(`/director/${dp.id}`);
      await setTheme(page, theme);
      await page.reload({ waitUntil: "load" });
      await expect(page.locator("#dv3-mobile-nav")).toBeVisible();
      await expect(page.locator("#dv3-center")).toBeVisible();
      await expect(page).toHaveScreenshot(`mobile-ws-${theme}.png`,
        { ...SHOT_OPTS, mask: [page.locator("#dv3-proj-info"), page.locator(".dv3-msgs")] });
      // 抽屜：side
      await page.click('#dv3-mobile-nav [data-mview="side"]');
      await expect(page.locator("#dv3-side")).toBeVisible();
      await expect(page.locator("#dv3-center")).toBeHidden();
      await expect(page).toHaveScreenshot(`mobile-side-${theme}.png`,
        { ...SHOT_OPTS, mask: [page.locator("#dv3-proj-info")] });
      await page.click('#dv3-mobile-nav [data-mview="center"]');
      await expect(page.locator("#dv3-center")).toBeVisible();
    });
  }
});
