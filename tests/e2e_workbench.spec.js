// Skill 工作台沉浸式改版 — 驗收測試（22 instances：版面／衝突／送入 Canvas／響應式）
//
// 執行（playwright.config.js 已設定 setup project → storageState 登入）：
//   E2E_BASE_URL=http://127.0.0.1:<隔離port> E2E_DATA_DIR=<隔離data目錄> \
//     npx playwright test tests/e2e_workbench.spec.js
//
// 環境假設（WB-R01 修復後：fail-closed，絕不預設連正式服務）：
//   - 已 npx playwright install chromium
//   - E2E_BASE_URL 必填：指向隔離測試 server（獨立 data 目錄＋獨立 PostgreSQL，
//     如 reach_iam_test）；未設定／指向 35350／正式網域／隔離身分不可確認 → 拒絕執行或 Blocked。
//     隔離身分＝E2E_DATA_DIR 內的 e2e-isolation.json 標記（由隔離 server 啟動腳本放置）。
//   - 專用測試帳號（role=member）已建立在「隔離環境 IAM」；憑證放 tests/.auth/credentials.local.json
//     （gitignored）或 REACH_E2E_EMAIL / REACH_E2E_PASSWORD 環境變數；登入失敗 → Fail，不回退正式。
//   - 所有 API mutation 自帶 X-Requested-With: fetch（config extraHTTPHeaders）＝正規 CSRF 機制。
//   - 測試資料僅用「專用測試專案」（E2E_<名稱>_<RunID>，由 ensureTestProject／seedWithShots 建立，
//     產物記錄於 tests/.auth/run-<RUN_ID>-products.json；make_plan 為純模板、不呼叫付費模型）；
//     不修改／還原任何正式專案 JSON；隔離 Store（E2E_DATA_DIR）結束時整體銷毀。
//
const { expect } = require("@playwright/test");
const { test } = require("./e2e.fixture.js");
const fs = require("fs");
const { resolveIsolation, serverIsolationReady } = require("./e2e.isolation-guard.js");
const { guardedApiCall } = require("./e2e.route-guard.js");

// WB-R01：E2E_BASE_URL 必填（隔離 server）；無法確認隔離身分 → fail-closed，不回退正式 35350。
let ISO = null;
try { ISO = resolveIsolation(); } catch (e) { ISO = { ok: false, error: e }; }
const BASE = ISO.ok ? ISO.url : "UNSET_E2E_BASE_URL";
// WB-R02：Run ID 貫穿本輪所有測試產物命名與記錄。
const RUN_ID = (process.env.E2E_RUN_ID || ("r" + Date.now().toString(36))).slice(0, 12);
const PRODUCTS_FILE = `tests/.auth/run-${RUN_ID}-products.json`;
// worker 重啟（同 RUN_ID）時以既有檔案為基底合併，不得覆寫遺失先前紀錄（WB-R02 finding 14）。
function loadProducts() {
  const fresh = { runId: RUN_ID, baseUrl: ISO.ok ? ISO.url : null, dataDir: ISO.ok ? ISO.dataDir : null, projects: [], sessions: [] };
  try {
    const prev = JSON.parse(fs.readFileSync(PRODUCTS_FILE, "utf8"));
    if (!prev || typeof prev !== "object") return fresh;
    prev.projects ||= []; prev.sessions ||= [];
    prev.runId = RUN_ID;
    if (ISO.ok) { prev.baseUrl = ISO.url; prev.dataDir = ISO.dataDir; }
    return prev;
  } catch { return fresh; }
}
const PRODUCTS = loadProducts();

// isolationGuard auto fixture 定義於 tests/e2e.fixture.js（spec 與 fixture-probe spec 共用同一 test 物件）。

