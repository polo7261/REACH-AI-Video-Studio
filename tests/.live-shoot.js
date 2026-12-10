// START-01 真實 LLM 實測（付費，上限 3 次生成）。用法：
//   node .live-shoot.js a        成功路徑（1 次生成）
//   node .live-shoot.js b        背景路徑（1 次生成）
//   node .live-shoot.js c-fail   失敗路徑：無效 Key（1 次 401 嘗試，不計生成）
//   node .live-shoot.js c-retry  改回正確 Key 後重試（1 次生成）
"use strict";
const { chromium } = require("/Users/sky/.npm-global/lib/node_modules/playwright");
const fs = require("fs");
const [, , MODE = "a"] = process.argv;
const BASE = "http://127.0.0.1:35381";
const OUT = "docs/audit/evidence/2026-12-10_START-01-live";
const RES = "/tmp/start01-live/result.json";
const IDEA_A = "一隻狗狗跑到公園裡，尋找一個小朋友。";
const IDEA_B = "一隻小貓在窗邊看雨，等雨停之後出門。";
const IDEA_C = "一隻倉鼠在滾輪上跑步，跑出一場夢。";
const load = () => JSON.parse(fs.existsSync(RES) ? fs.readFileSync(RES, "utf8") : "{}");
const save = (d) => fs.writeFileSync(RES, JSON.stringify(d, null, 2));
const r = load();

async function shot(page, name) {
  await page.screenshot({ path: `${OUT}/${name}.png` });
}

async function newestPid(before) {
  const res = await fetch(`${BASE}/api/projects`, { headers: { "X-Requested-With": "fetch" } });
  const d = await res.json();
  const ids = d.projects.map((p) => p.id);
  return ids.find((id) => !before.includes(id));
}

