(() => {
  const $ = (sel) => document.querySelector(sel);
  const state = { pid: null, plan: null, projects: [], polls: new Set(), cfg: null,
    activeProposal: null, proposalTimer: null, proposalEditing: false };  // NOVICE-01：提案 job／輪詢／行內編輯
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
        <span class="proj-meta muted">${esc(p.style_auto ? "智慧（待提案）" : (p.style || "—"))} · ${esc(p.ratio || "16:9")} · ${p.duration_seconds || 0}s · ${total} 鏡${tag}${ro}</span>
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
      if (state.pid !== pid || state.plan?.id !== pid) { state.castError = null; state.proposalEditing = false; }  // 換專案不帶上一個專案的錯誤／編輯狀態
      state.plan = data.plan;
      state.activeVideo = data.active_video_jobs || {};
      state.activeScript = data.active_script_job || null;  // START-01 P1-7
      state.activeProposal = data.active_proposal_job || null;  // NOVICE-01：重新整理後提案進度仍可見
      renderDetail(data.plan, data.timeline, !!data.can_write);
      renderProposalCard(data.plan, !!data.can_write);  // NOVICE-01
      renderDrafts(data.plan, !!data.can_write);  // NOVICE-01：建議角色草稿
      watchScriptJob();  // START-01 P1-7：進行中 → 接續輪詢
      watchProposalJob();  // NOVICE-01：進行中 → 接續輪詢
      Object.values(state.activeVideo).forEach((j) => pollJob(j.id));  // 重新整理／換頁回來接續輪詢
      renderFlow(data.plan);
      renderModelBar(data.plan);
      renderFilm(data.plan);
      renderScriptCard(data.plan);
      renderScriptBanner(data.plan);  // START-01 P1-7：script job 進行中／失敗狀態
      watchImageBusy(data.plan);
      $("#narration-text").value = data.plan.narration || "";
      renderUploads();
      showWorkspace();
      if (push) history.pushState({ pid }, "", `/studio?pid=${encodeURIComponent(pid)}`);
      window.scrollTo(0, 0);
    } catch (err) { toast(err.message, true); }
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

  // 角色設定圖「生成中」：來自專案檔 cast_pending（重新整理／換頁仍在），逾時 10 分鐘視為殘留
  const CAST_BUSY_TTL = 600;
  const castPending = (plan) => (plan.cast_pending || []).filter((x) => Date.now() / 1000 - Number(x.ts || 0) < CAST_BUSY_TTL);
  const spinBox = (label, p) => `<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;
      background:rgba(0,0,0,.55);color:#fff;font-size:11.5px;border-radius:6px;text-align:center;padding:4px">
      <span style="width:18px;height:18px;border:3px solid rgba(255,255,255,.35);border-top-color:#fff;border-radius:50%;animation:vgenspin 1s linear infinite"></span>
      <b>${label}</b><span style="opacity:.85">${esc(p.provider || "")}</span><span style="opacity:.85">已 <span data-elapsed="${esc(p.started_at || "")}">—</span></span></div>`;

  function watchCastBusy(plan) {
    clearTimeout(state.castTimer);
    if (!castPending(plan).length) return;
    state.castTimer = setTimeout(async () => {
      if (!onProject(plan.id)) return;
      try {
        const data = await api(`/api/projects/${plan.id}`);
        if (!onProject(plan.id)) return;
        const key = (pl) => castPending(pl).map((x) => x.token).join() + "|" + (pl.cast || []).map((c) => c.sheet).join();
        if (key(plan) !== key(data.plan)) { await openProject(plan.id, { push: false }); return; }
        watchCastBusy(data.plan);
      } catch { watchCastBusy(plan); }
    }, 4000);
  }

  async function renderFlow(plan) {
    const box = $("#cast");
    const cast = plan.cast || [];
    const pend = castPending(plan);
    const regen = Object.fromEntries(pend.filter((x) => x.kind === "regen").map((x) => [x.cid, x]));
    const newCards = pend.filter((x) => x.kind !== "regen").map((p) => `
      <div style="display:flex;gap:10px;align-items:flex-start;margin:8px 0">
        <div style="position:relative;width:110px;height:110px;border-radius:6px;border:1px dashed var(--line);background:var(--panel)">${spinBox("角色設定圖生成中", p)}</div>
        <div style="flex:1"><b>${esc(p.name || "角色")}</b> <span class="chip warn">生成中</span>
          <div class="muted" style="font-size:11.5px">${esc(p.description || "")}</div>
          <div class="muted" style="font-size:11.5px;margin-top:4px">約需 20–60 秒；可離開此頁，完成後會自動出現</div></div>
      </div>`).join("");
    watchCastBusy(plan);
    const errBox = state.castError && !pend.length ? `<div style="font-size:12px;color:#b91c1c;margin:6px 0;line-height:1.5">⚠ 角色設定圖生成失敗（${esc(state.castError.at)}）：${esc(state.castError.msg)}</div>` : "";
    if (!cast.length && !newCards) { box.innerHTML = errBox + '<div class="muted">尚無角色（先建立角色設定圖）</div>'; return; }
    box.innerHTML = errBox + newCards + cast.map((c) => `
      <div style="display:flex;gap:10px;align-items:flex-start;margin:8px 0">
        <div style="position:relative;width:110px"><img src="/media/${plan.id}/${c.sheet}" style="width:110px;border-radius:6px;border:1px solid var(--line);display:block">${regen[c.id] ? spinBox("重生中", regen[c.id]) : ""}</div>
        <div style="flex:1">
          <b>${esc(c.id)} ${esc(c.name)}</b>
          <span class="chip ${c.status === "approved" ? "ok" : "warn"}">${c.status === "approved" ? "已確認" : "待確認"}</span>
          ${(plan.shots || []).some((s) => (s.character_ids || []).includes(c.id))
            ? `<span class="chip ok">出場 ${(plan.shots || []).filter((s) => (s.character_ids || []).includes(c.id)).map((s) => esc(s.id)).join("、")}</span>`
            : `<span class="chip" title="目前劇本與分鏡沒有使用這個角色">未出場</span>`}
          <div class="muted" style="font-size:11.5px">${esc(c.description)}</div>
          <div class="actions" style="margin-top:6px">
            <button class="ghost small" data-approve="${c.id}">${c.status === "approved" ? "已確認" : "確認角色"}</button>
            <button class="ghost small" data-regen="${c.id}" ${regen[c.id] ? "disabled" : ""}>${regen[c.id] ? "重生中…" : "重生"}</button>
          </div>
        </div>
      </div>`).join("");
    box.querySelectorAll("[data-approve]").forEach((b) => b.addEventListener("click", async () => {
      try { await api(`/api/projects/${plan.id}/characters/${b.dataset.approve}/approve`, { method: "POST", body: "{}" }); toast("角色已確認"); await openProject(plan.id, { push: false }); }
      catch (err) { toast(err.message, true); }
    }));
    box.querySelectorAll("[data-regen]").forEach((b) => b.addEventListener("click", async () => {
      b.disabled = true; b.textContent = "重生中…";
      const img = b.closest("div[style*='display:flex']")?.querySelector("img");
      if (img && !img.parentElement.querySelector("[data-elapsed]")) img.insertAdjacentHTML("afterend",
        spinBox("重生中", { provider: "", started_at: new Date().toLocaleString("sv-SE").replace("T", " ") }));
      try { await api(`/api/projects/${plan.id}/characters/${b.dataset.regen}/regenerate`, { method: "POST", body: "{}" }); toast("角色圖已重生"); await openProject(plan.id, { push: false }); }
      catch (err) { toast(err.message, true); if (onProject(plan.id)) await openProject(plan.id, { push: false }); }
    }));
  }

  async function addCharacter() {
    const desc = $("#char-desc").value.trim();
    if (!desc) { toast("請填角色描述", true); return; }
    const btn = $("#btn-char"); btn.disabled = true; btn.textContent = "生成中…";
    if (state.plan) {  // 立即顯示佔位卡（伺服器也同步記錄，重新整理後仍在）
      state.plan.cast_pending = [...(state.plan.cast_pending || []), { token: "local", kind: "new",
        name: $("#char-name").value.trim() || "角色", description: desc, provider: "",
        ts: Date.now() / 1000, started_at: new Date().toLocaleString("sv-SE").replace("T", " ") }];
      renderFlow(state.plan);
    }
    try {
      await api(`/api/projects/${state.pid}/characters`, { method: "POST",
        body: JSON.stringify({ name: $("#char-name").value.trim() || "角色", description: desc }) });
      $("#char-desc").value = ""; $("#char-name").value = "";
      toast("角色設定圖已生成，確認後再產劇本");
      state.castError = null;
    } catch (err) { toast(err.message, true); state.castError = { msg: err.message, at: new Date().toLocaleTimeString("zh-TW", { hour12: false }) }; }
    finally {
      btn.disabled = false; btn.textContent = "生成角色設定圖";
      if (onProject(state.pid)) await openProject(state.pid, { push: false });  // 成功或失敗都以伺服器狀態為準（清掉佔位卡）
    }
  }

  // ------------------------------------------------------------- AI 創作提案（NOVICE-01）
  const SYN_LABELS = ["起", "承", "轉", "合"];
  const proposalActive = () => !!state.activeProposal && ["queued", "running", "cancelling"].includes(state.activeProposal.state);

  // 提案卡三態：生成中（進度：狀態、模型、已執行時間；不用虛構百分比）／完成（內容＋採用／重新提案／修改）／
  // 失敗（常駐中文原因＋重試）。舊專案（無 proposal、無 job、無錯誤）整卡隱藏，畫面不變。
  function renderProposalCard(plan, canWrite = true) {
    const card = $("#proposal-card");
    if (!card) return;
    const p = plan.proposal;
    const err = plan.proposal_error;
    const active = proposalActive();
    if (!p && !err && !active) { card.hidden = true; card.innerHTML = ""; return; }
    card.hidden = false;
    if (state.proposalEditing && p) { card.innerHTML = proposalEditHtml(p); wireProposalEdit(plan); return; }
    if (active) {
      card.innerHTML = `
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h3 style="margin:0">① AI 創作提案</h3><span class="chip warn">生成中</span>
          <span class="muted" style="font-size:12px">${esc(state.activeProposal.provider || "")} · 已 <b class="mono" data-elapsed="${esc(state.activeProposal.created_at || "")}">—</b></span>
          <span class="muted" style="font-size:12px;margin-left:auto">背景執行中，完成後此頁會自動更新（可先離開此頁）</span>
        </div>`;
      return;
    }
    if (!p) {  // 只有錯誤（沒有任何提案內容）
      const meta = [String(err.at || "").slice(0, 19), err.provider].filter(Boolean).join(" · ");
      card.innerHTML = `
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h3 style="margin:0">① AI 創作提案</h3><span class="chip err">生成失敗</span>
        </div>
        <div class="muted" style="font-size:12.5px;margin-top:6px;line-height:1.6">⚠ ${esc(String(err.message || ""))}${meta ? `（${esc(meta)}）` : ""}</div>
        <div class="actions" style="margin-top:8px">
          ${canWrite ? `<button class="ghost small" data-proposal-retry type="button">重新提案</button>` : ""}
          <a class="ghost small" href="/api-page">前往模型設定</a>
        </div>`;
      card.querySelector("[data-proposal-retry]")?.addEventListener("click", repropose);
      return;
    }
    // 完成（含採用後）
    const adopted = !!plan.proposal_adopted;
    const errNote = err ? `<div class="muted" style="font-size:12px;color:var(--err);margin-top:8px">⚠ 上次重新提案失敗：${esc(String(err.message || ""))}</div>` : "";
    const charsHtml = (p.characters || []).length
      ? `<div style="margin-top:10px"><span class="muted" style="font-size:12px">建議角色：</span>
         ${(p.characters || []).map((c) => `<div style="font-size:13px;margin-top:4px"><b>${esc(c.name)}</b>（${esc(c.role || "配角")}）——${esc(c.description || "")}</div>`).join("")}</div>`
      : "";
    const noPro = p.needs_protagonist ? "" : `<div class="muted" style="font-size:12.5px;margin-top:8px">本片為主題短片（無固定主角），採用後可直接生成劇本。</div>`;
    card.innerHTML = `
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
        <h3 style="margin:0">① AI 創作提案</h3>
        <span class="chip ${adopted ? "ok" : ""}">${adopted ? "已採用" : "待採用"}</span>
        <span class="muted" style="font-size:11.5px">${esc(p.provider || "")}/${esc(p.model || "")}${p.edited_at ? " · 已修改" : ""}</span>
        ${canWrite ? `<span style="margin-left:auto;display:inline-flex;gap:8px">
          ${adopted ? "" : `<button class="small" data-proposal-adopt type="button">採用提案</button>`}
          <button class="ghost small" data-proposal-regen type="button">重新提案</button>
          <button class="ghost small" data-proposal-edit type="button">修改</button></span>` : ""}
      </div>
      <div style="margin-top:10px;font-size:13.5px;line-height:1.7">
        <div><b style="font-size:15px">《${esc(p.title)}》</b></div>
        <div class="muted" style="margin-top:2px">調性 ${esc(p.tone || "—")} · 風格 ${esc(p.style || "—")} · 片長 ${esc(String(p.duration_seconds || "—"))} 秒 · 比例 ${esc(p.ratio || plan.ratio)}</div>
        <div style="margin-top:8px">${esc(p.logline)}</div>
        <ol style="margin:8px 0 0 18px;padding:0">${(p.synopsis || []).map((s, i) => `<li><b>${SYN_LABELS[i] || ""}</b>　${esc(s)}</li>`).join("")}</ol>
        ${charsHtml}${noPro}${errNote}
      </div>`;
    card.querySelector("[data-proposal-adopt]")?.addEventListener("click", adoptProposal);
    card.querySelector("[data-proposal-regen]")?.addEventListener("click", repropose);
    card.querySelector("[data-proposal-edit]")?.addEventListener("click", () => {
      state.proposalEditing = true;
      renderProposalCard(plan, canWrite);
    });
  }

  // 行內編輯（修改）：片名／調性／風格／片長／大綱／起承轉合；PATCH 白名單欄位，後端會清.limit
  function proposalEditHtml(p) {
    const syn = [0, 1, 2, 3].map((i) =>
      `<label>${SYN_LABELS[i]}<input type="text" data-proposal-syn="${i}" value="${esc((p.synopsis || [])[i] || "")}"></label>`).join("");
    return `
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap"><h3 style="margin:0">① AI 創作提案</h3>
        <span class="muted" style="font-size:12px">修改提案（可只改部分欄位）</span>
        <span style="margin-left:auto;display:inline-flex;gap:8px">
          <button class="small" data-proposal-save type="button">儲存</button>
          <button class="ghost small" data-proposal-cancel type="button">取消</button></span></div>
      <div class="grid two" style="gap:8px;margin-top:10px">
        <label>片名<input type="text" data-proposal-title value="${esc(p.title || "")}" maxlength="20"></label>
        <label>調性<input type="text" data-proposal-tone value="${esc(p.tone || "")}" maxlength="40"></label>
        <label>風格<input type="text" data-proposal-style value="${esc(p.style || "")}" maxlength="40"></label>
        <label>片長（秒，15–60）<input type="number" data-proposal-duration min="15" max="60" value="${esc(String(p.duration_seconds || 30))}"></label>
      </div>
      <label style="display:block;margin-top:8px">故事大綱<textarea data-proposal-logline rows="2">${esc(p.logline || "")}</textarea></label>
      <div class="grid two" style="gap:8px;margin-top:8px">${syn}</div>`;
  }

  function wireProposalEdit(plan) {
    const card = $("#proposal-card");
    card.querySelector("[data-proposal-cancel]").addEventListener("click", () => {
      state.proposalEditing = false;
      renderProposalCard(plan, true);
    });
    card.querySelector("[data-proposal-save]").addEventListener("click", async (e) => {
      const btn = e.target; btn.disabled = true;
      const body = {
        title: card.querySelector("[data-proposal-title]").value,
        tone: card.querySelector("[data-proposal-tone]").value,
        style: card.querySelector("[data-proposal-style]").value,
        duration_seconds: Number(card.querySelector("[data-proposal-duration]").value),
        logline: card.querySelector("[data-proposal-logline]").value,
        synopsis: [0, 1, 2, 3].map((i) => card.querySelector(`[data-proposal-syn="${i}"]`).value),
      };
      try {
        await api(`/api/projects/${plan.id}/proposal`, { method: "PATCH", body: JSON.stringify(body) });
        state.proposalEditing = false;
        toast("提案已更新");
        await openProject(plan.id, { push: false });
      } catch (err) { toast(err.message, true); btn.disabled = false; }
    });
  }

  async function adoptProposal() {
    try {
      await api(`/api/projects/${state.pid}/proposal/adopt`, { method: "POST", body: "{}" });
      toast("已採用提案");
      await openProject(state.pid, { push: false });
    } catch (err) { toast(err.message, true); }
  }

  async function repropose() {
    try {
      const data = await api(`/api/projects/${state.pid}/proposal/jobs`, { method: "POST", body: "{}" });
      state.activeProposal = data.job;
      toast(`已排入重新提案（${data.job.id}）`);
      await openProject(state.pid, { push: false });  // renderProposalCard 顯示生成中
    } catch (err) { toast(err.message, true); }
  }

  // 輪詢進行中的 proposal job（5s，比照 watchScriptJob）；重新整理／換頁回來由 openProject 接續。
  function watchProposalJob() {
    clearTimeout(state.proposalTimer);
    const j = state.activeProposal;
    if (!j || !["queued", "running", "cancelling"].includes(j.state)) return;
    state.proposalTimer = setTimeout(async () => {
      try {
        const d = await api(`/api/jobs/${j.id}`);
        const job = d.job || {};
        const done = ["succeeded", "error", "failed", "cancelled"].includes(job.state);
        if (!done) { state.activeProposal = job; watchProposalJob(); return; }
        state.activeProposal = null;
        if (job.state === "succeeded") toast("創作提案已完成");
        else if (job.state !== "cancelled") toast(`創作提案生成失敗：${job.message || job.state}`, true);
        if (onProject(job.project_id)) await openProject(job.project_id, { push: false });
      } catch { watchProposalJob(); }
    }, 5000);
  }

  // 建議角色草稿（採用提案後出現）：不自動生圖、不自動確認；按「生成角色設定圖」走既有角色流程。
  // 已用同名建立過角色 → 顯示「已建立」，不再提供按鈕。
  function renderDrafts(plan, canWrite = true) {
    const box = $("#char-drafts");
    if (!box) return;
    const drafts = plan.character_drafts || [];
    if (!drafts.length) { box.hidden = true; box.innerHTML = ""; return; }
    box.hidden = false;
    const castNames = new Set((plan.cast || []).map((c) => c.name));
    box.innerHTML = `<div class="muted" style="font-size:12px;margin-bottom:2px">提案建議角色（草稿——按「生成角色設定圖」才會建立）</div>` + drafts.map((d, i) => {
      const made = castNames.has(d.name);
      return `<div style="display:flex;gap:8px;align-items:flex-start;margin:6px 0;font-size:12.5px;line-height:1.5">
        <div style="flex:1"><b>${esc(d.name)}</b>（${esc(d.role || "配角")}）${made ? '<span class="chip ok">已建立</span>' : ""}
          <div class="muted">${esc(d.description || "")}</div></div>
        ${canWrite && !made ? `<button class="ghost small" data-draft-gen="${i}" type="button">生成角色設定圖</button>` : ""}
      </div>`;
    }).join("");
    box.querySelectorAll("[data-draft-gen]").forEach((b) => b.addEventListener("click", async () => {
      const d = drafts[Number(b.dataset.draftGen)];
      b.disabled = true; b.textContent = "生成中…";
      try {
        await api(`/api/projects/${plan.id}/characters`, { method: "POST",
          body: JSON.stringify({ name: d.name, description: d.description || "" }) });
        toast("角色設定圖已生成，確認後再產劇本");
        await openProject(plan.id, { push: false });
      } catch (err) { toast(err.message, true); b.disabled = false; b.textContent = "生成角色設定圖"; }
    }));
  }

  // START-01 P1-7：「③ 生成劇本與分鏡」改走 P1-3（背景 script job）；進行中 → 409 + 既有 job。
  async function expandScript() {
    const plan = state.plan || {};
    const drafts = plan.character_drafts || [];
    const approvedCast = (plan.cast || []).filter((c) => c.status === "approved");
    if (drafts.length && !approvedCast.length) {
      // NOVICE-01：有建議角色但尚未生成／確認 → 提示先確認角色，或改走主題短片（沿用既有規則）
      const names = drafts.map((d) => d.name).join("、");
      if (!confirm(`提案建議角色（${names}）尚未生成設定圖並確認。\n「確定」＝以主題短片模式繼續（不出現固定主角）；「取消」＝先去建立／確認角色。`)) return;
    }
    const btn = $("#btn-script"); btn.disabled = true; btn.textContent = "送出中…";
    try {
      const data = await api(`/api/projects/${state.pid}/script/jobs`, { method: "POST", body: "{}" });
      state.activeScript = data.job;
      toast(`已排入背景生成：劇本與分鏡（${data.job.id}）`);
      await openProject(state.pid, { push: false });  // renderDetail 會顯示生成中狀態
    } catch (err) {
      toast(err.message, true);
      btn.disabled = false; btn.textContent = "③ 生成劇本與分鏡";
    }
  }

  // START-01 P1-7：專案頁的 script job 狀態列——進行中 → 停用按鈕＋提示；失敗 → 原因＋重試。
  function renderScriptBanner(plan) {
    const sb = $("#script-banner");
    if (!sb) return;
    const btn = $("#btn-script");
    const active = state.activeScript && ["queued", "running", "cancelling"].includes(state.activeScript.state);
    const err = plan.script_error;
    if (active) {
      sb.hidden = false;
      sb.innerHTML = `<span class="chip warn">${esc("劇本與分鏡生成中")}</span>` +
        `<span class="muted">背景執行中，完成後此頁會自動更新（可先離開此頁）</span>`;
    } else if (err) {
      sb.hidden = false;
      const meta = [String(err.at || "").slice(0, 19), err.provider].filter(Boolean).join(" · ");
      sb.innerHTML = `<span class="chip err">${esc("生成失敗")}</span>` +
        `<span class="muted">${esc(String(err.message || ""))}${meta ? `（${esc(meta)}）` : ""}</span>` +
        `<a class="ghost small" href="/api-page">前往模型設定</a>` +  // R2/S5
        `<button class="ghost small" data-script-retry type="button">重試</button>`;
      sb.querySelector("[data-script-retry]").addEventListener("click", expandScript);
    } else {
      sb.hidden = true;
    }
    btn.disabled = !!active;
    btn.textContent = "③ 生成劇本與分鏡";
  }

  // START-01 P1-7：輪詢進行中的 script job（5s）。完成／失敗 → toast（不跳轉：正在看
  // 其他專案時只刷新目前開著的專案）；鏈在 job 終態收斂。
  function watchScriptJob() {
    clearTimeout(state.scriptTimer);
    const j = state.activeScript;
    if (!j || !["queued", "running", "cancelling"].includes(j.state)) return;
    state.scriptTimer = setTimeout(async () => {
      try {
        const d = await api(`/api/jobs/${j.id}`);
        const job = d.job || {};
        const done = ["succeeded", "error", "failed", "cancelled"].includes(job.state);
        if (!done) { state.activeScript = job; watchScriptJob(); return; }
        state.activeScript = null;
        if (job.state === "succeeded") toast("劇本與分鏡已完成");
        else if (job.state !== "cancelled") toast(`劇本與分鏡生成失敗：${job.message || job.state}`, true);
        if (onProject(job.project_id)) await openProject(job.project_id, { push: false });
      } catch { watchScriptJob(); }
    }, 5000);
  }

  const hasCjk = (t) => /[\u4e00-\u9fff]/.test(String(t || ""));
  // 中文說明後備：舊專案沒有 desc_zh → 用中文 action，或同順序的劇本節拍
  function beatZh(plan, s) {
    if (hasCjk(s.action)) return s.action;
    const beats = (plan.script || {}).beats || [];
    const i = (plan.shots || []).indexOf(s);
    const b = beats[i] || beats.find((x) => x.beat && x.beat === s.beat);
    return b?.description || "";
  }

  function renderScriptCard(plan) {
    const sc = plan.script || {};
    const beats = sc.beats || [];
    const card = $("#script-card");
    card.hidden = !beats.length && !plan.narration;
    if (card.hidden) return;
    $("#script-mode").textContent = sc.mode === "theme" ? "主題短片" : sc.mode === "character" ? "角色敘事" : "";
    $("#script-mode").hidden = !sc.mode;
    const cast = plan.cast || [];
    const used = new Set((plan.shots || []).flatMap((s) => s.character_ids || []));
    const unused = cast.filter((c) => !used.has(c.id));
    const warn = $("#script-cast-warn");
    if (warn) {
      const draft = unused.filter((c) => c.status !== "approved");
      warn.hidden = !unused.length;
      warn.innerHTML = !unused.length ? "" :
        `⚠ 角色 ${unused.map((c) => `<b>${esc(c.id)} ${esc(c.name)}</b>`).join("、")} 沒有出現在目前的劇本／分鏡中` +
        (sc.mode === "theme" ? "（劇本是在沒有角色時產生的主題短片）" : "") +
        `。要讓角色出場：${draft.length ? "先按角色旁的「確認角色」，再" : ""}按「③ 生成劇本與分鏡」重新產生（會取代目前的分鏡與關鍵影格）。`;
    }
    const missing = (plan.shots || []).some((s) => !String(s.desc_zh || "").trim());
    $("#btn-desc-zh").hidden = !missing;
    $("#script-body").innerHTML =
      (beats.length ? `<ol style="margin:0 0 8px 18px;padding:0">${beats.map((b) => `<li><b>${esc(b.beat || "")}</b>　${esc(b.description || "")}</li>`).join("")}</ol>` : "") +
      ((sc.elements || []).length ? `<div class="muted" style="font-size:12px">主題元素：${(sc.elements || []).map(esc).join("、")}</div>` : "") +
      (plan.narration ? `<div style="margin-top:6px"><span class="muted" style="font-size:12px">旁白：</span>${esc(plan.narration).replace(/\n+/g, " ")}</div>` : "");
  }

  function renderDetail(plan, timeline, canWrite = true) {
    $("#d-title").textContent = plan.title;
    const styleLabel = (p) => (p.style_auto ? "智慧（待提案）" : (p.style || "—")); // NOVICE-01 R1 F2
    $("#d-meta").textContent = `${styleLabel(plan)} · ${plan.ratio} · ${plan.duration_seconds}s · ${plan.shots.length} 鏡`;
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
        <div class="head"><span>${esc(s.id)} · ${esc(s.beat)} · ${esc(s.camera_zh)}</span>${vjob(s) ? `<span class="chip warn">影片生成中</span>` : statusChip(s.status)}</div>
        <div class="body">
          <div class="thumb" data-thumb style="position:relative">${vjob(s) ? `<div class="vgen-overlay" style="position:absolute;inset:0;z-index:2;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;background:rgba(0,0,0,.55);color:#fff;font-size:13px;border-radius:inherit">
              <span class="vgen-spin" style="width:22px;height:22px;border:3px solid rgba(255,255,255,.35);border-top-color:#fff;border-radius:50%;animation:vgenspin 1s linear infinite"></span>
              <b>影片生成中</b><span style="opacity:.85">${esc(vjob(s).provider)} · 已 <span data-elapsed="${esc(vjob(s).created_at || "")}">—</span></span></div>` : ""}${s.video
            ? `<video src="/media/${plan.id}/${esc(s.video)}" controls muted loop></video>`
            : s.image ? `<img src="/media/${plan.id}/${esc(s.image)}" alt="">` : `<span>${s.framing || "no frame"}</span>`}</div>
          ${s.video ? `<div class="muted" style="font-size:12px;margin:4px 0 2px">⏱ 影片生成耗時 ${s.video_gen_seconds != null ? fmtElapsed(s.video_gen_seconds) : "—（無紀錄）"}${s.video_gen_provider ? ` · ${esc(s.video_gen_provider)}` : ""}</div>` : ""}
          <select data-cam>${cams.map((c) => `<option value="${c}" ${c === s.camera ? "selected" : ""}>${c}${c === s.camera ? " · " + esc(s.camera_zh) : ""}</option>`).join("")}</select>
          <label class="muted" style="font-size:11.5px;margin:4px 0 2px;display:block">分鏡說明（中文，可修改）</label>
          <textarea data-desc rows="2" placeholder="${esc(beatZh(plan, s) || "尚無中文說明：可按上方「補上各鏡中文說明」")}" style="font-size:13px">${esc(s.desc_zh || "")}</textarea>
          <details style="margin-top:4px"><summary class="muted" style="font-size:11.5px;cursor:pointer">英文提示詞（送給模型）</summary>
          <textarea data-prompt rows="4">${esc(s.positive_prompt)}</textarea></details>
          <div class="actions" style="margin-top:0">
            <button class="ghost small" data-act="img" ${imgBusy(s) ? "disabled" : ""}>${imgBusy(s) ? "生成中…" : "生成關鍵影格"}</button>
            <select data-provider style="max-width:150px">
              ${[["minimax", "MiniMax H3 ✅"], ["volcano", "火山 Seedance（待開通）"], ["local-h3", "地端 H3 ncnn（220）"], ["local-comfy", "地端 ComfyUI（240）"], ["local-ltx", "地端 LTXV（219）"], ["local-wan", "地端 Wan（慢）"]]
                .map(([v, label]) => `<option value="${v}" ${(s.video_provider || "volcano") === v ? "selected" : ""}>${label}</option>`).join("")}
            </select>
            <button class="small" data-act="vid" ${vjob(s) ? "disabled" : ""}>${vjob(s) ? "生成中…" : "生成影片"}</button>
            ${vjob(s) ? `<button class="ghost small" data-act="vcancel">取消</button>` : ""}
          </div>
          ${s.video_error ? `<div class="muted" style="font-size:12px;color:#b91c1c;margin-top:4px;line-height:1.5">⚠ 上次影片失敗${s.video_error_at || s.video_error_provider ? `（${esc([String(s.video_error_at || "").slice(11, 16), s.video_error_provider].filter(Boolean).join(" · "))}）` : ""}：${esc(s.video_error)}</div>` : ""}
        </div>
      </article>`).join("");

    document.querySelectorAll(".shot").forEach((card) => {
      const sid = card.dataset.sid;
      card.querySelector("[data-cam]").addEventListener("change", async (e) => {
        try { await api(`/api/projects/${plan.id}/shots/${sid}`, { method: "PATCH", body: JSON.stringify({ camera: e.target.value }) }); await openProject(plan.id, { push: false }); }
        catch (err) { toast(err.message, true); }
      });
      card.querySelector("[data-desc]").addEventListener("change", async (e) => {
        try { await api(`/api/projects/${plan.id}/shots/${sid}`, { method: "PATCH", body: JSON.stringify({ desc_zh: e.target.value }) }); toast("中文說明已儲存"); }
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
      card.querySelector('[data-act="vcancel"]')?.addEventListener("click", async () => {
        const j = state.activeVideo?.[sid];
        if (!j || !confirm(`取消 ${sid} 的影片任務（${j.provider}）？地端任務若已開始可能無法立即停止。`)) return;
        try { await api(`/api/projects/${plan.id}/jobs/${j.id}/cancel`, { method: "POST", body: "{}" }); toast(`已取消 ${sid}`); }
        catch (err) { toast(err.message, true); }
        await openProject(plan.id, { push: false });
      });
      card.querySelector('[data-act="vid"]').addEventListener("click", (e) =>
        genVideo(sid, e.target, card.querySelector("[data-provider]").value));
    });
  }

  // 關鍵影格「生成中」狀態存在專案檔（shot.image_busy），換頁／重新整理回來仍保留
  const IMAGE_BUSY_TTL = 600;
  const imgBusy = (s) => !!s.image_busy && (Date.now() / 1000 - Number(s.image_busy)) < IMAGE_BUSY_TTL;
  const onProject = (pid) => state.pid === pid && !$("#workspace").hidden;

  function watchImageBusy(plan) {
    clearTimeout(state.imgTimer);
    if (!(plan.shots || []).some(imgBusy)) return;
    state.imgTimer = setTimeout(async () => {
      if (!onProject(plan.id)) return;
      try {
        const data = await api(`/api/projects/${plan.id}`);
        if (!onProject(plan.id)) return;
        const was = (plan.shots || []).filter(imgBusy).map((s) => s.id);
        const still = (data.plan.shots || []).filter(imgBusy).map((s) => s.id);
        if (was.join() !== still.join()) { await openProject(plan.id, { push: false }); return; }
        watchImageBusy(data.plan);
      } catch { watchImageBusy(plan); }
    }, 5000);
  }

  async function genImage(sid, btn) {
    const pid = state.pid;
    btn.disabled = true; btn.textContent = "生成中…";
    const shot = (state.plan?.shots || []).find((s) => s.id === sid);
    if (shot) { shot.image_busy = Date.now() / 1000; watchImageBusy(state.plan); }
    try {
      const data = await api(`/api/projects/${pid}/shots/${sid}/image`, { method: "POST", body: JSON.stringify({}) });
      toast(`${sid} 關鍵影格完成（${data.provider}/${data.model}）`);
    } catch (err) { toast(`${sid}：${err.message}`, true); }
    if (onProject(pid)) await openProject(pid, { push: false });
  }

  async function startVideo(sid, provider) {
    const data = await api(`/api/projects/${state.pid}/shots/${sid}/video`, { method: "POST", body: JSON.stringify({ provider }) });
    toast(`影片任務已建立：${sid} · ${data.job.task_id}`);
    pollJob(data.job.id);
    return data;
  }

  async function genVideo(sid, btn, provider = "volcano") {
    btn.disabled = true; btn.textContent = "送出中…";
    try {
      try { await startVideo(sid, provider); }
      catch (err) {
        const shot = (state.plan?.shots || []).find((s) => s.id === sid);
        if (!/進行中/.test(err.message) || !shot?.video_job) throw err;
        if (!confirm(`${err.message}\n\n要取消舊任務、改用 ${provider} 重新生成嗎？`)) return;
        await api(`/api/projects/${state.pid}/jobs/${shot.video_job}/cancel`, { method: "POST", body: "{}" }).catch(() => {});
        const data = await api(`/api/projects/${state.pid}/shots/${sid}/video`, { method: "POST", body: JSON.stringify({ provider, force: true }) });
        toast(`已改用 ${provider} 重新送出：${sid}`);
        pollJob(data.job.id);
      }
      await openProject(state.pid, { push: false });
    } catch (err) { toast(err.message, true); }
    finally { btn.disabled = false; btn.textContent = "生成影片"; }
  }

  // ------------------------------------------------------------- ④ 成片
  function renderFilm(plan) {
    const shots = plan.shots || [];
    const ready = shots.filter((s) => s.video).length;
    const queued = Object.keys(state.activeVideo || {}).length;
    const total = shots.reduce((a, s) => a + Number(s.duration_seconds || 0), 0);
    $("#film-status").textContent = `影片就緒 ${ready}/${shots.length} 鏡` + (queued ? ` · 生成中 ${queued}` : "")
      + ` · 預計片長 ${total.toFixed(1)}s` + (plan.narration_audio ? " · 已有旁白音檔" : " · 尚無旁白音檔");
    // 「生成影片」鈕：依剩餘鏡數動態命名；全部就緒時停用（避免「缺少」的誤解）
    const todo = shots.filter((s) => !s.video && !(state.activeVideo || {})[s.id]).length;
    const av = $("#btn-all-video");
    if (!av.dataset.running) {
      av.disabled = !todo;
      av.textContent = todo ? `生成其餘 ${todo} 鏡影片` : "各鏡影片已全部完成";
      av.title = todo ? "只送出還沒有影片、也不在生成中的分鏡；地端同一台 GPU 會依序排隊" : "";
    }
    $("#btn-film").disabled = !shots.length || ready < shots.length;
    $("#btn-film").title = ready < shots.length ? "所有分鏡都有影片才能合成" : "";
    $("#film-narr").disabled = !plan.narration_audio;
    const f = plan.film;
    $("#film-out").innerHTML = f ? `
      <video src="/media/${plan.id}/${esc(f.file)}" ${f.cover ? `poster="/media/${plan.id}/${esc(f.cover)}"` : ""} controls style="width:100%;max-width:960px;border-radius:8px"></video>
      <div class="muted" style="font-size:12px;margin-top:6px">${esc(f.width)}×${esc(f.height)} · ${esc(f.fps)}fps · ${esc(f.duration)}s · ${esc(f.clips)} 鏡 · ${esc(f.transition)}${f.narration ? " · 旁白" : ""}${f.ambience ? " · 底噪" : ""} · ${esc(f.created_at || "")}
        · <a href="/media/${plan.id}/${esc(f.file)}" download>下載 MP4</a></div>
      ${(f.warnings || []).map((w) => `<div class="muted" style="font-size:12px;color:#b45309">⚠ ${esc(w)}</div>`).join("")}` : "";
  }

  async function jobState(jid) {
    try { return (await api(`/api/jobs/${jid}`)).job.state; } catch { return "unknown"; }
  }

  async function waitJob(jid, label) {
    for (let i = 0; i < 360; i++) {  // 最多約 30 分鐘
      const st = await jobState(jid);
      if (!["queued", "running", "unknown"].includes(st)) return st;
      $("#btn-all-video").textContent = `${label} 生成中…（${Math.floor(i * 5 / 60)}m${(i * 5) % 60}s）`;
      await new Promise((r) => setTimeout(r, 5000));
    }
    return "timeout";
  }

  // 雲端來源同時送；地端（local-*，單 GPU）同一來源一次只跑一鏡，排隊依序送
  async function genAllVideos() {
    const btn = $("#btn-all-video");
    const shots = state.plan?.shots || [];
    const todo = [];
    for (const s of shots) {
      if (s.video) continue;
      if (s.status === "video_queued" && s.video_job) {
        const st = await jobState(s.video_job);
        if (["queued", "running"].includes(st)) continue;  // 真的還在跑
      }
      todo.push(s);
    }
    if (!todo.length) { toast("所有分鏡都已有影片或正在生成"); return; }
    btn.disabled = true; btn.dataset.running = "1";
    const prov = (s) => s.video_provider || "minimax";
    // 地端同來源若已有在跑的任務，先等它
    const busy = {};
    for (const s of shots) {
      if (!s.video && s.status === "video_queued" && s.video_job && prov(s).startsWith("local-")) busy[prov(s)] = s.video_job;
    }
    const lanes = {};
    for (const s of todo) {
      const key = prov(s).startsWith("local-") ? prov(s) : `cloud-${s.id}`;
      (lanes[key] = lanes[key] || []).push(s);
    }
    let ok = 0, fail = 0;
    await Promise.all(Object.entries(lanes).map(async ([key, list]) => {
      if (busy[key]) await waitJob(busy[key], key);
      for (const s of list) {
        try {
          const data = await startVideo(s.id, prov(s));
          if (key.startsWith("local-")) {
            const st = await waitJob(data.job.id, s.id);
            if (st === "succeeded") ok += 1; else { fail += 1; toast(`${s.id} 影片失敗（${st}）`, true); }
          } else { ok += 1; }
        } catch (err) { fail += 1; toast(`${s.id}：${err.message}`, true); }
      }
    }));
    delete btn.dataset.running; btn.disabled = false;
    toast(`影片任務：成功送出／完成 ${ok}，失敗 ${fail}`, fail > 0);
    await openProject(state.pid, { push: false });
  }

  async function composeFilm() {
    const btn = $("#btn-film");
    btn.disabled = true; btn.textContent = "合成中…（約 1 分鐘）";
    try {
      const body = { transition: $("#film-trans").value, narration: $("#film-narr").checked, ambience: $("#film-amb").checked };
      const data = await api(`/api/projects/${state.pid}/film`, { method: "POST", body: JSON.stringify(body) });
      toast(`成片完成：${data.film.duration}s`);
      await openProject(state.pid, { push: false });
    } catch (err) { toast(err.message, true); }
    finally { btn.textContent = "合成成片"; if (state.plan) renderFilm(state.plan); }
  }

  const vjob = (s) => state.activeVideo?.[s.id] || null;
  const fmtElapsed = (sec) => `${Math.floor(sec / 60)}m${String(Math.floor(sec % 60)).padStart(2, "0")}s`;
  if (!document.getElementById("vgen-style")) {
    const st = document.createElement("style"); st.id = "vgen-style";
    st.textContent = "@keyframes vgenspin{to{transform:rotate(360deg)}}"; document.head.appendChild(st);
  }
  setInterval(() => {
    document.querySelectorAll("[data-elapsed]").forEach((el) => {
      const t0 = Date.parse((el.dataset.elapsed || "").replace(" ", "T"));
      el.textContent = isNaN(t0) ? "—" : fmtElapsed(Math.max(0, (Date.now() - t0) / 1000));
    });
  }, 1000);

  async function pollJob(jid) {
    if (state.polls.has(jid)) return;
    state.polls.add(jid);
    for (let i = 0; i < 720; i++) {  // 最長約 1 小時（地端 H3 一鏡可達 30 分鐘）
      await new Promise((r) => setTimeout(r, 5000));
      try {
        const { job } = await api(`/api/jobs/${jid}`);
        const done = ["succeeded", "error", "failed", "cancelled"].includes(job.state);
        if (!done) continue;
        state.polls.delete(jid);
        if (job.state === "succeeded") toast(`影片完成：${job.shot_id}`);
        else if (job.state !== "cancelled") toast(`影片失敗：${job.shot_id} ${job.message || job.state}`, true);
        if (onProject(job.project_id)) await openProject(job.project_id, { push: false });  // 只刷新目前開著的專案
        await loadProjects();
        return;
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
  $("#btn-desc-zh").addEventListener("click", async (e) => {
    const b = e.currentTarget; b.disabled = true; b.textContent = "產生中…";
    try {
      const r = await api(`/api/projects/${state.pid}/shots/describe-zh`, { method: "POST", body: "{}" });
      toast(`已補上 ${r.updated} 鏡中文說明`);
      await openProject(state.pid, { push: false });
    } catch (err) { toast(err.message, true); }
    finally { b.disabled = false; b.textContent = "補上各鏡中文說明"; }
  });
  // 片名修改：點「✎ 改名」→ 行內輸入；Enter 儲存、Esc 取消
  $("#btn-title-edit").addEventListener("click", () => {
    const h = $("#d-title");
    if (!state.plan || h.querySelector("input")) return;
    const old = state.plan.title || "";
    h.innerHTML = `<input type="text" maxlength="60" style="font-size:20px;font-weight:700;padding:2px 8px;min-width:280px" aria-label="片名">`;
    const inp = h.querySelector("input"); inp.value = old; inp.focus(); inp.select();
    let done = false;
    const finish = async (save) => {
      if (done) return; done = true;
      const val = inp.value.trim();
      if (!save || !val || val === old) { h.textContent = old; return; }
      try {
        const r = await api(`/api/projects/${state.pid}/title`, { method: "PUT", body: JSON.stringify({ title: val }) });
        state.plan.title = r.title; h.textContent = r.title; toast("片名已更新");
        loadProjects();
      } catch (err) { h.textContent = old; toast(err.message, true); }
    };
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") finish(true); if (e.key === "Escape") finish(false); });
    inp.addEventListener("blur", () => finish(true));
  });
  $("#btn-all-video").addEventListener("click", genAllVideos);
  $("#btn-film").addEventListener("click", composeFilm);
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

// 圖片放大檢視：Studio 工作區內的角色設定圖、關鍵影格點一下即全螢幕檢視（Esc／點背景關閉；←→ 切換同區圖片）
(() => {
  const ws = document.getElementById("workspace");
  if (!ws) return;
  const st = document.createElement("style");
  st.textContent = `#workspace #cast img, #workspace .shot .thumb img { cursor: zoom-in; }
    .lbx { position: fixed; inset: 0; z-index: 10050; background: rgba(0,0,0,.88); display: flex; align-items: center; justify-content: center; }
    .lbx img { max-width: 94vw; max-height: 86vh; border-radius: 6px; box-shadow: 0 10px 40px rgba(0,0,0,.5); background: #222; }
    .lbx .lbx-bar { position: fixed; left: 0; right: 0; bottom: 14px; display: flex; gap: 10px; justify-content: center; align-items: center; color: #eee; font-size: 13px; }
    .lbx .lbx-bar a, .lbx .lbx-bar button { color: #fff; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.25); border-radius: 6px; padding: 5px 10px; text-decoration: none; cursor: pointer; font-size: 12.5px; }
    .lbx .lbx-nav { position: fixed; top: 50%; transform: translateY(-50%); font-size: 30px; color: #fff; background: rgba(255,255,255,.12); border: 0; border-radius: 50%; width: 46px; height: 46px; cursor: pointer; }
    .lbx .lbx-prev { left: 18px; } .lbx .lbx-next { right: 18px; }`;
  document.head.appendChild(st);

  let list = [], idx = 0, box = null;
  const show = () => {
    const img = list[idx];
    box.querySelector("img").src = img.src;
    box.querySelector(".lbx-cap").textContent = `${img.dataset.cap || img.alt || ""}　${list.length > 1 ? `${idx + 1} / ${list.length}` : ""}`;
    box.querySelector(".lbx-open").href = img.src;
    box.querySelectorAll(".lbx-nav").forEach((b) => { b.hidden = list.length < 2; });
  };
  const close = () => { box?.remove(); box = null; document.removeEventListener("keydown", onKey); };
  const onKey = (e) => {
    if (e.key === "Escape") close();
    if (e.key === "ArrowRight" && list.length > 1) { idx = (idx + 1) % list.length; show(); }
    if (e.key === "ArrowLeft" && list.length > 1) { idx = (idx - 1 + list.length) % list.length; show(); }
  };
  ws.addEventListener("click", (e) => {
    const img = e.target.closest("#cast img, .shot .thumb img");
    if (!img) return;
    const scope = img.closest("#cast") ? "#cast img" : ".shot .thumb img";
    list = [...ws.querySelectorAll(scope)];
    list.forEach((el) => {  // 標題：角色名稱／分鏡編號
      if (el.dataset.cap) return;
      const card = el.closest(".shot");
      el.dataset.cap = card ? (card.querySelector(".head span")?.textContent || "") : (el.closest("div[style*='display:flex']")?.querySelector("b")?.textContent || "");
    });
    idx = Math.max(0, list.indexOf(img));
    box = document.createElement("div");
    box.className = "lbx"; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "圖片檢視");
    box.innerHTML = `<button class="lbx-nav lbx-prev" aria-label="上一張">‹</button><img alt=""><button class="lbx-nav lbx-next" aria-label="下一張">›</button>
      <div class="lbx-bar"><span class="lbx-cap"></span><a class="lbx-open" target="_blank" rel="noopener">開新分頁看原圖</a><button class="lbx-close">關閉（Esc）</button></div>`;
    box.addEventListener("click", (ev) => {
      if (ev.target === box || ev.target.closest(".lbx-close")) return close();
      if (ev.target.closest(".lbx-prev")) { idx = (idx - 1 + list.length) % list.length; show(); }
      if (ev.target.closest(".lbx-next")) { idx = (idx + 1) % list.length; show(); }
    });
    document.body.appendChild(box);
    document.addEventListener("keydown", onKey);
    show();
  });
})();
