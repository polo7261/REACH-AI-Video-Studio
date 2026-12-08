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

      // openProject 結尾會 switchTab("chat")（director3.js:128）——等網路靜默（openProject
      // 的三個 API＋模板載入完成）再操作，否則 boot 競態會把已點選的分頁蓋回對話（fresh DB 必現）。
      await page.goto(`/director/${dp.id}`, { waitUntil: "networkidle" });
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
      await page.reload({ waitUntil: "networkidle" });   // 等 openProject 收尾（switchTab("chat")）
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

test.describe.serial("director v3 turn restore（M3-05）", () => {
  // e2e server 需帶 REACH_MOCK_CHAT（分派表：proposal 與 question 各一個 envelope）。
  const PROPOSAL_TXT = "請給我分鏡提案";
  const QUESTION_TXT = "請問主角設定？";

  test("proposal 完成 → 重新整理 → 仍可套用；切換對話再切回 → question 選項仍在", async ({ page, request }) => {
    const dp = await seedProject(request);
    // 兩個對話：提案輪與問答輪
    const r1 = await request.post(`/api/director/projects/${dp.id}/conversations`,
      { data: { title: "restore-提案" } });
    expect(r1.ok()).toBeTruthy();
    const r2 = await request.post(`/api/director/projects/${dp.id}/conversations`,
      { data: { title: "restore-問答" } });
    expect(r2.ok()).toBeTruthy();
    await page.goto(`/director/${dp.id}`);
    await expect(page.locator("#dv3-msgs")).toBeVisible();
    await page.locator(".dv3-conv", { hasText: "restore-提案" }).click();
    await expect(page.locator(".dv3-conv.on", { hasText: "restore-提案" })).toBeVisible();

    // 1) proposal turn：完成後操作區出現（全部套用＋shots）
    await page.fill("#dv3-ccomp textarea", PROPOSAL_TXT);
    await page.click("#dv3-ccomp [data-l4='submit']");
    const applyAll = page.locator(".dv3-actions .primary", { hasText: "套用" }).first();
    await expect(applyAll).toBeVisible({ timeout: 30000 });
    await expect(page.locator(".dv3-actions button", { hasText: "shots" }).first())
      .toBeVisible({ timeout: 30000 });

    // 2) 重新整理 → 仍可套用（restoreTurnExtras 從持久化 turns 還原）
    await page.reload({ waitUntil: "load" });
    await expect(applyAll).toBeVisible({ timeout: 15000 });

    // 3) 套用 → 成功（已套用收據）；再重新整理 → 顯示已套用、不再提供套用鈕
    await applyAll.click();
    await expect(page.locator(".toast").first()).toBeVisible({ timeout: 15000 });
    await page.reload({ waitUntil: "load" });
    await expect(page.locator(".dv3-warn", { hasText: "已套用" }).first()).toBeVisible({ timeout: 15000 });
    await expect(page.locator(".dv3-actions .primary", { hasText: "套用" })).toHaveCount(0);

    // 4) question turn 在另一個對話：選項按鈕出現；切換對話再切回 → 選項仍在
    await page.locator(".dv3-conv", { hasText: "restore-問答" }).click();
    await page.fill("#dv3-ccomp textarea", QUESTION_TXT);
    await page.click("#dv3-ccomp [data-l4='submit']");
    await expect(page.locator(".dv3-actions button").filter({ hasNotText: "套用" }).first())
      .toBeVisible({ timeout: 30000 });
    // 切回第一個對話再切回 question 對話 → 選項仍在
    await page.locator(".dv3-conv", { hasText: "restore-提案" }).click();
    await expect(page.locator("#dv3-msgs .dv3-msg").first()).toBeVisible();
    await page.locator(".dv3-conv", { hasText: "restore-問答" }).click();
    await expect(page.locator(".dv3-actions button").filter({ hasNotText: "套用" }).first())
      .toBeVisible({ timeout: 15000 });
  });
});