async function allPids() {
  const res = await fetch(`${BASE}/api/projects`, { headers: { "X-Requested-With": "fetch" } });
  return (await res.json()).projects.map((p) => p.id);
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();

  if (MODE === "a") {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "zh-TW" });
    const page = await ctx.newPage();
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    const before = await allPids();
    await page.fill("#hero-idea", IDEA_A);
    const t0 = Date.now();
    await page.click("#hero-start");
    await page.waitForSelector(".start-pop", { state: "visible", timeout: 10000 });
    const openMs = Date.now() - t0;
    await shot(page, "01-modal-open"); // 彈窗立即出現
    await page.waitForSelector('[data-open]:not([disabled])', { timeout: 20000 }); // 建立完成
    await shot(page, "02-created-scripting"); // 建立完成＋背景劇本中（第二節點輪詢）
    const createdMs = Date.now() - t0;
    await page.click("[data-bg]"); // 背景執行：關彈窗、留首頁
    await page.waitForSelector(".start-pop", { state: "detached" });
    await page.waitForFunction(() => document.body.innerText.includes("劇本與分鏡生成中"), null, { timeout: 10000 });
    await page.locator("#recent").scrollIntoViewIfNeeded();
    await shot(page, "03-card-scripting"); // 首頁卡片：生成中 chip
    await page.waitForFunction(() => {
      const cards = [...document.querySelectorAll("#recent a")];
      return cards.some((c) => c.innerText.includes(IDEA_A.slice(0, 6)) && c.innerText.includes("等待操作"));
    }, null, { timeout: 180000 }); // 5s 自動更新直到 job 完成
    const doneMs = (Date.now() - t0) / 1000;
    await page.locator("#recent").scrollIntoViewIfNeeded();
    await shot(page, "04-card-awaiting"); // 卡片變「等待操作」
    const pid = await newestPid(before);
    r.A = { pid, modalOpenMs: openMs, createdMs, frontendSeconds: doneMs };
    save(r);
    await page.goto(`${BASE}/studio?pid=${pid}`, { waitUntil: "networkidle" });
    await page.waitForTimeout(1200); // renderDetail 分鏡表
    await shot(page, "05-studio-shots"); // 工作台的分鏡
    await ctx.close();
    console.log("A done", JSON.stringify(r.A));
  }

  if (MODE === "b") {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "zh-TW" });
    const page = await ctx.newPage();
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    const before = await allPids();
    await page.fill("#hero-idea", IDEA_B);
    await page.click("#hero-start");
    await page.waitForSelector('[data-open]:not([disabled])', { timeout: 20000 }); // 建立回應已回
    const pid = await newestPid(before);
    await ctx.close(); // 立即關閉分頁（job 續跑）
    console.log("B tab closed, pid:", pid);
    // 伺服器端輪詢：等 job 完成（劇本寫回）
    const t0 = Date.now();
    let life = "";
    while (Date.now() - t0 < 180000) {
      const res = await fetch(`${BASE}/api/projects`, { headers: { "X-Requested-With": "fetch" } });
      const p = (await res.json()).projects.find((x) => x.id === pid);
      life = p && p.lifecycle;
      if (p && p.script_expanded && life === "awaiting") break;
      await new Promise((res2) => setTimeout(res2, 3000));
    }
    r.B = { pid, backgroundSeconds: (Date.now() - t0) / 1000 };
    save(r);
    const ctx2 = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "zh-TW" });
    const page2 = await ctx2.newPage();
    await page2.goto(BASE + "/", { waitUntil: "networkidle" });
    await page2.waitForFunction((idea) => {
      const cards = [...document.querySelectorAll("#recent a")];
      return cards.some((c) => c.innerText.includes(idea.slice(0, 6)) && c.innerText.includes("等待操作"));
    }, IDEA_B, { timeout: 15000 });
    await page2.locator("#recent").scrollIntoViewIfNeeded();
    await shot(page2, "06-card-b-after-reopen"); // 重開首頁：B 卡「等待操作」
    await page2.goto(`${BASE}/studio?pid=${pid}`, { waitUntil: "networkidle" });
    await page2.waitForTimeout(1200);
    await shot(page2, "07-studio-b-script-written"); // 劇本已寫回原專案
    await ctx2.close();
    console.log("B done", JSON.stringify(r.B));
  }

  if (MODE === "c-fail") {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "zh-TW" });
    const page = await ctx.newPage();
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    const before = await allPids();
    await page.fill("#hero-idea", IDEA_C);
    await page.click("#hero-start");
    await page.waitForSelector('[data-open]:not([disabled])', { timeout: 20000 });
    await page.waitForSelector("[data-start-err]:not([hidden])", { timeout: 60000 }); // LLM 失敗
    await shot(page, "08-modal-failure-live"); // 彈窗失敗＋中文原因
    const pid = await newestPid(before);
    await page.click("[data-bg]");
    await page.waitForFunction(() => document.body.innerText.includes("生成失敗"), null, { timeout: 15000 });
    await page.locator("#recent").scrollIntoViewIfNeeded();
    await shot(page, "09-card-failed-live"); // 卡片「生成失敗」
    await page.goto(`${BASE}/studio?pid=${pid}`, { waitUntil: "networkidle" });
    await page.waitForSelector("#script-banner:not([hidden])", { timeout: 10000 });
    await page.waitForTimeout(500);
    await shot(page, "10-studio-failure-live"); // 工作台：中文原因＋重試
    const banner = await page.textContent("#script-banner");
    r.C = { pid, banner: (banner || "").trim().slice(0, 200) };
    save(r);
    await ctx.close();
    console.log("C-fail done", JSON.stringify(r.C));
  }

  if (MODE === "c-retry") {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "zh-TW" });
    const page = await ctx.newPage();
    await page.goto(`${BASE}/studio?pid=${r.C.pid}`, { waitUntil: "networkidle" });
    await page.waitForSelector("#script-banner:not([hidden])", { timeout: 10000 });
    await page.click("[data-script-retry]"); // 重試：沿用原專案
    await page.waitForFunction(() => {
      const sb = document.querySelector("#script-banner");
      return sb && sb.hidden; // 成功後狀態列隱藏
    }, null, { timeout: 180000 });
    await page.waitForTimeout(1000);
    await shot(page, "11-studio-retry-success"); // 同一專案完成
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.waitForFunction((idea) => {
      const cards = [...document.querySelectorAll("#recent a")];
      return cards.some((c) => c.innerText.includes(idea.slice(0, 6)) && c.innerText.includes("等待操作"));
    }, IDEA_C, { timeout: 15000 });
    await page.locator("#recent").scrollIntoViewIfNeeded();
    await shot(page, "12-card-c-awaiting"); // 卡片「等待操作」
    const pids = await allPids();
    r.C.totalProjects = pids.length;
    save(r);
    await ctx.close();
    console.log("C-retry done", JSON.stringify(r.C));
  }

  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
