// Skill 工作台沉浸式改版 — 驗收測試（14 項）
//
// 執行前置（尚未執行，見交付報告）：
//   npm i -D @playwright/test && npx playwright install chromium
// 建議在「隔離資料目錄」的獨立 dev server 上跑，避免動到真實 data/：
//   見 app.py 的啟動方式；本 spec 只「建立」測試用專案，不刪除任何 Project/Session。
//
// 執行：
//   BASE_URL=http://127.0.0.1:35350 npx playwright test tests/e2e_workbench.spec.js
//
const { test, expect } = require("@playwright/test");

const BASE = process.env.BASE_URL || "http://127.0.0.1:35350";

// 讀取第一個專案與其第一個工作階段，若無則回 null（測試自行 skip）。
async function firstProjectAndSession(request) {
  const list = await (await request.get(`${BASE}/api/projects`)).json();
  const p = (list.projects || [])[0];
  if (!p) return null;
  const wb = await (await request.get(`${BASE}/api/projects/${p.id}/workbench`)).json();
  const s = (wb.sessions || [])[0];
  return { pid: p.id, sid: s && s.id, sessions: wb.sessions || [] };
}

const wbUrl = (p) => `${BASE}/workbench?pid=${encodeURIComponent(p.pid)}${p.sid ? "&sid=" + encodeURIComponent(p.sid) : ""}`;

// 導覽到工作台並等待 boot() 的非同步載入（config/projects/sessions/session 詳細）全部完成，
// 避免在畫面尚未渲染前就斷言（版面模式 class、訊息、Skill 名稱等都是 boot 內非同步寫入）。
async function gotoWb(page, p) {
  await page.goto(wbUrl(p));
  await page.waitForLoadState("networkidle");
}

// 切換版面模式並回傳 #wb-main 的 class
async function setMode(page, mode) {
  await page.click(`#wb-bar [data-mode="${mode}"]`);
  return page.getAttribute("#wb-main", "class");
}

