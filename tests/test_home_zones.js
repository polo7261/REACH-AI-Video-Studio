"use strict";
// F1-a：首頁／專案頁兩區分類與卡片導向（static/project_route.js 純邏輯）。
const test = require("node:test");
const assert = require("node:assert");
const { projectZone, projectHref, sourceLabel } = require("../static/project_route.js");

const t = (k) => ({
  "home.tagUnstarted": "未開始",
  "src.workbench": "工作台",
  "src.canvas": "畫布",
  "src.director": "導演",
}[k] || k);

test("分區：studio→專案；workbench/canvas/director/unknown→自由創作", () => {
  assert.equal(projectZone({ creation_source: "studio" }), "projects");
  assert.equal(projectZone({ creation_source: "workbench" }), "free");
  assert.equal(projectZone({ creation_source: "canvas" }), "free");
  assert.equal(projectZone({ creation_source: "director" }), "free");
  assert.equal(projectZone({ creation_source: "unknown" }), "free");
  assert.equal(projectZone({}), "free"); // 缺欄位視同 unknown
});

test("導向：決策表各分支組出正確深連結", () => {
  assert.equal(projectHref({ id: "aa", workspace: "studio" }), "/studio?pid=aa");
  assert.equal(projectHref({ id: "bb", workspace: "canvas" }), "/canvas?pid=bb");
  assert.equal(projectHref({ id: "cc", workspace: "workbench", restore_sid: "s1" }), "/workbench?pid=cc&sid=s1");
  assert.equal(projectHref({ id: "dd", workspace: "workbench", restore_sid: null }), "/workbench?pid=dd");
  assert.equal(projectHref({ id: "ee", workspace: "director", restore_conv: "cv1" }), "/director?pid=ee&conv=cv1");
  assert.equal(projectHref({ id: "ff", workspace: "director", restore_conv: null }), "/director?pid=ff");
  assert.equal(projectHref({ id: "hh", workspace: "unknown" }), "/studio?pid=hh"); // §2 rule 7
  assert.equal(projectHref({ id: "gg" }), "/studio?pid=gg"); // 無 workspace 欄位 → 預設 studio
});

test("導向：pid/sid/conv 送 encodeURIComponent", () => {
  assert.equal(projectHref({ id: "a b", workspace: "workbench", restore_sid: "s&x" }), "/workbench?pid=a%20b&sid=s%26x");
  assert.equal(projectHref({ id: "a b", workspace: "director", restore_conv: "c?x" }), "/director?pid=a%20b&conv=c%3Fx");
});

test("小標籤：工作台／畫布／導演／未開始", () => {
  assert.equal(sourceLabel({ creation_source: "workbench" }, t), "工作台");
  assert.equal(sourceLabel({ creation_source: "canvas" }, t), "畫布");
  assert.equal(sourceLabel({ creation_source: "director" }, t), "導演");
  assert.equal(sourceLabel({ creation_source: "unknown" }, t), "未開始");
  assert.equal(sourceLabel({}, t), "未開始");
});
