// 自由創作導向修正（fix/workbench-route）E2E——隔離 server。
// 執行（playwright.config.js：setup project → storageState 登入，fail-closed）：
//   E2E_BASE_URL=http://127.0.0.1:35352 E2E_DATA_DIR=/tmp/route-e2e-data \
//   REACH_E2E_EMAIL=... REACH_E2E_PASSWORD=... \
//   node_modules/.bin/playwright test tests/e2e_route_fix.spec.js
//
// 環境假設：
//   - 隔離 server：REACH_PORT=35352、REACH_DATA_DIR=E2E_DATA_DIR（暫存目錄，內含
//     e2e-isolation.json 標記）、DATABASE_URL=reach_iam_test_s2a；絕不連正式 35350／正式 data/。
//   - 本 spec 直寫「隔離 data dir」的專案檔當測試資料（E2E 專用 id 前綴 e2eroute；
//     隔離 store 結束時整體銷毀；絕不碰正式 data/）。GET /api/projects 純讀契約另由
//     tests/test_home_zones.py 的 R8 bytes 斷言涵蓋。
//   - 導向（需求 1）與下一步按鈕（需求 2）的狀態矩陣另由單元／node 測試涵蓋；
//     這裡驗真實頁面的點擊流程：首頁卡片 → 工作台 → 下一步 → 畫布。
const { expect } = require("@playwright/test");
const { test } = require("./e2e.fixture.js");
const fs = require("fs");
const path = require("path");

const DATA_DIR = process.env.E2E_DATA_DIR;
const BASE = process.env.E2E_BASE_URL;

function writeProject(pid, plan) {
  fs.mkdirSync(path.join(DATA_DIR, "projects"), { recursive: true });
  fs.writeFileSync(path.join(DATA_DIR, "projects", `${pid}.json`),
                   JSON.stringify(plan, null, 1), "utf8");
}
function writeMedia(pid, name, bytes) {
  fs.mkdirSync(path.join(DATA_DIR, "media", pid), { recursive: true });
  fs.writeFileSync(path.join(DATA_DIR, "media", pid, name), bytes);
}
function basePlan(pid, title, extra = {}) {
  return {
    id: pid, title, idea: "夜市", style: "cinematic", ratio: "16:9",
    duration_seconds: 24, created_at: "2026-12-01 00:00:00", stage: "storyboard",
    shots: [], workbench: { sessions: {} }, creation_source: "workbench",
    // S2a：DB（IAM）模式下未標記 workspace_id 的專案 fail-closed 不可見——
    // 指到 e2e 帳號（user 1）的 personal workspace（w_52a5c55416，測試 DB 固定）
    workspace_id: "w_52a5c55416", ...extra,
  };
}
const SESSION = (sid, updated) => ({ sid, title: "E2E session", skill_name: "自由創作",
                                     updated, shots: [{ image: "1.png" }] });

