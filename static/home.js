(() => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k) => window.REACH.t(k);
  let cfg = null, projects = [];

  function toast(msg, isErr = false) {
    const el = document.createElement("div");
    el.className = "toast" + (isErr ? " err" : ""); el.textContent = msg;
    document.body.appendChild(el); setTimeout(() => el.remove(), isErr ? 6000 : 3000);
  }

  // 匿名送出 → 401：開啟登入彈窗並帶 onSuccess；登入成功後 shell.js 呼叫 onSuccess(uid) 以
  // textarea 目前的值原地重送，取代先前的草稿暫存＋reload（D17 簡化方案；r2–r4 草稿類
  // findings 因機制移除而關閉）。重送帶 X-Expected-User（D23，Codex S1.1 r7 finding 的
  // 伺服器端關閉）：與 session 使用者不符 → 409 → toast＋reload，不保留 textarea。
  // CSRF：POST 帶 X-Requested-With 即通過 gate 的 header 檢查（_csrf_ok），登入回應已設
  // session cookie，重送不需任何 token、不放寬 CSRF。
  async function start(expectedUid = null) {
    const idea = $("#hero-idea").value.trim();
    if (!idea) { toast(t("common.needIdea"), true); $("#hero-idea").focus(); return; }
    const btn = $("#hero-start"); btn.disabled = true;
    try {
      const res = await fetch("/api/projects", {
        method: "POST",
        headers: {
          "Content-Type": "application/json", "X-Requested-With": "fetch",
          ...(typeof expectedUid === "string" || typeof expectedUid === "number" ? { "X-Expected-User": String(expectedUid) } : {}),
        },
        body: JSON.stringify({ idea }),
      });
      if (res.status === 401) { window.REACH?.showAuth?.(false, { onSuccess: (uid) => start(uid) }); btn.disabled = false; return; }
      if (res.status === 409) {
        toast(t("auth.identityChanged"), true);  // 帳號已變更：不保留 textarea，重新開始
        location.reload();
        return;
      }
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
      location.href = `/studio?pid=${encodeURIComponent(body.plan.id)}`;
    } catch (err) { toast(err.message, true); btn.disabled = false; }
  }

  // 首頁 UI polish：模型併入各 .tile[data-tool]（原 #model-strip 獨立區塊移除）。
  // 顯示友善簡稱（去掉尾端日期型版本號），完整 model ID 放 title；不截斷（CSS 允許換行）。
  const shortModel = (id) => String(id || "").replace(/[-_.]\d{6,}[\w.-]*$/, "") || String(id || "");
  function renderModels() {
    if (!cfg || !Array.isArray(cfg.steps)) return;
    cfg.steps.forEach((s) => {
      const r = (cfg.routing || {})[s.id];
      const slot = document.querySelector(`.tile-model[data-model-for="${s.id}"]`);
      if (!slot || !r) return;
      const p = (cfg.providers || []).find((x) => x.id === r.provider) || {};
      const local = p.scope === "local";
      slot.title = `${r.model}（${p.name || r.provider || ""}）`;
      slot.innerHTML = `<i class="scope-dot ${local ? "local" : "cloud"}" aria-hidden="true"></i>`
        + `<span class="tm-id">${esc(shortModel(r.model))}</span>`
        + `<span class="tm-scope">${esc(t(local ? "home.scopeLocal" : "home.scopeCloud"))}</span>`;
    });
  }

  // F1-a：首頁「最近專案」分兩區——「專案」（creation_source=studio）與
  // 「自由創作」（workbench／canvas／director，unknown 標「未開始」）。
  // 兩區各自依更新時間排序（後端已依 mtime 排序，保持原順序）、各自顯示最近 8 筆；
  // 沒資料的區塊顯示空狀態，不整區消失。卡片導向依後端 workspace 決策表。
  const RECENT_N = 8;

  function zoneHtml(p) {
    const href = window.REACH.projectHref(p, !window.REACH.user);  // PUB-01：匿名導專案頁
    // 「專案」區（studio 來源）不需小標籤；「自由創作」區標工作台／畫布／導演／未開始；
    // workspace=unknown（§2 rule 7）加「選擇工作區」提示（title）
    const unknown = p.workspace === "unknown" ? ` title="${esc(t("home.chooseWs"))}"` : "";
    const tag = p.creation_source === "studio" ? "" : `<span class="chip warn rzone-tag">${esc(window.REACH.sourceLabel(p))}</span>`;
    // PUB-01：非本人工作區的 public 專案（role=None，含匿名）→ 唯讀標示
    const ro = p.visibility === "public" && !p.role ? `<span class="chip rzone-tag">${esc(t("home.tagReadonly"))}</span>` : "";
    return `
      <a class="rcard" href="${href}"${unknown}>
        <span class="rthumb${p.cover || p.cover_video ? "" : " empty"}">${p.cover ? `<img src="/media/${esc(p.id)}/${esc(p.cover)}" alt="" loading="lazy">`
          : p.cover_video ? `<video src="/media/${esc(p.id)}/${esc(p.cover_video)}" preload="metadata" muted playsinline></video>`
          : '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3z"/></svg>'}</span>
        <span class="rmeta"><b>${esc(p.title)}</b>
          <span class="muted">${esc((p.created_at || "").slice(0, 10))} · ${p.shots} 鏡 · ${p.images} 圖 / ${p.videos} 片</span>
          ${tag}${ro}</span>
      </a>`;
  }

  function zoneSection(title, items) {
    return `
      <div class="sec-row rzone-head"><h2 class="sec">${esc(title)}</h2></div>
      <div class="recent">${items.length
        ? items.map(zoneHtml).join("")
        : `<div class="muted">${esc(t("home.zoneEmpty"))}</div>`}</div>`;
  }

  function renderRecent() {
    const box = $("#recent");
    // 兩區恆顯示（各含空狀態），不因無資料整區消失（r1 finding）
    const byZone = { projects: [], free: [] };
    (projects || []).forEach((p) => byZone[window.REACH.projectZone(p)].push(p));
    box.innerHTML = zoneSection(t("home.zoneProjects"), byZone.projects.slice(0, RECENT_N))
      + zoneSection(t("home.zoneFree"), byZone.free.slice(0, RECENT_N));
  }

  $("#hero-start").addEventListener("click", () => start());  // 明確無參數：不可把 Event 物件當 expectedUid（r8 finding）
  $("#hero-idea").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) start(); });
  window.REACH.onLang(() => { renderModels(); renderRecent(); });

  fetch("/api/config").then((r) => r.json()).then((d) => { cfg = d; renderModels(); }).catch(() => {});
  fetch("/api/projects").then((r) => r.json()).then((d) => { projects = d.projects || []; renderRecent(); }).catch(() => { $("#recent").innerHTML = ""; });
})();