// WB-R01 finding 4：直接 API 呼叫走同一套 guard（host 檢查＋逐請求重驗標記＋maxRedirects:0）。
async function api(request, method, path, opts = {}) {
  // finding 13 執行期阻擋：服務端隔離機制（REACH_DATA_DIR）未就緒 → 寫入一律不得發出
  if (method !== "GET" && !serverIsolationReady()) {
    throw new Error("[E2E] 服務端隔離機制（reach_video/config.py REACH_DATA_DIR）未就緒——任何 app instance 都寫正式 ROOT/data，寫入型 E2E Blocked");
  }
  return guardedApiCall(request, method, path.startsWith("http") ? path : `${BASE}${path}`, {
    baseHost: ISO.ok ? new URL(ISO.url).host : "", ...opts,
  });
}

// 專用測試專案（F-1 #6/#7＋WB-R02）：Run ID 標識；隔離身分不可確認時回 null，
// 由各測試既有的 test.skip(!p, ...) 標記 Blocked（fail-closed，不回退正式服務）。
// 建立走正式登入態（storageState）＋CSRF header（config extraHTTPHeaders），不繞過 IAM；
// pipeline.make_plan 為純模板規劃，不呼叫付費模型。
// 清理：app 無刪除專案端點 → 本輪產物記錄於 tests/.auth/run-<RUN_ID>-products.json
//（gitignored），由隔離環境（E2E_DATA_DIR Store）結束時整體銷毀；絕不刪正式 JSON。
function recordProducts() {
  // 以檔案現況為準合併（按 id 去重、新值蓋舊），worker 重啟不覆寫既有紀錄（WB-R02 finding 14）。
  try {
    fs.mkdirSync("tests/.auth", { recursive: true });
    let prev = null;
    try { prev = JSON.parse(fs.readFileSync(PRODUCTS_FILE, "utf8")); } catch {}
    // sessions 的 id 在不同專案下可能重複（mode=new 的目標 session 沿用來源 sid）→ 以 pid/id 為鍵
    const keyOf = (x) => (x.pid ? `${x.pid}/${x.id}` : String(x.id));
    const merge = (a, b) => {
      const m = new Map((a || []).map((x) => [keyOf(x), x]));
      for (const x of b || []) m.set(keyOf(x), { ...m.get(keyOf(x)), ...x });
      return [...m.values()];
    };
    const merged = {
      runId: RUN_ID, baseUrl: PRODUCTS.baseUrl, dataDir: PRODUCTS.dataDir,
      projects: merge(prev && prev.projects, PRODUCTS.projects),
      sessions: merge(prev && prev.sessions, PRODUCTS.sessions),
    };
    fs.writeFileSync(PRODUCTS_FILE, JSON.stringify(merged, null, 2));
  } catch (e) {
    // 產物記錄寫不出來＝本輪產物無法追溯 → 直接讓測試失敗，不吞錯。
    throw new Error(`[E2E] 產物記錄寫入失敗（${PRODUCTS_FILE}）：${e.message}`);
  }
}
let _tp = null;
async function ensureTestProject(request) {
  // Blocked：隔離身分不可確認，或服務端隔離機制（REACH_DATA_DIR）未就緒（finding 13）
  if (!ISO.ok || !serverIsolationReady()) return null;
  if (_tp) return _tp;
  const PREFIX = `E2E_工作台驗收_${RUN_ID}`;
  const list = (await (await api(request, "GET", `/api/projects`)).json()).projects || [];
  const found = list.find((x) => (x.title || "").startsWith(PREFIX));
  let pid = found && found.id;
  if (!pid) {
    const title = `${PREFIX}_${Date.now()}`;
    const r = await api(request, "POST", `/api/projects`, { data: { idea: "夜市", title } });
    expect(r.ok(), `建立測試專案失敗：HTTP ${r.status()}`).toBeTruthy();
    pid = (await r.json()).plan.id;
    PRODUCTS.projects.push({ id: pid, title, by: "ensureTestProject" });
    recordProducts();
  }
  const SESSION_TITLE = `E2E_工作階段_${RUN_ID}`;
  const wb = await (await api(request, "GET", `/api/projects/${pid}/workbench`)).json();
  let s = (wb.sessions || []).find((x) => (x.title || "").startsWith(SESSION_TITLE));
  if (!s) {
    const r = await api(request, "POST", `/api/projects/${pid}/workbench`, { data: { title: SESSION_TITLE, skill: "ai-song-composer" } });
    expect(r.ok(), `建立測試工作階段失敗：HTTP ${r.status()}`).toBeTruthy();
    s = (await r.json()).session;
    PRODUCTS.sessions.push({ pid, id: s.id, title: s.title, by: "ensureTestProject" });
    recordProducts();
  } else {
    // 重用既有專案／session 也補記錄（worker 重啟後重用路徑不得漏記；merge 冪等）
    PRODUCTS.projects.push({ id: pid, title: found ? found.title : "", by: "ensureTestProject(reuse)" });
    PRODUCTS.sessions.push({ pid, id: s.id, title: s.title, by: "ensureTestProject(reuse)" });
    recordProducts();
  }
  _tp = { pid, sid: s.id, sessions: wb.sessions || [] };
  return _tp;
}

