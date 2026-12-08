// DIR-RENDER-01：AI 對話訊息結構化渲染（Markdown）＋ XSS 負向測試。
//
// 前置（同 directorv3）：隔離 server（獨立 data 目錄＋隔離 DB）＋ e2e 測試帳號；
//   e2e server 需帶 REACH_MOCK_CHAT（分派表 value 為 JSON「字串」）：
//     {"秀我 XSS": "{\"response_type\":\"text\",\"text\":\"# 標題\\n\\n<script>window.__xssScript=1</script>\\n\\n<img src=x onerror=\\\"window.__xssImg=1\\\">\\n\\n[點我](javascript:window.__xssLink=1)\"}"}
//   export E2E_BASE_URL=http://127.0.0.1:<隔離port> E2E_DATA_DIR=<隔離data目錄>
//   npx playwright test tests/e2e_director_render.spec.js --project=directorrender
//
// 斷言三種 XSS 向量（<script>、onerror=、javascript:）皆被 DOMPurify 攔下，
// 且 Markdown（h1）正常渲染；使用者訊息維持純文字。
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

test.describe.serial("director v3 訊息渲染（DIR-RENDER-01）", () => {
  test("AI 訊息 Markdown 渲染且 XSS 三向量被攔下；使用者訊息維持純文字", async ({ page, request }) => {
    const dp = await seedProject(request);
    const cr = await request.post(`/api/director/projects/${dp.id}/conversations`,
      { data: { title: "render-xss" } });
    expect(cr.ok()).toBeTruthy();
    await page.setViewportSize(DESKTOP);
    await page.goto(`/director/${dp.id}`);
    await expect(page.locator("#dv3-msgs")).toBeVisible();
    // 等 openProject/openConv 完成（S.activeConv 就緒），否則送出會打到前一個對話（race）
    await page.waitForSelector(".dv3-conv.on", { state: "attached" });

    // 1) 使用者訊息：HTML 一律以純文字呈現（不建元素、不執行）
    await page.fill("#dv3-ccomp textarea", '<img src=x onerror="window.__xssUser=1">');
    await page.click("#dv3-ccomp [data-l4='submit']");
    await expect(page.locator(".dv3-msg.me .dv3-msg-body").last())
      .toContainText('<img src=x onerror="window.__xssUser=1">');
    await expect(page.locator(".dv3-msg.me img")).toHaveCount(0);

    // 2) AI 訊息：Mock 回惡意 Markdown——h1 應渲染；三向量不得生效
    await page.fill("#dv3-ccomp textarea", "秀我 XSS");
    await page.click("#dv3-ccomp [data-l4='submit']");
    // 註：mock 分派表對未命中 key 的訊息會 fallback 到第一個 envelope，故可能有多則 AI 回覆——以 first() 斷言
    await expect(page.locator(".dv3-msg.ai .dv3-msg-body h1", { hasText: "標題" }).first())
      .toBeVisible({ timeout: 30000 });

    const state = await page.evaluate(() => ({
      xssScript: window.__xssScript, xssImg: window.__xssImg, xssLink: window.__xssLink,
      aiHtml: [...document.querySelectorAll(".dv3-msg.ai .dv3-msg-body")]
        .map((el) => el.innerHTML).join("\n"),
    }));
    expect(state.xssScript, "<script> 不得執行").toBeUndefined();
    expect(state.xssImg, "onerror= 不得執行").toBeUndefined();
    expect(state.xssLink, "javascript: 連結不得生效").toBeUndefined();
    expect(state.aiHtml).not.toContain("<script");
    expect(state.aiHtml).not.toContain("onerror");
    expect(state.aiHtml).not.toContain("javascript:");

    // 3) 重新整理 → 持久化訊息同樣安全渲染
    await page.reload({ waitUntil: "load" });
    await expect(page.locator(".dv3-msg.ai .dv3-msg-body h1", { hasText: "標題" }).first()).toBeVisible();
    const after = await page.evaluate(() => ({
      xssScript: window.__xssScript, xssImg: window.__xssImg, xssLink: window.__xssLink,
      aiHtml: [...document.querySelectorAll(".dv3-msg.ai .dv3-msg-body")]
        .map((el) => el.innerHTML).join("\n"),
    }));
    expect(after.xssScript).toBeUndefined();
    expect(after.xssImg).toBeUndefined();
    expect(after.xssLink).toBeUndefined();
    expect(after.aiHtml).not.toContain("<script");
    expect(after.aiHtml).not.toContain("onerror");
    expect(after.aiHtml).not.toContain("javascript:");
  });
});
