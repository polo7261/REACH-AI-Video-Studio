// AI Director 流程修正（Phase F，P0）— Playwright E2E
//
// 前置：需在「隔離資料目錄 + providers.chat 已 mock」的獨立 server 上跑：
//   REACH_PORT=35402 PYTHONPATH=/Users/sky/REACH-AI-Video-Studio \
//     .venv/bin/python /tmp/reach_e2e_director_server.py &
//   BASE_URL=http://127.0.0.1:35402 npx playwright test tests/e2e_director.spec.js
//
// 本 spec 只在隔離 tmp 目錄建立測試專案，不刪除任何正式資料，不呼叫付費模型。
const { test, expect } = require("@playwright/test");

const BASE = process.env.BASE_URL || "http://127.0.0.1:35402";

// 每個測試建立一個獨立專案，避免互相污染。
async function newProject(request) {
  const r = await request.post(`${BASE}/api/projects`, {
    data: { idea: "AI 導演測試", title: `導演_${Date.now()}_${Math.random().toString(36).slice(2, 7)}` },
  });
  return (await r.json()).plan.id;
}

async function gotoDirector(page, pid) {
  await page.goto(`${BASE}/director?pid=${encodeURIComponent(pid)}`);
  await page.waitForLoadState("networkidle");
}

async function send(page, text) {
  await page.fill("#dr-input", text);
  await page.click("#dr-send");
}

test.describe("AI Director 流程驗收", () => {
  test("1. 新對話不刪舊對話（P0-5）", async ({ page, request }) => {
    const pid = await newProject(request);
    await gotoDirector(page, pid);

    await page.click("#dr-new");
    await send(page, "第一則故事");
    await expect(page.locator(".dr-draft")).toBeVisible({ timeout: 10000 });

    await page.click("#dr-new");
    await send(page, "第二則故事");
    await expect(page.locator(".dr-draft")).toBeVisible({ timeout: 10000 });

    // 兩則對話都還在，未被「新對話」刪除。
    await expect(page.locator("#dr-convs .dr-conv")).toHaveCount(2);

    // 切回第一則，舊訊息仍在。
    await page.locator("#dr-convs .dr-conv").nth(0).locator(".dr-conv-preview").click();
    await expect(page.locator("#dr-msgs")).toContainText("第一則故事");
    await expect(page.locator("#dr-msgs")).not.toContainText("第二則故事");
  });

  test("2. 送出後渲染摘要卡而非腳本堆（P1）", async ({ page, request }) => {
    const pid = await newProject(request);
    await gotoDirector(page, pid);

    await page.click("#dr-new");
    await send(page, "請做 2 鏡的森林短片");
    await expect(page.locator(".dr-draft")).toBeVisible({ timeout: 10000 });

    // 摘要卡：標題＋鏡數／秒數＋動作列；完整回覆預設摺疊（.dr-raw 為 hidden）。
    await expect(page.locator(".dr-draft-head")).toContainText("森林的迴響");
    await expect(page.locator(".dr-draft-head")).toContainText("2 鏡");
    await expect(page.locator(".dr-draft .dr-actions")).toContainText("存入工作台草稿");
    await expect(page.locator(".dr-draft .dr-actions")).toContainText("檢視完整回覆");
    await expect(page.locator(".dr-draft .dr-raw")).toBeHidden();
    // 完整回覆只住在摺疊的 .dr-raw，不另以 .md 區塊直接灌進聊天。
    await expect(page.locator("#dr-msgs .dr-msg.ai .md")).toHaveCount(0);
  });

  test("3. 鏡數不一致顯示警告（P0-3）", async ({ page, request }) => {
    const pid = await newProject(request);
    await gotoDirector(page, pid);

    await page.click("#dr-new");
    await send(page, "請做 8 鏡");
    await expect(page.locator(".dr-draft")).toBeVisible({ timeout: 10000 });

    // mock 只回 7 鏡，前端必須顯示差異警告，不得靜默當成完成。
    await expect(page.locator(".dr-warn")).toContainText("8 鏡");
    await expect(page.locator(".dr-warn")).toContainText("7 鏡");
  });

  test("4. 切換對話＋深連結（P0-1）", async ({ page, request }) => {
    const pid = await newProject(request);
    await gotoDirector(page, pid);

    await page.click("#dr-new");
    const cid1 = await page.locator("#dr-convs .dr-conv").nth(0).getAttribute("data-cid");
    await send(page, "版本甲");
    await expect(page.locator(".dr-draft")).toBeVisible({ timeout: 10000 });

    await page.click("#dr-new");
    const cid2 = await page.locator("#dr-convs .dr-conv").nth(1).getAttribute("data-cid");
    expect(cid2).not.toBe(cid1);
    await send(page, "版本乙");
    await expect(page.locator(".dr-draft")).toBeVisible({ timeout: 10000 });

    // 切回第一則 → URL 深連結到該 conversation，且內容隔離。
    await page.locator("#dr-convs .dr-conv").nth(0).locator(".dr-conv-preview").click();
    await expect(page).toHaveURL(new RegExp(`conv=${cid1}`));
    await expect(page.locator("#dr-msgs")).toContainText("版本甲");
    await expect(page.locator("#dr-msgs")).not.toContainText("版本乙");
  });

  test("5. 草稿 → 工作台（P0-4）", async ({ page, request }) => {
    const pid = await newProject(request);
    await gotoDirector(page, pid);

    await page.click("#dr-new");
    await send(page, "寫個兩鏡短片");
    await expect(page.locator(".dr-draft")).toBeVisible({ timeout: 10000 });

    await page.locator(".dr-draft [data-towb]").first().click();
    await expect(page.locator(".toast")).toContainText("已存入工作台草稿");

    // 對話綁定到 work，並提供開啟 Workbench 的連結。
    await expect(page.locator(".dr-draft .dr-actions")).toContainText("開啟 Workbench 編輯");

    // 後端確實建了一份工作台 session，內容與草稿一致（2 鏡）。
    const wb = await (await request.get(`${BASE}/api/projects/${pid}/workbench`)).json();
    expect(wb.sessions.length).toBe(1);
    const sid = wb.sessions[0].id;
    const ss = await (await request.get(`${BASE}/api/projects/${pid}/workbench/${sid}`)).json();
    expect(ss.session.shots.length).toBe(2);
  });

  test("6. 刪除需兩段確認（P0-5）", async ({ page, request }) => {
    const pid = await newProject(request);
    await gotoDirector(page, pid);

    await page.click("#dr-new");
    await expect(page.locator("#dr-convs .dr-conv")).toHaveCount(1);

    // 第一段：arming（顯示「確認」），尚未刪除。
    await page.locator("#dr-convs [data-del]").click();
    await expect(page.locator("#dr-convs [data-del]")).toHaveText("確認");
    await expect(page.locator("#dr-convs .dr-conv")).toHaveCount(1);

    // 第二段：確認刪除。
    await page.locator("#dr-convs [data-del]").click();
    await expect(page.locator("#dr-convs .dr-conv")).toHaveCount(0);
  });

  test("7. 行動版 390×844 無橫向溢出", async ({ page, request }) => {
    const pid = await newProject(request);
    await page.setViewportSize({ width: 390, height: 844 });
    await gotoDirector(page, pid);

    await page.click("#dr-new");
    await send(page, "森林短片");
    await expect(page.locator(".dr-draft")).toBeVisible({ timeout: 10000 });

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(overflow).toBe(false);
  });
});