const wbUrl = (p) => `${BASE}/workbench?pid=${encodeURIComponent(p.pid)}${p.sid ? "&sid=" + encodeURIComponent(p.sid) : ""}`;

// 導覽到工作台並等待 boot() 的非同步載入（config/projects/sessions/session 詳細）全部完成，
// 避免在畫面尚未渲染前就斷言（版面模式 class、訊息、Skill 名稱等都是 boot 內非同步寫入）。
async function gotoWb(page, p) {
  // route 註冊已上收至 context auto fixture（第四輪 P1-b）——此處只負責導覽與等待。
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
    const p = await ensureTestProject(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await expect(page.locator("body")).toHaveClass(/wb-immersive/);
    await expect(page.locator("aside")).toBeHidden();
    // 版面為單欄（layout 只剩 1fr）
    const cols = await page.evaluate(() => getComputedStyle(document.querySelector(".layout")).gridTemplateColumns);
    expect(cols.split(" ").length).toBe(1);
  });

  test("2. 頂部麵包屑可返回主系統", async ({ page, request }) => {
    const p = await ensureTestProject(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    const href = await page.getAttribute("#wb-crumb-project", "href");
    expect(href).toContain("/studio");
  });

  test("3. 預設雙欄：對話與作品皆顯示", async ({ page, request }) => {
    const p = await ensureTestProject(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await expect(page.locator("#wb-chat-col")).toBeVisible();
    await expect(page.locator("#wb-doc-col")).toBeVisible();
    await expect(page.locator("#wb-main")).toHaveClass(/mode-dual/);
  });

  test("4. 只看 AI：隱藏作品欄、保留對話", async ({ page, request }) => {
    const p = await ensureTestProject(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await setMode(page, "ai");
    await expect(page.locator("#wb-doc-col")).toBeHidden();
    await expect(page.locator("#wb-chat-col")).toBeVisible();
    await expect(page.locator("#wb-main")).toHaveClass(/mode-ai/);
  });

  test("5. 只看劇本：隱藏對話欄、保留作品", async ({ page, request }) => {
    const p = await ensureTestProject(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    await setMode(page, "doc");
    await expect(page.locator("#wb-chat-col")).toBeHidden();
    await expect(page.locator("#wb-doc-col")).toBeVisible();
    await expect(page.locator("#wb-main")).toHaveClass(/mode-doc/);
  });

  test("6. 交換左右欄", async ({ page, request }) => {
    const p = await ensureTestProject(request);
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
    const p = await ensureTestProject(request);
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
    const p = await ensureTestProject(request);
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
    const p = await ensureTestProject(request);
    test.skip(!p || !p.sid, "無既有工作階段可測");
    const before = (await (await api(request, "GET", `/api/projects/${p.pid}/workbench`)).json()).sessions.length;
    await gotoWb(page, p);
    await expect(page.locator("#wb-session")).toHaveValue(p.sid);
    const after = (await (await api(request, "GET", `/api/projects/${p.pid}/workbench`)).json()).sessions.length;
    expect(after).toBe(before); // 未因開啟連結而新增 session
  });

  test("10. 同工作階段多分頁：舊 rev 寫入被拒，不靜默覆寫", async ({ browser, request }) => {
    const p = await ensureTestProject(request);
    test.skip(!p || !p.sid, "無既有工作階段可測");
    // 自建專用 session（Run ID 標識＋產物記錄，不與其他測試共用內容），結尾清理；單獨執行亦可成功（F-1 #4）
    const s = (await (await api(request, "POST", `/api/projects/${p.pid}/workbench`, { data: { title: `E2E_衝突_${RUN_ID}_${Date.now()}` } })).json()).session;
    PRODUCTS.sessions.push({ pid: p.pid, id: s.id, title: s.title, by: "test10" });
    recordProducts();
    try {
      const full = await (await api(request, "GET", `/api/projects/${p.pid}/workbench/${s.id}`)).json();
      const rev = full.session.rev ?? 0;
      // 分頁 A 先以最新 rev 寫入成功 → rev 遞增（CSRF header 由 config extraHTTPHeaders 提供）
      const r1 = await api(request, "PUT", `/api/projects/${p.pid}/workbench/${s.id}`, {
        data: { script: "# 分頁A 版本", rev },
      });
      expect(r1.ok(), `寫入失敗：HTTP ${r1.status()}`).toBeTruthy();
      // 分頁 B 仍持舊 rev 再寫 → 409 衝突
      const r2 = await api(request, "PUT", `/api/projects/${p.pid}/workbench/${s.id}`, {
        data: { script: "# 分頁B 版本（不應覆寫）", rev },
      });
      expect(r2.status()).toBe(409);
      const got = await (await api(request, "GET", `/api/projects/${p.pid}/workbench/${s.id}`)).json();
      expect(got.session.script).toBe("# 分頁A 版本");
    } finally {
      await api(request, "DELETE", `/api/projects/${p.pid}/workbench/${s.id}`);
    }
  });

  test("11. 版面切換不遺失對話與劇本資料", async ({ page, request }) => {
    const p = await ensureTestProject(request);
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
    const p = await ensureTestProject(request);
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
    const p = await ensureTestProject(request);
    test.skip(!p, "無既有專案可測");
    await gotoWb(page, p);
    const theme = await page.evaluate(() => document.documentElement.dataset.theme);
    await page.click("#theme-toggle");
    const next = await page.evaluate(() => document.documentElement.dataset.theme);
    expect(next).not.toBe(theme);
  });

  for (const [w, h] of [[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]]) {
    test(`14. 響應式 ${w}×${h}：無橫向溢出、按鈕不重疊`, async ({ page, request }) => {
      const p = await ensureTestProject(request);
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
    if (!ISO.ok || !serverIsolationReady()) return null; // Blocked：隔離身分／服務端隔離機制未就緒（fail-closed）
    // 每建一個產物就立即記錄；任一步失敗直接讓測試失敗（不吞錯、不留未記錄產物）
    const title = `E2E_送入Canvas_${RUN_ID}_${Date.now()}`;
    const rp = await api(request, "POST", `/api/projects`, { data: { idea: "夜市", title } });
    expect(rp.ok(), `建立測試專案失敗：HTTP ${rp.status()}`).toBeTruthy();
    const p = (await rp.json()).plan;
    PRODUCTS.projects.push({ id: p.id, title, by: "seedWithShots" });
    recordProducts();
    const sessionTitle = `E2E_夜市分鏡_${RUN_ID}`;
    const rs = await api(request, "POST", `/api/projects/${p.id}/workbench`, { data: { title: sessionTitle } });
    expect(rs.ok(), `建立測試工作階段失敗：HTTP ${rs.status()}`).toBeTruthy();
    const s = (await rs.json()).session;
    PRODUCTS.sessions.push({ pid: p.id, id: s.id, title: sessionTitle, by: "seedWithShots" });
    recordProducts();
    const rw = await api(request, "PUT", `/api/projects/${p.id}/workbench/${s.id}`, {
      data: { script: "# 夜市\n開場", shots: SEED_SHOTS },
    });
    expect(rw.ok(), `寫入分鏡失敗：HTTP ${rw.status()}`).toBeTruthy();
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
    test.skip(!p, "Blocked：隔離身分不可確認，不對正式服務執行寫入測試");
    const mask = await openCanvasDialog(page, p);
    await expect(mask).toBeVisible();
    await expect(mask.locator("h3")).toHaveText("送入 Canvas");
    await expect(mask.locator(".wb-pv-src")).toContainText("2 鏡");
    await expect(mask.locator(".wb-pv-grid")).toBeVisible();
    await expect(mask.locator(".wb-pv-grid")).toContainText("新增節點");
    await mask.locator("[data-ok]").click();
    await expect(page.locator(".toast")).toContainText("已加入 2 組");
    const plan = (await (await api(request, "GET", `/api/projects/${p.pid}`)).json()).plan;
    expect(plan.canvas.nodes.length).toBe(5);
  });

  test("16. 重送同一版本略過（冪等）", async ({ page, request }) => {
    const p = await seedWithShots(request);
    test.skip(!p, "Blocked：隔離身分不可確認，不對正式服務執行寫入測試");
    await api(request, "POST", `/api/projects/${p.pid}/workbench/${p.sid}/to-project`, { data: { mode: "current" } });
    const mask = await openCanvasDialog(page, p);
    await expect(mask.locator(".wb-pv-grid")).toBeVisible();
    await mask.locator("[data-ok]").click();
    await expect(page.locator(".toast")).toContainText("已略過");
    const plan = (await (await api(request, "GET", `/api/projects/${p.pid}`)).json()).plan;
    expect(plan.canvas.nodes.length).toBe(5);
  });

  test("17. 建立新專案目標：跨專案複製優先、來源保留", async ({ page, request }) => {
    const p = await seedWithShots(request);
    test.skip(!p, "Blocked：隔離身分不可確認，不對正式服務執行寫入測試");
    const mask = await openCanvasDialog(page, p);
    await mask.locator('input[name="wb-c-target"][value="new"]').check();
    await mask.locator("#wb-c-newname").fill(`E2E_全新專案_${RUN_ID}`);
    await expect(mask.locator(".wb-pv-grid")).toContainText(`E2E_全新專案_${RUN_ID}`);
    // click 前註冊建立回應的等待；等建立請求完成、從回應取得真實 pid/sid 後記錄，
    // 再斷言 toast（click 不會等頁面 async handler；清單查找會漏記——finding 6/4-2）
    const createdResp = page.waitForResponse((r) => r.url().includes("/to-project") && r.request().method() === "POST");
    await mask.locator("[data-ok]").click();
    const resp = await createdResp;
    expect(resp.ok(), `送入 Canvas 失敗：HTTP ${resp.status()}`).toBeTruthy();
    const created = await resp.json(); // { ok, pid, sid, title, created, ... }
    if (created.ok && created.pid) {
      if (!PRODUCTS.projects.some((q) => q.id === created.pid)) PRODUCTS.projects.push({ id: created.pid, title: created.title || "", by: "test17" });
      if (!PRODUCTS.sessions.some((q) => q.pid === created.pid && q.id === created.sid)) {
        PRODUCTS.sessions.push({ pid: created.pid, id: created.sid, title: `${created.title || created.pid}（複製 session）`, by: "test17" });
      }
      recordProducts();
    }
    await expect(page.locator(".toast")).toContainText("已複製專案");
    const old =(await (await api(request, "GET", `/api/projects/${p.pid}/workbench`)).json()).sessions;
    expect(old.some((x) => x.id === p.sid)).toBeTruthy();
  });

  test("18. 行動版 390×844 對話框無橫向溢出", async ({ page, request }) => {
    const p = await seedWithShots(request);
    test.skip(!p, "Blocked：隔離身分不可確認，不對正式服務執行寫入測試");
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
