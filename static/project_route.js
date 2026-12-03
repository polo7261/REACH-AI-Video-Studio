/* F1-a 首頁／專案頁兩區分類與卡片導向的純邏輯：
   - projectZone：creation_source=studio →「專案」區；workbench/canvas/director/unknown →「自由創作」區。
   - projectHref：依後端 _routing（smart-project-router.md §2 決策表）算好的 workspace/
     restore_sid/restore_conv 組深連結：/studio?pid、/canvas?pid、/workbench?pid&sid、/director?pid&conv。
   - sourceLabel：卡片小標籤（工作台／畫布／導演／未開始）；t 為 i18n 函式（shell.js 注入）。
   shell.js 與 node:test 共用；不碰 DOM。 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.REACH_PROJECT_ROUTE = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  function projectZone(p) {
    return p && p.creation_source === "studio" ? "projects" : "free";
  }

  function projectHref(p, anon) {
    // PUB-01：匿名（未登入）一律導專案頁唯讀檢視——工作區頁（canvas/workbench/director）
    // 是登入後的工作區，匿名點 public 專案卡不該被彈去 /login。
    if (anon) return `/studio?pid=${encodeURIComponent(p.id)}`;
    const pid = encodeURIComponent(p.id);
    if (p.workspace === "canvas") return `/canvas?pid=${pid}`;
    if (p.workspace === "workbench") {
      const sid = p.restore_sid ? `&sid=${encodeURIComponent(p.restore_sid)}` : "";
      return `/workbench?pid=${pid}${sid}`;
    }
    if (p.workspace === "director") {
      const conv = p.restore_conv ? `&conv=${encodeURIComponent(p.restore_conv)}` : "";
      return `/director?pid=${pid}${conv}`;
    }
    // studio 與 unknown（§2 rule 7：unknown 導 studio，前端卡片標「選擇工作區」提示）
    return `/studio?pid=${pid}`;
  }

  function sourceLabel(p, t) {
    const src = (p && p.creation_source) || "unknown";
    if (src === "unknown") return t("home.tagUnstarted");
    return t(`src.${src}`) || src;
  }

  return { projectZone, projectHref, sourceLabel };
});
