/* 畫布專案下拉選單的純邏輯：
   只列 (a) 畫布直接建立（creation_source=canvas）或
        (b) 自由創作／Skill 工作台建立（workbench）且已有實質畫布內容（D2：node output 或非空 prompt）。
   一句話 studio 專案不列；?pid= 指向它時由 initialRoute 回傳 blocked，交給 UI 顯示提示。
   canvas.js 與 node:test 共用；不碰 DOM。 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.REACH_CANVAS_PROJECTS = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const SOURCE_LABEL = { canvas: "畫布", workbench: "自由創作" };

  function isListable(p) {
    if (!p) return false;
    if (p.creation_source === "canvas") return true;
    return p.creation_source === "workbench" && !!p.canvas_has_content;
  }

  function projectLabel(p) {
    const tag = SOURCE_LABEL[p.creation_source];
    return `${p.title || p.id}${tag ? `（${tag}）` : ""}`;
  }

  function dropdownProjects(projects) {
    return (projects || []).filter(isListable);
  }

  function initialRoute(projects, requestedPid) {
    const list = projects || [];
    const req = list.find((p) => p.id === requestedPid);
    if (req) return isListable(req) ? { pid: req.id } : { pid: req.id, blocked: req.creation_source || "unknown" };
    const first = list.find(isListable);
    return { pid: first ? first.id : null };
  }

  const NOTICE = {
    studio: { text: "此專案屬於分鏡工作室", href: (pid) => `/studio?pid=${encodeURIComponent(pid)}`, label: "前往分鏡工作室" },
    director: { text: "此專案屬於 AI 導演", href: (pid) => `/director?pid=${encodeURIComponent(pid)}`, label: "前往 AI 導演" },
    workbench: { text: "此專案尚無實質畫布內容", href: (pid) => `/workbench?pid=${encodeURIComponent(pid)}`, label: "前往 Skill 工作台" },
    unknown: { text: "此專案不在畫布選單", href: () => "/", label: "回到首頁" },
  };

  function noticeFor(source, pid) {
    const n = NOTICE[source] || NOTICE.unknown;
    return { text: n.text, href: n.href(pid), label: n.label };
  }

  return { SOURCE_LABEL, isListable, projectLabel, dropdownProjects, initialRoute, noticeFor };
});
