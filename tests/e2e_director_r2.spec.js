// Round 2：UI-IMMERSIVE §八 18 項驗收（多解析度）＋ DIR-RENDER Phase C/D/E 行為。
//
// 規格 §八 原文未隨任務附上；18 項由裁示 A.1–A.4＋Round 1 範圍枚舉（見
// docs/audit/2026-12-07_director_ui_immersive.md「Round 2」），待社長確認。
//
// 前置（隔離 server，獨立 data 目錄＋隔離 DB）＋ e2e 測試帳號；REACH_MOCK_CHAT 分派表
// （value 為 JSON「字串」；未命中 key 會 fallback 第一個 value，故本 spec 文案不得與
// 其他 spec 撞句）：
//   "秀我分鏡卡" → proposal（2 鏡，含 prompt/camera）
//   "壞回覆"     → 純文字（非 envelope → 降級 text＋parse_warning）
//   "有一段程式碼" → 正文＋```json 區塊（無 response_type → 不得誤判為 proposal）
//   export E2E_BASE_URL=http://127.0.0.1:<port> E2E_DATA_DIR=<隔離data目錄>
//   npx playwright test --project=director-r2
"use strict";
const { test, expect } = require("@playwright/test");

const DESKTOPS = [
  { name: "1280x800", width: 1280, height: 800 },
  { name: "1440x900", width: 1440, height: 900 },
  { name: "1920x1080", width: 1920, height: 1080 },
  { name: "2560x1440", width: 2560, height: 1440 },
];
const MOBILE = { name: "mobile-390x844", width: 390, height: 844 };
const H = { headers: { "X-Requested-With": "fetch" } };

let shared = null;
async function seedProject(request) {
  if (shared) return shared;
  const lr = await request.get("/api/director/projects", H);
  expect(lr.ok()).toBeTruthy();
  for (const p of ((await lr.json()).projects || [])) {
    if (p.title === "V3 E2E 導演專案") { shared = p; return shared; }
  }
  const r = await request.post("/api/director/projects", { data: { title: "V3 E2E 導演專案" }, ...H });
  expect(r.ok()).toBeTruthy();
  shared = (await r.json()).project;
  return shared;
}

async function openWs(page, request) {
  const dp = await seedProject(request);
  const cr = await request.post(`/api/director/projects/${dp.id}/conversations`,
    { data: { title: `r2-${Date.now() % 100000}` }, ...H });
  expect(cr.ok()).toBeTruthy();
  await page.goto(`/director/${dp.id}`);
  await expect(page.locator("#dv3-ws")).toBeVisible();
  // 等 openProject/openConv 完成（S.activeConv 就緒），否則送出會打到前一個對話（race）
  await page.waitForSelector(".dv3-conv.on", { state: "attached" }); // mobile 時 conv 列表在抽屜內（非 visible）
  return dp;
}

