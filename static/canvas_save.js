/* 畫布存檔回應守衛：切換專案後才回來的舊 PUT 不得 merge 到新畫布。
   canvas.js 與 node:test 共用；不碰 DOM。 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.REACH_CANVAS_SAVE = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  function createSaveRunner({ put, merge, isCurrent, onSaved, onError }) {
    return async function run(pid, canvas) {
      try {
        const res = await put(pid, canvas);
        if (!isCurrent(pid, canvas)) return false;
        merge(res.canvas, canvas);
        if (onSaved) onSaved();
        return true;
      } catch (err) {
        if (!isCurrent(pid, canvas)) return false;
        if (onError) onError(err);
        return false;
      }
    };
  }

  return { createSaveRunner };
});
