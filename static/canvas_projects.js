/* 畫布專案下拉選單的純邏輯：只列 studio 專案；目前若為自由創作／導演專案則額外顯示並標示。
   canvas.js 與 node:test 共用；不碰 DOM。 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.REACH_CANVAS_PROJECTS = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const SOURCE_LABEL = { workbench: "自由創作", director: "導演", unknown: "未分類" };

  function projectLabel(p) {
    const tag = SOURCE_LABEL[p.creation_source];
    return `${p.title || p.id}${tag ? `（${tag}）` : ""}`;
  }

  function dropdownProjects(projects, pid) {
    const opts = (projects || []).filter((p) => p.creation_source === "studio");
    const cur = (projects || []).find((p) => p.id === pid);
    if (cur && cur.creation_source !== "studio") opts.push(cur);
    return opts;
  }

  function resolveInitialProject(projects, requestedPid) {
    const list = projects || [];
    if (list.some((p) => p.id === requestedPid)) return requestedPid;
    const studio = list.filter((p) => p.creation_source === "studio");
    return (studio[0] || list[0] || {}).id || null;
  }

  return { SOURCE_LABEL, projectLabel, dropdownProjects, resolveInitialProject };
});