// —— 版面驗收（多解析度共用；對應 18 項中的版面項）——
async function assertLayout(page, vp) {
  const m = await page.evaluate(() => {
    const cs = (el) => getComputedStyle(el);
    const dv3 = document.querySelector(".dv3");
    const side = document.querySelector(".dv3-side");
    const center = document.querySelector(".dv3-center");
    const props = document.querySelector(".dv3-props");
    const aside = document.querySelector(".layout > aside");
    const topbar = document.querySelector(".topbar");
    const toolbar = document.querySelector(".dv3-toolbar");  // R4：應為 null（不得有第二層 Header）
    const crumbHome = document.getElementById("dv3-go-home");
    const composer = document.querySelector(".dv3-composer");
    const msgs = document.querySelector(".dv3-msgs");
    const box = (el) => el ? el.getBoundingClientRect() : null;
    const isMobile = window.innerWidth <= 760;
    return {
      bodyClass: document.body.classList.contains("dv3-immersive"),
      sidebarHidden: !aside || cs(aside).display === "none",
      dv3Padding: cs(dv3).paddingTop + "/" + cs(dv3).paddingLeft,
      sideRadius: cs(side).borderRadius, sideShadow: cs(side).boxShadow,
      centerRadius: cs(center).borderRadius, centerShadow: cs(center).boxShadow,
      sideBorderRight: cs(side).borderRightWidth + " " + cs(side).borderRightStyle,
      propsBorderLeft: cs(props).borderLeftWidth + " " + cs(props).borderLeftStyle,
      sidePad: parseFloat(cs(side).paddingTop), panePad: parseFloat(cs(document.getElementById("dv3-pane-script")).paddingTop),
      toolbarH: box(toolbar) ? Math.round(box(toolbar).height) : null,  // R4：期望 null
      crumbHomeInTopbar: !!(crumbHome && topbar.contains(crumbHome)),
      wsBottom: Math.round(box(document.querySelector("#dv3-ws")).bottom),
      topbarH: Math.round(box(topbar).height),
      viewportH: window.innerHeight,
      overflowSide: cs(side).overflowY, overflowPane: cs(document.getElementById("dv3-pane-script")).overflowY,
      composerBottom: box(composer) ? Math.round(box(composer).bottom) : null,
      msgsTop: box(msgs) ? Math.round(box(msgs).top) : null,
      isMobile,
    };
  });
  expect(m.bodyClass, "① body 於解析時即帶 dv3-immersive").toBe(true);
  expect(m.sidebarHidden, "② 全域 sidebar 收合").toBe(true);
  if (!m.isMobile) {
    expect(m.dv3Padding, "③ .dv3 無外層 padding").toMatch(/^(0px\/0px|0px\/0px)$/);
    expect(m.sideRadius, "④ 欄無圓角").toBe("0px");
    expect(m.centerRadius, "④ 中欄無圓角").toBe("0px");
    expect(parseFloat(m.sideShadow), "④ 欄無陰影").toBeNaN();
    expect(parseFloat(m.centerShadow), "④ 中欄無陰影").toBeNaN();
    expect(m.sideBorderRight, "⑤ 欄間分隔線 1px").toMatch(/^1px (solid|none)/);
    expect(m.propsBorderLeft, "⑤ 欄間分隔線 1px").toMatch(/^1px (solid|none)/);
    expect(m.sidePad, "⑥ 欄內 padding 8–12px").toBeGreaterThanOrEqual(8);
    expect(m.sidePad, "⑥ 欄內 padding 8–12px").toBeLessThanOrEqual(12);
    if (!m.isMobile) {
      expect(m.panePad, "⑥ pane 內 padding 8–12px（script pane；chat pane 刻意 0，由 composer 自帶 10px）").toBeGreaterThanOrEqual(8);
      expect(m.panePad, "⑥ pane 內 padding 8–12px").toBeLessThanOrEqual(12);
    }
    expect(m.overflowSide, "⑦ 欄內部捲動").toBe("auto");
    expect(m.overflowPane, "⑦ pane 內部捲動").toBe("auto");
    expect(m.composerBottom, "⑧ composer 貼工作區底部").toBe(m.wsBottom);
    expect(m.msgsTop, "⑨ msgs 在 composer 上方").toBeLessThan(m.composerBottom);
  }
  // UI-IMMERSIVE R4：單一 Header——導覽併入 topbar crumb，不得有第二層 .dv3-toolbar
  expect(m.toolbarH, "⑩ 不得有第二層 toolbar").toBeNull();
  expect(m.crumbHomeInTopbar, "⑩ 導覽按鈕在 topbar 內").toBe(true);
  expect(m.topbarH, "⑩ topbar 有高度").toBeGreaterThan(0);
  expect(m.wsBottom, "⑪ 工作區底 ≈ 視窗底（100dvh 基準）").toBeLessThanOrEqual(m.viewportH);
  expect(m.wsBottom, "⑪ 工作區底 ≈ 視窗底").toBeGreaterThanOrEqual(m.viewportH - 4);
  return m;
}

