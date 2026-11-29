// WB-R01 隔離防護的負面／正面案例（不需 server，node:test 直接跑）：
//   node --test tests/test_e2e_isolation_guard.js
// 覆蓋：未設定 E2E_BASE_URL → 拒絕；指向 35350／正式網域 → 拒絕；僅不同 port 但
// 隔離標記不可確認 → 拒絕；標記齊備且匹配 → 允許。
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { resolveIsolation } = require("./e2e.isolation-guard.js");

function withEnv(env, fn) {
  const keys = ["E2E_BASE_URL", "E2E_DATA_DIR", "E2E_RUN_ID", "PUBLIC_BASE_URL", "E2E_DOTENV_PATH"];
  const saved = Object.fromEntries(keys.map((k) => [k, process.env[k]]));
  try {
    for (const k of keys) delete process.env[k];
    // 預設指向不存在的 .env，測試絕不讀到 repo 真實 .env；個別案例可覆寫
    process.env.E2E_DOTENV_PATH = path.join(os.tmpdir(), "no-such-reach-dotenv");
    Object.assign(process.env, env);
    fn();
  } finally {
    for (const k of keys) {
      if (saved[k] === undefined) delete process.env[k];
      else process.env[k] = saved[k];
    }
  }
}

function assertRejects(env, needle) {
  withEnv(env, () => {
    assert.throws(() => resolveIsolation(), (e) => e.message.includes(needle), `應拒絕：${JSON.stringify(env)}`);
  });
}

test("未設定 E2E_BASE_URL → 拒絕執行", () => {
  assertRejects({}, "未設定 E2E_BASE_URL");
});

test("指向正式 port 35350（127.0.0.1／localhost）→ 拒絕", () => {
  assertRejects({ E2E_BASE_URL: "http://127.0.0.1:35350", E2E_DATA_DIR: "/tmp/x" }, "正式服務");
  assertRejects({ E2E_BASE_URL: "http://localhost:35350", E2E_DATA_DIR: "/tmp/x" }, "正式服務");
  assertRejects({ E2E_BASE_URL: "http://[::1]:35350", E2E_DATA_DIR: "/tmp/x" }, "正式服務");
});

test("指向正式網域 → 拒絕", () => {
  assertRejects({ E2E_BASE_URL: "https://reach-video.com", E2E_DATA_DIR: "/tmp/x" }, "正式服務");
  assertRejects({ E2E_BASE_URL: "https://sub.reach-video.com", E2E_DATA_DIR: "/tmp/x" }, "正式服務");
});

test("PUBLIC_BASE_URL 的 host 也列入黑名單 → 拒絕", () => {
  withEnv({ E2E_BASE_URL: "https://prod.example.io:8443", E2E_DATA_DIR: "/tmp/x", PUBLIC_BASE_URL: "https://prod.example.io:8443" }, () => {
    assert.throws(() => resolveIsolation(), (e) => e.message.includes("正式服務"));
  });
});

test("任何 host 的 35350（尾點、0.0.0.0、IPv4-mapped IPv6、區網 IP）→ 拒絕", () => {
  for (const u of [
    "http://localhost.:35350",
    "http://0.0.0.0:35350",
    "http://[::ffff:127.0.0.1]:35350",
    "http://192.168.1.10:35350",
  ]) {
    assertRejects({ E2E_BASE_URL: u, E2E_DATA_DIR: "/tmp/x" }, "正式服務");
  }
});

test("正式網域加尾點 → 拒絕", () => {
  assertRejects({ E2E_BASE_URL: "https://reach-video.com.", E2E_DATA_DIR: "/tmp/x" }, "正式服務");
});

test("PUBLIC_BASE_URL 的非 loopback host 換 port 仍拒絕", () => {
  assertRejects(
    { E2E_BASE_URL: "https://prod.example.io:9443", E2E_DATA_DIR: "/tmp/x", PUBLIC_BASE_URL: "https://prod.example.io" },
    "正式服務",
  );
});