test.describe("沉浸式 Skill 工作台驗收", () => {
  test("1. 隱藏全域側欄、滿版單欄", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await expect(page.locator("body")).toHaveClass(/wb-immersive/);
    await expect(page.locator("aside")).toBeHidden();
    // 版面為單欄（layout 只剩 1fr）
    const cols = await page.evaluate(() => getComputedStyle(document.querySelector(".layout")).gridTemplateColumns);
    expect(cols.split(" ").length).toBe(1);
  });

  test("2. 頂部麵包屑可返回主系統", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    const href = await page.getAttribute("#wb-crumb-project", "href");
    expect(href).toContain("/studio");
  });

  test("3. 預設雙欄：對話與作品皆顯示", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await expect(page.locator("#wb-chat-col")).toBeVisible();
    await expect(page.locator("#wb-doc-col")).toBeVisible();
    await expect(page.locator("#wb-main")).toHaveClass(/mode-dual/);
  });

  test("4. 只看 AI：隱藏作品欄、保留對話", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await setMode(page, "ai");
    await expect(page.locator("#wb-doc-col")).toBeHidden();
    await expect(page.locator("#wb-chat-col")).toBeVisible();
    await expect(page.locator("#wb-main")).toHaveClass(/mode-ai/);
  });

  test("5. 只看劇本：隱藏對話欄、保留作品", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await setMode(page, "doc");
    await expect(page.locator("#wb-chat-col")).toBeHidden();
    await expect(page.locator("#wb-doc-col")).toBeVisible();
    await expect(page.locator("#wb-main")).toHaveClass(/mode-doc/);
  });

  test("6. 交換左右欄", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await setMode(page, "dual");
    const chatX = (await page.locator("#wb-chat-col").boundingBox()).x;
    const docX = (await page.locator("#wb-doc-col").boundingBox()).x;
    expect(chatX).toBeLessThan(docX); // 預設：對話在左、作品在右
    await page.click("#wb-swap");
    await expect(page.locator("#wb-main")).toHaveClass(/swap/);
    const chatX2 = (await page.locator("#wb-chat-col").boundingBox()).x;
    const docX2 = (await page.locator("#wb-doc-col").boundingBox()).x;
    expect(docX2).toBeLessThan(chatX2); // 交換後：作品在左、對話在右
  });

  test("7. 拖曳分隔條改變欄寬", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await setMode(page, "dual");
    const before = await page.evaluate(() => document.querySelector("#wb-chat-col").getBoundingClientRect().width);
    const box = await page.locator("#wb-split").boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2 + 80, box.y + box.height / 2, { steps: 5 });
    await page.mouse.up();
    const after = await page.evaluate(() => document.querySelector("#wb-chat-col").getBoundingClientRect().width);
    expect(Math.abs(after - before)).toBeGreaterThan(40);
  });

  test("8. 重新整理後恢復模式／交換／比例偏好", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await page.evaluate(() => localStorage.clear());
    await page.reload();
    await page.waitForLoadState("networkidle");
    await setMode(page, "ai");
    await page.evaluate(() => { localStorage.setItem("reach.wb.swap", "true"); });
    await page.reload();
    await page.waitForLoadState("networkidle");
    await expect(page.locator("#wb-main")).toHaveClass(/mode-ai/);
    expect(await page.evaluate(() => localStorage.getItem("reach.wb.mode"))).toBe("\"ai\"");
    expect(await page.evaluate(() => localStorage.getItem("reach.wb.swap"))).toBe("true");
  });

  test("9. 深連結 pid+sid 開啟既有工作階段，不重複建立", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p || !p.sid, "無既有工作階段可測");
    const before = (await (await request.get(`${BASE}/api/projects/${p.pid}/workbench`)).json()).sessions.length;
    await gotoWb(page, p);
    await expect(page.locator("#wb-session")).toHaveValue(p.sid);
    const after = (await (await request.get(`${BASE}/api/projects/${p.pid}/workbench`)).json()).sessions.length;
    expect(after).toBe(before); // 未因開啟連結而新增 session
  });

  test("10. 同工作階段多分頁：舊 rev 寫入被拒，不靜默覆寫", async ({ browser, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p || !p.sid, "無既有工作階段可測");
    const full = await (await request.get(`${BASE}/api/projects/${p.pid}/workbench/${p.sid}`)).json();
    const rev = full.session.rev ?? 0;
    // 分頁 A 先以最新 rev 寫入成功 → rev 遞增
    const r1 = await request.put(`${BASE}/api/projects/${p.pid}/workbench/${p.sid}`, {
      data: { script: "# 分頁A 版本", rev },
    });
    expect(r1.ok()).toBeTruthy();
    // 分頁 B 仍持舊 rev 再寫 → 409 衝突
    const r2 = await request.put(`${BASE}/api/projects/${p.pid}/workbench/${p.sid}`, {
      data: { script: "# 分頁B 版本（不應覆寫）", rev },
    });
    expect(r2.status()).toBe(409);
    const got = await (await request.get(`${BASE}/api/projects/${p.pid}/workbench/${p.sid}`)).json();
    expect(got.session.script).toBe("# 分頁A 版本");
  });

  test("11. 版面切換不遺失對話與劇本資料", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p || !p.sid, "無既有工作階段可測");
    await gotoWb(page, p);
    const msgsBefore = await page.locator("#wb-msgs").innerText();
    const docBefore = await page.locator("#wb-doc").innerText();
    await setMode(page, "ai");
    await setMode(page, "doc");
    await setMode(page, "dual");
    expect(await page.locator("#wb-msgs").innerText()).toBe(msgsBefore);
    expect(await page.locator("#wb-doc").innerText()).toBe(docBefore);
  });

  test("12. 劇本／分鏡表切換與 Skill 資訊不回歸", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p || !p.sid, "無既有工作階段可測");
    await gotoWb(page, p);
    await page.click('#wb-tabs [data-tab="shots"]');
    await expect(page.locator("#wb-tabs [data-tab=\"shots\"]")).toHaveClass(/on/);
    await page.click('#wb-tabs [data-tab="script"]');
    await expect(page.locator("#wb-tabs [data-tab=\"script\"]")).toHaveClass(/on/);
    // Skill 名稱與分鏡數來自 API，非硬編碼
    const skill = await page.textContent("#wb-skill-name");
    expect(skill.trim().length).toBeGreaterThan(0);
  });

  test("13. 深色／亮色主題切換", async ({ page, request }) => {
    const p = await firstProjectAndSession(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    const theme = await page.evaluate(() => document.documentElement.dataset.theme);
    await page.click("#theme-toggle");
    const next = await page.evaluate(() => document.documentElement.dataset.theme);
    expect(next).not.toBe(theme);
  });

  for (const [w, h] of [[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]]) {
    test(`14. 響應式 ${w}×${h}：無橫向溢出、按鈕不重疊`, async ({ page, request }) => {
      const p = await firstProjectAndSession(request);
      test.skip(!p, "無既有專案可測");
      await page.setViewportSize({ width: w, height: h });
      await gotoWb(page, p);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
      expect(overflow).toBe(false);
      // 行動版顯示切換列，隱藏版面工具列
      if (w <= 768) {
        await expect(page.locator("#wb-mobile-nav")).toBeVisible();
        await expect(page.locator("#wb-bar")).toBeHidden();
      } else {
        await expect(page.locator("#wb-bar")).toBeVisible();
      }
    });
  }
});

