// e2e 隔離防護（WB-R01）：E2E 一律 fail-closed，絕不回退正式服務。
//
// 規則：
//   1. 必須明確提供 E2E_BASE_URL（隔離測試 server）；未提供 → 拒絕啟動。
//   2. URL 指向正式服務 → 拒絕：任何 host 的 port 35350；黑名單網域（含子網域、尾點）；
//      PUBLIC_BASE_URL（process.env，否則讀 repo .env）的 host——非 loopback 不論 port，loopback 需 port 相符。
//   3. 僅 port 不同不視為隔離：必須提供 E2E_DATA_DIR，且該目錄內有 e2e-isolation.json
//      標記（{ baseUrl, database: "isolated", createdAt }，由隔離 server 啟動腳本放置），
//      內容 baseUrl 與 E2E_BASE_URL 一致 → 才視為「隔離身分可確認」。
//      注意（finding 13）：標記是「啟動腳本的本機聲明」，不是對遠端 server 的證明——
//      服務端確實使用隔離 Store 的保證，需 config.py 支援 REACH_DATA_DIR（見 r2-fix-report.md §3）。
//   4. 無法確認隔離身分 → 呼叫端必須 fail / skip（Blocked），不得改打正式服務。
//   5. 本模組不修改任何正式 server 程式（隔離機制需求另見 r2-fix-report.md）。
"use strict";

const fs = require("fs");
const path = require("path");

const OFFICIAL_LOCAL_PORTS = [35350];
const OFFICIAL_DOMAINS = [
  "reach.localhost",
  "reach-video.com",
  "reachai.example.com",
];
const MARKER_NAME = "e2e-isolation.json";

function hostOf(raw) {
  try {
    return new URL(raw);
  } catch {
    return null;
  }
}

// loopback 類 host：同一台機器上可能有多個 port，PUBLIC_BASE_URL 比對需精確到 port
const LOOPBACK = /^(127\.\d+\.\d+\.\d+|localhost|\[::1\]|::1|0\.0\.0\.0|\[::ffff:7f00:1\]|\[::\])$/;

function normHost(h) {
  return String(h || "").toLowerCase().replace(/\.$/, "");
}

function portOf(u) {
  return u.port ? Number(u.port) : u.protocol === "https:" ? 443 : 80;
}

