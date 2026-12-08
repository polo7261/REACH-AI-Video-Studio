(() => {
  const $ = (sel) => document.querySelector(sel);
  const state = { pid: null, plan: null, projects: [], polls: new Set(), cfg: null };
  const PROJECT_STEPS = ["script", "character", "keyframe", "tts"];

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k) => window.REACH.t(k);

  function toast(msg, isErr = false) {
    const el = document.createElement("div");
    el.className = "toast" + (isErr ? " err" : "");
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), isErr ? 7000 : 3500);
  }

  // 外掛登入牆：並發 401 共享同一個登入等待（showAuth 只保留最後一個 callback）——
  // 首個 401 開彈窗；登入成功 → 所有等待者各自重送一次；取消/取代 → reject（呼叫端按鈕恢復）。
  let loginWait = null;
  const withLoginWall = (retry) => {
    if (!loginWait) {
      loginWait = new Promise((resolve, reject) => {
        if (!window.REACH?.showAuth) { reject(new Error("auth")); return; }
        window.REACH.showAuth(false, { onSuccess: () => resolve(), onClose: () => reject(new Error("登入已取消")) });
      }).finally(() => { loginWait = null; });
    }
    return loginWait.then(retry);
  };

  async function api(path, options = {}, _retried = false) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" },
      ...options,
    });
    let body = null;
    try { body = await res.json(); } catch { body = null; }
    if (!res.ok) {
      if (res.status === 401) {
        if (body && body.code === "login_required" && !_retried) {
          // 登入成功後原地重送同一請求一次（_retried 防循環）
          return withLoginWall(() => api(path, options, true));
        }
        window.REACH?.showAuth?.();
      }
      throw new Error((body && body.error) || `HTTP ${res.status}`);
    }
    return body;
  }

  const statusChip = (s) => {
    const map = { planned: "", image_ready: "warn", video_queued: "warn", video_ready: "ok" };
    return `<span class="chip ${map[s] || ""}">${esc(s)}</span>`;
  };

  // ------------------------------------------------------------- 概覽／工作區切換
  function showOverview() {
    $("#workspace").hidden = true;
    $("#overview").hidden = false;
  }

  function showWorkspace() {
    $("#overview").hidden = true;
    $("#workspace").hidden = false;
  }

  function backToList() {
    state.pid = null;
    state.plan = null;
    showOverview();
    history.pushState({}, "", "/studio");
    window.scrollTo(0, 0);
  }

  // ------------------------------------------------------------- 專案卡片（概覽）
  function fmtDate(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (isNaN(d)) return "";
    const opts = { month: "short", day: "numeric" };
    const date = d.toLocaleDateString("zh-Hant", opts);
    const time = d.toLocaleTimeString("zh-Hant", { hour: "2-digit", minute: "2-digit" });
    return `${date} ${time}`;
  }

  function coverHtml(p) {
    if (p.cover) return `<img src="/media/${esc(p.id)}/${esc(p.cover)}" alt="" loading="lazy">`;
    if (p.cover_video) return `<video src="/media/${esc(p.id)}/${esc(p.cover_video)}" muted loop playsinline preload="metadata"></video>`;
    return '<span class="proj-cover-fallback">✦</span>';
  }

  function renderCard(p) {
    const total = p.shots || 0;
    const done = p.videos || 0;
    // 「專案」區（studio 來源）不需小標籤；「自由創作」區標工作台／畫布／導演／未開始；
    // workspace=unknown（§2 rule 7）加「選擇工作區」提示（title）
    const unknown = p.workspace === "unknown" ? ` title="${esc(t("home.chooseWs"))}"` : "";
    const tag = p.creation_source === "studio" ? "" : ` <span class="chip warn proj-zone-tag">${esc(window.REACH.sourceLabel(p))}</span>`;
    // PUB-01：非本人工作區的 public 專案（role=None，含匿名）→ 唯讀標示
    const ro = p.visibility === "public" && !p.role ? ` <span class="chip proj-zone-tag">${esc(t("home.tagReadonly"))}</span>` : "";
    return `<article class="proj-card" role="button" tabindex="0" data-pid="${esc(p.id)}" aria-label="開啟專案 ${esc(p.title)}"${unknown}>
      <span class="proj-cover">${coverHtml(p)}</span>
      <span class="proj-body">
        <b class="proj-title">${esc(p.title || "未命名專案")}</b>
        <span class="proj-meta muted">${esc(p.style || "—")} · ${esc(p.ratio || "16:9")} · ${p.duration_seconds || 0}s · ${total} 鏡${tag}${ro}</span>
        <progress class="proj-progress" value="${done}" max="${total}" aria-label="完成 ${done}/${total} 鏡"></progress>
        <span class="proj-foot">
          <span class="muted">${p.images} 圖 · ${p.videos} 片 · 完成 ${done}/${total}</span>
          <time class="muted">${fmtDate(p.updated_at || p.created_at)}</time>
        </span>
      </span>
    </article>`;
  }

  function tsOf(p, key) {
    const t = Date.parse(p[key] || "");
    return isNaN(t) ? 0 : t;
  }

  // F1-a：專案頁同首頁的兩區分類（「專案」＝creation_source=studio；「自由創作」＝
  // workbench/canvas/director，unknown 標「未開始」）。搜尋與排序在各自區內套用；
  // 沒資料的區塊顯示空狀態，不整區消失。卡片導向依後端 workspace 決策表。
  function zoneCards(items, q) {
    if (!items.length) {
      const msg = q ? `沒有符合「${q}」的專案` : t("home.zoneEmpty");
      return `<div class="muted proj-none">${esc(msg)}</div>`;
    }
    return items.map(renderCard).join("");
  }

  function renderOverview() {
    const grid = $("#proj-grid");
    const empty = $("#overview-empty");
    const list = state.projects || [];
    const q = ($("#proj-search").value || "").trim().toLowerCase();
    const sort = $("#proj-sort").value || "updated";
    const cmps = {
      updated: (a, b) => tsOf(b, "updated_at") - tsOf(a, "updated_at"),
      created: (a, b) => tsOf(b, "created_at") - tsOf(a, "created_at"),
      title: (a, b) => (a.title || "").localeCompare(b.title || ""),
      duration: (a, b) => (b.duration_seconds || 0) - (a.duration_seconds || 0),
    };
    const match = (p) => !q || (p.title || "").toLowerCase().includes(q) || (p.style || "").toLowerCase().includes(q);
    const byZone = { projects: [], free: [] };
    list.forEach((p) => byZone[window.REACH.projectZone(p)].push(p));
    const zones = [
      { key: "projects", title: t("home.zoneProjects"), items: byZone.projects.filter(match).sort(cmps[sort] || cmps.updated) },
      { key: "free", title: t("home.zoneFree"), items: byZone.free.filter(match).sort(cmps[sort] || cmps.updated) },
    ];

    // 兩區恆顯示（各含空狀態），不因無資料整區消失（r1 finding）；無任何專案時保留 CTA 面板
    empty.hidden = list.length > 0;
    grid.innerHTML = zones.map((z) => `
      <div class="proj-zone proj-zone-${z.key}">
        <h2 class="sec">${esc(z.title)}</h2>
        <div class="proj-grid">${zoneCards(z.items, q)}</div>
      </div>`).join("");
    grid.querySelectorAll(".proj-card").forEach((el) => {
      const open = () => {
        const p = list.find((x) => x.id === el.dataset.pid);
        // PUB-01：匿名一律導專案頁唯讀檢視（工作區頁需登入）
        if (!window.REACH.user) { location.href = window.REACH.projectHref(p, true); return; }
        // studio 專案留在本頁細節；其他來源依決策表導向對應工作區
        if (p && p.workspace && p.workspace !== "studio") location.href = window.REACH.projectHref(p);
        else openProject(el.dataset.pid);
      };
      el.addEventListener("click", open);
      el.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); }
      });
    });
  }

  // ------------------------------------------------------------- projects
  async function loadProjects() {
    const data = await api("/api/projects");
    state.projects = data.projects || [];
    renderOverview();
    renderJobs(data.jobs || []);
  }

  function renderJobs(jobs) {
    const box = $("#jobs");
    if (!box) return;
    const cnt = document.getElementById("jobs-count");
    if (cnt) cnt.textContent = jobs.length ? `（${jobs.length}）` : "";
    if (!jobs.length) { box.innerHTML = '<div class="muted">—</div>'; return; }
    box.innerHTML = `<table class="map"><tr><th>任務</th><th>鏡頭</th><th>模型</th><th>狀態</th></tr>` +
      jobs.map((j) => `<tr><td class="mono">${esc(j.id)}</td><td>${esc(j.shot_id)}</td><td class="mono">${esc(j.model)}</td>
        <td>${j.state === "succeeded" ? '<span class="chip ok">succeeded</span>' : j.state === "error" ? `<span class="chip err">error</span> <span class="muted">${esc(j.message || "")}</span>` : `<span class="chip warn">${esc(j.state)}</span>`}</td></tr>`).join("") +
      "</table>";
  }

  async function createProject() {
    const payload = {
      title: $("#f-title").value.trim(),
      idea: $("#f-idea").value.trim(),
      style: $("#f-style").value.trim(),
      duration: Number($("#f-duration").value || 24),
      ratio: $("#f-ratio").value,
      character: $("#f-character").value.trim(),
      location: $("#f-location").value.trim(),
    };
    if (!payload.idea) { toast("請先輸入一句話故事", true); return; }
    const btn = $("#btn-create");
    btn.disabled = true;
    try {
      const data = await api("/api/projects", { method: "POST", body: JSON.stringify(payload) });
      $("#f-idea").value = "";
      $("#f-title").value = "";
      closeModal();
      toast(`已建立：${data.plan.title}（${data.plan.shots.length} 鏡）`);
      await loadProjects();
      await openProject(data.plan.id);
    } catch (err) { toast(err.message, true); }
    finally { btn.disabled = false; }
  }

  async function openProject(pid, { push = true } = {}) {
    try {
      const data = await api(`/api/projects/${pid}`);
      state.pid = pid;
      state.plan = data.plan;
      renderDetail(data.plan, data.timeline, !!data.can_write);
      renderFlow(data.plan);
      renderModelBar(data.plan);
      renderPreauthPanel(data.plan, !!data.can_write);
      $("#narration-text").value = data.plan.narration || "";
      renderUploads();
      showWorkspace();
      if (push) history.pushState({ pid }, "", `/studio?pid=${encodeURIComponent(pid)}`);
      window.scrollTo(0, 0);
    } catch (err) { toast(err.message, true); }
  }

  // ------------------------------------------------------------- M4 P1b：額度與核准面板
  async function renderPreauthPanel(plan, canWrite) {
    const box = $("#preauth-panel");
    if (!box) return;
    const cnt = $("#preauth-count");
    const parts = [];
    let mode = null;
    try {
      const st = await api("/api/settings/preauth");
      mode = st.mode;
      const rem = st.remaining || {};
      const fmt = (v) => (v === null || v === undefined ? "需核准" : `剩餘 ${v} 次`);
      parts.push(`<p><strong>預授權模式：${esc(mode)}</strong>（shadow＝照常生成、只記錄）　·　
        圖片 ${esc(fmt(rem.image))}｜影片 ${esc(fmt(rem.video))}｜配音 ${esc(fmt(rem.audio))}｜文字 ${esc(fmt(rem.text))}</p>`);
    } catch (err) { /* 未登入等：面板只顯示基本訊息 */ }
    // 待核准清單（project:read）
    let pending = 0;
    try {
      const data = await api(`/api/projects/${plan.id}/generation-requests`);
      const rows = (data.requests || []).filter((r) => r.status === "pending_approval");
      pending = rows.length;
      if (cnt) cnt.textContent = pending ? String(pending) : "";
      if (rows.length) {
        parts.push(`<h4 style="margin:10px 0 6px">待核准（${rows.length}）</h4>`);
        parts.push(rows.map((r) => `
          <div class="card" style="padding:8px 10px;margin-bottom:8px;display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <span><code>${esc(r.request_id)}</code>　${esc(r.kind)}／${esc(r.provider)} ${esc(r.model)}　${esc(r.node_kind || "")}</span>
            ${canWrite ? `<span style="margin-left:auto">
              <button type="button" data-approve="${esc(r.request_id)}">核准</button>
              <button type="button" data-reject="${esc(r.request_id)}">拒絕</button></span>` : ""}
          </div>`).join(""));
      }
    } catch (err) { /* 無權限／無 DB：略 */ }
    if (canWrite && pending === 0) parts.push("<p class=\"muted\">目前沒有待核准的生成請求。</p>");
    // admin：token allowance 管理（頒發／撤銷）
    try {
      const me = await api("/api/auth/me");
      if (me.user && ["admin", "owner"].includes(me.user.system_role)) {
        const all = await api("/api/settings/allowances?all=1");
        const rows = all.allowances || [];
        parts.push(`<h4 style="margin:12px 0 6px">Token 額度（管理員）</h4>
          <form id="allowance-form" class="actions" style="flex-wrap:wrap;gap:8px">
            <input name="token_id" placeholder="token_id" required style="width:110px">
            <input name="workspace_id" placeholder="workspace_id" required style="width:150px">
            <select name="kind">
              <option value="image">image</option><option value="video">video</option>
              <option value="audio">audio</option><option value="text">text</option>
            </select>
            <input name="limit_jobs" type="number" min="0" value="5" style="width:90px" title="次數上限">
            <button type="submit">頒發</button>
          </form>
          <div class="scroll-box" style="max-height:200px;margin-top:8px">
          ${rows.length ? rows.map((a) => `
            <div style="display:flex;gap:10px;padding:4px 0;border-bottom:1px solid var(--border);align-items:center">
              <span>#${a.id} token ${a.token_id} · ${esc(a.workspace_id)} · ${esc(a.kind)} ·
                ${a.used_jobs}/${a.limit_jobs} 次${a.revoked_at ? " · 已撤銷" : ""}</span>
              ${a.revoked_at ? "" : `<button type="button" data-revoke="${a.id}" style="margin-left:auto">撤銷</button>`}
            </div>`).join("") : '<p class="muted">尚無任何 token 額度。</p>'}
          </div>`);
      }
    } catch (err) { /* 未登入：略 */ }
    box.innerHTML = parts.join("") || "—";
    box.querySelectorAll("[data-approve]").forEach((b) => b.addEventListener("click", async () => {
      try {
        await api(`/api/projects/${plan.id}/generation-requests/${b.dataset.approve}/approve`, { method: "POST" });
        toast("已核准（15 分鐘內重送原生成請求即會執行）");
        renderPreauthPanel(plan, canWrite);
      } catch (err) { toast(err.message, true); }
    }));
    box.querySelectorAll("[data-reject]").forEach((b) => b.addEventListener("click", async () => {
      try {
        await api(`/api/projects/${plan.id}/generation-requests/${b.dataset.reject}/reject`, { method: "POST" });
        toast("已拒絕");
        renderPreauthPanel(plan, canWrite);
      } catch (err) { toast(err.message, true); }
    }));
    box.querySelectorAll("[data-revoke]").forEach((b) => b.addEventListener("click", async () => {
      try {
        await api(`/api/settings/allowances/${b.dataset.revoke}`, { method: "DELETE" });
        toast("已撤銷");
        renderPreauthPanel(plan, canWrite);
      } catch (err) { toast(err.message, true); }
    }));
    const form = box.querySelector("#allowance-form");
    if (form) form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      try {
        await api("/api/settings/allowances", { method: "POST", body: JSON.stringify({
          token_id: Number(fd.get("token_id")), workspace_id: fd.get("workspace_id"),
          kind: fd.get("kind"), limit_jobs: Number(fd.get("limit_jobs")) }) });
        toast("已頒發");
        renderPreauthPanel(plan, canWrite);
      } catch (err) { toast(err.message, true); }
    });
  }

  // ------------------------------------------------------------- 專案模型選擇
  async function renderModelBar(plan) {
    const box = $("#model-bar");
    try {
      if (!state.cfg) state.cfg = await api("/api/config");
    } catch (err) { box.innerHTML = `<div class="muted">模型清單讀取失敗：${esc(err.message)}</div>`; return; }
    // M4-1：比例選單由 /api/config 提供（原寫死於 studio.html）；建立表單在開頁時就要填
    const rsel = $("#f-ratio");
    if (rsel && Array.isArray(state.cfg.ratios) && state.cfg.ratios.length) {
      const cur = rsel.value || "16:9";
      rsel.innerHTML = state.cfg.ratios.map((r) => `<option value="${esc(r)}" ${r === cur ? "selected" : ""}>${esc(r)}</option>`).join("");
    }
    const cfg = state.cfg;
    const own = plan.models || {};
    const scopeName = { cloud: "雲端", local: "地端" };
    box.innerHTML = cfg.steps.filter((s) => PROJECT_STEPS.includes(s.id)).map((s) => {
      const g = cfg.routing[s.id];
      const cur = own[s.id] ? `${own[s.id].provider}|${own[s.id].model}` : "";
      const groups = ["cloud", "local"].map((scope) => {
        const opts = cfg.providers.filter((p) => p.scope === scope).flatMap((p) =>
          p.models.filter((m) => m.kind === s.kind && m.status !== "license").map((m) => {
            const v = `${p.id}|${m.id}`;
            const mark = m.status === "ok" ? "✓ " : m.status === "quota" ? "⚠ " : "· ";
            return `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${mark}${esc(m.id)}（${esc(p.name)}）</option>`;
          }));
        return opts.length ? `<optgroup label="${scopeName[scope]}">${opts.join("")}</optgroup>` : "";
      }).join("");
      return `<div><label>${esc(s.label)}</label>
        <select data-model-step="${esc(s.id)}">
          <option value="" ${cur ? "" : "selected"}>沿用全域（${esc(g.model)}）</option>${groups}
        </select></div>`;
    }).join("");
    box.querySelectorAll("[data-model-step]").forEach((sel) => sel.addEventListener("change", async () => {
      const [provider = "", model = ""] = sel.value ? sel.value.split("|") : [];
      try {
        const res = await api(`/api/projects/${plan.id}/models`, { method: "PUT",
          body: JSON.stringify({ step: sel.dataset.modelStep, provider, model }) });
        plan.models = res.models;
        toast(model ? `本專案改用：${model}` : "已改回沿用全域設定");
      } catch (err) { toast(err.message, true); }
    }));
  }

  async function renderFlow(plan) {
    const box = $("#cast");
    const cast = plan.cast || [];
    if (!cast.length) { box.innerHTML = '<div class="muted">尚無角色（先建立角色設定圖）</div>'; return; }
    box.innerHTML = cast.map((c) => `
      <div style="display:flex;gap:10px;align-items:flex-start;margin:8px 0">
        <img src="/media/${plan.id}/${c.sheet}" style="width:110px;border-radius:6px;border:1px solid var(--line)">
        <div style="flex:1">
          <b>${esc(c.id)} ${esc(c.name)}</b>
          <span class="chip ${c.status === "approved" ? "ok" : "warn"}">${esc(c.status)}</span>
          <div class="muted" style="font-size:11.5px">${esc(c.description)}</div>
          <div class="actions" style="margin-top:6px">
            <button class="ghost small" data-approve="${c.id}">${c.status === "approved" ? "已確認" : "確認角色"}</button>
            <button class="ghost small" data-regen="${c.id}">重生</button>
          </div>
        </div>
      </div>`).join("");
    box.querySelectorAll("[data-approve]").forEach((b) => b.addEventListener("click", async () => {
      try { await api(`/api/projects/${plan.id}/characters/${b.dataset.approve}/approve`, { method: "POST", body: "{}" }); toast("角色已確認"); await openProject(plan.id, { push: false }); }
      catch (err) { toast(err.message, true); }
    }));
    box.querySelectorAll("[data-regen]").forEach((b) => b.addEventListener("click", async () => {
      b.disabled = true; b.textContent = "重生中…";
      try { await api(`/api/projects/${plan.id}/characters/${b.dataset.regen}/regenerate`, { method: "POST", body: "{}" }); toast("角色圖已重生"); await openProject(plan.id, { push: false }); }
      catch (err) { toast(err.message, true); b.disabled = false; b.textContent = "重生"; }
    }));
  }

  async function addCharacter() {
    const desc = $("#char-desc").value.trim();
    if (!desc) { toast("請填角色描述", true); return; }
    const btn = $("#btn-char"); btn.disabled = true; btn.textContent = "生成中…";
    try {
      await api(`/api/projects/${state.pid}/characters`, { method: "POST",
        body: JSON.stringify({ name: $("#char-name").value.trim() || "角色", description: desc }) });
      $("#char-desc").value = ""; $("#char-name").value = "";
      toast("角色設定圖已生成，確認後再產劇本");
      await openProject(state.pid, { push: false });
    } catch (err) { toast(err.message, true); }
    finally { btn.disabled = false; btn.textContent = "生成角色設定圖"; }
  }

  async function expandScript() {
    const btn = $("#btn-script"); btn.disabled = true; btn.textContent = "編寫中…";
    try {
      const data = await api(`/api/projects/${state.pid}/script/expand`, { method: "POST", body: "{}" });
      toast(`劇本與 ${data.plan.shots.length} 鏡分鏡完成（${data.source}）`);
      await openProject(state.pid, { push: false });
    } catch (err) { toast(err.message, true); }
    finally { btn.disabled = false; btn.textContent = "② 生成劇本與分鏡"; }
  }

  function renderDetail(plan, timeline, canWrite = true) {
    $("#d-title").textContent = plan.title;
    $("#d-meta").textContent = `${plan.style} · ${plan.ratio} · ${plan.duration_seconds}s · ${plan.shots.length} 鏡`;
    const ready = plan.shots.filter((s) => s.status === "video_ready").length;
    $("#d-status").textContent = `完成 ${ready}/${plan.shots.length} 鏡`;
    $("#timeline").innerHTML = timeline.map((t) => `<div class="${esc(t.status)}" title="${esc(t.shot_id)} · ${esc(t.camera)}"></div>`).join("");
    // PUB-01：公開瀏覽開關——僅對有 write 權限者顯示；狀態每次 render 依 plan 同步
    const pt = $("#pub-toggle");
    if (pt) {
      pt.hidden = !canWrite;
      pt.title = t("pub.hint");
      $("#pub-switch").checked = plan.visibility === "public";
      $("#pub-switch-label").textContent = t("pub.label");
    }

    const cams = ["locked", "pan", "tilt", "dolly_in", "dolly_out", "tracking", "crane", "orbit_180", "orbit_360", "bullet_time", "dolly_zoom", "whip_pan", "pov", "handheld", "drone"];
    $("#shots").innerHTML = plan.shots.map((s) => `
      <article class="shot" data-sid="${s.id}">
        <div class="head"><span>${esc(s.id)} · ${esc(s.beat)} · ${esc(s.camera_zh)}</span>${statusChip(s.status)}</div>
        <div class="body">
          <div class="thumb" data-thumb>${s.video
            ? `<video src="/media/${plan.id}/${esc(s.video)}" controls muted loop></video>`
            : s.image ? `<img src="/media/${plan.id}/${esc(s.image)}" alt="">` : `<span>${s.framing || "no frame"}</span>`}</div>
          <select data-cam>${cams.map((c) => `<option value="${c}" ${c === s.camera ? "selected" : ""}>${c}${c === s.camera ? " · " + esc(s.camera_zh) : ""}</option>`).join("")}</select>
          <textarea data-prompt rows="4">${esc(s.positive_prompt)}</textarea>
          <div class="actions" style="margin-top:0">
            <button class="ghost small" data-act="img">生成關鍵影格</button>
            <select data-provider style="max-width:150px">
              ${[["minimax", "MiniMax H3 ✅"], ["volcano", "火山 Seedance（待開通）"], ["local-comfy", "地端 ComfyUI（240）"], ["local-ltx", "地端 LTXV（219）"], ["local-wan", "地端 Wan（慢）"]]
                .map(([v, label]) => `<option value="${v}" ${(s.video_provider || "volcano") === v ? "selected" : ""}>${label}</option>`).join("")}
            </select>
            <button class="small" data-act="vid">生成影片</button>
          </div>
        </div>
      </article>`).join("");

    document.querySelectorAll(".shot").forEach((card) => {
      const sid = card.dataset.sid;
      card.querySelector("[data-cam]").addEventListener("change", async (e) => {
        try { await api(`/api/projects/${plan.id}/shots/${sid}`, { method: "PATCH", body: JSON.stringify({ camera: e.target.value }) }); await openProject(plan.id, { push: false }); }
        catch (err) { toast(err.message, true); }
      });
      card.querySelector("[data-prompt]").addEventListener("change", async (e) => {
        try { await api(`/api/projects/${plan.id}/shots/${sid}`, { method: "PATCH", body: JSON.stringify({ positive_prompt: e.target.value }) }); toast("Prompt 已儲存"); }
        catch (err) { toast(err.message, true); }
      });
      card.querySelector('[data-act="img"]').addEventListener("click", (e) => genImage(sid, e.target));
      card.querySelector("[data-provider]").addEventListener("change", async (e) => {
        try {
          await api(`/api/projects/${plan.id}/shots/${sid}`, { method: "PATCH", body: JSON.stringify({ video_provider: e.target.value }) });
          toast(`已記住 ${sid} 的影片來源：${e.target.value}`);
        } catch (err) { toast(err.message, true); }
      });
      card.querySelector('[data-act="vid"]').addEventListener("click", (e) =>
        genVideo(sid, e.target, card.querySelector("[data-provider]").value));
    });
  }

  async function genImage(sid, btn) {
    btn.disabled = true; btn.textContent = "生成中…";
    try {
      const data = await api(`/api/projects/${state.pid}/shots/${sid}/image`, { method: "POST", body: JSON.stringify({}) });
      toast(`關鍵影格完成（${data.provider}/${data.model}）`);
      await openProject(state.pid, { push: false });
    } catch (err) { toast(err.message, true); btn.disabled = false; btn.textContent = "生成關鍵影格"; }
  }

  async function genVideo(sid, btn, provider = "volcano") {
    btn.disabled = true; btn.textContent = "送出中…";
    try {
      const data = await api(`/api/projects/${state.pid}/shots/${sid}/video`, { method: "POST", body: JSON.stringify({ provider }) });
      toast(`影片任務已建立：${data.job.task_id}`);
      await openProject(state.pid, { push: false });
      pollJob(data.job.id);
    } catch (err) { toast(err.message, true); }
    finally { btn.disabled = false; btn.textContent = "生成影片"; }
  }

  async function pollJob(jid) {
    if (state.polls.has(jid)) return;
    state.polls.add(jid);
    for (let i = 0; i < 90; i++) {
      await new Promise((r) => setTimeout(r, 5000));
      try {
        const { job } = await api(`/api/jobs/${jid}`);
        if (job.state === "succeeded") { toast(`影片完成：${job.shot_id}`); await openProject(state.pid, { push: false }); await loadProjects(); state.polls.delete(jid); return; }
        if (job.state === "error" || job.state === "failed") { toast(`影片失敗：${job.message || job.state}`, true); state.polls.delete(jid); return; }
      } catch { /* keep polling */ }
    }
    state.polls.delete(jid);
  }

  async function tts() {
    const btn = $("#btn-tts");
    btn.disabled = true; btn.textContent = "合成中…";
    try {
      const text = $("#narration-text").value.trim();
      await api(`/api/projects/${state.pid}/narration`, { method: "POST", body: JSON.stringify({ text }) });
      const data = await api(`/api/projects/${state.pid}/tts`, { method: "POST", body: JSON.stringify({ text, voice: $("#tts-voice").value }) });
      $("#tts-out").innerHTML = `<audio controls src="${data.audio_url}" style="width:100%"></audio>`;
      toast(`配音完成（${(data.bytes / 1024).toFixed(0)} KB）`);
    } catch (err) { toast(err.message, true); }
    finally { btn.disabled = false; btn.textContent = "生成配音"; }
  }

  async function aiScript() {
    const btn = $("#btn-ai-script");
    btn.disabled = true; btn.textContent = "重寫中…";
    try {
      const data = await api(`/api/projects/${state.pid}/script`, { method: "POST", body: JSON.stringify({}) });
      toast(`分鏡已由 ${data.source} 重寫`);
      await openProject(state.pid, { push: false });
    } catch (err) { toast(err.message, true); }
    finally { btn.disabled = false; btn.textContent = "AI 重寫分鏡"; }
  }

  async function uploadFiles() {
    const input = $("#upload-input");
    if (!input.files.length) { toast("請先選擇檔案", true); return; }
    const fd = new FormData();
    [...input.files].forEach((f) => fd.append("files", f));
    const btn = $("#btn-upload"); btn.disabled = true; btn.textContent = "上傳中…";
    try {
      const res = await fetch(`/api/projects/${state.pid}/uploads`, {
        method: "POST", body: fd, headers: { "X-Requested-With": "fetch" },
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
      toast(`已上傳 ${data.uploads.length} 個檔案`);
      input.value = "";
      await renderUploads();
    } catch (err) { toast(err.message, true); }
    finally { btn.disabled = false; btn.textContent = "上傳到專案"; }
  }

  async function renderUploads() {
    if (!state.pid) return;
    const box = $("#uploads");
    try {
      const data = await api(`/api/projects/${state.pid}/uploads`);
      const cnt = document.getElementById("uploads-count");
      if (cnt) cnt.textContent = data.uploads.length ? `（${data.uploads.length}）` : "";
      if (!data.uploads.length) { box.innerHTML = '<div class="muted">尚無上傳</div>'; return; }
      box.innerHTML = data.uploads.map((u) => {
        const ext = u.name.split(".").pop().toLowerCase();
        const media = ["mp4", "mov", "webm"].includes(ext) ? `<video src="${esc(u.url)}" muted preload="metadata"></video>`
          : ["png", "jpg", "jpeg", "webp"].includes(ext) ? `<img src="${esc(u.url)}" loading="lazy" alt="">`
          : '<span class="muted">♪ 音訊</span>';
        return `<a class="up-item" href="${esc(u.url)}" target="_blank" title="${esc(u.name)}">
          <span class="up-thumb">${media}</span>
          <span class="up-name">${esc(u.name)}</span><span class="muted up-size">${(u.size / 1048576).toFixed(1)} MB</span></a>`;
      }).join("");
    } catch { box.innerHTML = '<div class="muted">讀取失敗</div>'; }
  }

  // ------------------------------------------------------------- 新專案 Modal
  function openModal() {
    $("#proj-modal").hidden = false;
    $("#f-idea").focus();
  }
  function closeModal() {
    $("#proj-modal").hidden = true;
  }

  // ------------------------------------------------------------- 事件
  $("#btn-create").addEventListener("click", createProject);
  $("#btn-new").addEventListener("click", openModal);
  $("#btn-new-empty").addEventListener("click", openModal);
  $("#btn-modal-close").addEventListener("click", closeModal);
  $("#proj-modal").addEventListener("click", (e) => { if (e.target === $("#proj-modal")) closeModal(); });
  $("#btn-back").addEventListener("click", backToList);
  $("#proj-search").addEventListener("input", renderOverview);
  $("#proj-sort").addEventListener("change", renderOverview);

  $("#st-tabs").addEventListener("click", (e) => {
    const b = e.target.closest("[data-pane]"); if (!b) return;
    document.querySelectorAll("#st-tabs .tab").forEach((x) => x.classList.toggle("active", x === b));
    document.querySelectorAll(".st-pane").forEach((p) => { p.hidden = p.dataset.pane !== b.dataset.pane; });
  });
  $("#btn-upload").addEventListener("click", uploadFiles);
  $("#btn-char").addEventListener("click", addCharacter);
  $("#btn-script").addEventListener("click", expandScript);
  $("#btn-tts").addEventListener("click", tts);
  $("#btn-ai-script").addEventListener("click", aiScript);

  // PUB-01：公開瀏覽開關——監聽只在模組載入掛一次（renderDetail 會重複執行，只同步狀態）。
  // 失敗（含登入牆取消）→ 回復開關原狀，plan 不落在不一致狀態。
  $("#pub-switch").addEventListener("change", async (e) => {
    const on = e.target.checked;
    try {
      await api(`/api/projects/${state.pid}/visibility`,
                { method: "PUT", body: JSON.stringify({ visibility: on ? "public" : "private" }) });
      if (state.plan) state.plan.visibility = on ? "public" : "private";
      toast(t("pub.changed"));
    } catch (err) {
      e.target.checked = !on;
      toast(err.message, true);
    }
  });

  window.addEventListener("popstate", () => {
    const pid = new URLSearchParams(location.search).get("pid");
    if (pid) { openProject(pid, { push: false }); }
    else { state.pid = null; state.plan = null; showOverview(); }
  });

  loadProjects()
    .then(async () => {
      // M4-1：建立表單的比例選單由 /api/config 提供（原寫死於 studio.html）
      try {
        state.cfg = state.cfg || await api("/api/config");
        const rsel = $("#f-ratio");
        if (rsel && Array.isArray(state.cfg.ratios) && state.cfg.ratios.length) {
          rsel.innerHTML = state.cfg.ratios
            .map((r) => `<option value="${esc(r)}" ${r === "16:9" ? "selected" : ""}>${esc(r)}</option>`).join("");
        }
      } catch { /* 讀不到沿用 HTML 預設選項 */ }
      // 深連結：?pid= 直接進入工作區；否則停留在專案總覽
      const want = new URLSearchParams(location.search).get("pid");
      if (want) await openProject(want, { push: false });
    })
    .catch((err) => toast(err.message, true));
})();