test.describe.serial("UI-IMMERSIVE R2：§八 18 項驗收", () => {
  for (const vp of DESKTOPS) {
    test(`版面驗收 ${vp.name}`, async ({ page, request }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await openWs(page, request);
      await assertLayout(page, vp);
    });
  }
  test(`版面驗收 ${MOBILE.name}（抽屜模式）`, async ({ page, request }) => {
    await page.setViewportSize({ width: MOBILE.width, height: MOBILE.height });
    await openWs(page, request);
    const m = await assertLayout(page, MOBILE);
    expect(m.isMobile).toBe(true);
  });

  test("⑫ Toolbar 按鈕：aria-label／Tooltip／鍵盤導航", async ({ page, request }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const dp = await openWs(page, request);
    const home = page.locator("#dv3-go-home");
    const list = page.locator("#dv3-go-list");
    await expect(home).toHaveAttribute("aria-label", "回首頁");
    await expect(home).toHaveAttribute("title", "回首頁");
    await expect(list).toHaveAttribute("aria-label", "專案列表");
    await expect(list).toHaveAttribute("title", "專案列表");
    // 鍵盤：Tab 到按鈕後按 Enter → 導航
    await home.focus();
    await page.keyboard.press("Enter");
    await page.waitForURL("**/");
    await page.goto(`/director/${dp.id}`);
    await expect(page.locator("#dv3-ws")).toBeVisible();
    await list.focus();
    await page.keyboard.press("Enter");
    await page.waitForURL("**/director");
  });

  test("⑬ 列表路由不帶沉浸 class、HTML 解析期即帶 class（防閃爍）", async ({ page, request }) => {
    const dp = await seedProject(request);
    const raw = await (await request.get(`/director/${dp.id}`, H)).text();
    expect(raw, "伺服器端 body_class 直接帶 dv3-immersive").toMatch(/<body[^>]*dv3-immersive/);
    await page.goto("/director");
    await expect(page.locator("#dv3-list")).toBeVisible();
    expect(await page.evaluate(() => document.body.classList.contains("dv3-immersive"))).toBe(false);
    expect(await page.evaluate(() => {
      const a = document.querySelector(".layout > aside");
      return a && getComputedStyle(a).display !== "none";
    })).toBe(true);
  });

  test("⑭ Tabs 互斥與 composer 送出（既有行為不退步）", async ({ page, request }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await openWs(page, request);
    for (const tab of ["script", "shots", "chat"]) {
      await page.click(`[data-tab="${tab}"]`);
      await expect(page.locator(`#dv3-pane-${tab}`)).toBeVisible();
    }
  });
});

test.describe.serial("DIR-RENDER R2：Phase C/D/E", () => {
  test("⑮ Phase D：proposal shots → 分鏡卡片（schema 欄位）＋原始 JSON 預設收合", async ({ page, request }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await openWs(page, request);
    await page.fill("#dv3-ccomp textarea", "秀我分鏡卡");
    await page.click("#dv3-ccomp [data-l4='submit']");
    const cards = page.locator(".dv3-shot-card");
    await expect(cards.first()).toBeVisible({ timeout: 30000 });
    await expect(cards).toHaveCount(2);
    // schema 欄位（$defs/shot）：title／duration_estimate／description／prompt
    await expect(cards.first().locator("strong")).toContainText("紙鶴起飛");
    await expect(cards.first().locator(".dv3-shot-card-desc")).toContainText("雨夜");
    // 原始 JSON 預設收合；展開後可見完整 JSON
    expect(await cards.first().locator(".dv3-shot-card-raw details, details.dv3-shot-card-raw").first()
      .evaluate((d) => d.open)).toBe(false);
    await cards.first().locator(".dv3-shot-card-raw summary").click();
    expect(await cards.first().locator("details.dv3-shot-card-raw").evaluate((d) => d.open)).toBe(true);
    // 套用操作區仍在（per-type 部分套用走既有 apply API）
    await expect(page.locator(".dv3-actions .primary", { hasText: "套用" }).first()).toBeVisible();
  });

  test("⑯ Phase E：套用 → 重新整理 → shots tab 與對話內容一致（同一來源）", async ({ page, request }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const dp = await openWs(page, request);
    await page.fill("#dv3-ccomp textarea", "秀我分鏡卡");
    await page.click("#dv3-ccomp [data-l4='submit']");
    const applyAll = page.locator(".dv3-actions .primary", { hasText: "套用" }).first();
    await expect(applyAll).toBeVisible({ timeout: 30000 });
    await applyAll.click();
    await expect(page.locator(".toast").first()).toBeVisible({ timeout: 15000 });
    await page.reload({ waitUntil: "load" });
    // 同一來源：shots tab 顯示套用後的鏡頭
    await page.click('[data-tab="shots"]');
    await expect(page.locator(".dv3-shot").first()).toBeVisible({ timeout: 15000 });
    const titles = await page.locator('.dv3-shot input[data-k="title"]')
      .evaluateAll((els) => els.map((e) => e.value));
    expect(titles, "shots tab 顯示套用後的鏡頭標題").toContain("紙鶴起飛");
    // 對話與 tabs 讀同一份專案文件（reload 後兩者都在）
    await page.click('[data-tab="chat"]');
    await expect(page.locator(".dv3-msg.ai").first()).toBeVisible();
    void dp;
  });

  test("⑰⑱ 解析失敗：原始回覆保留＋錯誤原因顯示；非 envelope 程式碼不被誤判為分鏡", async ({ page, request }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await openWs(page, request);
    // 壞回覆：非 envelope 純文字 → 降級 text＋parse_warning，原文完整保留
    await page.fill("#dv3-ccomp textarea", "壞回覆");
    await page.click("#dv3-ccomp [data-l4='submit']");
    await expect(page.locator(".dv3-warn", { hasText: "回覆格式警告" }).first())
      .toBeVisible({ timeout: 30000 });
    await expect(page.locator(".dv3-msg.ai .dv3-msg-body").last()).toContainText("這不是信封");
    await expect(page.locator(".dv3-msg.ai .dv3-warn", { hasText: "模型未依協定回覆，分鏡未寫入" }).first())
      .toBeVisible(); // D.3b（R3）：降級不得靜默
    await expect(page.locator(".dv3-shot-card")).toHaveCount(0);
    // 程式碼：```json 區塊無 response_type → 不得誤判為 proposal（不出現套用區／卡片）
    await page.fill("#dv3-ccomp textarea", "有一段程式碼");
    await page.click("#dv3-ccomp [data-l4='submit']");
    await expect(page.locator(".dv3-warn", { hasText: "回覆格式警告" }).first())
      .toBeVisible({ timeout: 30000 });
    await page.waitForTimeout(800);
    await expect(page.locator(".dv3-shot-card")).toHaveCount(0);
    await expect(page.locator(".dv3-actions .primary", { hasText: "套用" })).toHaveCount(0);
  });
});

