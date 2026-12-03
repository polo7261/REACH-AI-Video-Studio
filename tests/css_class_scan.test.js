// M3 UI hotfix：掃 director3.js 用到的 class（classList.add/remove/toggle 字面值），
// 斷言 app.css 有對應規則——防止再出現「JS 切 class 但 CSS 沒規則」的錯亂。
// 執行：node --test tests/css_class_scan.test.js
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const assert = require("node:assert");

const ROOT = path.join(__dirname, "..");
const js = fs.readFileSync(path.join(ROOT, "static", "director3.js"), "utf8");
const css = fs.readFileSync(path.join(ROOT, "static", "app.css"), "utf8");

// 抓 classList.(add|remove|toggle)("cls"...) 的所有字面 class 名（toggle 第二參數不影響「有用到」）
const used = new Set();
for (const m of js.matchAll(/classList\.(?:add|remove|toggle)\(([^)]*\))/g)) {
  for (const s of m[1].matchAll(/"([^"]+)"/g)) used.add(s[1]);
}

function cssHasRule(cls) {
  // 規則選擇器含 .cls（.hidden / .dv3-conv.on / .dv3-tabs button.on 等）；
  // 註解裡不算——粗掃去註解後比對。
  const noComment = css.replace(/\/\*[\s\S]*?\*\//g, "");
  return new RegExp(`\\.${cls}(?=[\\s{,:.[>+~])`).test(noComment);
}

test("director3.js 用到的每個 class 在 app.css 都有規則", () => {
  assert.ok(used.size > 0, "掃描應至少找到一個 class");
  const missing = [...used].filter((c) => !cssHasRule(c));
  assert.deepStrictEqual(missing, [],
    `這些 class 被 director3.js 切換但 app.css 無規則：${missing.join(", ")}`);
});

test("關鍵 class（hidden、on）明確存在", () => {
  assert.ok(used.has("hidden") && used.has("on"), "director3.js 應使用 hidden 與 on");
  assert.ok(cssHasRule("hidden"), "app.css 需有 .hidden 規則（display:none）");
  assert.ok(cssHasRule("on"), "app.css 需有 .on 規則");
});
