/* 專案世代守衛：pid + epoch + canvas 物件 identity 三者都相同才算同一畫面。
   canvas.js 與 node:test 共用；不碰 DOM。 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.REACH_CANVAS_CONTEXT = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  function contextOf(state) {
    return { pid: state.pid, epoch: state.epoch, canvas: state.canvas };
  }

  function sameContext(state, ctx) {
    return !!ctx && state.pid === ctx.pid && state.epoch === ctx.epoch && state.canvas === ctx.canvas;
  }

  return { contextOf, sameContext };
});