// Playwright 不會載入 .env；為免 PUBLIC_BASE_URL 只寫在 .env 而漏判，這裡自行讀取。
// 只取該行的值做比對，絕不輸出內容；讀不到回傳空字串。
function readDotenvPublicBase() {
  const p = process.env.E2E_DOTENV_PATH || path.join(__dirname, "..", ".env");
  let txt;
  try {
    txt = fs.readFileSync(p, "utf8");
  } catch {
    return "";
  }
  for (const line of txt.split(/\r?\n/)) {
    const m = line.match(/^\s*(?:export\s+)?PUBLIC_BASE_URL\s*=\s*(.*)$/);
    if (m) return m[1].trim().replace(/^(['"])(.*)\1$/, "$2");
  }
  return "";
}

// 容許省略 scheme（例如 "prod.example.io:8443"）：裸值一律補 http:// 再解析——直接 new URL()
// 會把 "host:port" 的 host: 誤判成 scheme 而回傳空 hostname（WB-R02 finding 16）。
// 仍無法解析或非 http(s) 則回 null（略過此條，其餘規則照常生效）。
function parseLoose(v) {
  if (!v) return null;
  const withScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(v) ? v : "http://" + v;
  const u = hostOf(withScheme);
  return u && /^https?:$/.test(u.protocol) ? u : null;
}

function isOfficial(u) {
  if (!u) return true; // 無法解析＝不信任
  const host = normHost(u.hostname);
  const port = portOf(u);
  // 任何 host 的 35350 一律拒絕：localhost.／0.0.0.0／[::ffff:127.0.0.1]／區網 IP 都可能連到本機正式服務
  if (OFFICIAL_LOCAL_PORTS.includes(port)) return true;
  if (OFFICIAL_DOMAINS.some((d) => host === d || host.endsWith("." + d))) return true;
  // 正式對外位址：process.env 優先，其次 repo 根目錄 .env 的 PUBLIC_BASE_URL
  const pub = String(process.env.PUBLIC_BASE_URL || readDotenvPublicBase()).trim();
  const pu = parseLoose(pub);
  if (pu) {
    const ph = normHost(pu.hostname);
    // 非 loopback：同 host 任何 port 都視為正式；loopback：需 host+port 精確相符
    if (ph === host && (!LOOPBACK.test(ph) || portOf(pu) === port)) return true;
  }
  return false;
}

/**
 * 解析並驗證隔離測試環境。回傳 { ok: true, url, dataDir, runId }；不合法時 throw，
 * 訊息可直接顯示給執行者。opts：{ requireMarker: boolean }（預設 true）。
 */
function resolveIsolation(opts = {}) {
  const requireMarker = opts.requireMarker !== false;
  const raw = (process.env.E2E_BASE_URL || "").trim();
  const problems = [];
  if (!raw) {
    throw new Error(
      "[E2E 隔離防護] 未設定 E2E_BASE_URL——E2E 不再預設連線正式服務（35350）。" +
        "請啟動隔離測試 server 並設定 E2E_BASE_URL 與 E2E_DATA_DIR（含 e2e-isolation.json 標記）。",
    );
  }
  const u = hostOf(raw);
  if (!u || !/^https?:$/.test(u.protocol)) problems.push(`E2E_BASE_URL 非合法 http(s) URL：${raw}`);
  if (isOfficial(u)) problems.push(`E2E_BASE_URL 指向正式服務（${raw}）：禁止對 35350／正式網域執行 E2E`);
  const dataDir = (process.env.E2E_DATA_DIR || "").trim();
  if (!dataDir) problems.push("未設定 E2E_DATA_DIR（隔離 server 的專屬 data 目錄）；僅 port 不同不視為隔離");
  if (problems.length) throw new Error("[E2E 隔離防護] " + problems.join("；"));
  const abs = path.resolve(dataDir);
  if (requireMarker) {
    const markerPath = path.join(abs, MARKER_NAME);
    let marker = null;
    try {
      marker = JSON.parse(fs.readFileSync(markerPath, "utf8"));
    } catch {
      throw new Error(
        `[E2E 隔離防護] 無法確認隔離身分：${markerPath} 不存在或不可讀。` +
          "請由隔離 server 啟動腳本放置標記（含 baseUrl 與 database:\"isolated\"）；本輪拒絕執行，不回退正式服務。",
      );
    }
    const mUrl = String(marker.baseUrl || "").replace(/\/$/, "");
    if (mUrl !== raw.replace(/\/$/, "")) {
      throw new Error(`[E2E 隔離防護] 隔離標記的 baseUrl（${mUrl}）與 E2E_BASE_URL（${raw}）不一致——疑似標記錯置，拒絕執行。`);
    }
    if (marker.database !== "isolated") {
      throw new Error("[E2E 隔離防護] 隔離標記未宣告 database:\"isolated\"——拒絕執行。");
    }
  }
  return { ok: true, url: raw.replace(/\/$/, ""), dataDir: abs, runId: (process.env.E2E_RUN_ID || "").trim() };
}

/**
 * finding 13 的執行期阻擋：client 與 app 同機（同 repo）→ 直接檢查 reach_video/config.py
 * 是否已支援 REACH_DATA_DIR。未支援＝任何 app instance 都寫正式 ROOT/data → 寫入型 E2E
 * 一律不得執行（呼叫端 fail / Blocked）。可傳 configPath 覆寫（測試用）。
 */
function serverIsolationReady(configPath) {
  try {
    const p = configPath || path.join(__dirname, "..", "reach_video", "config.py");
    return fs.readFileSync(p, "utf8").includes("REACH_DATA_DIR");
  } catch {
    return false;
  }
}

module.exports = { resolveIsolation, isOfficial, serverIsolationReady, MARKER_NAME };
