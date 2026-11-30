"use strict";
const test = require("node:test");
const assert = require("node:assert");
const {
  projectLabel, dropdownProjects, initialRoute, noticeFor, isListable,
} = require("../static/canvas_projects.js");
const { createProjectLoader } = require("../static/canvas_loader.js");

const PROJECTS = [
  { id: "S", title: "一句話分鏡", creation_source: "studio", canvas_has_content: true },
  { id: "C", title: "畫布專案", creation_source: "canvas", canvas_has_content: false },
  { id: "V", title: "生活感旅行記憶 Vlog", creation_source: "workbench", canvas_has_content: true },
  { id: "W", title: "自由創作未送畫布", creation_source: "workbench", canvas_has_content: false },
  { id: "D", title: "導演專案", creation_source: "director", canvas_has_content: true },
  { id: "U", title: "未分類", creation_source: "unknown", canvas_has_content: true },
];

test("下拉不列 studio；只列畫布直接建立與有內容的自由創作", () => {
  assert.deepEqual(dropdownProjects(PROJECTS).map((p) => p.id), ["C", "V"]);
  assert.equal(isListable(PROJECTS[0]), false);
  assert.equal(isListable(PROJECTS[3]), false); // workbench 無實質畫布內容
  assert.equal(isListable(PROJECTS[4]), false);
  assert.equal(isListable(PROJECTS[5]), false);
});

test("畫布與自由創作有來源標示", () => {
  assert.equal(projectLabel(PROJECTS[1]), "畫布專案（畫布）");
  assert.equal(projectLabel(PROJECTS[2]), "生活感旅行記憶 Vlog（自由創作）");
});

test("?pid=一句話專案時 blocked=studio，不當成畫布專案", () => {
  assert.deepEqual(initialRoute(PROJECTS, "S"), { pid: "S", blocked: "studio" });
});

test("?pid=自由創作有內容時直接載入，不 blocked", () => {
  assert.deepEqual(initialRoute(PROJECTS, "V"), { pid: "V" });
  assert.deepEqual(initialRoute(PROJECTS, "C"), { pid: "C" });
});

test("?pid=工作台但無畫布內容時 blocked=workbench", () => {
  assert.deepEqual(initialRoute(PROJECTS, "W"), { pid: "W", blocked: "workbench" });
});

test("無效 pid 回退第一個可列專案；全不可列回 null", () => {
  assert.deepEqual(initialRoute(PROJECTS, "NOPE"), { pid: "C" });
  assert.deepEqual(initialRoute([PROJECTS[0], PROJECTS[4]], null), { pid: null });
});

test("studio 提示文字與 /studio?pid= 連結", () => {
  const n = noticeFor("studio", "S");
  assert.equal(n.text, "此專案屬於分鏡工作室");
  assert.equal(n.href, "/studio?pid=S");
  assert.equal(n.label, "前往分鏡工作室");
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
