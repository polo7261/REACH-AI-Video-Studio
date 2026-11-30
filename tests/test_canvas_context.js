"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { contextOf, sameContext } = require("../static/canvas_context.js");

test("A→B→A 後，A 的舊世代（pid 相同）仍不算同一畫面", () => {
  const canvasA1 = { id: "A1" };
  let state = { pid: "A", epoch: 1, canvas: canvasA1 };
  const oldA = contextOf(state);
  assert.equal(sameContext(state, oldA), true);

  state = { pid: "B", epoch: 2, canvas: { id: "B" } };
  assert.equal(sameContext(state, oldA), false);

  // 切回 A：pid 相同，但 epoch 與 canvas 物件都已換新
  state = { pid: "A", epoch: 3, canvas: { id: "A2" } };
  assert.equal(sameContext(state, oldA), false);

  state = { pid: "A", epoch: 1, canvas: canvasA1 };
  assert.equal(sameContext(state, oldA), true);
});

test("epoch 不同、即使 pid/canvas 相同也不得套用", () => {
  const canvas = { id: "A" };
  const ctx = { pid: "A", epoch: 1, canvas };
  assert.equal(sameContext({ pid: "A", epoch: 2, canvas }, ctx), false);
  assert.equal(sameContext({ pid: "A", epoch: 1, canvas: { id: "A" } }, ctx), false);
  assert.equal(sameContext({ pid: "A", epoch: 1, canvas }, null), false);
});