test.describe("自由創作導向（fix/workbench-route）", () => {
  test("首頁自由創作卡片 → 一律進 Skill 工作台（畫布有內容＋last_workspace=canvas 也一樣）", async ({ page }) => {
    writeProject("e2e0a1b2c3", basePlan("e2e0a1b2c3", "E2E 自由創作（有畫布）", {
      workbench: { sessions: { aaaaaaaa: SESSION("aaaaaaaa", "2026-12-01 01:00:00") } },
      canvas: { nodes: [{ id: "N9", prompt: "夜市", output: { type: "image", file: "c.png" } }] },
      last_workspace: "canvas", last_session_id: "aaaaaaaa",
    }));
    await page.goto(`${BASE}/`);
    const card = page.locator('a.rcard[href*="e2e0a1b2c3"]');
    await expect(card.first()).toBeVisible();
    await page.screenshot({ path: "tests/.auth/shot-home-freezone.png", fullPage: false });
    await card.first().click();
    // last_workspace=canvas 不得跳 /canvas；必須回工作台並還原 last_session_id
    await page.waitForURL(/\/workbench\?pid=e2e0a1b2c3&sid=aaaaaaaa$/);
  });

  test("工作台畫布無內容 → 下一步按鈕顯示預設文案、點了走送入 Canvas 流程", async ({ page }) => {
    writeProject("e2e0a1b2c4", basePlan("e2e0a1b2c4", "E2E 自由創作（無畫布）", {
      workbench: { sessions: { aaaaaaaa: SESSION("aaaaaaaa", "2026-12-01 01:00:00") } },
      last_workspace: "workbench", last_session_id: "aaaaaaaa",
    }));
    await page.goto(`${BASE}/workbench?pid=e2e0a1b2c4&sid=aaaaaaaa`);
    await page.waitForLoadState("networkidle");
    const nb = page.locator("#wb-next-step");
    await expect(nb).toBeVisible();
    await expect(nb).toHaveText(/下一步：無限畫布/);
    await nb.click();
    // 沿用既有「送入 Canvas」對話框（不另寫一套）：三個目標 radio 必出現
    await expect(page.locator('input[name="wb-c-target"]')).toHaveCount(3);
    await page.screenshot({ path: "tests/.auth/shot-next-step-no-canvas.png", fullPage: false });
  });

  test("工作台畫布有內容 → 按鈕變「繼續在畫布製作」、點了直接進 /canvas", async ({ page }) => {
    await page.goto(`${BASE}/workbench?pid=e2e0a1b2c3&sid=s1`);
    await page.waitForLoadState("networkidle");
    const nb = page.locator("#wb-next-step");
    await expect(nb).toBeVisible();
    await expect(nb).toHaveText(/繼續在畫布製作/);
    await page.screenshot({ path: "tests/.auth/shot-next-step-has-canvas.png", fullPage: false });
    await nb.click();
    await page.waitForURL(/\/canvas\?pid=e2e0a1b2c3/);
  });

  test("送入 Canvas 成功後 → 下一步按鈕立即切「繼續在畫布製作」（codex r1 P2-2）", async ({ page }) => {
    await page.goto(`${BASE}/workbench?pid=e2e0a1b2c4&sid=aaaaaaaa`);
    await page.waitForLoadState("networkidle");
    const nb = page.locator("#wb-next-step");
    await expect(nb).toHaveText(/下一步：無限畫布/);
    await nb.click();  // 送到無限畫布（無畫布內容）
    await expect(page.locator('input[name="wb-c-target"]')).toHaveCount(3);
    // 對話框預設「目前專案」→ 確認送入
    await page.locator('.wb-pop button').filter({ hasText: "送入 Canvas" }).click();
    // 送入成功（mode=current）→ 摘要刷新 → canvas_has_content=true → 按鈕切態
    await expect(nb).toHaveText(/繼續在畫布製作/, { timeout: 10000 });
  });

  test("只有影片、沒有圖片的專案 → 首頁卡片用 <video> 封面（方案 A）", async ({ page }) => {
    writeProject("e2e0a1b2c5", basePlan("e2e0a1b2c5", "E2E 自由創作（僅影片）", {
      workbench: { sessions: { aaaaaaaa: { sid: "aaaaaaaa", title: "S", skill_name: "自由創作",
                                     updated: "2026-12-01 01:00:00",
                                     shots: [{ video: "v.mp4" }] } } },
      last_workspace: "workbench", last_session_id: "aaaaaaaa",
    }));
    writeMedia("e2e0a1b2c5", "v.mp4", Buffer.alloc(1024, 1));
    await page.goto(`${BASE}/`);
    const card = page.locator('a.rcard[href*="e2e0a1b2c5"]');
    await expect(card.first()).toBeVisible();
    await expect(card.locator(".rthumb video")).toHaveCount(1);
    await expect(card.locator(".rthumb img")).toHaveCount(0);
  });
});
