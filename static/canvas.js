// 無限畫布：節點（卡片）＋ 連線（流水線），類 n8n 工作流
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const W = 320, H = 200, GAP = 120;
  const svg = (body, size = 16, fill = "none") => `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="${fill}" stroke="${fill === "none" ? "currentColor" : "none"}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${body}</svg>`;
  const IC = {
    text: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    image: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="10" r="1.6"/><path d="m21 16-5-5-9 8"/>',
    video: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3z"/>',
    audio: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M6 6l12 12M18 6 6 18"/>',
    play: '<path d="M8 5.5v13l11-6.5z"/>', layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
    spark: '<path d="M12 3.5 13.8 9l5.7 1.5-5.7 1.6L12 17.5l-1.8-5.4-5.7-1.6L10.2 9z"/>',
    sliders: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
    compose: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
    up: '<path d="m6 15 6-6 6 6"/>', down: '<path d="m6 9 6 6 6-6"/>',
    grip: '<circle cx="9" cy="6" r="1.3" fill="currentColor" stroke="none"/><circle cx="15" cy="6" r="1.3" fill="currentColor" stroke="none"/><circle cx="9" cy="12" r="1.3" fill="currentColor" stroke="none"/><circle cx="15" cy="12" r="1.3" fill="currentColor" stroke="none"/><circle cx="9" cy="18" r="1.3" fill="currentColor" stroke="none"/><circle cx="15" cy="18" r="1.3" fill="currentColor" stroke="none"/>', dl: '<path d="M12 4v11m-5-4 5 5 5-5M5 20h14"/>',
    chev: '<path d="m6 9 6 6 6-6"/>', ratio: '<rect x="3" y="7" width="18" height="10" rx="2"/>',
  };
  const KIND = {
    text: { name: "文字", step: "script", modelKind: "text" },
    image: { name: "圖片", step: "keyframe", modelKind: "image" },
    video: { name: "影片", step: "video", modelKind: "video" },
    audio: { name: "配音", step: "tts", modelKind: "tts" },
    compose: { name: "影片合成", step: "", modelKind: "" },
  };
  const TRANS = [["cut", "硬切"], ["fade", "交叉淡化"], ["fadeblack", "黑場淡入淡出"], ["dissolve", "溶接"]];
  const MODES = {
    video: [["t2v", "文生影片"], ["i2v", "首幀生成影片"], ["flf", "首尾幀生成影片", true]],
    image: [["t2i", "文生圖"], ["i2i", "參考圖生圖"]],
  };
  const RATIOS = ["16:9", "4:3", "1:1", "3:4", "9:16", "21:9"];
  const ORIG = [["keep", "原聲"], ["duck", "原聲壓低"], ["mute", "靜音"]];
  const EMO = { "": "自動", neutral: "平靜", happy: "開心", sad: "悲傷", angry: "生氣", fearful: "害怕", disgusted: "厭惡", surprised: "驚訝" };
  const VOICES = ["male-qn-qingse", "female-shaonv", "female-yujie", "male-qn-jingying"];
  const DEFAULT_PARAMS = { video: { ratio: "16:9", duration: 5, resolution: "768P" }, image: { ratio: "16:9" }, audio: { voice: "male-qn-qingse" }, text: {}, compose: { transition: "cut", tdur: 0.5, clips: [] } };

  const { projectLabel, dropdownProjects, initialRoute, noticeFor } = REACH_CANVAS_PROJECTS;
  const state = { pid: null, cfg: null, canvas: null, sel: null, selEdge: null, polls: new Set(), saveTimer: null, roles: [], openLines: new Set(), openMore: null, projects: [], loadSeq: 0, epoch: 0 };
  const { contextOf, sameContext: ctxMatches } = REACH_CANVAS_CONTEXT;
  const context = () => contextOf(state);
  const sameContext = (ctx) => ctxMatches(state, ctx);
  const cv = $("#cv"), world = $("#cv-world"), nodesEl = $("#cv-nodes"), edgesEl = $("#cv-edges-svg");
  const panel = $("#cv-panel"), pop = $("#cv-pop"), notice = $("#cv-notice");

  function toast(msg, isErr = false) {
    const el = document.createElement("div");
    el.className = "toast" + (isErr ? " err" : ""); el.textContent = msg;
    document.body.appendChild(el); setTimeout(() => el.remove(), isErr ? 7000 : 3000);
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
  async function api(path, opt = {}, _retried = false) {
    const res = await fetch(path, { headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" }, ...opt });
    let body = null; try { body = await res.json(); } catch { body = null; }
    if (!res.ok) {
      if (res.status === 401) {
        if (body && body.code === "login_required" && !_retried) {
          // 登入成功後原地重送同一請求一次（_retried 防循環）
          return withLoginWall(() => api(path, opt, true));
        }
        window.REACH?.showAuth?.();
      }
      const e = new Error((body && body.error) || `HTTP ${res.status}`); e.body = body; throw e;
    }
    return body;
  }
  const node = (id) => state.canvas.nodes.find((n) => n.id === id);
  const vp = () => state.canvas.viewport;

  // ---------------------------------------------------------------- 儲存
  // (5) 儲存狀態精簡：文字改單一字形（title/aria-label 保留完整語意）；錯誤同時有 toast
  const SAVE_GLYPH = { "已儲存": "✓", "已載入": "✓", "未儲存…": "●", "儲存失敗": "!",
                       "載入失敗": "!", "載入中…": "…", "—": "—" };
  function setSave(t) {
    const el = $("#cv-save");
    el.textContent = SAVE_GLYPH[t] ?? t;
    el.title = t; el.setAttribute("aria-label", `儲存狀態：${t}`);
    el.classList.toggle("cv-save-ok", t === "已儲存" || t === "已載入");
    el.classList.toggle("cv-save-dirty", t === "未儲存…");
    el.classList.toggle("cv-save-err", t === "儲存失敗" || t === "載入失敗");
  }
  function save(now = false) {
    if (!state.pid || !state.canvas) return null;
    clearTimeout(state.saveTimer); state.saveTimer = null;
    setSave("未儲存…");
    const pid = state.pid, canvas = state.canvas;
    const run = () => { state.saveTimer = null; return saveRunner(pid, canvas); };
    if (now) return run();
    state.saveTimer = setTimeout(run, 600);
    return null;
  }
  // 伺服器回來的 output/status 為準，版面保留本地
  function mergeServer(serverCanvas, target) {
    const canvas = target || state.canvas;
    if (!canvas) return;
    const map = Object.fromEntries(serverCanvas.nodes.map((n) => [n.id, n]));
    canvas.nodes.forEach((n) => {
      const s = map[n.id]; if (!s) return;
      const changed = JSON.stringify([n.output, n.status, n.message]) !== JSON.stringify([s.output, s.status, s.message]);
      Object.assign(n, { output: s.output, status: s.status, message: s.message, job_id: s.job_id });
      if (changed && canvas === state.canvas) renderNode(n);
    });
  }
  const saveRunner = REACH_CANVAS_SAVE.createSaveRunner({
    put: (pid, canvas) => api(`/api/projects/${pid}/canvas`, { method: "PUT", body: JSON.stringify(canvas) }),
    merge: mergeServer,
    isCurrent: (pid, canvas) => state.pid === pid && state.canvas === canvas,
    onSaved: () => setSave("已儲存"),
    onError: (err) => { setSave("儲存失敗"); toast(err.message, true); },
  });

  // ---------------------------------------------------------------- 視圖
  // F2-06：視圖控制——沿用既有縮放數學；錨點可指定（預設＝視窗中心）
  function zoomAt(cx, cy, kNext) {
    const v = vp();
    const k = Math.max(0.2, Math.min(2.5, kNext));
    v.x = cx - (cx - v.x) * (k / v.k); v.y = cy - (cy - v.y) * (k / v.k); v.k = k;
    applyView();
  }
  function zoomStep(f) {
    const r = cv.getBoundingClientRect();
    zoomAt(r.width / 2, r.height / 2, vp().k * f);
  }
  function applyView() {
    const v = vp();
    world.style.transform = `translate(${v.x}px, ${v.y}px) scale(${v.k})`;
    cv.style.backgroundPosition = `${v.x}px ${v.y}px`;
    cv.style.backgroundSize = `${20 * v.k}px ${20 * v.k}px`;
    $("#cv-zoom").textContent = `${Math.round(v.k * 100)}%`;
    drawMini();
  }
  function toWorld(cx, cy) {
    const r = cv.getBoundingClientRect(), v = vp();
    return { x: (cx - r.left - v.x) / v.k, y: (cy - r.top - v.y) / v.k };
  }
  function fit() {
    const ns = state.canvas && state.canvas.nodes; if (!ns || !ns.length) return;
    const r = cv.getBoundingClientRect();
    const minX = Math.min(...ns.map((n) => n.x)), maxX = Math.max(...ns.map((n) => n.x + W));
    const minY = Math.min(...ns.map((n) => n.y)), maxY = Math.max(...ns.map((n) => n.y + H));
    const k = Math.max(0.3, Math.min(1.2, Math.min((r.width - 160) / (maxX - minX), (r.height - 340) / (maxY - minY))));
    Object.assign(vp(), { k, x: r.width / 2 - ((minX + maxX) / 2) * k, y: (r.height - 200) / 2 - ((minY + maxY) / 2) * k });
    applyView(); save();
  }

  // ---------------------------------------------------------------- 渲染
  function preview(n) {
    const o = n.output;
    if (n.status === "running") return `<div class="cv-empty"><span class="cv-spin"></span><span class="muted">生成中…</span></div>`;
    if (o && o.type === "video") return `<video src="${esc(o.url)}" controls muted loop preload="metadata"></video>`;
    if (o && o.type === "image") return `<img src="${esc(o.url)}" alt="">`;
    if (o && o.type === "audio") return `<div class="cv-empty">${svg(IC.audio, 34)}<audio src="${esc(o.url)}" controls preload="none"></audio></div>`;
    if (o && o.type === "text") return `<div class="cv-text">${esc(o.text)}</div>`;
    const tries = {
      video: [["i2v", IC.layers, "首幀生成影片"], ["text", IC.spark, "文字生成影片"]],
      image: [["text", IC.spark, "由文字生成圖片"]],
      text: [], audio: [["text", IC.spark, "由文字生成配音"]], compose: [],
    }[n.kind];
    if (n.kind === "compose") return `<div class="cv-empty"><span class="cv-big">${svg(IC.compose, 40)}</span>
      <span class="muted cv-tip">${upstream(n).filter((u) => u.kind === "video").length ? "點選卡片，在下方排序並按「合成」" : "把影片節點連到這裡（從影片卡右側 + 拖過來）"}</span></div>`;
    return `<div class="cv-empty">
      <span class="cv-big">${svg(n.kind === "video" ? IC.play : IC[n.kind], 40, n.kind === "video" ? "currentColor" : "none")}</span>
      ${tries.length ? `<div class="cv-try"><span class="muted">嘗試：</span>${tries.map(([k, ic, label]) => `<button type="button" data-try="${k}">${svg(ic, 14)} ${label}</button>`).join("")}</div>`
        : '<span class="muted cv-tip">點選卡片，在下方輸入提示詞</span>'}
    </div>`;
  }
  function renderNode(n) {
    let el = nodesEl.querySelector(`[data-id="${n.id}"]`);
    if (!el) {
      el = document.createElement("div");
      el.className = "cv-node"; el.dataset.id = n.id;
      nodesEl.appendChild(el);
    }
    el.style.transform = `translate(${n.x}px, ${n.y}px)`;
    el.classList.toggle("sel", state.sel === n.id);
    el.classList.toggle("err", n.status === "error");
    el.innerHTML = `
      <div class="cv-label">${svg(IC[n.kind], 13)}<span>${esc(n.title)}</span>
        ${n.status === "done" ? '<span class="chip ok">完成</span>' : n.status === "error" ? '<span class="chip err">失敗</span>' : ""}
        ${n.kind === "compose" && n.output && n.output.duration ? `<span class="chip">${n.output.clips} 段 · ${n.output.duration}s</span>` : ""}
        ${cvSet.showSize ? `<span class="chip mono cv-size-chip">${W}×${H}</span>` : ""}
        <button class="cv-del" type="button" data-del title="刪除節點">${svg(IC.x, 13)}</button></div>
      <div class="cv-card">${preview(n)}${n.status === "error" && n.message ? `<div class="cv-msg">${esc(n.message)}</div>` : ""}</div>
      <button class="cv-port in" type="button" data-port="in" title="新增上游節點">${svg(IC.plus, 15)}</button>
      <button class="cv-port out" type="button" data-port="out" title="新增下游節點／拖曳連線">${svg(IC.plus, 15)}</button>`;
  }
  function edgePath(a, b) {
    const x1 = a.x + W, y1 = a.y + H / 2 + 22, x2 = b.x, y2 = b.y + H / 2 + 22;
    const dx = Math.max(60, Math.abs(x2 - x1) / 2);
    return `M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}`;
  }
  function renderEdges(temp) {
    edgesEl.innerHTML = state.canvas.edges.map((e, i) => {
      const a = node(e.from), b = node(e.to); if (!a || !b) return "";
      const live = a.status === "running" || b.status === "running";
      return `<path class="cv-edge-hit" data-edge="${i}" d="${edgePath(a, b)}"/>
        <path class="cv-edge ${live ? "live" : ""} ${state.selEdge === i ? "sel" : ""}" d="${edgePath(a, b)}"/>`;
    }).join("") + (temp ? `<path class="cv-edge temp" d="${temp}"/>` : "");
  }
  function renderAll() {
    nodesEl.innerHTML = "";
    state.canvas.nodes.forEach(renderNode);
    renderEdges(); applyView(); renderPanel();
  }

  // ---------------------------------------------------------------- 節點操作
  function nextId() { return "N" + (Math.max(0, ...state.canvas.nodes.map((n) => +n.id.slice(1))) + 1); }
  function addNode(kind, x, y) {
    const id = nextId();
    const count = state.canvas.nodes.filter((n) => n.kind === kind).length + 1;
    const n = { id, kind, title: `${KIND[kind].name}節點 ${count}`, x, y, prompt: "", model: "",
      mode: (MODES[kind] || [[""]])[0][0], params: { ...DEFAULT_PARAMS[kind] }, output: null, status: "idle" };
    state.canvas.nodes.push(n); renderNode(n); return n;
  }
  function connect(from, to) {
    if (from === to || state.canvas.edges.some((e) => e.from === from && e.to === to)) return;
    state.canvas.edges.push({ from, to }); renderEdges();
  }
  function freeY(x, y) { // 避免疊在一起
    while (state.canvas.nodes.some((n) => Math.abs(n.x - x) < W && Math.abs(n.y - y) < H + 40)) y += H + 70;
    return y;
  }
  function addBeside(baseId, side, kind) {
    const b = node(baseId);
    const x = side === "out" ? b.x + W + GAP : b.x - W - GAP;
    const n = addNode(kind, x, freeY(x, b.y));
    side === "out" ? connect(b.id, n.id) : connect(n.id, b.id);
    select(n.id); save(); return n;
  }
  function removeNode(id) {
    state.canvas.nodes = state.canvas.nodes.filter((n) => n.id !== id);
    state.canvas.edges = state.canvas.edges.filter((e) => e.from !== id && e.to !== id);
    nodesEl.querySelector(`[data-id="${id}"]`)?.remove();
    if (state.sel === id) state.sel = null;
    renderEdges(); renderPanel(); save();
  }
  let panPending = false;
  function select(id) {
    state.sel = id; state.selEdge = null;
    nodesEl.querySelectorAll(".cv-node").forEach((el) => el.classList.toggle("sel", el.dataset.id === id));
    if (id && ccpFolded && cvSet.autoExpand) { ccpFolded = false; lastFoldedId = id; }
    if (id && !ccpFolded && cvSet.autoExpand) panPending = true;
    renderEdges(); renderPanel();
  }

  // ---------------------------------------------------------------- 彈出選單
  function openPop(anchor, html, onClick) {
    pop.innerHTML = html; pop.hidden = false;
    const r = anchor.getBoundingClientRect(), c = cv.getBoundingClientRect();
    const pw = pop.offsetWidth, ph = pop.offsetHeight;
    let left = r.left - c.left, top = r.bottom - c.top + 6;
    if (top + ph > c.height - 8) {
      // 往上開：貼著觸發按鈕上方（§4.6：Popover 不得浮到畫布中央）
      top = r.top - c.top - ph - 6;
    }
    left = Math.max(8, Math.min(left, c.width - pw - 8));
    pop.style.left = `${left}px`; pop.style.top = `${Math.max(8, top)}px`;
    pop.onclick = (e) => { const b = e.target.closest("[data-v]"); if (b && !b.disabled) onClick(b.dataset.v, b); };
  }
  const closePop = () => { pop.hidden = true; pop.onclick = null; };
  const kindMenu = (title) => `<div class="pop-title">${title}</div>` + Object.entries(KIND).map(([k, v]) =>
    `<button type="button" data-v="${k}">${svg(IC[k], 16)}<span>${v.name}節點</span></button>`).join("");

  // ---------------------------------------------------------------- 底部面板
  function modelsFor(kind) {
    const mk = KIND[kind].modelKind;
    return state.cfg.providers.flatMap((p) => p.models.filter((m) => m.kind === mk && m.status !== "license")
      .map((m) => ({ v: `${p.id}|${m.id}`, id: m.id, p, m })));
  }
  function currentModel(n) {
    if (n.model) return n.model;
    const r = state.cfg.routing[KIND[n.kind].step]; return `${r.provider}|${r.model}`;
  }
  function upstream(n) { return state.canvas.edges.filter((e) => e.to === n.id).map((e) => node(e.from)).filter(Boolean); }
  function paramSummary(n) {
    const p = n.params || {};
    if (n.kind === "video") return `${p.ratio || "16:9"} · ${p.resolution || "768P"} · ${p.duration || 5}s${p.audio === false ? " · 無聲" : ""}`;
    if (n.kind === "image") return p.ratio || "16:9";
    if (n.kind === "audio") return p.voice || VOICES[0];
    return "";
  }
  // ---------------------------------------------------------------- 影片合成面板
  const natNo = (t) => { const m = String(t || "").match(/分鏡\s*(\d+)/); return m ? +m[1] : 9999; };
  function composeClips(n) {
    const ups = upstream(n).filter((u) => u.kind === "video");
    const p = n.params || (n.params = { ...DEFAULT_PARAMS.compose });
    const saved = p.clips || [];
    const idx = (id) => { const i = saved.findIndex((c) => c.id === id); return i < 0 ? 1e4 : i; };
    ups.sort((a, b) => idx(a.id) - idx(b.id) || natNo(a.title) - natNo(b.title) || a.y - b.y || a.x - b.x);
    p.clips = ups.map((u) => { const c = saved.find((x) => x.id === u.id) || {}; return { id: u.id, on: c.on !== false, cut_in: +c.cut_in || 0, cut_out: +c.cut_out || 0, orig: c.orig || "keep", lines: Array.isArray(c.lines) ? c.lines : [] }; });
    return ups;
  }
  function linesEditor(c, i) {
    const opts = (sel) => state.roles.map((r) => `<option value="${esc(r.id)}" ${r.id === sel ? "selected" : ""}>${esc(r.name)}</option>`).join("");
    return `<div class="cmp-lines" data-i="${i}">
      ${c.lines.map((ln, j) => `<div class="cmp-line" data-li="${j}">
        <select data-f="role">${opts(ln.role)}</select>
        <input data-f="text" value="${esc(ln.text)}" placeholder="台詞或口白（中文約每秒 4 字）">
        <button type="button" class="cmp-mv" data-act="del" title="刪除">${svg(IC.x, 13)}</button></div>`).join("")}
      <button type="button" class="ghost small" data-act="add">＋ 新增一句</button>
    </div>`;
  }
  async function loadRoles(signal) {
    try {
      const roles = (await api(`/api/projects/${state.pid}/voices`, signal ? { signal } : {})).roles || [];
      if (!signal || !signal.aborted) state.roles = roles;
    } catch (err) {
      if (err.name !== "AbortError") state.roles = [];
    }
  }
  async function openVoices() {
    const ctx = context();
    if (!ctx.pid || !ctx.canvas) return;
    const [cat, cur] = await Promise.all([api("/api/voices"), api(`/api/projects/${ctx.pid}/voices`)]);
    if (!sameContext(ctx)) return;
    let roles = cur.roles.map((r) => ({ ...r }));
    const dlg = document.createElement("div"); dlg.className = "vx-mask";
    const vopts = (sel) => `<optgroup label="克隆音色">${cat.cloned.map((v) => `<option value="${esc(v.id)}" ${v.id === sel ? "selected" : ""}>${esc(v.id)}</option>`).join("") || '<option disabled>（尚無）</option>'}</optgroup>
      <optgroup label="MiniMax 內建">${cat.builtin.map((v) => `<option value="${esc(v.id)}" ${v.id === sel ? "selected" : ""}>${esc(v.name)}${v.desc ? `｜${esc(v.desc).slice(0, 24)}` : ""}</option>`).join("")}</optgroup>
      ${[...cat.builtin, ...cat.cloned].some((v) => v.id === sel) ? "" : `<option value="${esc(sel)}" selected>${esc(sel)}</option>`}`;
    const draw = () => {
      dlg.innerHTML = `<div class="vx">
        <div class="vx-head"><b>${svg(IC.audio, 16)} 角色聲音表</b><span class="muted">同一角色整部片固定一個聲音；「鎖定」後 AI 配音不會改它</span><button type="button" class="cmp-mv" data-x="close">${svg(IC.x, 16)}</button></div>
        <div class="vx-body">
          <div class="vx-row vx-th"><span>角色</span><span>描述</span><span>音色</span><span>語速</span><span>音調</span><span>情緒</span><span>鎖定</span><span></span></div>
          ${roles.map((r, i) => `<div class="vx-row" data-i="${i}">
            <input data-f="name" value="${esc(r.name)}" ${r.id === "narrator" ? 'title="旁白"' : ""}>
            <input data-f="desc" value="${esc(r.desc || "")}" placeholder="年齡、性別、個性">
            <select data-f="voice_id">${vopts(r.voice_id)}</select>
            <input data-f="speed" type="number" min="0.5" max="2" step="0.1" value="${r.speed}">
            <input data-f="pitch" type="number" min="-12" max="12" step="1" value="${r.pitch}">
            <select data-f="emotion">${Object.entries(EMO).map(([k, l]) => `<option value="${k}" ${r.emotion === k ? "selected" : ""}>${l}</option>`).join("")}</select>
            <input data-f="locked" type="checkbox" ${r.locked ? "checked" : ""}>
            <span class="vx-act"><button type="button" class="ghost small" data-x="play">試聽</button>${r.id === "narrator" ? "" : `<button type="button" class="cmp-mv" data-x="del">${svg(IC.x, 13)}</button>`}</span>
            ${r.reason ? `<small class="muted vx-why">AI：${esc(r.reason)}</small>` : ""}
          </div>`).join("")}
          <button type="button" class="ghost small" data-x="add">＋ 新增角色</button>
          <details class="vx-clone"><summary>上傳音檔做聲音克隆</summary>
            <div class="muted" style="font-size:11.5px;margin:6px 0">音檔 10 秒～5 分鐘、單人清楚說話（mp3/m4a/wav）。克隆後出現在「克隆音色」；MiniMax 於首次使用時計費。</div>
            <div class="vx-cl"><input type="file" id="vx-file" accept="audio/*"><input id="vx-id" placeholder="音色 ID，例 reachLeadMale01"><button type="button" class="small" data-x="clone">克隆</button></div>
          </details>
        </div>
        <div class="vx-foot"><span class="muted" id="vx-msg">${cat.source === "api" ? `音色 ${cat.builtin.length} 個（MiniMax 即時清單）` : "音色清單：備用清單（MiniMax 目錄未取得）"}</span>
          <button type="button" class="ghost small" data-x="close">取消</button><button type="button" class="small" data-x="save">儲存</button></div>
      </div>`;
    };
    const msg = (t) => { const el = dlg.querySelector("#vx-msg"); if (el) el.textContent = t; };
    dlg.addEventListener("change", (e) => {
      const row = e.target.closest(".vx-row[data-i]"); if (!row) return;
      const r = roles[+row.dataset.i], f = e.target.dataset.f;
      r[f] = f === "locked" ? e.target.checked : (f === "speed" || f === "pitch") ? +e.target.value : e.target.value;
    });
    dlg.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-x]"); if (!b) { if (e.target === dlg) dlg.remove(); return; }
      const row = b.closest(".vx-row[data-i]"), r = row && roles[+row.dataset.i];
      if (b.dataset.x === "close") dlg.remove();
      if (b.dataset.x === "add") { roles.push({ id: `role${Date.now().toString(36)}`, name: "新角色", desc: "", voice_id: "male-qn-qingse", speed: 1, pitch: 0, vol: 1, emotion: "", locked: false }); draw(); }
      if (b.dataset.x === "del") { roles.splice(+row.dataset.i, 1); draw(); }
      if (b.dataset.x === "play") {
        if (!sameContext(ctx)) return;
        b.disabled = true; b.textContent = "合成中…";
        try {
          const res = await api(`/api/projects/${ctx.pid}/voices/preview`, { method: "POST", body: JSON.stringify({ role: r }) });
          if (!sameContext(ctx)) return;
          new Audio(res.url).play();
        } catch (err) { if (sameContext(ctx)) msg(`✗ ${err.message}`); }
        b.disabled = false; b.textContent = "試聽";
      }
      if (b.dataset.x === "clone") {
        const f = dlg.querySelector("#vx-file").files[0], vid = dlg.querySelector("#vx-id").value.trim();
        if (!f || !vid) { msg("請選音檔並填音色 ID"); return; }
        try {
          const fd = new FormData(); fd.append("file", f); fd.append("voice_id", vid);
          b.disabled = true; msg("上傳並克隆中…（約 10–60 秒）");
          // 外掛登入牆：api() 統一攔 401 login_required（headers 覆寫保留 FormData 的自動 Content-Type）
          const res = await api("/api/voices/clone", { method: "POST", headers: { "X-Requested-With": "fetch" }, body: fd });
          cat.cloned.unshift({ id: res.voice_id, name: res.voice_id, desc: "剛克隆" }); draw(); msg(`✓ 已克隆 ${res.voice_id}，可在音色選單選用`);
        } catch (err) { msg(`✗ ${err.message}`); b.disabled = false; }
      }
      if (b.dataset.x === "save") {
        if (!sameContext(ctx)) { dlg.remove(); return; }
        try {
          const res = await api(`/api/projects/${ctx.pid}/voices`, { method: "PUT", body: JSON.stringify({ roles }) });
          if (!sameContext(ctx)) { dlg.remove(); return; }
          state.roles = res.roles; dlg.remove(); toast("角色聲音已儲存"); renderPanel();
        } catch (err) { if (sameContext(ctx)) msg(`✗ ${err.message}`); }
      }
    });
    draw(); document.body.appendChild(dlg);
  }
  function renderComposePanel(n) {
    const ups = composeClips(n), p = n.params;
    const ready = ups.filter((u) => u.output && u.output.type === "video");
    const o = n.output && n.output.type === "video" ? n.output : null;
    panel.classList.add("cvp-wide"); // 影片合成加寬至約 720px（不超出 viewport）
    panel.innerHTML = `
      <div class="cvp-top">
        <span class="muted">${svg(IC.compose, 14)} ${esc(n.title)}</span>
        <span class="muted" style="font-size:11.5px">${ups.length ? `${ready.length}／${ups.length} 段已生成` : "尚未連接影片節點"}</span>
        ${o ? `<a class="cvp-btn" style="margin-left:auto;text-decoration:none" href="${esc(o.url)}" download>${svg(IC.dl, 14)}<span>下載成片 · ${o.duration || ""}s</span></a>` : ""}
        <button type="button" class="icon-btn sm cvp-fold" id="cvp-fold" title="收合" aria-label="收合">${svg(IC.down, 14)}</button>
      </div>
      <div class="cmp-list">${ups.length ? ups.map((u, i) => {
        const c = p.clips[i], ok = u.output && u.output.type === "video";
        const more = state.openMore === u.id;
        return `<div class="cmp-row ${c.on && ok ? "" : "off"}" data-i="${i}" tabindex="0" aria-label="片段 ${i + 1}：${esc(u.title)}">
          <div class="cmp-li">
            <button type="button" class="cmp-handle" title="拖曳排序（鍵盤：Alt＋↑／↓）" aria-label="拖曳排序">${svg(IC.grip || IC.layers, 14)}</button>
            <span class="cmp-no">${i + 1}</span>
            <span class="cmp-th">${ok ? `<video src="${esc(u.output.url)}#t=0.5" muted preload="metadata"></video>` : svg(IC.video, 14)}</span>
            <span class="cmp-t" title="${esc(u.title)}${ok ? "" : "（尚未生成，會略過）"}">${esc(u.title)}</span>
            <span class="cmp-dur">${ok ? `<span data-dur="${i}">—</span>` : '<span title="尚未生成（會略過）">略過</span>'}</span>
            <select class="cmp-orig" data-k="orig" title="聲音來源（影片原聲）">${ORIG.map(([v, l]) => `<option value="${v}" ${c.orig === v ? "selected" : ""}>${l}</option>`).join("")}</select>
            <label class="cmp-on" title="是否納入成片"><input type="checkbox" ${c.on ? "checked" : ""} data-k="on" aria-label="納入成片"></label>
            <button type="button" class="cmp-more-btn ${more ? "on" : ""}" data-more="${esc(u.id)}" title="更多設定（頭／尾／台詞）" aria-label="更多設定">${more ? svg(IC.x, 13) : svg(IC.chev, 13)}</button>
          </div>
          ${more ? `<div class="cmp-more">
            <label class="cmp-trim" title="剪掉開頭秒數">頭 <input type="number" min="0" step="0.1" value="${c.cut_in}" data-k="cut_in" aria-label="剪掉開頭秒數"></label>
            <label class="cmp-trim" title="剪掉結尾秒數">尾 <input type="number" min="0" step="0.1" value="${c.cut_out}" data-k="cut_out" aria-label="剪掉結尾秒數"></label>
            <button type="button" class="cmp-lbtn ${state.openLines.has(u.id) ? "on" : ""}" data-lines="${esc(u.id)}" title="台詞／口白">${svg(IC.audio, 13)}${c.lines.length || ""} 台詞</button>
          </div>
          ${state.openLines.has(u.id) ? linesEditor(c, i) : ""}` : ""}
        </div>`; }).join("") : '<div class="muted" style="padding:14px 4px;font-size:12.5px">從影片節點右側的 + 拖一條線到這張卡片；也可以按上方工具列的「合成分鏡」自動連好全部分鏡。</div>'}</div>
      <div class="cvp-bar">
        <button type="button" class="cvp-btn" id="cmp-trans">${svg(IC.layers, 14)}<span>${esc((TRANS.find((t) => t[0] === p.transition) || TRANS[0])[1])}${p.transition !== "cut" ? ` · ${p.tdur}s` : ""}</span>${svg(IC.chev, 12)}</button>
        <button type="button" class="cvp-btn" id="cmp-voices" title="每個角色固定一個聲音（內建或克隆）">${svg(IC.audio, 14)}<span>角色聲音 · ${state.roles.length}</span></button>
        <button type="button" class="cvp-btn" id="cmp-ai" title="AI 依劇本與場景：配音色、寫台詞／口白">${svg(IC.spark, 14)}<span>AI 配音</span></button>
        <span class="muted" style="font-size:11.5px" id="cmp-total"></span>
        <span style="flex:1"></span>
        <button type="button" class="cvp-go" id="cvp-run" ${n.status === "running" || !ready.length ? "disabled" : ""}>${svg(IC.compose, 13)} ${n.status === "running" ? "合成中…" : "合成"}</button>
      </div>`;
    // 讀片長
    const durs = {};
    const total = () => {
      let t = 0, k = 0;
      ups.forEach((u, i) => { const c = p.clips[i]; if (c.on && durs[i] != null) { t += Math.max(0.5, durs[i] - c.cut_in - c.cut_out); k++; } });
      if (p.transition !== "cut" && k > 1) t -= (k - 1) * p.tdur;
      $("#cmp-total").textContent = k ? `預估 ${t.toFixed(1)} 秒` : "";
    };
    panel.querySelectorAll(".cmp-th video").forEach((v) => {
      const i = +v.closest(".cmp-row").dataset.i;
      v.addEventListener("loadedmetadata", () => { durs[i] = v.duration; const el = panel.querySelector(`[data-dur="${i}"]`); if (el) el.textContent = `${v.duration.toFixed(1)}s`; total(); });
    });
    panel.querySelectorAll(".cmp-row select.cmp-orig").forEach((sel) => sel.addEventListener("change", () => {
      p.clips[+sel.closest(".cmp-row").dataset.i].orig = sel.value; save();
    }));
    panel.querySelectorAll("[data-lines]").forEach((b) => b.addEventListener("click", () => {
      const id = b.dataset.lines; state.openLines.has(id) ? state.openLines.delete(id) : state.openLines.add(id); renderPanel();
    }));
    panel.querySelectorAll("[data-more]").forEach((b) => b.addEventListener("click", () => {
      state.openMore = state.openMore === b.dataset.more ? null : b.dataset.more; renderPanel();
    }));
    // R8 拖曳排序（放置指示線）＋鍵盤替代（Alt＋↑／↓）；只動 p.clips 順序，欄位不動
    const moveClip = (i, j, refocus) => {
      if (i === j || i < 0 || j < 0 || i >= p.clips.length || j >= p.clips.length) return;
      const [c] = p.clips.splice(i, 1); p.clips.splice(j, 0, c);
      save(); renderPanel();
      if (refocus) panel.querySelector(`.cmp-row[data-i="${j}"]`)?.focus();
    };
    panel.querySelectorAll(".cmp-handle").forEach((h) => {
      h.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        const rows = [...panel.querySelectorAll(".cmp-row")];
        const from = +h.closest(".cmp-row").dataset.i;
        const row = h.closest(".cmp-row"); row.classList.add("dragging");
        const listEl = panel.querySelector(".cmp-list");
        const targetIdx = (y) => { const k = rows.filter((r) => r.getBoundingClientRect().top + r.offsetHeight / 2 < y).length; return Math.max(0, Math.min(rows.length, k)); };
        const move = (ev) => {
          const lr = listEl.getBoundingClientRect(); // 邊緣自動捲動：讓指示線與放置位置可達清單下方／上方
          if (ev.clientY < lr.top + 24) listEl.scrollTop -= 7;
          else if (ev.clientY > lr.bottom - 24) listEl.scrollTop += 7;
          const k = targetIdx(ev.clientY);
          rows.forEach((r) => r.classList.remove("cmp-drop-above", "cmp-drop-below"));
          if (k !== from && k !== from + 1 && rows[k]) rows[k].classList.add("cmp-drop-above");
          else if (k === from + 1 && rows[k]) rows[k].classList.add("cmp-drop-below");
          else if (k !== from && rows[k - 1]) rows[k - 1].classList.add("cmp-drop-below");
        };
        const up = (ev) => {
          removeEventListener("pointermove", move); removeEventListener("pointerup", up);
          rows.forEach((r) => r.classList.remove("cmp-drop-above", "cmp-drop-below", "dragging"));
          const k = targetIdx(ev.clientY), to = k > from ? k - 1 : k;
          if (to !== from && to !== from + 0) moveClip(from, to === from + 1 ? from : to);
        };
        addEventListener("pointermove", move); addEventListener("pointerup", up);
      });
    });
    panel.querySelectorAll(".cmp-row").forEach((r) => r.addEventListener("keydown", (e) => {
      if (!e.altKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
      e.preventDefault();
      const i = +r.dataset.i, j = e.key === "ArrowUp" ? i - 1 : i + 1;
      moveClip(i, j, true);
    }));
    panel.querySelectorAll(".cmp-lines").forEach((box) => {
      const c = p.clips[+box.dataset.i];
      box.addEventListener("change", (e) => {
        const row = e.target.closest("[data-li]"); if (!row) return;
        const ln = c.lines[+row.dataset.li]; ln[e.target.dataset.f] = e.target.value; save();
      });
      box.addEventListener("click", (e) => {
        const b = e.target.closest("button"); if (!b) return;
        if (b.dataset.act === "add") c.lines.push({ role: (state.roles[1] || state.roles[0] || { id: "narrator" }).id, text: "" });
        if (b.dataset.act === "del") c.lines.splice(+b.closest("[data-li]").dataset.li, 1);
        save(); renderPanel();
      });
    });
    $("#cmp-voices").addEventListener("click", () => openVoices());
    $("#cmp-ai").addEventListener("click", async (e) => {
      const b = e.currentTarget; b.disabled = true; b.querySelector("span").textContent = "AI 分析劇本中…";
      const ctx = context();
      try {
        await save(true);
        if (!sameContext(ctx)) return;
        const r = await api(`/api/projects/${ctx.pid}/canvas/${n.id}/audio-plan`, { method: "POST", body: "{}" });
        if (!sameContext(ctx)) return;
        state.roles = r.roles; n.params.clips = r.node.params.clips;
        n.params.clips.forEach((c) => { if (c.lines && c.lines.length) { state.openLines.add(c.id); state.openMore = state.openMore || c.id; } });
        toast(`已配置 ${r.roles.length} 個角色聲音、${n.params.clips.reduce((k, c) => k + (c.lines || []).length, 0)} 句台詞`);
        renderPanel();
      } catch (err) {
        if (!sameContext(ctx)) return;
        toast(err.message, true); b.disabled = false; b.querySelector("span").textContent = "AI 配音";
      }
    });
    panel.querySelectorAll(".cmp-row input").forEach((inp) => inp.addEventListener("change", () => {
      const c = p.clips[+inp.closest(".cmp-row").dataset.i];
      if (inp.dataset.k === "on") c.on = inp.checked; else c[inp.dataset.k] = Math.max(0, +inp.value || 0);
      inp.closest(".cmp-row").classList.toggle("off", !c.on); total(); save();
    }));
    $("#cvp-run").addEventListener("click", () => runNode(n.id).catch(() => {}));
    $("#cmp-trans").addEventListener("click", (e) => {
      e.stopPropagation();
      const html = '<div class="pop-title">鏡頭轉場</div>' + TRANS.map(([v, l]) => `<button type="button" data-v="${v}" class="${p.transition === v ? "on" : ""}">${svg(IC.layers, 15)}<span>${l}</span></button>`).join("")
        + '<div class="pop-title">轉場長度</div>' + [0.3, 0.5, 0.8, 1.2].map((d) => `<button type="button" data-v="d${d}" class="${p.tdur === d ? "on" : ""}"><span>${d} 秒</span></button>`).join("");
      openPop(e.currentTarget, html, (v) => { if (v[0] === "d") p.tdur = +v.slice(1); else p.transition = v; closePop(); save(); renderPanel(); });
    });
    $("#cvp-fold").addEventListener("click", () => foldComposer(n.id));
    requestAnimationFrame(layoutDock);
  }
  // ---- 畫布設定（CANVAS-SHELL-01 R2 §7.2；P0 存 localStorage；跨裝置同步＝NEEDS_APPROVAL）
  const CV_SET_KEY = "reach.canvas.settings";
  const CV_SET_DEFAULTS = { composerStart: "expand", autoExpand: false, showSize: false, showEdges: true, minimap: false };
  const loadCvSet = () => { try { return { ...CV_SET_DEFAULTS, ...JSON.parse(localStorage.getItem(CV_SET_KEY) || "{}") }; } catch { return { ...CV_SET_DEFAULTS }; } };
  let cvSet = loadCvSet();
  const saveCvSet = () => { try { localStorage.setItem(CV_SET_KEY, JSON.stringify(cvSet)); } catch {} };

  // ---- Creative Composer（CANVAS-COMPOSER-01 ④；F4：依節點類型配置 L1 Tab／L4 工具列）
  let CCP = null;
  let lastFoldedId = null, foldTimer = null;
  // §4.3 補充：Composer 展開時若選中節點被面板遮住，動畫平移視角讓節點完整露出（不改縮放）；收合不移回
  let panAnim = 0;
  function ensureNodeVisible(n) {
    if (!n || panel.hidden || ccpFolded || state.sel !== n.id) return;
    const el = nodesEl.querySelector(`[data-id="${n.id}"]`); if (!el) return;
    // 視覺 rect：呼叫時機在進場動畫後，量測即所得
    const pr = panel.getBoundingClientRect(), nr = el.getBoundingClientRect(), r = cv.getBoundingClientRect(), m = 14;
    if (!(nr.left < pr.right + m && nr.right > pr.left - m && nr.top < pr.bottom + m && nr.bottom > pr.top - m)) return;
    const dxRight = (pr.right + m) - nr.left;       // 整顆移到面板右側（dx > 0）
    const dyUp = (pr.top - m) - nr.bottom;          // 整顆移到面板上方（dy < 0）
    let dx = 0, dy = 0;
    const dxOk = nr.right + dxRight <= r.width - 8; // 右移後仍在視窗內才優先
    if (dxOk && Math.abs(dxRight) <= Math.abs(dyUp)) dx = dxRight;
    else if (dyUp < 0) dy = dyUp;
    else dx = dxRight;
    if (!dx && !dy) return;
    const cur = vp(), from = { x: cur.x, y: cur.y }, to = { x: cur.x + dx, y: cur.y + dy };
    const finish = () => { vp().x = to.x; vp().y = to.y; applyView(); drawMini(); save(); };
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { finish(); return; }
    cancelAnimationFrame(panAnim);
    const t0 = performance.now(), dur = 340, ease = (t) => 1 - Math.pow(1 - t, 3);
    const step = (now) => {
      const t = Math.min(1, (now - t0) / dur), e = ease(t);
      vp().x = from.x + (to.x - from.x) * e; vp().y = from.y + (to.y - from.y) * e;
      applyView(); drawMini();
      if (t < 1) panAnim = requestAnimationFrame(step); else finish();
    };
    panAnim = requestAnimationFrame(step);
  }
  // 寬面板（影片合成）不壓底部 Dock：dock 右移保留 ≥16px；空間不足先縮面板寬（右側仍須讓出視圖膠囊）
  function layoutDock() {
    const dock = $("#cv-dock"); if (!dock) return;
    const wide = !panel.hidden && panel.classList.contains("cvp-wide");
    if (!wide) { dock.style.left = ""; dock.style.transform = ""; panel.style.width = ""; return; }
    const vw = innerWidth, dw = dock.offsetWidth;
    const pillW = document.querySelector(".cv-zoom-pill")?.offsetWidth || 220;
    const maxPanelRight = vw - 16 - pillW - 16 - dw - 16; // 膠囊＋間距＋dock＋16px 面板間距
    const want = Math.min(520, vw - 48);
    panel.style.width = maxPanelRight - 16 < want ? Math.max(480, maxPanelRight - 16) + "px" : "";
    requestAnimationFrame(() => {
      const pr = panel.getBoundingClientRect();
      dock.style.left = pr.right + 16 + "px";
      dock.style.transform = "none";
    });
  }
  // 送出固定同行最右：量測 L4 溢出，依序收納次要項——資源預估→More、參數文字→圖示、風格/鏡頭文字→圖示
  let l4Observer = null;
  function fitL4() {
    if (!CCP || ccpFolded || panel.hidden) return;
    const l4 = $("#cvp-ccomp .ccp-l4"); if (!l4) return;
    if (!l4.isConnected) return;
    const over = () => l4.scrollWidth > l4.clientWidth + 1;
    const apply = (lv) => {
      panel.classList.toggle("l4-tight", lv >= 1);
      l4.classList.toggle("l4-slim", lv >= 2);
      l4.classList.toggle("l4-icons", lv >= 3);
      const more = l4.querySelector('[data-l4="more"]');
      if (more) more.hidden = lv < 1;
    };
    let level = 0; apply(level);
    while (level < 3 && over()) apply(++level);
  }
  function watchL4() {
    l4Observer?.disconnect(); l4Observer = null;
    const l4 = $("#cvp-ccomp .ccp-l4"); if (!l4) return;
    l4Observer = new MutationObserver(() => fitL4());
    l4Observer.observe(l4, { childList: true, subtree: false });
  }
  function foldComposer(id) {
    ccpFolded = true; lastFoldedId = id;
    panel.classList.add("cvp-exit");                    // 縮回膠囊（260ms；中途點膠囊可反向）
    clearTimeout(foldTimer);
    foldTimer = setTimeout(() => { panel.classList.remove("cvp-exit"); renderPanel(); }, 240);
  }
  function unfoldComposer(id) {
    clearTimeout(foldTimer); panel.classList.remove("cvp-exit");
    ccpFolded = false; lastFoldedId = id; panPending = true; renderPanel(); // cvp-enter 由 renderPanel 掛上
  }
  function composerTabs(n) {
    const modes = MODES[n.kind];
    if (n.kind === "image") return modes.map(([v, l]) => ({ id: v, label: l }));
    if (n.kind === "video") return modes.map(([v, l, off]) => ({ id: v, label: l, disabled: !!off }));
    return [{ id: "prompt", label: n.kind === "audio" ? "配音" : "提示詞" }];
  }
  // CANVAS-SHELL-01 R2 §6/§7A：左下停靠；未選節點＝收合 pill（專案級 Agent 尚無畫布 API＝GAP）
  let ccpFolded = cvSet.composerStart === "collapse";
  function renderFoldedPill(n) {
    panel.hidden = false;
    panel.classList.remove("cvp-idle", "cvp-wide"); layoutDock();
    panel.classList.add("cvp-folded"); panel.classList.remove("cvp-enter");
    panel.innerHTML = `<button type="button" class="cvp-pill cvp-pill-node" id="cvp-pill" title="展開 ${esc(n.title)}" aria-label="展開 ${esc(n.title)}">${svg(IC[n.kind], 14)}<span>${esc(n.title)}</span></button>`;
    $("#cv-panel .cvp-pill").addEventListener("click", () => unfoldComposer(n.id));
  }
  function renderPanel() {
    const n = state.sel && node(state.sel);
    if (CCP) { CCP.destroy(); CCP = null; }
    if (!state.cfg) { panel.hidden = true; return; }
    if (!n) {
      // 設計變更（2026-12-09 裁示）：未選節點時左下閒置膠囊「隱藏」（不再顯示「選取節點以編輯」）；
      // 只在選取節點後出現收合膠囊／展開面板。brief §4.2 已同步。
      panel.hidden = true; panel.classList.remove("cvp-idle", "cvp-folded", "cvp-enter");
      layoutDock();
      return;
    }
    panel.hidden = false;
    panel.classList.remove("cvp-idle", "cvp-wide"); layoutDock();
    panel.classList.toggle("cvp-folded", ccpFolded);
    const pillBtn = ccpFolded
      ? `<button type="button" class="cvp-pill cvp-pill-node" id="cvp-pill" title="展開 ${esc(n.title)}" aria-label="展開 ${esc(n.title)}">${svg(IC[n.kind], 14)}<span>${esc(n.title)}</span></button>`
      : "";
    const foldBtn = ccpFolded ? "" : `<button type="button" class="icon-btn sm cvp-fold" id="cvp-fold" title="收合" aria-label="收合">${svg(IC.down, 14)}</button>`;
    if (n.kind === "compose") { if (ccpFolded) { renderFoldedPill(n); return; } renderComposePanel(n); return; }
    const mv = currentModel(n);
    const mk = KIND[n.kind].modelKind;
    const ups = upstream(n);
    const [mvp, mvm] = String(mv).split("|");
    const byKind = mvp && mvm ? { [mk]: { providerId: mvp, modelId: mvm } } : {};
    const tabs = composerTabs(n).concat([{ id: "agent", label: "Agent 對話", disabled: true, note: "專案級 Agent：畫布尚未提供 Agent API（GAP）" }]);
    panel.innerHTML = `
      <div class="cvp-top">
        ${pillBtn || `<span class="muted">${svg(IC[n.kind], 14)} ${esc(n.title)}</span>
        ${ups.length ? `<span class="cvp-ups">上游：${ups.map((u) => `<span class="chip">${esc(u.title)}${u.output ? " ✓" : ""}</span>`).join(" ")}</span>` : '<span class="muted" style="font-size:11.5px">未連接上游</span>'}`}
        ${foldBtn}
      </div>
      ${ccpFolded ? "" : '<div class="cvp-ccomp" id="cvp-ccomp"></div>'}`;
    $("#cvp-fold")?.addEventListener("click", () => foldComposer(n.id));
    $("#cvp-pill")?.addEventListener("click", () => unfoldComposer(n.id));
    // §4.3：從膠囊位置滑出（transform+opacity；內容晚 60ms 淡入）——
    // 插入首影格必須停在 scale(.62)（transition 先關、reflow 後放行），移除 class 才會滑出
    if (!ccpFolded && lastFoldedId === n.id) {
      panel.style.transition = "none";
      panel.classList.add("cvp-enter");
      void panel.offsetWidth;
      panel.style.transition = "";
      requestAnimationFrame(() => requestAnimationFrame(() => panel.classList.remove("cvp-enter")));
    }
    lastFoldedId = null;
    const ccompRoot = $("#cvp-ccomp");
    CCP = window.ReachComposer && ccompRoot ? window.ReachComposer.mount(ccompRoot, {
      cfg: state.cfg,
      tabs,
      mode: n.mode && tabs.some((t) => t.id === n.mode) ? n.mode : undefined,
      kinds: Object.fromEntries(tabs.map((t) => [t.id, mk])),
      modelKinds: [mk],
      l2: { manage: false },
      // §4.5：文字＝模型/Skill/送出；配音＝模型/音色/參數/生成（皆不顯示風格、鏡頭）
      l4: n.kind === "text" ? { style: false, camera: false, skill: true }
        : n.kind === "audio" ? { style: false, camera: false } : {},
      placeholder: {
        prompt: n.kind === "text" ? "描述要產生的劇本、分鏡或提示詞…" : "輸入要配音的文字；上游文字節點的內容會自動帶入",
        t2i: "描述你想要生成的畫面…", i2i: "描述你想要生成的畫面…",
        t2v: "描述你想要生成的影片…", i2v: "描述你想要生成的影片…",
      },
      // F4：參數依節點類型——文字節點無參數；其餘沿用畫布自身參數選單（時長／聲音等，比例已依 capabilities）
      params: n.kind === "text" ? false : undefined,
      tightL4: true,
      onMore: (anchor) => {
        const est = $("#cvp-ccomp .ccp-est")?.textContent || "";
        openPop(anchor, `<div class="pop-title">更多</div><div class="cv-help-body"><p>${esc(est)}</p></div>`);
      },
      paramsLabel: n.kind === "text" ? null : () => paramSummary(n),
      onParams: (anchor) => { openParams(anchor, n); },
      onInput: (v) => { n.prompt = v; save(); },
      onModeChange: (m) => { n.mode = m; save(); },
      onModelChange: (m, byk) => {
        const sel = byk && byk[mk];
        if (sel && sel.providerId) { n.model = sel.providerId + "|" + sel.modelId; save(); }
      },
      validate: (m, s) => n.status !== "running" && !!((s.text || "").trim()),
      onSubmit: () => runNode(n.id).catch(() => {}),
    }) : null;
    watchL4();
    if (CCP) {
      requestAnimationFrame(fitL4);
      if (panPending) {
        panPending = false;
        // 等面板長高穩定後平移；之後複檢（面板高度遲變／字體載入也能收斂）
        let lastH = -1, runs = 0;
        const waitStable = () => {
          if (ccpFolded || panel.hidden) return;
          const h = panel.offsetHeight;
          if (h === lastH || ++runs > 24) {
            const retry = (k) => { ensureNodeVisible(n); if (k > 0) setTimeout(() => { if (!ccpFolded && !panel.hidden) retry(k - 1); }, 420); };
            retry(3);
          } else { lastH = h; setTimeout(waitStable, 90); }
        };
        setTimeout(waitStable, 120);
      }
      CCP.setText(n.prompt || "");
      CCP.setModels(byKind);
      // F2-04：素材列＝上游節點縮圖（文字上游保留「內容自動帶入」語意）
      CCP.setAssets(ups.map((u) => {
        const out = u.output || {};
        if (u.kind === "video" && out.url) return { video: out.url, label: u.title };
        if (u.kind === "image" && out.url) return { img: out.url, label: u.title };
        if (u.kind === "text" && out.text) return { text: out.text.slice(0, 60), label: u.title };
        return { label: u.title };
      }));
    }
  }
  function openParams(anchor, n) {
    const p = n.params || (n.params = {});
    let html = "";
    if (n.kind === "video" || n.kind === "image") {
      // M4-1：比例清單由 /api/config 提供（原寫死）；模型 capabilities.sizes 不支援的比例停用
      const ratios = (state.cfg && state.cfg.ratios) || RATIOS;
      const sizes = state.cfg && state.cfg.ratio_sizes;
      const cv = String(currentModel(n)).split("|");
      const pm = (state.cfg.providers.find((x) => x.id === cv[0]) || {}).models;
      const mm = (pm || []).find((x) => x.id === cv[1]);
      const capSizes = mm && mm.capabilities && Array.isArray(mm.capabilities.sizes) ? mm.capabilities.sizes : null;
      html += `<div class="pop-title">比例</div><div class="ratio-grid">${ratios.map((r) => {
        const [a, b] = r.split(":").map(Number), w = a >= b ? 18 : Math.round(18 * a / b), h = a >= b ? Math.round(18 * b / a) : 18;
        const off = capSizes && sizes && sizes[r] && !capSizes.includes(sizes[r]);
        return `<button type="button" data-v="ratio:${r}" ${off ? `disabled title="此模型不支援該比例"` : ""} class="${(p.ratio || "16:9") === r ? "on" : ""}"><i style="width:${w}px;height:${h}px"></i>${r}</button>`;
      }).join("")}</div>`;
    }
    if (n.kind === "video") {
      html += `<div class="pop-title">時長 <span class="muted" id="dur-v">${p.duration || 5}s</span></div>
        <input type="range" min="2" max="30" step="1" value="${p.duration || 5}" id="dur-r" class="range">
        <div class="pop-title">解析度</div><div class="seg">${["768P", "1080P", "2K", "4K"].map((r) => `<button type="button" data-v="res:${r}" class="${(p.resolution || "768P") === r ? "on" : ""}">${r}</button>`).join("")}</div>
        <div class="pop-title">影片聲音 <span class="muted" style="font-size:11px">關閉＝只出畫面，聲音統一由合成配音</span></div><div class="seg">${[["on", "模型生成聲音"], ["off", "不生成聲音"]].map(([v, l]) => `<button type="button" data-v="aud:${v}" class="${(p.audio === false ? "off" : "on") === v ? "on" : ""}">${l}</button>`).join("")}</div>`;
    }
    if (n.kind === "audio") {
      html += `<div class="pop-title">聲音</div>` + VOICES.map((v) => `<button type="button" data-v="voice:${v}" class="${(p.voice || VOICES[0]) === v ? "on" : ""}">${v}</button>`).join("");
    }
    openPop(anchor, `<div class="pop-params">${html}</div>`, (v) => {
      const [k, val] = v.split(/:(.+)/);
      if (k === "ratio") p.ratio = val; if (k === "res") p.resolution = val; if (k === "voice") p.voice = val; if (k === "aud") p.audio = val === "on";
      save(); openParams(anchor, n); renderPanelBarOnly(n);
    });
    $("#dur-r")?.addEventListener("input", (e) => { p.duration = +e.target.value; $("#dur-v").textContent = `${p.duration}s`; renderPanelBarOnly(n); save(); });
  }
  function renderPanelBarOnly(n) { const s = $("#cvp-params span"); if (s) s.textContent = paramSummary(n); }

  // ---------------------------------------------------------------- 小地圖（G3）
  const mini = $("#cv-mini"), miniSvg = $("#cv-mini-svg");
  function applyMiniVis() { mini.hidden = !cvSet.minimap; }
  function drawMini() {
    if (mini.hidden || !state.canvas) return;
    const ns = state.canvas.nodes; if (!ns.length) { miniSvg.innerHTML = '<text x="100" y="62" text-anchor="middle" font-size="10" fill="currentColor" opacity=".5">無節點</text>'; return; }
    const pad = 60, bx0 = Math.min(...ns.map((n) => n.x)) - pad, by0 = Math.min(...ns.map((n) => n.y)) - pad;
    const bx1 = Math.max(...ns.map((n) => n.x + W)) + pad, by1 = Math.max(...ns.map((n) => n.y + H)) + pad;
    const s = Math.min(200 / (bx1 - bx0), 120 / (by1 - by0));
    const px = (x) => (x - bx0) * s, py = (y) => (y - by0) * s;
    let html = ns.map((n) => `<rect x="${px(n.x)}" y="${py(n.y)}" width="${Math.max(4, W * s)}" height="${Math.max(3, H * s)}" rx="2"
      class="cv-mini-node ${n.id === state.sel ? "on" : ""}" data-id="${n.id}"/>`).join("");
    const r = cv.getBoundingClientRect(), v = vp();
    // 視窗範圍框（世界座標 → mini）
    const wx0 = -v.x / v.k, wy0 = -v.y / v.k, wx1 = (r.width - v.x) / v.k, wy1 = (r.height - v.y) / v.k;
    html += `<rect class="cv-mini-win" x="${px(wx0)}" y="${py(wy0)}" width="${Math.max(6, (wx1 - wx0) * s)}" height="${Math.max(6, (wy1 - wy0) * s)}" rx="3"/>`;
    miniSvg.innerHTML = html;
  }
  const miniPan = (ev) => {
    const r = mini.getBoundingClientRect(), v = vp(), cr = cv.getBoundingClientRect();
    const ns = state.canvas.nodes; if (!ns.length) return;
    const pad = 60, bx0 = Math.min(...ns.map((n) => n.x)) - pad, by0 = Math.min(...ns.map((n) => n.y)) - pad;
    const bx1 = Math.max(...ns.map((n) => n.x + W)) + pad, by1 = Math.max(...ns.map((n) => n.y + H)) + pad;
    const s = Math.min(200 / (bx1 - bx0), 120 / (by1 - by0));
    const wx = bx0 + (ev.clientX - r.left) / s, wy = by0 + (ev.clientY - r.top) / s;
    v.x = cr.width / 2 - wx * v.k; v.y = cr.height / 2 - wy * v.k;
    applyView();
  };
  mini.addEventListener("pointerdown", (e) => { e.stopPropagation(); mini.setPointerCapture(e.pointerId); miniPan(e);
    const mv = (m) => miniPan(m), up = () => { mini.removeEventListener("pointermove", mv); mini.removeEventListener("pointerup", up); };
    mini.addEventListener("pointermove", mv); mini.addEventListener("pointerup", up); });

  // ---------------------------------------------------------------- 畫布設定對話框（G2）
  const CV_SHORTCUTS = [["Delete／Backspace", "刪除選取節點"], ["Esc", "關閉選單／提示"], ["拖曳空白處", "平移畫布"], ["觸控板捏合／⌘+滾輪", "縮放"], ["從節點右側 + 拖曳", "連到另一張卡片"]];
  function openCanvasSettings() {
    const dlg = document.createElement("div"); dlg.className = "vx-mask";
    const cat = (id, t) => `<button type="button" class="cvx-cat ${id === "general" ? "on" : ""}" data-cat="${id}">${t}</button>`;
    dlg.innerHTML = `<div class="cvx-dlg" role="dialog" aria-label="畫布設定">
      <div class="cvx-side">
        ${cat("general", "一般")}${cat("view", "檢視")}${cat("keys", "快捷鍵")}
      </div>
      <div class="cvx-body">
        <div class="cvx-pane" data-pane="general">
          <label class="cvx-row"><span>主題</span>
            <select id="cvx-theme"><option value="dark">深色</option><option value="light">淺色</option></select></label>
          <label class="cvx-row"><span>語言</span>
            <select id="cvx-lang"><option value="zh-Hant">繁體中文</option><option value="zh-Hans">简体中文</option><option value="en">English</option></select></label>
          <label class="cvx-row"><span>輸入框預設</span>
            <select id="cvx-start"><option value="expand">展開</option><option value="collapse">收合</option></select></label>
          <label class="cvx-row"><span>選取節點時自動展開輸入框</span><input type="checkbox" id="cvx-auto"></label>
          <label class="cvx-row"><span>顯示節點尺寸資訊</span><input type="checkbox" id="cvx-size"></label>
        </div>
        <div class="cvx-pane" data-pane="view" hidden>
          <label class="cvx-row"><span>連線顯示</span><input type="checkbox" id="cvx-edges"></label>
          <label class="cvx-row"><span>小地圖</span><input type="checkbox" id="cvx-mini"></label>
        </div>
        <div class="cvx-pane" data-pane="keys" hidden>
          <div class="cvx-keys">${CV_SHORTCUTS.map(([k, d]) => `<div class="cvx-krow"><kbd>${k}</kbd><span>${d}</span></div>`).join("")}</div>
        </div>
      </div>
      <div class="cvx-foot">
        <button type="button" class="ghost small" id="cvx-reset">全部重設</button>
        <span style="flex:1"></span>
        <button type="button" class="ghost small" id="cvx-cancel">取消</button>
        <button type="button" class="primary small" id="cvx-save">儲存</button>
      </div></div>`;
    document.body.appendChild(dlg);
    const $d = (s) => dlg.querySelector(s);
    // 現值
    $d("#cvx-theme").value = document.documentElement.dataset.theme || "dark";
    $d("#cvx-lang").value = localStorage.getItem("reach.lang") || "zh-Hant";
    $d("#cvx-start").value = cvSet.composerStart;
    $d("#cvx-auto").checked = cvSet.autoExpand;
    $d("#cvx-size").checked = cvSet.showSize;
    $d("#cvx-edges").checked = cvSet.showEdges;
    $d("#cvx-mini").checked = cvSet.minimap;
    // 分類切換（空分類不建立）
    dlg.querySelectorAll(".cvx-cat").forEach((b) => b.addEventListener("click", () => {
      dlg.querySelectorAll(".cvx-cat").forEach((x) => x.classList.toggle("on", x === b));
      dlg.querySelectorAll(".cvx-pane").forEach((pn) => (pn.hidden = pn.dataset.pane !== b.dataset.cat));
    }));
    $d("#cvx-cancel").addEventListener("click", () => dlg.remove());
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.remove(); });
    $d("#cvx-reset").addEventListener("click", () => {
      $d("#cvx-theme").value = "dark"; $d("#cvx-lang").value = "zh-Hant"; $d("#cvx-start").value = "expand";
      $d("#cvx-auto").checked = false; $d("#cvx-size").checked = false; $d("#cvx-edges").checked = true; $d("#cvx-mini").checked = false;
    });
    $d("#cvx-save").addEventListener("click", () => {
      // 主題／語言沿用全站設定（同 shell.js 機制）
      document.documentElement.dataset.theme = $d("#cvx-theme").value;
      try { localStorage.setItem("reach.theme", $d("#cvx-theme").value); } catch {}
      const lb = document.querySelector(`#lang-menu [data-lang="${$d("#cvx-lang").value}"]`); lb?.click();
      cvSet = { composerStart: $d("#cvx-start").value, autoExpand: $d("#cvx-auto").checked, showSize: $d("#cvx-size").checked, showEdges: $d("#cvx-edges").checked, minimap: $d("#cvx-mini").checked };
      saveCvSet(); applyEdgeVis(); applyMiniVis(); drawMini();
      state.canvas?.nodes.forEach(renderNode);
      ccpFolded = cvSet.composerStart === "collapse"; renderPanel();
      dlg.remove(); toast("畫布設定已儲存");
    });
  }

  // ---------------------------------------------------------------- 執行
  async function runNode(id) {
    const n = node(id);
    const ctx = context();
    if (!n || !ctx.pid || !ctx.canvas) return;
    if (n.kind === "video" && n.mode === "i2v") {
      const hasImg = ctx.canvas.edges.some((e) => e.to === id && (node(e.from) || {}).kind === "image" && ((node(e.from) || {}).output || {}).type === "image");
      const hasText = ctx.canvas.edges.some((e) => e.to === id && ((node(e.from) || {}).output || {}).type === "text") || (n.prompt || "").trim();
      if (!hasImg && hasText) { n.mode = "t2v"; toast("上游沒有圖片，已改用「文字生成影片」"); if (state.sel === id) renderPanel(); }
    }
    await save(true);
    if (!sameContext(ctx)) return;
    n.status = "running"; n.message = null; renderNode(n); renderEdges(); if (state.sel === id) renderPanel();
    try {
      const res = await api(`/api/projects/${ctx.pid}/canvas/run`, { method: "POST", body: JSON.stringify({ node_id: id }) });
      if (!sameContext(ctx)) return;
      Object.assign(n, res.node); renderNode(n); renderEdges(); if (state.sel === id) renderPanel();
      if (res.job) { toast(`影片任務已送出（${res.job.model}）`); await pollJob(res.job.id, id); if (!sameContext(ctx)) return; }
      else toast(n.kind === "compose" ? `合成完成：${(n.output || {}).duration || "?"} 秒` : `${n.title} 完成`);
    } catch (err) {
      if (!sameContext(ctx)) return; // 已切換／回跳：舊錯誤不得畫進新畫布
      Object.assign(n, err.body && err.body.node ? err.body.node : { status: "error", message: err.message });
      renderNode(n); renderEdges(); if (state.sel === id) renderPanel();
      // M4 預授權相容（PR 審閱裁示）：被擋時給可行動提示，而非裸錯誤
      const code = err.body && err.body.code;
      if (code === "approval_required") toast("此節點需要核准：請到專案頁「額度與核准」核准後重試", true);
      else if (code === "quota_exceeded") toast("額度用盡：請管理員於 Studio「額度與核准」發放 token 額度", true);
      else toast(err.message, true);
      throw err;
    }
  }
  async function pollJob(jid, nid) {
    const ctx = context();
    const key = `${ctx.epoch}:${jid}`;
    if (state.polls.has(key)) return; state.polls.add(key);
    try {
      for (let i = 0; i < 180; i++) {
        await new Promise((r) => setTimeout(r, 5000));
        if (!sameContext(ctx)) return;
        let job; try { ({ job } = await api(`/api/jobs/${jid}`)); } catch { continue; }
        if (job.state === "succeeded" || job.state === "error" || job.state === "failed") {
          if (!sameContext(ctx)) return;
          const { canvas } = await api(`/api/projects/${ctx.pid}/canvas`);
          if (!sameContext(ctx)) return;
          mergeServer(canvas, ctx.canvas); renderEdges(); if (state.sel === nid) renderPanel();
          if (job.state !== "succeeded") throw new Error(job.message || "影片生成失敗");
          toast(`${node(nid)?.title || nid} 影片完成`); return;
        }
      }
      throw new Error("影片生成逾時");
    } finally { state.polls.delete(key); }
  }
  async function runAll() {
    const ctx = context(), canvas = ctx.canvas;
    if (!canvas) return;
    const ns = canvas.nodes, indeg = Object.fromEntries(ns.map((n) => [n.id, 0]));
    canvas.edges.forEach((e) => { indeg[e.to]++; });
    const queue = ns.filter((n) => !indeg[n.id]).map((n) => n.id), order = [];
    while (queue.length) {
      const id = queue.shift(); order.push(id);
      canvas.edges.filter((e) => e.from === id).forEach((e) => { if (--indeg[e.to] === 0) queue.push(e.to); });
    }
    if (order.length !== ns.length) { toast("流程有循環連線，無法依序執行", true); return; }
    // 確認步驟：付費生成前二次確認（PR 審閱裁示：與 M4 預授權相容）
    const targets = order.map((id) => node(id)).filter((n) => n && (n.prompt.trim() || upstream(n).length));
    if (!targets.length) { toast("畫布上沒有可執行的節點（先新增節點並填提示詞）"); return; }
    const byKind = {};
    targets.forEach((n) => { byKind[n.kind] = (byKind[n.kind] || 0) + 1; });
    let quotaLine = "";
    try {
      const pre = await api("/api/settings/preauth");
      const remain = pre.remaining || {};
      const fmt = (v) => v == null ? "需核准" : `${v} 次`;
      const parts = [];
      if (byKind.image) parts.push(`圖片 ${fmt(remain.image)}`);
      if (byKind.video) parts.push(`影片 ${fmt(remain.video)}`);
      if (byKind.audio) parts.push(`配音 ${fmt(remain.audio)}`);
      if (byKind.text) parts.push(`文字 ${fmt(remain.text)}`);
      if (parts.length) quotaLine = `目前額度：${parts.join("、")}。`;
    } catch { /* 額度查詢失敗不阻擋（enforce 端仍會把關） */ }
    const kindLine = Object.entries(byKind).map(([k, c]) => `${k === "audio" ? "配音" : k === "image" ? "圖片" : k === "video" ? "影片" : "文字"}×${c}`).join("、");
    if (!confirm(`執行整條流程會對 ${targets.length} 個節點送出生成（${kindLine}），可能耗用付費額度。\n${quotaLine}\n若額度不足，生成時會先送核准；未核准的節點會標示失敗。要繼續嗎？`)) return;
    const btn = $("#cv-run-all"); btn.disabled = true;
    try {
      for (const id of order) {
        if (!sameContext(ctx)) return;
        const n = node(id);
        if (!n) continue;
        if (!n.prompt.trim() && !upstream(n).length) continue; // 空節點略過
        await runNode(id);
        if (!sameContext(ctx)) return;
      }
      toast("流程執行完成");
    } catch { if (sameContext(ctx)) toast("流程中斷：請查看標示失敗的節點", true); }
    finally { btn.disabled = false; }
  }

  // ---------------------------------------------------------------- 互動
  let drag = null;
  cv.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target.closest(".cv-panel, .cv-pop, .cv-top-left, .cv-top-right, .cv-view, .cv-dock, video, audio, textarea")) return;
    closePop();
    const el = e.target.closest(".cv-node");
    const port = e.target.closest("[data-port]");
    if (el && e.target.closest("[data-del], [data-try]")) return;
    if (el && port) {
      drag = { type: "port", id: el.dataset.id, side: port.dataset.port, sx: e.clientX, sy: e.clientY, moved: false, anchor: port };
    } else if (el) {
      const n = node(el.dataset.id);
      drag = { type: "node", id: n.id, sx: e.clientX, sy: e.clientY, ox: n.x, oy: n.y, moved: false };
      if (state.sel !== n.id) select(n.id);
    } else {
      const edgeHit = e.target.closest("[data-edge]");
      if (edgeHit) { state.selEdge = +edgeHit.dataset.edge; state.sel = null; renderEdges(); renderPanel();
        nodesEl.querySelectorAll(".cv-node.sel").forEach((x) => x.classList.remove("sel")); return; }
      drag = { type: "pan", sx: e.clientX, sy: e.clientY, ox: vp().x, oy: vp().y, moved: false };
      cv.classList.add("panning");
    }
    try { cv.setPointerCapture(e.pointerId); } catch {}
  });
  cv.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.sx, dy = e.clientY - drag.sy;
    if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
    if (!drag.moved) return;
    if (drag.type === "pan") { vp().x = drag.ox + dx; vp().y = drag.oy + dy; applyView(); }
    else if (drag.type === "node") {
      const n = node(drag.id); n.x = drag.ox + dx / vp().k; n.y = drag.oy + dy / vp().k;
      nodesEl.querySelector(`[data-id="${n.id}"]`).style.transform = `translate(${n.x}px, ${n.y}px)`; renderEdges();
    } else if (drag.type === "port") {
      const n = node(drag.id), p = toWorld(e.clientX, e.clientY);
      const sx = drag.side === "out" ? n.x + W : n.x, sy = n.y + H / 2 + 22;
      renderEdges(drag.side === "out" ? `M${sx},${sy} C${sx + 80},${sy} ${p.x - 80},${p.y} ${p.x},${p.y}` : `M${p.x},${p.y} C${p.x + 80},${p.y} ${sx - 80},${sy} ${sx},${sy}`);
    }
  });
  cv.addEventListener("pointerup", (e) => {
    if (!drag) return;
    const d = drag; drag = null; cv.classList.remove("panning");
    if (d.type === "pan" && !d.moved) { state.sel = null; state.selEdge = null; nodesEl.querySelectorAll(".cv-node.sel").forEach((x) => x.classList.remove("sel")); renderEdges(); renderPanel(); }
    if (d.type === "pan" && d.moved) save();
    if (d.type === "node" && d.moved) save();
    if (d.type === "port") {
      if (d.moved) {
        const target = document.elementsFromPoint(e.clientX, e.clientY).map((x) => x.closest && x.closest(".cv-node")).find(Boolean);
        if (target && target.dataset.id !== d.id) { d.side === "out" ? connect(d.id, target.dataset.id) : connect(target.dataset.id, d.id); save(); }
        renderEdges();
      } else {
        openPop(d.anchor, kindMenu(d.side === "out" ? "新增下游節點" : "新增上游節點"), (k) => { closePop(); addBeside(d.id, d.side, k); });
      }
    }
  });
  nodesEl.addEventListener("click", (e) => {
    const el = e.target.closest(".cv-node"); if (!el) return;
    if (e.target.closest("[data-del]")) { removeNode(el.dataset.id); return; }
    const t = e.target.closest("[data-try]");
    if (t) {
      const n = node(el.dataset.id);
      if (t.dataset.try === "i2v") { n.mode = "i2v"; addBeside(n.id, "in", "image"); }
      else addBeside(n.id, "in", "text");
    }
  });
  cv.addEventListener("wheel", (e) => {
    if (e.target.closest(".cv-panel, .cv-pop, .cv-text")) return;
    e.preventDefault();
    const v = vp();
    if (e.ctrlKey || e.metaKey) {
      const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
      const k = Math.max(0.2, Math.min(2.5, v.k * Math.exp(-e.deltaY * 0.01)));
      v.x = mx - (mx - v.x) * (k / v.k); v.y = my - (my - v.y) * (k / v.k); v.k = k;
    } else { v.x -= e.deltaX; v.y -= e.deltaY; }
    applyView(); save();
  }, { passive: false });
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("textarea, input, select")) return;
    if (e.key === "Delete" || e.key === "Backspace") {
      if (state.sel) { removeNode(state.sel); e.preventDefault(); }
      else if (state.selEdge !== null) { state.canvas.edges.splice(state.selEdge, 1); state.selEdge = null; renderEdges(); save(); e.preventDefault(); }
    }
    if (e.key === "Escape") closePop();
  });
  document.addEventListener("pointerdown", (e) => { if (!pop.hidden && !e.target.closest(".cv-pop, .cvp-btn, [data-port]")) closePop(); });
  $("#cv-fit").addEventListener("click", fit);
  $("#cv-zoom-out").addEventListener("click", () => zoomStep(1 / 1.25));
  $("#cv-zoom-in").addEventListener("click", () => zoomStep(1.25));
  $("#cv-zoom").addEventListener("click", () => { const v = vp(), r = cv.getBoundingClientRect(); zoomAt(r.width / 2, r.height / 2, 1); });
  function applyEdgeVis() {
    edgesEl.style.display = cvSet.showEdges ? "" : "none";
    const b = $("#cv-edges-btn");
    b.classList.toggle("off", !cvSet.showEdges);
    b.title = cvSet.showEdges ? "隱藏連線" : "顯示連線";
    b.setAttribute("aria-label", b.title);
  }
  $("#cv-edges-btn").addEventListener("click", () => { cvSet.showEdges = !cvSet.showEdges; saveCvSet(); applyEdgeVis(); });
  $("#cv-mini-btn").addEventListener("click", () => { cvSet.minimap = !cvSet.minimap; saveCvSet(); applyMiniVis(); drawMini(); });
  $("#cv-settings").addEventListener("click", () => openCanvasSettings());
  applyEdgeVis(); applyMiniVis();
  addEventListener("resize", () => { fitL4(); layoutDock(); });
  // §4 更多選單：刪除專案（沿用既有 API＋權限；無分享/改名/資料夾功能＝GAP 不做鈕）
  const moreBtn = $("#cv-more"), moreMenu = $("#cv-more-menu");
  moreBtn.addEventListener("click", (e) => { e.stopPropagation(); moreMenu.hidden = !moreMenu.hidden; });
  document.addEventListener("click", (e) => { if (!moreMenu.hidden && !e.target.closest("#cv-more-menu")) moreMenu.hidden = true; });
  $("#cv-del-project").addEventListener("click", async () => {
    moreMenu.hidden = true;
    if (!state.pid) return;
    const pr = (state.projects || []).find((x) => x.id === state.pid);
    if (!confirm(`刪除專案「${esc(projectLabel(pr) || state.pid)}」？此操作不可復原。`)) return;
    try {
      await api(`/api/projects/${state.pid}`, { method: "DELETE" });
      toast("專案已刪除"); location.href = "/";
    } catch (err) { toast(err.message || "刪除失敗", true); }
  });
  // §9 長提示改「?」說明 popover；#cv-help 已從底部 Dock 移進 ⋯ More 選單（(3) Dock 精簡）
  $("#cv-help-menu").addEventListener("click", (e) => {
    moreMenu.hidden = true;
    openPop($("#cv-more"), `<div class="pop-title">快捷鍵與操作</div><div class="cv-help-body">
      <p>拖曳空白處平移</p><p>觸控板捏合／⌘+滾輪縮放</p><p>從節點右側 + 拖到另一張卡片即可連線</p><p>Delete 刪除選取節點</p><p>點選節點，在左下編輯提示詞</p></div>`);
  });
  $("#cv-run-all").addEventListener("click", runAll);
  // 一鍵：把所有影片節點接到一個合成節點（優先「分鏡 N」）
  const composeShots = () => {
    const vids = state.canvas.nodes.filter((n) => n.kind === "video");
    const shots = vids.filter((n) => natNo(n.title) < 9999);
    const pick = (shots.length ? shots : vids).sort((a, b) => natNo(a.title) - natNo(b.title) || a.y - b.y);
    if (!pick.length) { toast("畫布上還沒有影片節點", true); return; }
    let c = state.canvas.nodes.find((n) => n.kind === "compose");
    if (!c) {
      const x = Math.max(...pick.map((n) => n.x)) + W + GAP * 2;
      const ys = pick.map((n) => n.y), y = (Math.min(...ys) + Math.max(...ys)) / 2;
      c = addNode("compose", x, freeY(x, y)); c.title = "影片合成";
      renderNode(c);
    }
    pick.forEach((v) => connect(v.id, c.id));
    select(c.id); save();
    const done = pick.filter((v) => v.output && v.output.type === "video").length;
    toast(`已連接 ${pick.length} 段影片（${done} 段已生成），在下方排序後按「合成」`);
  };
  $("#cv-compose").addEventListener("click", composeShots);
  // 窄視窗：右上動作收進 ⋯ More 選單（CSS 斷點切換顯示；同一處理器）
  $("#cv-run-all-menu").addEventListener("click", () => { moreMenu.hidden = true; runAll(); });
  $("#cv-compose-menu").addEventListener("click", () => { moreMenu.hidden = true; composeShots(); });
  $("#cv-add").addEventListener("click", (e) => {
    e.stopPropagation();
    openPop(e.currentTarget, kindMenu("新增節點"), (k) => {
      closePop();
      const r = cv.getBoundingClientRect(), c = toWorld(r.left + r.width / 2, r.top + r.height / 2 - 100);
      const x = c.x - W / 2; const n = addNode(k, x, freeY(x, c.y - H / 2)); select(n.id); save();
    });
  });
  $("#cv-project").addEventListener("change", (e) => {
    loadProject(e.target.value).catch((err) => toast(err.message, true));
  });

  // ---------------------------------------------------------------- 啟動／切換
  function renderProjectOptions(pid, blocked = false) {
    const opts = dropdownProjects(state.projects);
    const placeholder = blocked || !pid ? '<option value="" selected disabled>選擇畫布專案</option>' : "";
    $("#cv-project").innerHTML = placeholder + opts.map((p) => `<option value="${esc(p.id)}" ${p.id === pid ? "selected" : ""}>${esc(projectLabel(p))}</option>`).join("");
    $("#cv-project").value = pid || "";
  }
  function showNotice(pid, source) {
    projectLoader.cancel();
    state.loadSeq++;
    state.epoch++;
    clearTimeout(state.saveTimer); state.saveTimer = null;
    state.pid = pid;
    state.canvas = null;
    state.sel = null; state.selEdge = null; state.roles = [];
    state.openLines.clear();
    nodesEl.innerHTML = ""; edgesEl.innerHTML = ""; panel.hidden = true;
    history.replaceState(null, "", `/canvas?pid=${encodeURIComponent(pid)}`);
    renderProjectOptions("", true);
    const n = noticeFor(source, pid);
    notice.innerHTML = `<div class="box"><b>${esc(n.text)}</b><a class="small" href="${esc(n.href)}">${esc(n.label)}</a></div>`;
    notice.classList.add("show");
    setSave("—");
  }
  async function flushSave() {
    if (!state.saveTimer || !state.canvas || !state.pid) return;
    clearTimeout(state.saveTimer); state.saveTimer = null;
    const pid = state.pid, canvas = state.canvas;
    try { await api(`/api/projects/${pid}/canvas`, { method: "PUT", body: JSON.stringify(canvas) }); } catch { /* 舊專案存檔失敗不阻擋切換 */ }
  }
  let loadingEpoch = 0;
  const projectLoader = REACH_CANVAS_LOADER.createProjectLoader({
    fetchCanvas: (pid, signal) => api(`/api/projects/${encodeURIComponent(pid)}/canvas`, { signal }).then((r) => r.canvas),
    apply: async (pid, canvas, signal) => {
      if (state.pid !== pid || state.epoch !== loadingEpoch || (signal && signal.aborted)) return;
      state.canvas = canvas;
      await loadRoles(signal);
      if (state.pid !== pid || state.epoch !== loadingEpoch || (signal && signal.aborted)) return;
      const fresh = canvas.viewport.x === 0 && canvas.viewport.y === 0;
      renderAll(); setSave("已載入");
      if (fresh) fit();
      canvas.nodes.filter((n) => n.status === "running" && n.job_id).forEach((n) => pollJob(n.job_id, n.id).catch(() => {}));
    },
    fail: (pid, err) => {
      if (state.pid !== pid) return;
      setSave("載入失敗"); toast(err.message, true);
    },
  });

  async function loadProject(pid) {
    if (!pid || (pid === state.pid && state.canvas)) return;
    const seq = ++state.loadSeq;
    const epoch = ++state.epoch;
    projectLoader.cancel();
    await flushSave();
    if (seq !== state.loadSeq) return; // 等存檔期間又切了別的專案
    loadingEpoch = epoch;
    state.pid = pid;
    state.canvas = null;
    state.sel = null; state.selEdge = null; state.roles = [];
    state.openLines.clear();
    history.replaceState(null, "", `/canvas?pid=${encodeURIComponent(pid)}`);
    notice.classList.remove("show"); notice.innerHTML = "";
    renderProjectOptions(pid);
    nodesEl.innerHTML = ""; edgesEl.innerHTML = ""; panel.hidden = true;
    setSave("載入中…");
    await projectLoader.switchTo(pid);
  }

  async function boot() {
    const [cfg, list] = await Promise.all([api("/api/config"), api("/api/projects")]);
    state.cfg = cfg;
    state.projects = list.projects || [];
    const route = initialRoute(state.projects, new URLSearchParams(location.search).get("pid"));
    if (route.blocked) { showNotice(route.pid, route.blocked); return; }
    let pid = route.pid;
    if (!pid) {
      const res = await api("/api/projects", { method: "POST", body: JSON.stringify({ idea: "未命名畫布", title: "未命名畫布", creation_source: "canvas" }) });
      state.projects.push({ id: res.plan.id, title: res.plan.title, creation_source: res.plan.creation_source || "canvas", canvas_has_content: false });
      pid = res.plan.id;
    }
    await loadProject(pid);
  }
  boot().catch((err) => toast(err.message, true));
})();
