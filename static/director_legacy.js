// AI 導演：對話式創作（原創／改編／執導），草稿經共享文件服務寫入工作台，正式送出 Canvas 走工作台核准
(() => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const svg = (b, s = 16) => `<svg class="ico" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${b}</svg>`;
  const IC = {
    text: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    image: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="10" r="1.6"/><path d="m21 16-5-5-9 8"/>',
    video: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3z"/>',
    audio: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    mountain: '<path d="m3 19 6-9 4 5 3-4 5 8z"/><circle cx="17" cy="6" r="2"/>', edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
    sword: '<path d="M14.5 4H20v5.5L9 20.5 3.5 15z"/><path d="m6 13 5 5"/>', city: '<path d="M4 20V9l5-3v14M9 20V4h6v16M15 20v-9l5 2v7"/>',
    fan: '<path d="M12 20 4 9a11 11 0 0 1 16 0z"/><path d="M12 20 9 7M12 20l3-13"/>', eye: '<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    rocket: '<path d="M5 15c-1 2-1 4-1 4s2 0 4-1M9 15l-3-3c2-6 7-9 12-9 0 5-3 10-9 12z"/><circle cx="14" cy="10" r="1.6"/>',
    smile: '<circle cx="12" cy="12" r="9"/><path d="M8.5 14.5a4.5 4.5 0 0 0 7 0M9 9.5h.01M15 9.5h.01"/>',
    users: '<circle cx="9" cy="8" r="3"/><path d="M3 20c.6-3 3-5 6-5s5.4 2 6 5M16 5a3 3 0 0 1 0 6M18 15c1.6.6 2.7 2.4 3 5"/>',
    face: '<circle cx="12" cy="12" r="9"/><path d="M9 10h.01M15 10h.01M9.5 15h5"/>', clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    hook: '<path d="M12 3v11a4 4 0 1 1-8 0"/><circle cx="12" cy="3" r="1"/>', film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  };
  const MODE_NAME = { original: "劇本原創", adapt: "劇本改編", direct: "導演執導" };

  const st = { pid: null, cfg: null, mode: "original", model: "", attach: null,
    settings: { skill: "", skill_name: "", models: {}, gen_mode: "manual" },
    convs: [], activeId: "", conv: null, canvas: null, busy: false,
    renaming: "", armDelete: "" };

  function toast(msg, isErr = false) {
    const el = document.createElement("div"); el.className = "toast" + (isErr ? " err" : ""); el.textContent = msg;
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
      throw new Error((body && body.error) || `HTTP ${res.status}`);
    }
    return body;
  }

  // ---------------------------------------------------------------- 簡易 Markdown
  function md(src) {
    const blocks = String(src).split(/```/);
    return blocks.map((b, i) => {
      if (i % 2) { const body = b.replace(/^[a-z]*\n/i, ""); return `<pre><code>${esc(body)}</code></pre>`; }
      const lines = esc(b).split("\n"); let html = "", list = null;
      const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
      for (const ln of lines) {
        const m = ln.match(/^(#{1,4})\s+(.*)/), li = ln.match(/^\s*(?:[-*]|\d+[.)])\s+(.*)/);
        if (li) { if (!list) { html += "<ul>"; list = true; } html += `<li>${inline(li[1])}</li>`; continue; }
        if (list) { html += "</ul>"; list = null; }
        if (m) html += `<h${Math.min(4, m[1].length + 2)}>${inline(m[2])}</h${Math.min(4, m[1].length + 2)}>`;
        else if (/^\s*\|.*\|\s*$/.test(ln)) html += `<div class="mono md-row">${inline(ln)}</div>`;
        else if (ln.trim()) html += `<p>${inline(ln)}</p>`;
      }
      if (list) html += "</ul>";
      return html;
    }).join("");
  }

  const modelList = () => !st.cfg ? [] : st.cfg.providers.flatMap((p) => p.models.filter((m) => m.kind === "text" && m.status !== "license").map((m) => ({ v: `${p.id}|${m.id}`, id: m.id, p, m })));

  // ---------------------------------------------------------------- 對話（conversation）狀態
  function msgs() { return (st.conv && st.conv.messages) || []; }

  async function refreshConvs() {
    try {
      const h = await api(`/api/projects/${st.pid}/director`);
      st.convs = h.conversations || [];
      renderConvList();
    } catch { /* 列表非關鍵路徑 */ }
  }

  function renderConvList() {
    const el = $("#dr-convs"); if (!el) return;
    const count = $("#dr-conv-count"); if (count) count.textContent = st.convs.length ? `${st.convs.length}` : "";
    const q = ($("#dr-conv-search").value || "").trim().toLowerCase();
    const list = st.convs.filter((c) => !q || ((c.title || "") + " " + (c.preview || "")).toLowerCase().includes(q));
    el.innerHTML = list.length ? list.map((c) => {
      const editing = st.renaming === c.id;
      const title = editing
        ? `<input class="dr-conv-input" data-save="${esc(c.id)}" value="${esc(c.title || "")}" placeholder="對話名稱">`
        : `<b>${esc(c.title || "未命名對話")}</b>`;
      const delLabel = st.armDelete === c.id ? "確認" : "✕";
      return `<div class="dr-conv ${c.id === st.activeId ? "on" : ""}" data-cid="${esc(c.id)}">
        <div class="dr-conv-head">${title}
          <span class="dr-conv-tools">
            ${!editing ? `<button type="button" class="icon-btn xs" data-rename="${esc(c.id)}" title="重新命名">✎</button>` : ""}
            <button type="button" class="icon-btn xs ${st.armDelete === c.id ? "armed" : ""}" data-del="${esc(c.id)}" title="${st.armDelete === c.id ? "再按一次確認刪除" : "刪除"}">${delLabel}</button>
          </span>
        </div>
        <button type="button" class="dr-conv-preview" data-load="${esc(c.id)}"><span class="muted">${esc(c.preview || "（尚無內容）")}</span></button>
        <small class="muted">${esc(c.message_count)} 則 · ${esc((c.updated_at || "").slice(5, 16))}</small>
      </div>`;
    }).join("") : '<div class="muted" style="font-size:12px">沒有對話，點上方「＋ 新對話」開始。</div>';
    el.querySelectorAll(".dr-conv-input").forEach((inp) => {
      inp.onkeydown = (e) => { if (e.key === "Enter") saveRename(inp); };
      inp.onblur = () => saveRename(inp);
      setTimeout(() => { inp.focus(); inp.select(); }, 0);
    });
  }

  async function saveRename(inp) {
    const id = inp.dataset.save, title = inp.value.trim();
    if (st.renaming !== id) return;
    st.renaming = "";
    if (!title) { renderConvList(); return; }
    try {
      await api(`/api/projects/${st.pid}/director/${id}`, { method: "PATCH", body: JSON.stringify({ title }) });
      if (st.conv && st.conv.id === id) st.conv.title = title;
      await refreshConvs();
    } catch (err) { toast(err.message, true); renderConvList(); }
  }

  async function loadConv(id) {
    if (st.busy) return;
    if (!id) { st.conv = null; st.activeId = ""; render(); return; }
    try {
      const r = await api(`/api/projects/${st.pid}/director/${id}`);
      st.conv = r.conversation;
      st.activeId = id;
      st.mode = st.conv.mode || "original";
      history.replaceState(null, "", `/director?pid=${st.pid}&conv=${id}`);
      render();
    } catch (err) { toast(err.message, true); }
  }

  async function newConv() {
    if (st.busy) return;
    try {
      const r = await api(`/api/projects/${st.pid}/director`, { method: "POST", body: JSON.stringify({ title: "" }) });
      st.activeId = r.conversation.id; st.conv = r.conversation;
      await refreshConvs();
      history.replaceState(null, "", `/director?pid=${st.pid}&conv=${st.activeId}`);
      render(); $("#dr-input").focus();
    } catch (err) { toast(err.message, true); }
  }

  async function deleteConv(id) {
    if (st.armDelete !== id) { st.armDelete = id; renderConvList(); setTimeout(() => { if (st.armDelete === id) { st.armDelete = ""; renderConvList(); } }, 3000); return; }
    st.armDelete = "";
    try {
      await api(`/api/projects/${st.pid}/director/${id}`, { method: "DELETE" });
      if (st.activeId === id) st.activeId = "";
      await refreshConvs();
      const first = st.convs[0];
      if (first) await loadConv(first.id);
      else { st.conv = null; render(); }
    } catch (err) { toast(err.message, true); }
  }

  // ---------------------------------------------------------------- 渲染
  function draftTitle(d) {
    const h = (d.script || "").match(/^#\s+(.+)$/m);
    if (h) return h[1].trim();
    return ((d.shots || [])[0]?.title) || "未命名作品";
  }
  function shotTable(d) {
    const rows = (d.shots || []).map((s, i) => `<tr><td class="n">${i + 1}</td><td><b>${esc(s.title || "分鏡")}</b><span class="muted">${esc(s.desc || "")}</span></td><td class="n">${esc(s.seconds)}s</td></tr>`).join("");
    return `<details class="dr-shots"><summary>分鏡表（${d.shot_count ?? 0} 鏡）</summary><table>${rows}</table></details>`;
  }
  function draftCard(m, i) {
    const d = m.draft || {};
    const bound = (st.conv && st.conv.work_id) || "";
    const warn = d.warnings || [];
    return `<div class="dr-draft">
      <div class="dr-draft-head"><b>${esc(draftTitle(d))}</b><span class="muted">${d.shot_count ?? 0} 鏡 · ${d.total_duration ?? 0} 秒</span></div>
      ${warn.length ? `<div class="dr-warn">${warn.map(esc).join("<br>")}</div>` : ""}
      ${(d.shots || []).length ? shotTable(d) : ""}
      <div class="dr-actions">
        <span class="dr-meta">${esc(MODE_NAME[m.mode] || "")} · ${esc(m.model || "")}</span>
        <button class="small" type="button" data-towb="${i}">存入工作台草稿</button>
        ${bound ? `<a class="small" href="/workbench?pid=${esc(st.pid)}&sid=${esc(bound)}">開啟 Workbench 編輯</a>` : ""}
        <button class="ghost small" type="button" data-viewraw="${i}">檢視完整回覆</button>
        <button class="ghost small" type="button" data-copy="${i}">複製</button>
      </div>
      <div class="dr-raw" hidden>${md(m.content)}</div>
    </div>`;
  }
  function renderMessages() {
    $("#dr-welcome").hidden = msgs().length > 0;
    $("#dr-msgs").innerHTML = msgs().map((m, i) => m.role === "user"
      ? `<div class="dr-msg user"><div class="dr-bubble">${esc(m.display || m.content).replace(/\n/g, "<br>")}</div>
          <span class="dr-meta">${esc(MODE_NAME[m.mode] || "")}</span></div>`
      : `<div class="dr-msg ai"><div class="dr-ai-dot"></div><div class="dr-body">
          ${m.draft ? draftCard(m, i) : `<div class="md">${md(m.content)}</div>
          <div class="dr-actions"><span class="dr-meta">${esc(MODE_NAME[m.mode] || "")} · ${esc(m.model || "")}</span><button class="ghost small" type="button" data-copy="${i}">複製</button></div>`}
        </div></div>`).join("") + (st.busy ? '<div class="dr-msg ai"><div class="dr-ai-dot"></div><div class="dr-body"><span class="cv-spin"></span> <span class="muted">導演思考中…</span></div></div>' : "");
    const sc = $("#dr-scroll"); sc.scrollTop = sc.scrollHeight;
  }
  function renderAssets() {
    const nodes = (st.canvas && st.canvas.nodes) || [];
    $("#dr-asset-count").textContent = nodes.length ? `${nodes.length}` : "";
    $("#dr-assets").innerHTML = nodes.length ? nodes.map((n) => {
      const o = n.output || {};
      const thumb = o.type === "image" ? `<img src="${esc(o.url)}" alt="">` : o.type === "video" ? `<video src="${esc(o.url)}" muted preload="metadata"></video>` : svg(IC[n.kind] || IC.text, 22);
      return `<a class="dr-asset" href="/canvas?pid=${encodeURIComponent(st.pid)}" title="在畫布開啟"><span class="dr-thumb">${thumb}</span><span>${esc(n.title)}</span></a>`;
    }).join("") : '<div class="muted" style="font-size:12px">畫布還沒有節點。</div>';
  }
  function renderModel() {
    const list = modelList();
    const cur = st.model || (st.cfg ? `${st.cfg.routing.script.provider}|${st.cfg.routing.script.model}` : "");
    const hit = list.find((x) => x.v === cur);
    $("#dr-model").innerHTML = `${svg(IC.text, 14)}<span>${esc(hit ? hit.id : cur.split("|")[1] || "模型")}</span>`;
  }
  function renderMode() { document.querySelectorAll("#dr-modes button").forEach((b) => b.classList.toggle("on", b.dataset.mode === st.mode)); }
  function renderSets() {
    const s = st.settings, el = $("#dr-sets"), chips = [];
    if (s.skill) chips.push(["skill", "Skill", s.skill_name || s.skill]);
    if (s.models.image) chips.push(["image", "圖片", s.models.image.split("|")[1]]);
    if (s.models.video) chips.push(["video", "影片", s.models.video.split("|")[1]]);
    if (s.skill || s.models.image || s.models.video || s.gen_mode === "auto") chips.push(["mode", "模式", s.gen_mode === "auto" ? "自動生成" : "手動生成"]);
    el.hidden = !chips.length;
    el.innerHTML = chips.map(([k, l, v]) => `<span class="dr-set"><i>${l}</i>${esc(v)}<button type="button" data-k="${k}" title="${k === "mode" ? "切換" : "移除"}">${k === "mode" ? "⇄" : "✕"}</button></span>`).join("");
    el.querySelectorAll("button").forEach((b) => b.onclick = () => {
      const k = b.dataset.k;
      if (k === "skill") { s.skill = ""; s.skill_name = ""; }
      else if (k === "mode") s.gen_mode = s.gen_mode === "auto" ? "manual" : "auto";
      else delete s.models[k];
      renderSets();
    });
  }
  function renderAttach() {
    const a = $("#dr-attach");
    if (!st.attach) { a.hidden = true; return; }
    a.hidden = false;
    a.innerHTML = `${svg(IC.text, 14)} <span>${esc(st.attach.name)}（${st.attach.text.length} 字）</span><button type="button" class="cv-del" style="opacity:1" id="dr-attach-x">✕</button>`;
    $("#dr-attach-x").onclick = () => { st.attach = null; renderAttach(); };
  }
  function render() { renderConvList(); renderMessages(); renderAssets(); renderModel(); renderMode(); renderSets(); }

  // ---------------------------------------------------------------- 彈出選單
  const pop = $("#dr-pop");
  function openPop(anchor, html, onPick) {
    pop.innerHTML = html; pop.hidden = false;
    const r = anchor.getBoundingClientRect(), host = pop.offsetParent.getBoundingClientRect();
    pop.style.left = `${Math.max(8, r.left - host.left)}px`;
    pop.style.top = `${Math.max(8, r.top - host.top - pop.offsetHeight - 6)}px`;
    pop.onclick = (e) => { const b = e.target.closest("[data-v]"); if (b) onPick(b.dataset.v); };
  }
  const closePop = () => { pop.hidden = true; };
  document.addEventListener("pointerdown", (e) => { if (!pop.hidden && !e.target.closest("#dr-pop, #dr-model")) closePop(); });

  // ---------------------------------------------------------------- 送出
  async function send(text, opts = {}) {
    if (st.busy) return;
    text = (text ?? $("#dr-input").value).trim();
    if (!text && !st.attach) { $("#dr-input").focus(); return; }
    if (!st.activeId) {
      const name = (text || (st.attach && st.attach.name) || "新對話").slice(0, 40);
      const r = await api(`/api/projects/${st.pid}/director`, { method: "POST", body: JSON.stringify({ title: name }) });
      st.activeId = r.conversation.id; st.conv = r.conversation;
      history.replaceState(null, "", `/director?pid=${st.pid}&conv=${st.activeId}`);
    }
    const mode = opts.mode || st.mode;
    const payload = { text, mode, model: st.model, use_canvas: opts.useCanvas ?? $("#dr-use-canvas").checked,
      skill: st.settings.skill, models: st.settings.models, gen_mode: st.settings.gen_mode };
    if (st.attach) { payload.attachment = st.attach.text; payload.attachment_name = st.attach.name; }
    st.busy = true;
    st.conv.messages.push({ role: "user", display: text || `（上傳：${st.attach.name}）`, mode });
    $("#dr-input").value = ""; renderMessages();
    try {
      const res = await api(`/api/projects/${st.pid}/director/${st.activeId}/chat`, { method: "POST", body: JSON.stringify(payload) });
      st.conv.messages.pop(); st.conv.messages.push(res.user, res.reply);
      st.conv.mode = mode;
      st.attach = null; renderAttach();
      refreshConvs();
    } catch (err) { st.conv.messages.pop(); $("#dr-input").value = text; toast(err.message, true); }
    finally { st.busy = false; renderMessages(); }
  }

  // ---------------------------------------------------------------- 草稿 → 工作台（共享文件服務）
  async function toWorkbench(i) {
    const m = msgs()[i], d = m && m.draft;
    if (!d || (!(d.shots || []).length && !(d.script || "").trim())) { toast("這則回覆沒有可用的劇本或分鏡", true); return; }
    try {
      const r = await api(`/api/projects/${st.pid}/director/${st.activeId}/to-workbench`, { method: "POST", body: JSON.stringify({}) });
      st.conv.work_id = r.session_id;
      await refreshConvs();
      toast("已存入工作台草稿，可開啟 Workbench 編輯");
      renderMessages();
    } catch (err) { toast(err.message, true); }
  }

  // ---------------------------------------------------------------- 事件
  $("#dr-send").addEventListener("click", () => send());
  $("#dr-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); send(); }
  });
  $("#dr-input").addEventListener("input", (e) => {
    const ta = e.target, before = ta.value.slice(0, ta.selectionStart);
    if (!before.endsWith("@")) return;
    const nodes = (st.canvas && st.canvas.nodes) || [];
    const html = `<div class="pop-title">節點</div>` + (nodes.length ? nodes.map((n) => `<button type="button" data-v="node:${esc(n.title)}">${svg(IC[n.kind] || IC.text, 15)}<span>${esc(n.title)}</span></button>`).join("") : '<div class="muted" style="padding:4px 10px;font-size:12px">畫布沒有節點</div>')
      + `<div class="pop-title">模型</div>` + modelList().map((x) => `<button type="button" data-v="model:${esc(x.v)}">${svg(IC.text, 15)}<span class="pm-name">${esc(x.id)}<small>${esc(x.p.name)}</small></span></button>`).join("");
    openPop(ta, html, (v) => {
      const [kind, val] = v.split(/:(.+)/);
      const pos = ta.selectionStart;
      if (kind === "node") { ta.value = ta.value.slice(0, pos - 1) + `@${val} ` + ta.value.slice(pos); $("#dr-use-canvas").checked = true; }
      else { ta.value = ta.value.slice(0, pos - 1) + ta.value.slice(pos); st.model = val; renderModel(); toast(`已切換模型：${val.split("|")[1]}`); }
      closePop(); ta.focus();
    });
  });
  $("#dr-modes").addEventListener("click", (e) => { const b = e.target.closest("[data-mode]"); if (b) { st.mode = b.dataset.mode; renderMode(); } });
  $("#dr-model").addEventListener("click", (e) => {
    const cur = st.model || `${st.cfg.routing.script.provider}|${st.cfg.routing.script.model}`;
    openPop(e.currentTarget, `<div class="pop-title">對話模型</div>` + modelList().map((x) => `<button type="button" data-v="${esc(x.v)}" class="${x.v === cur ? "on" : ""}">${svg(IC.text, 15)}<span class="pm-name">${esc(x.id)}<small>${esc(x.p.name)}</small></span><em class="chip ${x.m.status === "ok" ? "ok" : ""}">${x.m.status === "ok" ? "已實測" : "未實測"}</em></button>`).join(""),
      (v) => { st.model = v; renderModel(); closePop(); });
  });
  $("#dr-upload").addEventListener("click", () => $("#dr-file").click());
  $("#dr-file").addEventListener("change", async (e) => {
    const f = e.target.files[0]; e.target.value = "";
    if (!f) return;
    if (f.size > 2 * 1024 * 1024) { toast("檔案太大（上限 2 MB）", true); return; }
    const text = (await f.text()).slice(0, 60000);
    st.attach = { name: f.name, text }; st.mode = "adapt"; renderMode(); renderAttach();
    toast(text.length >= 60000 ? "已載入前 60,000 字" : `已載入 ${f.name}`);
    $("#dr-input").focus();
  });
  $("#dr-welcome").addEventListener("click", (e) => {
    const b = e.target.closest("[data-start]"); if (!b) return;
    const k = b.dataset.start;
    if (k === "upload") $("#dr-file").click();
    else if (k === "canvas") { $("#dr-use-canvas").checked = true; st.mode = "direct"; renderMode(); send("請根據目前畫布上的節點，分析現況，並建議下一步該補哪些鏡頭與節點。", { mode: "direct", useCanvas: true }); }
    else if (k === "optimize") { $("#dr-use-canvas").checked = true; st.mode = "direct"; renderMode(); send("請逐一優化畫布上各節點的提示詞，讓畫面更具體、運鏡與光線更清楚，最後輸出 JSON shots。", { mode: "direct", useCanvas: true }); }
    else { st.mode = "direct"; renderMode(); const ta = $("#dr-input"); ta.placeholder = "輸入一句話故事，例如：一名少女在雨夜的霓虹街道上追逐一枚飄走的紙鶴"; ta.focus(); }
  });
  $("#dr-msgs").addEventListener("click", async (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.copy) { const m = msgs()[+b.dataset.copy]; try { await navigator.clipboard.writeText(m.content); toast("已複製"); } catch { toast("無法存取剪貼簿", true); } }
    if (b.dataset.viewraw) { const raw = b.closest(".dr-draft").querySelector(".dr-raw"); raw.hidden = !raw.hidden; b.textContent = raw.hidden ? "檢視完整回覆" : "收起回覆"; return; }
    if (b.dataset.towb) { b.disabled = true; try { await toWorkbench(+b.dataset.towb); } finally { b.disabled = false; } }
  });
  $("#dr-convs").addEventListener("click", async (e) => {
    const load = e.target.closest("[data-load]");
    const rename = e.target.closest("[data-rename]");
    const del = e.target.closest("[data-del]");
    if (load) { await loadConv(load.dataset.load); return; }
    if (rename) { st.renaming = rename.dataset.rename; renderConvList(); return; }
    if (del) { await deleteConv(del.dataset.del); return; }
  });
  $("#dr-conv-search").addEventListener("input", () => renderConvList());
  $("#dr-conv-add").addEventListener("click", () => newConv());
  $("#dr-new").addEventListener("click", () => newConv());
  $("#dr-project").addEventListener("change", (e) => { location.href = `/director?pid=${encodeURIComponent(e.target.value)}`; });

  async function boot() {
    const [cfg, list] = await Promise.all([api("/api/config"), api("/api/projects")]);
    st.cfg = cfg;
    let projects = list.projects || [];
    if (!projects.length) {
      const res = await api("/api/projects", { method: "POST", body: JSON.stringify({ idea: "AI 導演新專案", title: "未命名專案", creation_source: "director" }) });
      projects = [{ id: res.plan.id, title: res.plan.title }];
    }
    let pid = new URLSearchParams(location.search).get("pid");
    if (!pid || !projects.some((p) => p.id === pid)) pid = projects[0].id;
    st.pid = pid;
    $("#dr-project").innerHTML = projects.map((p) => `<option value="${esc(p.id)}" ${p.id === pid ? "selected" : ""}>${esc(p.title)}</option>`).join("");
    $("#dr-open-canvas").href = `/canvas?pid=${pid}`;
    const [hist, cv] = await Promise.all([api(`/api/projects/${pid}/director`), api(`/api/projects/${pid}/canvas`)]);
    st.convs = hist.conversations || []; st.canvas = cv.canvas;
    const hs = hist.settings || {};
    st.settings = { skill: hs.skill || "", skill_name: "", models: hs.models || {}, gen_mode: hs.gen_mode === "auto" ? "auto" : "manual" };
    try {
      const inc = JSON.parse(sessionStorage.getItem("reach.director.settings") || "null");
      if (inc) { sessionStorage.removeItem("reach.director.settings"); st.settings = { skill: inc.skill || "", skill_name: inc.skill_name || "", models: inc.models || {}, gen_mode: inc.gen_mode === "auto" ? "auto" : "manual" }; }
    } catch (_) {}
    if (st.settings.skill && !st.settings.skill_name) {
      api("/api/skills").then((d) => { const k = (d.skills || []).find((x) => x.slug === st.settings.skill); if (k) { st.settings.skill_name = k.cn; renderSets(); } }).catch(() => {});
    }
    let activeId = new URLSearchParams(location.search).get("conv") || hist.active_conversation_id || (st.convs[0]?.id || "");
    if (activeId && !st.convs.some((c) => c.id === activeId)) activeId = st.convs[0]?.id || "";
    st.activeId = activeId;
    renderConvList(); renderSets(); renderModel(); renderMode(); renderAssets();
    if (activeId) await loadConv(activeId);
    else { st.conv = null; renderMessages(); history.replaceState(null, "", `/director?pid=${pid}`); }
    try {
      const pre = sessionStorage.getItem("reach.director.prefill");
      if (pre) { sessionStorage.removeItem("reach.director.prefill"); const el = $("#dr-input"); el.value = pre; el.focus(); el.dispatchEvent(new Event("input")); }
    } catch (_) {}
  }
  boot().catch((err) => toast(err.message, true));
})();
