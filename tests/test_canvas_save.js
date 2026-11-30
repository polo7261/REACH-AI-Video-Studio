"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { createSaveRunner } = require("../static/canvas_save.js");

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

test("切換專案後才回來的舊存檔回應不得 merge", async () => {
  let state = { pid: "A", canvas: { id: "A" } };
  const d = deferred();
  const merged = [], saved = [], errors = [];
  const run = createSaveRunner({
    put: (pid, canvas) => { assert.equal(canvas.id, "A"); return d.promise; },
    merge: (c, target) => merged.push([c.id, target.id]),
    isCurrent: (pid, canvas) => state.pid === pid && state.canvas === canvas,
    onSaved: () => saved.push(true),
    onError: (err) => errors.push(err.message),
  });
  const p = run("A", state.canvas);
  state = { pid: "B", canvas: { id: "B" } }; // 已切到 B
  d.resolve({ canvas: { id: "Aserver" } });
  await p;
  assert.deepEqual(merged, []);
  assert.deepEqual(saved, []);
  assert.deepEqual(errors, []);
});

test("目前畫布存檔成功才 merge 與標示已儲存", async () => {
  const state = { pid: "A", canvas: { id: "A" } };
  const merged = [], saved = [];
  const run = createSaveRunner({
    put: () => Promise.resolve({ canvas: { id: "Aserver" } }),
    merge: (c, target) => merged.push([c.id, target.id]),
    isCurrent: (pid, canvas) => state.pid === pid && state.canvas === canvas,
    onSaved: () => saved.push(true),
    onError: () => {},
  });
  assert.equal(await run("A", state.canvas), true);
  assert.deepEqual(merged, [["Aserver", "A"]]);
  assert.deepEqual(saved, [true]);
});

test("切換後才失敗不顯示錯誤；目前畫布失敗才 onError", async () => {
  let state = { pid: "A", canvas: { id: "A" } };
  const errors = [];
  const runner = createSaveRunner({
    put: () => Promise.reject(new Error("boom")),
    merge: () => {},
    isCurrent: (pid, canvas) => state.pid === pid && state.canvas === canvas,
    onSaved: () => {},
    onError: (err) => errors.push(err.message),
  });
  const p = runner("A", state.canvas);
  state = { pid: "B", canvas: { id: "B" } };
  await p;
  assert.deepEqual(errors, []);
  await runner("B", state.canvas);
  assert.deepEqual(errors, ["boom"]);
});