test("PUBLIC_BASE_URL 只寫在 .env（process.env 未設）也會被讀到 → 拒絕", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "reach-dotenv-"));
  try {
    const envFile = path.join(dir, ".env");
    fs.writeFileSync(envFile, "FOO=1\nexport PUBLIC_BASE_URL=\"https://prod.example.io\"\n");
    assertRejects({ E2E_BASE_URL: "https://prod.example.io:8443", E2E_DATA_DIR: "/tmp/x", E2E_DOTENV_PATH: envFile }, "正式服務");
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("PUBLIC_BASE_URL 無法解析 → 不崩潰，其餘規則照常（仍要求隔離標記）", () => {
  assertRejects(
    { E2E_BASE_URL: "http://127.0.0.1:45998", E2E_DATA_DIR: "/tmp/definitely-not-a-reach-data-dir", PUBLIC_BASE_URL: "::not a url::" },
    "無法確認隔離身分",
  );
});

test("僅不同 port、隔離標記不可確認 → 拒絕（不得僅以 port 判定隔離）", () => {
  assertRejects({ E2E_BASE_URL: "http://127.0.0.1:45999", E2E_DATA_DIR: "/tmp/definitely-not-a-reach-data-dir" }, "無法確認隔離身分");
});

test("標記的 baseUrl 與 E2E_BASE_URL 不一致 → 拒絕", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "reach-iso-"));
  try {
    fs.writeFileSync(path.join(dir, "e2e-isolation.json"), JSON.stringify({ baseUrl: "http://127.0.0.1:46001", database: "isolated", createdAt: "t" }));
    assertRejects({ E2E_BASE_URL: "http://127.0.0.1:46002", E2E_DATA_DIR: dir }, "不一致");
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("標記未宣告 database=isolated → 拒絕", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "reach-iso-"));
  try {
    fs.writeFileSync(path.join(dir, "e2e-isolation.json"), JSON.stringify({ baseUrl: "http://127.0.0.1:46003", createdAt: "t" }));
    assertRejects({ E2E_BASE_URL: "http://127.0.0.1:46003", E2E_DATA_DIR: dir }, 'database:"isolated"');
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("正確隔離 server（標記齊備且匹配）→ 允許", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "reach-iso-"));
  try {
    fs.writeFileSync(path.join(dir, "e2e-isolation.json"), JSON.stringify({ baseUrl: "http://127.0.0.1:46004", database: "isolated", createdAt: "t" }));
    withEnv({ E2E_BASE_URL: "http://127.0.0.1:46004", E2E_DATA_DIR: dir, E2E_RUN_ID: "run42" }, () => {
      const r = resolveIsolation();
      assert.equal(r.ok, true);
      assert.equal(r.url, "http://127.0.0.1:46004");
      assert.equal(r.runId, "run42");
    });
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("PUBLIC_BASE_URL 為 loopback 正式 port 時，同機另一 port 的隔離 server（標記齊備）→ 允許", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "reach-iso-"));
  try {
    fs.writeFileSync(path.join(dir, "e2e-isolation.json"), JSON.stringify({ baseUrl: "http://127.0.0.1:46005", database: "isolated", createdAt: "t" }));
    withEnv({ E2E_BASE_URL: "http://127.0.0.1:46005", E2E_DATA_DIR: dir, PUBLIC_BASE_URL: "http://127.0.0.1:35350" }, () => {
      assert.equal(resolveIsolation().ok, true);
    });
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("PUBLIC_BASE_URL 省略 scheme 且含 port（host:port）→ 仍封鎖同 host 任何 port（finding 16）", () => {
  withEnv({ E2E_BASE_URL: "http://prod.example.io:9443", E2E_DATA_DIR: "/tmp/x", PUBLIC_BASE_URL: "prod.example.io:8443" }, () => {
    assert.throws(() => resolveIsolation(), (e) => e.message.includes("正式服務"));
  });
  withEnv({ E2E_BASE_URL: "http://prod.example.io:9443", E2E_DATA_DIR: "/tmp/x", PUBLIC_BASE_URL: "prod.example.io" }, () => {
    assert.throws(() => resolveIsolation(), (e) => e.message.includes("正式服務"));
  });
});

test("serverIsolationReady：config.py 已含 REACH_DATA_DIR → true；未含／檔案不存在 → false（finding 13）", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "reach-cfg-"));
  try {
    const withIt = path.join(dir, "with.py");
    fs.writeFileSync(withIt, 'DATA = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data")\n');
    assert.equal(require("./e2e.isolation-guard.js").serverIsolationReady(withIt), true);
    const withoutIt = path.join(dir, "without.py");
    fs.writeFileSync(withoutIt, 'DATA = ROOT / "data"\n');
    assert.equal(require("./e2e.isolation-guard.js").serverIsolationReady(withoutIt), false);
    assert.equal(require("./e2e.isolation-guard.js").serverIsolationReady(path.join(dir, "missing.py")), false);
    // commit E（736a6e9）後：config.py 已支援 REACH_DATA_DIR（config.DATA 隨環境變數指向隔離路徑）
    // → 服務端隔離機制就緒，寫入型 E2E 解除 Blocked（行為面由 tests/test_config_data_dir.py 驗證）
    assert.equal(require("./e2e.isolation-guard.js").serverIsolationReady(), true);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
