/* 專案切換載入器：只套用最後一次請求；切換時 abort 前一個請求。
   canvas.js 與 node:test 共用；不直接碰 DOM。 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.REACH_CANVAS_LOADER = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  function createProjectLoader({ fetchCanvas, apply, fail }) {
    let seq = 0;
    let ac = null;

    async function switchTo(pid) {
      const mine = ++seq;
      if (ac) ac.abort();
      ac = null;
      const controller = typeof AbortController === "function" ? new AbortController() : null;
      ac = controller;
      const signal = controller ? controller.signal : undefined;
      try {
        const value = await fetchCanvas(pid, signal);
        if ((signal && signal.aborted) || mine !== seq) return false;
        await apply(pid, value, signal);
        return true;
      } catch (err) {
        if ((signal && signal.aborted) || mine !== seq || (err && err.name === "AbortError")) return false;
        if (fail) fail(pid, err);
        return false;
      }
    }

    function cancel() {
      seq++;
      if (ac) ac.abort();
      ac = null;
    }

    return { switchTo, cancel };
  }

  return { createProjectLoader };
});