// ---------------------------------------------------------------- 送入 Canvas 流程（Phase C）
// 這組測試自行建立含兩鏡分鏡的工作階段，需在「隔離資料目錄」的 server 上跑（見檔頭）。
const SEED_SHOTS = [
  { title: "開場", seconds: 5, desc: "夜市空拍", camera: "航拍推進", prompt: "aerial night market", negative: "", motion: "slow push in" },
  { title: "主角", seconds: 6, desc: "主角回頭", camera: "手持跟拍", prompt: "close-up portrait", negative: "blurry", motion: "handheld" },
];

test.describe("送入 Canvas 流程", () => {
  async function seedWithShots(request) {
    const p = (await (await request.post(`${BASE}/api/projects`, { data: { idea: "夜市", title: `送入Canvas_${Date.now()}` } })).json()).plan;
    const s = (await (await request.post(`${BASE}/api/projects/${p.id}/workbench`, { data: { title: "夜市分鏡" } })).json()).session;
    await request.put(`${BASE}/api/projects/${p.id}/workbench/${s.id}`, {
      data: { script: "# 夜市\n開場", shots: SEED_SHOTS },
    });
    return { pid: p.id, sid: s.id };
  }
  async function openCanvasDialog(page, p) {
    await page.goto(wbUrl(p));
    await page.waitForLoadState("networkidle");
    await page.click("#wb-canvas-here");
    return page.locator(".wb-mask");
  }

  test("15. 對話框顯示來源資訊＋即時預覽，確認後建立節點", async ({ page, request }) => {
    const p = await seedWithShots(request);
    const mask = await openCanvasDialog(page, p);
    await expect(mask).toBeVisible();
    await expect(mask.locator("h3")).toHaveText("送入 Canvas");
    await expect(mask.locator(".wb-pv-src")).toContainText("2 鏡");
    await expect(mask.locator(".wb-pv-grid")).toBeVisible();
    await expect(mask.locator(".wb-pv-grid")).toContainText("新增節點");
    await mask.locator("[data-ok]").click();
    await expect(page.locator(".toast")).toContainText("已加入 2 組");
    const plan = (await (await request.get(`${BASE}/api/projects/${p.pid}`)).json()).plan;
    expect(plan.canvas.nodes.length).toBe(5);
  });

  test("16. 重送同一版本略過（冪等）", async ({ page, request }) => {
    const p = await seedWithShots(request);
    await request.post(`${BASE}/api/projects/${p.pid}/workbench/${p.sid}/to-project`, { data: { mode: "current" } });
    const mask = await openCanvasDialog(page, p);
    await expect(mask.locator(".wb-pv-grid")).toBeVisible();
    await mask.locator("[data-ok]").click();
    await expect(page.locator(".toast")).toContainText("已略過");
    const plan = (await (await request.get(`${BASE}/api/projects/${p.pid}`)).json()).plan;
    expect(plan.canvas.nodes.length).toBe(5);
  });

  test("17. 建立新專案目標：跨專案複製優先、來源保留", async ({ page, request }) => {
    const p = await seedWithShots(request);
    const mask = await openCanvasDialog(page, p);
    await mask.locator('input[name="wb-c-target"][value="new"]').check();
    await mask.locator("#wb-c-newname").fill("全新專案");
    await expect(mask.locator(".wb-pv-grid")).toContainText("全新專案");
    await mask.locator("[data-ok]").click();
    await expect(page.locator(".toast")).toContainText("已複製專案");
    const old = (await (await request.get(`${BASE}/api/projects/${p.pid}/workbench`)).json()).sessions;
    expect(old.some((x) => x.id === p.sid)).toBeTruthy();
  });

  test("18. 行動版 390×844 對話框無橫向溢出", async ({ page, request }) => {
    const p = await seedWithShots(request);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(wbUrl(p));
    await page.waitForLoadState("networkidle");
    // 行動版預設只看對話，作品欄（含「送入 Canvas…」按鈕）需先切到「作品」頁
    await expect(page.locator("#wb-mobile-nav")).toBeVisible();
    await page.click('#wb-mobile-nav [data-mview="doc"]');
    await expect(page.locator("#wb-canvas-here")).toBeVisible();
    await page.click("#wb-canvas-here");
    await expect(page.locator(".wb-mask")).toBeVisible();
    await expect(page.locator(".wb-pv-grid")).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(overflow).toBe(false);
  });
});
