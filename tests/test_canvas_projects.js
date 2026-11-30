"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { projectLabel, dropdownProjects, resolveInitialProject } = require("../static/canvas_projects.js");
const { createProjectLoader } = require("../static/canvas_loader.js");

const PROJECTS = [
  { id: "S", title: "一句話專案", creation_source: "studio" },
  { id: "W", title: "工作台作品", creation_source: "workbench" },
  { id: "D", title: "導演專案", creation_source: "director" },
  { id: "U", title: "未分類", creation_source: "unknown" },
];

test("下拉只列 studio 專案，自由創作／導演／未分類都不出現", () => {
  assert.deepEqual(dropdownProjects(PROJECTS, null).map((p) => p.id), ["S"]);
});

test("?pid=自由創作時，選單額外顯示該專案並標示自由創作", () => {
  const opts = dropdownProjects(PROJECTS, "W");
  assert.deepEqual(opts.map((p) => p.id), ["S", "W"]);
  assert.equal(projectLabel(opts[1]), "工作台作品（自由創作）");
});

test("由 URL 進入自由創作專案時不默默切到別的專案", () => {
  assert.equal(resolveInitialProject(PROJECTS, "W"), "W");
  assert.equal(resolveInitialProject(PROJECTS, "D"), "D");
  assert.equal(resolveInitialProject(PROJECTS, "U"), "U");
});

test("目前專案本身是 studio 時選單不重複出現", () => {
  assert.deepEqual(dropdownProjects(PROJECTS, "S").map((p) => p.id), ["S"]);
});

test("無效 pid 才回退到第一個 studio；沒有 studio 才退而求其次", () => {
  assert.equal(resolveInitialProject(PROJECTS, "NOPE"), "S");
  assert.equal(resolveInitialProject([PROJECTS[1], PROJECTS[2]], null), "W");
  assert.equal(resolveInitialProject([], null), null);
});

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

test("A→B 快速切換：A 被 abort，B 先到就只套用 B", async () => {
  const applied = [];
  let dA;
  const loader = createProjectLoader({
    fetchCanvas: (pid, signal) => {
      if (pid === "A") {
        dA = deferred();
        signal.addEventListener("abort", () => dA.reject(Object.assign(new Error("aborted"), { name: "AbortError" })), { once: true });
        return dA.promise;
      }
      return Promise.resolve({ pid: "B" });
    },
    apply: (pid) => { applied.push(pid); },
    fail: () => { applied.push("fail"); },
  });

  const a = loader.switchTo("A");
  await new Promise((r) => setImmediate(r));
  await loader.switchTo("B");
  dA.resolve({ pid: "A" }); // A 即使回應也不得蓋掉 B
  await a;
  assert.deepEqual(applied, ["B"]);
});

test("正常載入會套用；cancel 後不再套用", async () => {
  const applied = [];
  const loader = createProjectLoader({
    fetchCanvas: (pid, signal) => new Promise((resolve, reject) => {
      signal.addEventListener("abort", () => reject(Object.assign(new Error("aborted"), { name: "AbortError" })), { once: true });
      setTimeout(() => resolve({ pid }), 10);
    }),
    apply: (pid) => { applied.push(pid); },
    fail: () => { applied.push("fail"); },
  });
  await loader.switchTo("A");
  assert.deepEqual(applied, ["A"]);
  const b = loader.switchTo("B");
  loader.cancel();
  await b;
  assert.deepEqual(applied, ["A"]);
});

test("非 abort 的錯誤才呼叫 fail", async () => {
  const failed = [];
  const loader = createProjectLoader({
    fetchCanvas: () => Promise.reject(new Error("boom")),
    apply: () => {},
    fail: (pid, err) => failed.push(`${pid}:${err.message}`),
  });
  assert.equal(await loader.switchTo("A"), false);
  assert.deepEqual(failed, ["A:boom"]);
});
