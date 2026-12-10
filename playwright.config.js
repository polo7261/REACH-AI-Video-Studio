// Playwright 設定：Workbench E2E 走「setup project → storageState」的登入模式（F-1 修復）。
//
// 執行（WB-R01 修復後：**不再預設連正式 35350**，一律 fail-closed）：
//   1) 起隔離測試 server（獨立 data 目錄＋獨立 PostgreSQL，如 reach_iam_test），
//      於其 data 目錄放置 e2e-isolation.json 標記（{ baseUrl, database: "isolated", createdAt }）。
//   2) export E2E_BASE_URL=http://127.0.0.1:<隔離port> E2E_DATA_DIR=<隔離data目錄>
//   3) npx playwright test tests/e2e_workbench.spec.js
//
// 未設定 E2E_BASE_URL、指向正式服務（35350／正式網域）、或隔離身分不可確認時，
// config 載入即拋錯拒絕啟動；登入失敗／server 不可用皆直接 Fail，不回退正式服務。
// 憑證與 state 僅存 gitignored 的 tests/.auth/。
const { defineConfig } = require("@playwright/test");
const { resolveIsolation } = require("./tests/e2e.isolation-guard.js");

// 載入即驗證：不通過就拒絕啟動（WB-R01 負面案例的機制化）。
resolveIsolation();

const BASE_URL = process.env.E2E_BASE_URL.trim();

module.exports = defineConfig({
  testDir: "./tests",
  timeout: 30000,
  workers: 1, // 測試共用專用測試專案，保持順序執行
  reporter: [["list"]],
  use: {
    baseURL: BASE_URL,
    // 所有 API mutation（PUT/POST/DELETE）自帶 CSRF 證據；瀏覽器頁面內的 fetch
    // 由 workbench.js 自行帶此 header，多一份不影響行為。GET 帶著亦無妨。
    extraHTTPHeaders: { "X-Requested-With": "fetch" },
  },
  projects: [
    {
      name: "setup",
      testMatch: /e2e\.auth-setup\.js/,
    },
    {
      name: "workbench",
      testMatch: /e2e_workbench\.spec\.js/,
      dependencies: ["setup"], // setup 失敗（登入失敗／隔離身分不可確認）→ 本 project 全部 skip（fail-closed）
      use: {
        storageState: "tests/.auth/state.json",
      },
    },
    {
      // 自由創作導向修正（fix/workbench-route）：首頁卡片 → 工作台 → 下一步 → 畫布
      name: "route-fix",
      testMatch: /e2e_route_fix\.spec\.js/,
      dependencies: ["setup"],
      use: {
        storageState: "tests/.auth/state.json",
      },
    },
    {
      // 外掛登入牆（feat/plugin-login-wall）匿名側：外掛頁 public 探測、401 login_required body、
      // 未登入生成→彈窗→登入→自動重送、待核准行內提示（不帶 storageState）
      name: "loginwall",
      testMatch: /e2e_loginwall\.spec\.js/,
      dependencies: ["setup"],
    },
    {
      // 外掛登入牆登入側：已登入點生成直接成功、不出現彈窗（storageState 來自 setup）
      name: "loginwall-auth",
      testMatch: /e2e_loginwall_auth\.spec\.js/,
      dependencies: ["setup"],
      use: {
        storageState: "tests/.auth/state.json",
      },
    },
    {
      // 登入／註冊彈窗互動修正（fix/auth-modal-interaction）匿名側：遮罩／ESC 不關窗、
      // 失敗保留輸入、稍後再說、捲動鎖定、焦點陷阱、OAuth 失敗恢復（桌機）
      name: "auth-modal",
      testMatch: /e2e_auth_modal\.spec\.js/,
      dependencies: ["setup"],
    },
    {
      // 同上，行動版視窗（觸控）：鍵盤／滑鼠／觸控操作相容
      name: "auth-modal-mobile",
      testMatch: /e2e_auth_modal\.spec\.js/,
      dependencies: ["setup"],
      use: {
        viewport: { width: 390, height: 844 },
        hasTouch: true,
        isMobile: true,
      },
    },
    {
      // M3：AI Director V3 UI——Desktop/Mobile × Light/Dark 截圖比對
      name: "directorv3",
      testMatch: /e2e_director_v3\.spec\.js/,
      dependencies: ["setup"],
      use: {
        storageState: "tests/.auth/state.json",
      },
    },
    {
      // M3 UI hotfix：可見性行為斷言（列表/工作區互斥、tab pane 互斥、卡片對比、topbar 不透明）
      name: "directorv3vis",
      testMatch: /e2e_director_v3_visibility\.spec\.js/,
      dependencies: ["setup"],
      use: {
        storageState: "tests/.auth/state.json",
      },
    },
    {
      // Round 2：UI-IMMERSIVE §八 18 項驗收（多解析度）＋ DIR-RENDER Phase C/D/E
      name: "director-r2",
      testMatch: /e2e_director_r2\.spec\.js/,
      dependencies: ["setup"],
      use: {
        storageState: "tests/.auth/state.json",
      },
    },
    {
      // DIR-RENDER-01：AI 訊息 Markdown 渲染＋XSS 負向（<script>/onerror=/javascript:）
      name: "directorrender",
      testMatch: /e2e_director_render\.spec\.js/,
      dependencies: ["setup"],
      use: {
        storageState: "tests/.auth/state.json",
      },
    },
    {
      // isolationGuard auto fixture 的執行回歸（第五輪 P1-b）：不登入、不連 server，
      // 驗證 context.route 攔截真的註冊（fixture tuple 寫錯時此 project 會真連 35350 而失敗）。
      name: "fixture-probe",
      testMatch: /e2e_fixture_probe\.spec\.js/,
    },
  ],
});
