// e2e 登入 setup（F-1 修復＋WB-R01）：以專用測試帳號取得 storageState，供 workbench project 使用。
//
// 帳號來源（擇一，密碼不入版控、不輸出）：
//   1. REACH_E2E_EMAIL / REACH_E2E_PASSWORD 環境變數
//   2. tests/.auth/credentials.local.json（{ "email": ..., "password": ... }；gitignored）
// 行為（WB-R01）：僅對 E2E_BASE_URL（隔離 server）登入；未提供 E2E_BASE_URL → 直接 Fail；
// 登入失敗 → Fail，不自動改用任何正式帳號／正式服務。
const { test, expect } = require("@playwright/test");
const fs = require("fs");
const { resolveIsolation } = require("./e2e.isolation-guard.js");
const { guardedApiCall } = require("./e2e.route-guard.js");

const CRED_PATH = "tests/.auth/credentials.local.json";
const STATE_PATH = "tests/.auth/state.json";

test("e2e 登入並寫出 storageState（隔離 server）", async ({ request }) => {
  const iso = resolveIsolation(); // 未提供隔離端點／正式位址 → 此處即 Fail
  let email = process.env.REACH_E2E_EMAIL;
  let password = process.env.REACH_E2E_PASSWORD;
  if ((!email || !password) && fs.existsSync(CRED_PATH)) {
    ({ email, password } = JSON.parse(fs.readFileSync(CRED_PATH, "utf8")));
  }
  expect(email && password, "缺少 e2e 測試帳號：請建立 tests/.auth/credentials.local.json 或設定 REACH_E2E_EMAIL/REACH_E2E_PASSWORD（不會回退正式帳號）").toBeTruthy();

  // 同一套 egress guard（host 檢查＋呼叫前重驗標記）；maxRedirects:0——307/308 會保留
  // method 與 body，不得把登入憑證轉送到任何非隔離端點（finding 4）
  const r = await guardedApiCall(request, "POST", `${iso.url}/api/auth/login`, {
    data: { email, password }, baseHost: new URL(iso.url).host,
  });
  expect(r.ok(), `e2e 測試帳號登入失敗（${iso.url}）：HTTP ${r.status()}——Fail-closed，不回退正式服務`).toBeTruthy();
  fs.mkdirSync("tests/.auth", { recursive: true });
  await request.storageState({ path: STATE_PATH });
});