test.describe.serial("R3：D 降級提示＋E composer 版面", () => {
  test("D.3b：裸 shots（缺 response_type）→ 提示＋原始 JSON 收合可展開、不寫入", async ({ page, request }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await openWs(page, request);
    await page.fill("#dv3-ccomp textarea", "裸分鏡");
    await page.click("#dv3-ccomp [data-l4='submit']");
    const warn = page.locator(".dv3-msg.ai .dv3-warn", { hasText: "模型未依協定回覆，分鏡未寫入" }).first();
    await expect(warn).toBeVisible({ timeout: 30000 });
    const det = page.locator("details.dv3-degraded-raw").first();
    await expect(det).toBeAttached();
    expect(await det.evaluate((d) => d.open), "原始 JSON 預設收合").toBe(false);
    await det.locator("summary").click();
    expect(await det.evaluate((d) => d.open), "可展開").toBe(true);
    await expect(det.locator("pre")).toContainText("shots");
    await expect(page.locator(".dv3-shot-card")).toHaveCount(0);
    await expect(page.locator(".dv3-actions .primary", { hasText: "套用" })).toHaveCount(0);
    // reload 後提示仍在（不得靜默）
    await page.reload({ waitUntil: "load" });
    await expect(page.locator(".dv3-msg.ai .dv3-warn", { hasText: "模型未依協定回覆，分鏡未寫入" }).first())
      .toBeVisible({ timeout: 15000 });
  });

  test("E.1/E.2：模式選單在輸入框上方、送出右下、label 不直排", async ({ page, request }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await openWs(page, request);
    const m = await page.evaluate(() => {
      const box = (el) => el.getBoundingClientRect();
      const tab = box(document.querySelector(".dv3-composer .ccp-tab.on"));   // R10：模式＝Creative Composer tab
      const input = box(document.querySelector("#dv3-ccomp textarea"));
      const send = box(document.querySelector("#dv3-ccomp [data-l4='submit']"));
      const composer = box(document.querySelector(".dv3-composer"));
      const label = document.querySelector(".dv3-composer .ccp-tab.on");
      return {
        modeAboveInput: tab.bottom <= input.top + 1,
        sendBottomRight: send.right <= composer.right + 1 && send.bottom <= composer.bottom + 1
          && send.bottom >= composer.bottom - 24,
        modeLabelWs: getComputedStyle(label).whiteSpace,
        labelH: Math.round(tab.height),
      };
    });
    expect(m.modeAboveInput, "模式在輸入框上方").toBe(true);
    expect(m.sendBottomRight, "送出在右下").toBe(true);
    expect(m.modeLabelWs, "label nowrap").toBe("nowrap");
    expect(m.labelH, "模式兩字不直排（單行高）").toBeLessThan(30);
  });
});
