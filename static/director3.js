// AI Director V3（M3）：/director 列表＋/director/<dp_id> 三欄工作區。
// 沿 shell 主題／i18n（dv3.*）／登入牆（api.js 同款 api()）；
// 編輯 autosave（debounce 600ms）＋expected_revision＋409 衝突對話框沿 Workbench 模式。
(() => {
  const T = (k) => (window.REACH && window.REACH.t ? window.REACH.t(k) : k);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $ = (id) => document.getElementById(id);

  function toast(msg, isErr = false) {
    const t = document.createElement("div"); t.className = "toast" + (isErr ? " err" : ""); t.textContent = msg;
    document.body.appendChild(t); setTimeout(() => t.remove(), 4000);
  }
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
    const res = await fetch(path, { headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" }, ...options });
    let body = null; try { body = await res.json(); } catch { body = null; }
    if (!res.ok) {
      const e = new Error((body && body.error) || `HTTP ${res.status}`); e.status = res.status; e.body = body;
      if (res.status === 401) {
        if (body && body.code === "login_required" && !_retried) return withLoginWall(() => api(path, options, true));
        window.REACH?.showAuth?.();
      }
      throw e;
    }
    return body;
  }
  function dialog({ title, bodyHtml, okText, onOk }) {
    const mask = document.createElement("div"); mask.className = "wb-mask";
    mask.innerHTML = `<div class="wb-pop card" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <h3>${esc(title)}</h3><div class="wb-pop-body">${bodyHtml}</div>
      <div class="wb-pop-f"><button type="button" class="ghost small" data-cancel>${esc(T("common.cancel"))}</button>
      <button type="button" class="small primary" data-ok>${esc(okText || T("common.ok"))}</button></div></div>`;
    document.body.appendChild(mask);
    const close = () => { mask.remove(); document.removeEventListener("keydown", key); };
    const key = (e) => { if (e.key === "Escape") close(); };
    document.addEventListener("keydown", key);
    mask.addEventListener("click", (e) => { if (e.target === mask) close(); });
    mask.querySelector("[data-cancel]").onclick = close;
    mask.querySelector("[data-ok]").onclick = async (e) => {
      const btn = e.target; btn.disabled = true;
      try { await onOk(mask, close); } catch (err) { toast(err.message || String(err), true); btn.disabled = false; }
    };
    return { el: mask, close };
  }
  const saveState = (id, msg) => { const el = $(id); if (el) el.textContent = msg || ""; };

  // ---------------------------------------------------------------- 狀態
  const S = {
    dp: null, rev: 0, convs: [], activeConv: null, msgs: [], tab: "chat",
    turnPoll: null, saveT: null, drafts: {},  // drafts: {script, shots, chars, scenes} 未存編輯
  };
  const DP_ID_RE = /^\/director\/(dp_[0-9a-f]{12})/;
  const fmt = (iso) => (iso ? String(iso).replace("T", " ").slice(0, 16) : "—");
  // UI-IMMERSIVE：工作區沉浸模式——只在 /director/<id> 工作區開啟，列表頁與其他頁面不受影響
  function setImmersive(on) { document.body.classList.toggle("dv3-immersive", !!on); }

  // ---------------------------------------------------------------- 列表
  async function renderList() {
    setImmersive(false);
    $("dv3-list").classList.remove("hidden"); $("dv3-ws").classList.add("hidden");
    let projects = [];
    try { projects = (await api("/api/director/projects")).projects || []; } catch (e) { toast(e.message, true); }
    const cards = $("dv3-cards"); cards.innerHTML = "";
    $("dv3-empty").classList.toggle("hidden", projects.length > 0);
    for (const p of projects) {
      const card = document.createElement("button"); card.type = "button"; card.className = "card dv3-card";
      card.innerHTML = `<h3>${esc(p.title || "(未命名)")}</h3>
        <p class="muted">${esc(T("dv3.cardShots"))} ${p.shots ?? 0} · ${esc(T("dv3.cardChars"))} ${p.characters ?? 0} · rev ${p.rev ?? 0}</p>
        <p class="muted">${esc(fmt(p.updated_at))}</p>`;
      card.onclick = () => { location.href = `/director/${p.id}`; };
      cards.appendChild(card);
    }
  }
  function newProjectDialog() {
    dialog({
      title: T("dv3.newProject"),
      bodyHtml: `<label class="dv3-field"><span>${esc(T("dv3.projTitle"))}</span>
        <input name="title" required placeholder="${esc(T("dv3.projTitlePh"))}"></label>`,
      okText: T("dv3.create"),
      onOk: async (mask, close) => {
        const title = mask.querySelector("[name=title]").value.trim();
        if (!title) throw new Error(T("dv3.needTitle"));
        const r = await api("/api/director/projects", { method: "POST", body: JSON.stringify({ title }) });
        close(); location.href = `/director/${r.project.id}`;
      },
    });
  }
  function fromLegacyDialog() {
    dialog({
      title: T("dv3.fromLegacy"),
      bodyHtml: `<p class="muted" style="font-size:12px;margin:0 0 6px">${esc(T("dv3.legacyHint"))}</p>
        <label class="dv3-field"><span>project id</span><input name="pid" required pattern="[a-f0-9]{10}" placeholder="a1b2c3d4e5"></label>
        <label class="dv3-field"><span>conversation id</span><input name="conv" required pattern="conv_[0-9a-f]{12}" placeholder="conv_…"></label>`,
      okText: T("dv3.upgrade"),
      onOk: async (mask, close) => {
        const pid = mask.querySelector("[name=pid]").value.trim();
        const conv = mask.querySelector("[name=conv]").value.trim();
        const r = await api("/api/director/projects/from-legacy", {
          method: "POST", body: JSON.stringify({ pid, conv_id: conv }) });
        close(); toast(T("dv3.upgraded")); location.href = `/director/${r.project.id}`;
      },
    });
  }

  // ---------------------------------------------------------------- 工作區
  async function openProject(dpId) {
    setImmersive(true);
    $("dv3-list").classList.add("hidden"); $("dv3-ws").classList.remove("hidden");
    try { S.dp = (await api(`/api/director/projects/${dpId}`)).project; } catch (e) { toast(e.message, true); return; }
    S.rev = S.dp.rev;
    S.drafts = {};
    renderInfo(); renderSkill(); loadTemplates();
    const active = S.dp.active_conversation_id;
    const convs = (await api(`/api/director/projects/${dpId}/conversations`)).conversations || [];
    S.convs = convs;
    renderConvList();
    const first = convs.find((c) => c.id === active) || convs[0];
    if (first) await openConv(first.id); else renderMsgs();
    switchTab("chat");
  }
  function renderInfo() {
    // UI-IMMERSIVE R4：專案名同步到 topbar crumb（單一 Header）
    const cp = $("dv3-crumb-proj"); if (cp) cp.textContent = S.dp.title || "—";
    const t = S.dp.target || {};
    $("dv3-proj-info").innerHTML = `<h2>${esc(S.dp.title || "")}</h2>
      <p class="muted">rev ${S.dp.rev} · ${esc(S.dp.status || "")}</p>
      <p class="muted">${esc(T("dv3.aspect"))} ${esc(t.aspect_ratio || "—")} · ${esc(T("dv3.duration"))} ${esc(t.duration_target || "—")}</p>`;
  }
  async function renderSkill() {
    const ul = $("dv3-skill-list"); ul.innerHTML = "";
    try {
      const refs = (await api(`/api/director/projects/${S.dp.id}/skills/stale`)).skill_refs || [];
      if (!refs.length) { ul.innerHTML = `<li class="muted">${esc(T("dv3.noSkills"))}</li>`; return; }
      for (const r of refs) {
        const li = document.createElement("li");
        li.innerHTML = `${esc(r.slug)} v${esc(r.version)} ${r.stale
          ? `<span class="chip err">${esc(T("dv3.skillStale"))}</span>`
          : `<span class="chip ok">${esc(T("dv3.skillFresh"))}</span>`}`;
        ul.appendChild(li);
      }
    } catch { ul.innerHTML = `<li class="muted">—</li>`; }
  }

  // ---- 對話
  function renderConvList() {
    const nav = $("dv3-convs"); nav.innerHTML = "";
    for (const c of S.convs) {
      const b = document.createElement("button"); b.type = "button";
      b.className = "dv3-conv" + (c.id === S.activeConv ? " on" : "");
      b.innerHTML = `<span>${esc(c.title || T("dv3.untitled"))}</span><span class="muted">${c.message_count ?? 0}</span>`;
      b.onclick = () => openConv(c.id);
      nav.appendChild(b);
    }
  }
  async function refreshConvs() {
    S.convs = (await api(`/api/director/projects/${S.dp.id}/conversations`)).conversations || [];
    renderConvList();
  }
  function newConvDialog() {
    dialog({
      title: T("dv3.newConv"),
      bodyHtml: `<label class="dv3-field"><span>${esc(T("dv3.convTitle"))}</span><input name="title"></label>`,
      okText: T("dv3.create"),
      onOk: async (mask, close) => {
        const title = mask.querySelector("[name=title]").value.trim();
        const r = await api(`/api/director/projects/${S.dp.id}/conversations`,
                            { method: "POST", body: JSON.stringify({ title }) });
        close(); await refreshConvs(); await openConv(r.conversation.id);
      },
    });
  }
  async function openConv(convId) {
    S.activeConv = convId;
    renderConvList();
    const r = await api(`/api/director/projects/${S.dp.id}/conversations/${convId}`);
    S.conv = r.conversation;
    S.msgs = r.conversation.messages || [];
    renderMsgs();
    restoreTurnExtras();  // M3-r1 M3-05：從持久化 turns 還原 question／proposal 操作區
    // 重新整理不遺失：有 running turn → 續接輪詢（M3-2a）
    const turns = r.conversation.turns || {};
    const running = Object.values(turns).find((t) => t.status === "running");
    if (running) pollTurn(convId, running.id);
    else saveState("dv3-turn-state", "");
  }
  function restoreTurnExtras() {
    // M3-r1 M3-05：最新一輪 done 的 question／proposal 還原操作區；狀態依 server 端紀錄
    //（applied_receipts）——已套用者顯示已套用，未套的區塊仍可（部分）套用。
    // R4 修③：降級回覆（response_type=text＋parse_warning）也納入還原（⑰⑱）。
    const turns = (S.conv && S.conv.turns) || {};
    const done = Object.values(turns)
      .filter((t) => t.status === "done"
        && (t.response_type === "question" || t.response_type === "proposal" || t.parse_warning))
      .sort((a, b) => String(a.finished_at || "").localeCompare(String(b.finished_at || "")));
    const last = done[done.length - 1];
    if (!last) return;
    if (last.parse_warning) {
      // D.3b：降級提示（原始回覆已由訊息氣泡的 dv3-degraded-raw 呈現，此處只補警告行）
      const box = $("dv3-msgs");
      const warn = document.createElement("p"); warn.className = "muted dv3-warn";
      warn.textContent = `${T("dv3.parseWarn")}: ${last.parse_warning}`;
      box.appendChild(warn);
      box.scrollTop = box.scrollHeight;
      if (last.response_type !== "proposal") return;
    }
    if (last.response_type === "question") { renderTurnExtras(last.id, last); return; }
    const receipts = last.applied_receipts || [];
    const doneTypes = new Set(receipts.flatMap((r) => r.types || []));
    const discardedTypes = new Set((last.discarded_receipts || []).flatMap((r) => r.types || []));
    const rest = Object.keys(last.proposal || {})
      .filter((k) => last.proposal[k] && !doneTypes.has(k) && !discardedTypes.has(k));
    const box = $("dv3-msgs");
    if (receipts.length) {
      const p = document.createElement("p");
      p.className = "muted dv3-warn";
      p.textContent = `${T("dv3.applied")}: ${(receipts[receipts.length - 1].types || []).join(", ") || "—"}`;
      box.appendChild(p);
    }
    if (discardedTypes.size) {
      const p = document.createElement("p");
      p.className = "muted dv3-warn";
      p.textContent = `${T("dv3.discarded")}: ${[...discardedTypes].join(", ")}`;
      box.appendChild(p);
    }
    // DIR-RENDER-01 R4 修③：還原路徑也要顯示分鏡卡（此前只渲染按鈕＝與即時路徑不一致）
    if (last.response_type === "proposal" && last.proposal) appendProposalCards(box, last.proposal);
    if (!rest.length) { box.scrollTop = box.scrollHeight; return; }
    const row = document.createElement("div"); row.className = "dv3-actions";
    const all = document.createElement("button"); all.type = "button"; all.className = "primary small";
    all.textContent = `${T("dv3.applyAll")}（${rest.join(" · ")}）`;
    all.onclick = () => applyProposal(last.id, rest);
    row.appendChild(all);
    const drop = document.createElement("button"); drop.type = "button"; drop.className = "ghost small";
    drop.textContent = T("dv3.discard");
    drop.onclick = () => discardProposal(last.id, rest);
    row.appendChild(drop);
    for (const t of rest) {
      const b = document.createElement("button"); b.type = "button"; b.className = "ghost small";
      b.textContent = T(`dv3.type.${t}`) === `dv3.type.${t}` ? t : T(`dv3.type.${t}`);
      b.onclick = () => applyProposal(last.id, [t]);
      row.appendChild(b);
    }
    box.appendChild(row);
    box.scrollTop = box.scrollHeight;
  }
  // DIR-RENDER-01：AI 訊息以 Markdown 呈現——一律先 marked.parse 再 DOMPurify 消毒才寫入 DOM；
  // 使用者訊息維持純文字 esc()。vendor 未載入時退回純文字（不得讓未消毒 HTML 進 DOM）。
  function renderAiBody(text) {
    const raw = String(text || "");
    if (!window.marked || !window.DOMPurify) return esc(raw);
    return DOMPurify.sanitize(marked.parse(raw, { breaks: true }));
  }
  function renderMsgs() {
    const box = $("dv3-msgs"); box.innerHTML = "";
    if (!S.msgs.length) {
      box.innerHTML = `<p class="muted dv3-empty-msg">${esc(T("dv3.noMsgs"))}</p>`;
    }
    const turns = (S.conv && S.conv.turns) || {};
    for (const m of S.msgs) {
      const bubble = document.createElement("div");
      bubble.className = `dv3-msg ${m.role === "user" ? "me" : "ai"}`;
      if (m.role === "user") {
        bubble.innerHTML = `<div class="dv3-msg-body">${esc(m.content || "")}</div>`;
      } else {
        // D.3b（R3）：降級回覆（turn 帶 parse_warning）→ 明確提示「分鏡未寫入」；
        // 內容為 JSON 物件（如裸 {"shots":…}）時收合於 <details> 可展開，不得靜默。
        const turn = m.turn_id ? turns[m.turn_id] : null;
        const degraded = turn && turn.parse_warning;
        let inner;
        if (degraded) {
          const raw = String(m.content || "");
          const looksJson = /^\s*[[{]/.test(raw);
          inner = `<p class="muted dv3-warn">${esc(T("dv3.degraded"))}（${esc(turn.parse_warning)}）</p>`
            + (looksJson
              ? `<details class="dv3-degraded-raw"><summary>${esc(T("dv3.rawReply"))}</summary><pre>${esc(raw)}</pre></details>`
              : `<div class="dv3-msg-body">${renderAiBody(raw)}</div>`);
        } else {
          inner = `<div class="dv3-msg-body">${renderAiBody(m.content)}</div>`;
        }
        bubble.innerHTML = inner;
      }
      box.appendChild(bubble);
    }
    box.scrollTop = box.scrollHeight;
  }
  async function sendMessage(mode, s) {
    const text = (s && s.text ? s.text : "").trim();
    if (!text) return;
    const model = (s && s.model) || null;
    if (model && model.providerId && model.modelId) {
      try { localStorage.setItem("reach.dv3.model", model.providerId + "|" + model.modelId); } catch {}
    }
    CCP && CCP.setText("");
    const box = $("dv3-msgs");
    const pending = document.createElement("div");
    pending.className = "dv3-msg me pending";
    pending.innerHTML = `<div class="dv3-msg-body">${esc(text)}</div>
      <div class="muted dv3-turn-hint">${esc(T("dv3.thinking"))}</div>`;
    box.appendChild(pending); box.scrollTop = box.scrollHeight;
    try {
      const r = await api(`/api/director/projects/${S.dp.id}/conversations/${S.activeConv}/turns`,
        { method: "POST", body: JSON.stringify({ text, mode, provider: (model && model.providerId) || undefined, model: (model && model.modelId) || undefined }) });
      pollTurn(S.activeConv, r.turn_id, pending);
    } catch (e) {
      pending.remove(); toast(e.message, true);
    }
  }
  function pollTurn(convId, turnId, pendingEl) {
    clearTimeout(S.turnPoll);
    saveState("dv3-turn-state", T("dv3.running"));
    const tick = async () => {
      let turn = null;
      try { turn = (await api(`/api/director/projects/${S.dp.id}/conversations/${convId}/turns/${turnId}`)).turn; }
      catch { S.turnPoll = setTimeout(tick, 1500); return; }
      if (turn.status === "running") { S.turnPoll = setTimeout(tick, 1200); return; }
      saveState("dv3-turn-state", "");
      if (pendingEl) pendingEl.remove();
      if (turn.status === "failed") { toast(`${T("dv3.turnFailed")}: ${turn.error || ""}`, true); }
      await openProject(S.dp.id);  // 重讀（rev／訊息與 envelope；turn 會推進 rev）
      // R4 修③：卡片與操作區由 openProject→restoreTurnExtras 統一渲染（此前的第二次
      // renderTurnExtras 會讓分鏡卡重複出現）。
    };
    S.turnPoll = setTimeout(tick, 600);
  }
  // DIR-RENDER-01 R4 修③：分鏡卡渲染抽共用——即時（renderTurnExtras）與還原
  //（restoreTurnExtras）兩條路徑都必須顯示；欄位僅取 production-package $defs/shot。
  function appendProposalCards(box, proposal) {
    const shots = Array.isArray(proposal.shots) ? proposal.shots : [];
    if (!shots.length) return;
    const wrap = document.createElement("div"); wrap.className = "dv3-proposal-shots";
    for (const s of shots) {
      if (!s || typeof s !== "object") continue;
      const card = document.createElement("div"); card.className = "card dv3-shot-card";
      const meta = [];
      if (s.duration_estimate) meta.push(esc(String(s.duration_estimate)));
      if (s.scene_id) meta.push(`scene_id: ${esc(String(s.scene_id))}`);
      card.innerHTML = `<div class="dv3-shot-card-head"><strong>${esc(s.title || "(未命名鏡頭)")}</strong>`
        + `<span class="muted">${meta.join(" · ")}</span></div>`
        + (s.description ? `<p class="dv3-shot-card-desc">${esc(String(s.description))}</p>` : "")
        + (s.prompt ? `<p class="muted mono dv3-shot-card-prompt">${esc(String(s.prompt))}</p>` : "")
        + `<details class="dv3-shot-card-raw"><summary>${esc(T("dv3.rawJson"))}</summary>`
        + `<pre>${esc(JSON.stringify(s, null, 2))}</pre></details>`;
      wrap.appendChild(card);
    }
    box.appendChild(wrap);
  }
  function renderTurnExtras(turnId, turn) {
    // 最新一輪的 question／proposal 在訊息流後呈現操作區
    const box = $("dv3-msgs");
    if (turn.response_type === "question" && turn.question && Array.isArray(turn.question.options)) {
      const row = document.createElement("div"); row.className = "dv3-actions";
      for (const opt of turn.question.options) {
        const b = document.createElement("button"); b.type = "button"; b.className = "ghost small";
        b.textContent = opt;
        b.onclick = () => { if (!CCP) return; CCP.setText(opt); $("#dv3-ccomp [data-l4='submit']")?.click(); };
        row.appendChild(b);
      }
      box.appendChild(row);
    }
    if (turn.response_type === "proposal" && turn.proposal) {
      // DIR-RENDER-01 R2 Phase C/D：分鏡卡片；原始 JSON 以 <details> 預設收合。
      appendProposalCards(box, turn.proposal);
      const row = document.createElement("div"); row.className = "dv3-actions";
      const summary = Object.entries(turn.proposal)
        .filter(([, v]) => v && (Array.isArray(v) ? v.length : Object.keys(v).length))
        .map(([k, v]) => `${k}×${Array.isArray(v) ? v.length : 1}`).join(" · ");
      const all = document.createElement("button"); all.type = "button"; all.className = "primary small";
      all.textContent = `${T("dv3.applyAll")}${summary ? `（${summary}）` : ""}`;
      all.onclick = () => applyProposal(turnId, null);
      row.appendChild(all);
      for (const t of Object.keys(turn.proposal)) {
        if (!turn.proposal[t]) continue;
        const b = document.createElement("button"); b.type = "button"; b.className = "ghost small";
        b.textContent = T(`dv3.type.${t}`) === `dv3.type.${t}` ? t : T(`dv3.type.${t}`);
        b.onclick = () => applyProposal(turnId, [t]);
        row.appendChild(b);
      }
      box.appendChild(row);
    }
    if (turn.parse_warning) {
      const warn = document.createElement("p"); warn.className = "muted dv3-warn";
      warn.textContent = `${T("dv3.parseWarn")}: ${turn.parse_warning}`;
      box.appendChild(warn);
    }
    box.scrollTop = box.scrollHeight;
  }
  async function applyProposal(turnId, types) {
    try {
      const r = await api(`/api/director/projects/${S.dp.id}/conversations/${S.activeConv}/turns/${turnId}/apply`,
        { method: "POST", body: JSON.stringify({ types }) });
      const skipped = r.skipped || [];
      toast(`${T("dv3.applied")}: ${r.applied.join(", ") || "—"}`
        + (skipped.length ? ` · ${T("dv3.skipped")}: ${skipped.length}` : ""), skipped.length > 0);
      await openProject(S.dp.id);
      switchTab("shots");
    } catch (e) { toast(e.message, true); }
  }

  // M3-05：捨棄 proposal——狀態持久化在 turn（discarded_receipts），重開對話不再出現操作按鈕
  async function discardProposal(turnId, types) {
    try {
      await api(`/api/director/projects/${S.dp.id}/conversations/${S.activeConv}/turns/${turnId}/discard`,
        { method: "POST", body: JSON.stringify({ types }) });
      toast(`${T("dv3.discarded")}: ${types.join(", ") || "—"}`);
      await openConv(S.activeConv);
    } catch (e) { toast(e.message, true); }
  }

  // ---- tabs
  function switchTab(tab) {
    S.tab = tab;
    document.querySelectorAll("#dv3-tabs [data-tab]").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
    for (const pane of document.querySelectorAll(".dv3-pane")) pane.classList.add("hidden");
    $(`dv3-pane-${tab}`).classList.remove("hidden");
    if (tab === "script") renderScript();
    if (tab === "shots") renderShots();
    if (tab === "cast") renderCast();
    if (tab === "preview") renderPreview();
    if (tab === "import") renderReceipts();
    if (tab === "diff") initDiff();
  }

  // ---- singleton patch（autosave；409 → 衝突對話框沿 Workbench）
  async function patchProject(patch, stateId, after) {
    try {
      const r = await api(`/api/director/projects/${S.dp.id}`,
        { method: "PATCH", body: JSON.stringify({ ...patch, expected_revision: S.rev }) });
      S.dp = r.project; S.rev = r.project.rev;
      saveState(stateId, T("dv3.saved"));
      setTimeout(() => saveState(stateId, ""), 1500);
      renderInfo();
      if (after) after(r.project);
    } catch (e) {
      if (e.status === 409) handleConflict(stateId);
      else { saveState(stateId, T("dv3.saveFailed")); toast(e.message, true); }
    }
  }
  function handleConflict(stateId) {
    // 409：本機編輯快照到 localStorage，二選一（沿 Workbench handleConflict）
    if (S.dp) { try { localStorage.setItem(`reach.dv3.draft.${S.dp.id}`, JSON.stringify({ drafts: S.drafts, at: Date.now() })); } catch {} }
    dialog({
      title: T("dv3.conflict"),
      bodyHtml: `<p style="margin:0 0 6px;font-size:13px">${esc(T("dv3.conflictBody"))}</p>
        <p class="muted" style="font-size:12px;margin:0">${esc(T("dv3.conflictHint"))}</p>`,
      okText: T("dv3.loadLatest"),
      onOk: async (mask, close) => { close(); await openProject(S.dp.id); toast(T("dv3.loadedLatest")); },
    });
  }
  const debounced = (fn, ms = 600) => { clearTimeout(S.saveT); S.saveT = setTimeout(fn, ms); };

  function renderScript() {
    $("dv3-script-format").value = (S.dp.script && S.dp.script.format) || "script_v1";
    $("dv3-script-body").value = (S.dp.script && S.dp.script.body) || "";
    $("dv3-script-rev").textContent = `rev ${S.rev}`;
    saveState("dv3-script-state", "");
  }
  function onScriptInput() {
    saveState("dv3-script-state", T("dv3.unsaved"));
    debounced(() => {
      const body = $("dv3-script-body").value;
      const prov = (S.dp.script && S.dp.script.provenance) || { kind: "creative" };
      patchProject({ script: { format: $("dv3-script-format").value || "script_v1", body, provenance: prov } },
        "dv3-script-state");
    });
  }

  // ---- shots
  function renderShots() {
    const box = $("dv3-shots"); box.innerHTML = "";
    const shots = S.dp.shots || [];
    if (!shots.length) box.innerHTML = `<p class="muted">${esc(T("dv3.noShots"))}</p>`;
    for (const s of shots) {
      const card = document.createElement("div"); card.className = "card dv3-shot";
      card.innerHTML = `
        <div class="dv3-shot-head"><strong>${esc(s.shot_id)}</strong>
          <span class="muted">rev ${s.revision ?? 0}${s.provenance && s.provenance.origin === "ai_chat" ? " · " + esc(T("dv3.fromAI")) : ""}</span></div>
        <label class="dv3-field"><span>${esc(T("dv3.fTitle"))}</span><input data-k="title" value="${esc(s.title || "")}"></label>
        <label class="dv3-field"><span>${esc(T("dv3.fSeconds"))}</span><input data-k="duration_estimate" value="${esc(s.duration_estimate || "")}" placeholder="5/1"></label>
        <label class="dv3-field"><span>${esc(T("dv3.fCamera"))}</span><input data-k="camera" value="${esc(typeof s.camera === "object" && s.camera ? (s.camera.notes || "") : (s.camera || ""))}"></label>
        <label class="dv3-field"><span>${esc(T("dv3.fPrompt"))}</span><textarea data-k="prompt" rows="2">${esc(s.prompt || "")}</textarea></label>
        <label class="dv3-field"><span>${esc(T("dv3.fDesc"))}</span><textarea data-k="description" rows="2">${esc(s.description || "")}</textarea></label>
        ${s.provenance && s.provenance.kind === "fact" && !s.provenance.fact_confirmed
          ? `<button type="button" class="ghost small" data-confirm>${esc(T("dv3.confirmFact"))}</button>` : ""}
        ${s.provenance && s.provenance.fact_confirmed
          ? `<span class="chip ok">${esc(T("dv3.factConfirmed"))} ${esc(fmt(s.provenance.fact_confirmed.at))}</span>` : ""}
        <button type="button" class="ghost small btn-danger" data-del>${esc(T("dv3.delShot"))}</button>`;
      card.querySelectorAll("[data-k]").forEach((inp) => {
        inp.addEventListener("input", () => {
          saveState("dv3-shots-state", T("dv3.unsaved"));
          debounced(() => saveShot(s.shot_id, card));
        });
      });
      card.querySelector("[data-del]").onclick = async () => {
        try {
          await api(`/api/director/projects/${S.dp.id}/entities/shots/${s.shot_id}?expected_revision=${s.revision ?? 0}`,
                    { method: "DELETE" });
          await openProject(S.dp.id);
        } catch (e) { toast(e.message, true); }
      };
      const cf = card.querySelector("[data-confirm]");
      if (cf) cf.onclick = async () => {
        try {
          await api(`/api/director/projects/${S.dp.id}/facts/shots/${s.shot_id}/confirm`,
                    { method: "POST", body: JSON.stringify({ expected_revision: s.revision ?? 0 }) });
          toast(T("dv3.factOk")); await openProject(S.dp.id);
        } catch (e) { toast(e.message, true); }
      };
      box.appendChild(card);
    }
  }
  async function saveShot(shotId, card) {
    const cur = (S.dp.shots || []).find((s) => s.shot_id === shotId);
    if (!cur) return;
    const patch = { ...cur };
    card.querySelectorAll("[data-k]").forEach((inp) => {
      patch[inp.dataset.k] = inp.dataset.k === "camera"
        ? (inp.value.trim() ? { notes: inp.value } : {})  // V3 camera 是物件（schema）
        : inp.value;
    });
    try {
      await api(`/api/director/projects/${S.dp.id}/entities/shots/${shotId}`,
        { method: "PUT", body: JSON.stringify({ ...patch, expected_revision: cur.revision ?? 0 }) });
      saveState("dv3-shots-state", T("dv3.saved"));
      setTimeout(() => saveState("dv3-shots-state", ""), 1500);
      S.dp = (await api(`/api/director/projects/${S.dp.id}`)).project; S.rev = S.dp.rev;
      renderInfo();
    } catch (e) {
      if (e.status === 409) handleConflict("dv3-shots-state");
      else { saveState("dv3-shots-state", T("dv3.saveFailed")); toast(e.message, true); }
    }
  }
  function addShot() {
    dialog({
      title: T("dv3.addShot"),
      bodyHtml: `<label class="dv3-field"><span>${esc(T("dv3.fTitle"))}</span><input name="title" required></label>
        <label class="dv3-field"><span>${esc(T("dv3.fPrompt"))}</span><textarea name="prompt" rows="2"></textarea></label>`,
      okText: T("dv3.create"),
      onOk: async (mask, close) => {
        await api(`/api/director/projects/${S.dp.id}/entities/shots/new`,
          { method: "PUT", body: JSON.stringify({ title: mask.querySelector("[name=title]").value,
                                                  prompt: mask.querySelector("[name=prompt]").value }) });
        close(); await openProject(S.dp.id); switchTab("shots");
      },
    });
  }

  // ---- characters / scenes
  function renderCast() {
    const box = $("dv3-cast"); box.innerHTML = "";
    const renderList = (key, entityLabel) => {
      const items = S.dp[key] || [];
      const h = document.createElement("h4"); h.textContent = `${entityLabel} (${items.length})`;
      box.appendChild(h);
      for (const e of items) {
        const card = document.createElement("div"); card.className = "card dv3-entity";
        const idf = key === "characters" ? "character_id" : "scene_id";
        const fields = key === "characters"
          ? [["name", T("dv3.fName")], ["description", T("dv3.fDesc")], ["appearance", T("dv3.fAppear")], ["personality", T("dv3.fPersona")], ["costume", T("dv3.fCostume")]]
          : [["name", T("dv3.fName")], ["location", T("dv3.fLocation")], ["time_of_day", T("dv3.fTime")], ["description", T("dv3.fDesc")]];
        card.innerHTML = `<div class="dv3-shot-head"><strong>${esc(e[idf])}</strong>
            <span class="muted">rev ${e.revision ?? 0}</span></div>`
          + fields.map(([k, label]) =>
              `<label class="dv3-field"><span>${esc(label)}</span><input data-k="${k}" value="${esc(e[k] || "")}"></label>`).join("")
          + `<button type="button" class="ghost small" data-tpl>${esc(T("dv3.tplSave"))}</button>`;
        card.querySelectorAll("[data-k]").forEach((inp) => {
          inp.addEventListener("input", () => {
            saveState("dv3-cast-state", T("dv3.unsaved"));
            debounced(() => saveEntity(key, idf, e[idf], card));
          });
        });
        card.querySelector("[data-tpl]").onclick = () => saveAsTemplate(key === "characters" ? "character" : "visual_bible", e);
        box.appendChild(card);
      }
    };
    renderList("characters", T("dv3.tabCastChars"));
    renderList("scenes", T("dv3.tabCastScenes"));
    if (!(S.dp.characters || []).length && !(S.dp.scenes || []).length) {
      box.innerHTML = `<p class="muted">${esc(T("dv3.noCast"))}</p>`;
    }
  }
  async function saveEntity(key, idf, id, card) {
    const cur = (S.dp[key] || []).find((e) => e[idf] === id);
    if (!cur) return;
    const patch = { ...cur };
    card.querySelectorAll("[data-k]").forEach((inp) => { patch[inp.dataset.k] = inp.value; });
    try {
      await api(`/api/director/projects/${S.dp.id}/entities/${key}/${id}`,
        { method: "PUT", body: JSON.stringify({ ...patch, expected_revision: cur.revision ?? 0 }) });
      saveState("dv3-cast-state", T("dv3.saved"));
      setTimeout(() => saveState("dv3-cast-state", ""), 1500);
      S.dp = (await api(`/api/director/projects/${S.dp.id}`)).project; S.rev = S.dp.rev;
    } catch (e) {
      if (e.status === 409) handleConflict("dv3-cast-state");
      else { saveState("dv3-cast-state", T("dv3.saveFailed")); toast(e.message, true); }
    }
  }
  function addEntity(key) {
    dialog({
      title: key === "characters" ? T("dv3.addChar") : T("dv3.addScene"),
      bodyHtml: `<label class="dv3-field"><span>${esc(T("dv3.fName"))}</span><input name="name" required></label>
        <label class="dv3-field"><span>${esc(T("dv3.fDesc"))}</span><textarea name="description" rows="2"></textarea></label>`,
      okText: T("dv3.create"),
      onOk: async (mask, close) => {
        await api(`/api/director/projects/${S.dp.id}/entities/${key}/new`,
          { method: "PUT", body: JSON.stringify({ name: mask.querySelector("[name=name]").value,
                                                  description: mask.querySelector("[name=description]").value }) });
        close(); await openProject(S.dp.id); switchTab("cast");
      },
    });
  }

  // ---- preview
  function renderPreview() {
    const shots = S.dp.shots || [];
    const total = shots.reduce((acc, s) => {
      const m = String(s.duration_estimate || "").match(/^(\d+(?:\.\d+)?)/);
      return acc + (m ? parseFloat(m[1]) : 0);
    }, 0);
    $("dv3-preview").innerHTML = `
      <h3>${esc(S.dp.title || "")}</h3>
      <p class="muted">${esc(T("dv3.cardShots"))} ${shots.length} · ${esc(T("dv3.estTotal"))} ${Math.round(total * 10) / 10}s · ${esc(T("dv3.cardChars"))} ${(S.dp.characters || []).length} · ${esc(T("dv3.scenesN"))} ${(S.dp.scenes || []).length}</p>
      <pre class="dv3-script-view">${esc((S.dp.script && S.dp.script.body) || T("dv3.noScript"))}</pre>
      <ol class="dv3-shotlist">${shots.map((s) => `<li><strong>${esc(s.title || s.shot_id)}</strong> — ${esc(s.description || s.prompt || "")}</li>`).join("")}</ol>`;
  }

  // ---- import
  async function renderReceipts() {
    const box = $("dv3-receipts");
    const receipts = S.dp.import_receipts || {};
    const rows = Object.values(receipts);
    if (!rows.length) { box.innerHTML = `<p class="muted">${esc(T("dv3.noImports"))}</p>`; return; }
    box.innerHTML = rows.map((r) => `<div class="card dv3-receipt">
      <strong>${esc(r.import_id || r.at || "")}</strong>
      <p class="muted">${esc(JSON.stringify(r.summary || r).slice(0, 400))}</p></div>`).join("");
  }
  async function runImport(ev) {
    ev.preventDefault();
    const zip = $("dv3-import-zip").files[0];
    const jsonText = $("dv3-import-json").value.trim();
    const dry = $("dv3-import-dry").checked ? "?dry_run=true" : "";
    try {
      let r;
      if (zip) {
        const fd = new FormData();
        fd.append("package", zip);
        if (S.rev != null) fd.append("expected_revision", S.rev);
        if (dry) fd.append("dry_run", "true");
        const res = await fetch(`/api/director/projects/${S.dp.id}/import`,
          { method: "POST", body: fd, headers: { "X-Requested-With": "fetch" } });
        r = await res.json();
        if (!res.ok) throw new Error(r.error || `HTTP ${res.status}`);
      } else if (jsonText) {
        const pkg = JSON.parse(jsonText);
        r = await api(`/api/director/projects/${S.dp.id}/import${dry}`,
          { method: "POST", body: JSON.stringify({ package: pkg, expected_revision: S.rev }) });
      } else { toast(T("dv3.importEmpty"), true); return; }
      if (r.warnings && r.warnings.length) toast(`${T("dv3.importWarn")}: ${r.warnings.join("；").slice(0, 200)}`, true);
      else toast(T("dv3.imported"));
      await openProject(S.dp.id); switchTab("import");
    } catch (e) { toast(e.message, true); }
  }

  // ---- diff
  function initDiff() {
    const sel = $("dv3-diff-entity");
    const opts = [["script", T("dv3.tabScript")]];
    for (const s of S.dp.shots || []) opts.push([`shots:${s.shot_id}`, `${T("dv3.tabShots")} · ${s.title || s.shot_id}`]);
    for (const c of S.dp.characters || []) opts.push([`characters:${c.character_id}`, `${T("dv3.tabCastChars")} · ${c.name || c.character_id}`]);
    for (const sc of S.dp.scenes || []) opts.push([`scenes:${sc.scene_id}`, `${T("dv3.tabCastScenes")} · ${sc.name || sc.scene_id}`]);
    sel.innerHTML = opts.map(([v, label]) => `<option value="${esc(v)}">${esc(label)}</option>`).join("");
    $("dv3-diff-table").innerHTML = "";
  }
  async function runDiff() {
    const val = $("dv3-diff-entity").value;
    const [etype, eid] = val.includes(":") ? val.split(":") : [val, val];
    const a = $("dv3-diff-a").value || "0";
    const b = $("dv3-diff-b").value;
    const qs = new URLSearchParams({ rev_a: a });
    if (b !== "" && b != null) qs.set("rev_b", b);
    try {
      const r = await api(`/api/director/projects/${S.dp.id}/diff/${etype}/${eid}?${qs}`);
      const rows = r.diff || [];
      $("dv3-diff-table").innerHTML = `<tr><th>${esc(T("dv3.fField"))}</th><th>A</th><th>B</th></tr>` +
        (rows.length
          ? rows.map((d) => `<tr><td>${esc(d.field)}</td><td>${esc(JSON.stringify(d.old) || "—")}</td><td>${esc(JSON.stringify(d.new) || "—")}</td></tr>`).join("")
          : `<tr><td colspan="3" class="muted">${esc(T("dv3.noDiff"))}</td></tr>`);
    } catch (e) { toast(e.message, true); }
  }

  // ---- 範本（workspace）
  async function loadTemplates() {
    const ul = $("dv3-tpl-list"); ul.innerHTML = "";
    if (!S.dp.workspace_id) { ul.innerHTML = `<li class="muted">${esc(T("dv3.noWs"))}</li>`; return; }
    try {
      const rows = (await api(`/api/workspaces/${S.dp.workspace_id}/templates`)).templates || [];
      if (!rows.length) { ul.innerHTML = `<li class="muted">${esc(T("dv3.noTemplates"))}</li>`; return; }
      for (const row of rows) {
        const li = document.createElement("li");
        li.innerHTML = `<span>${esc(row.name)} <span class="muted">(${esc(row.kind)})</span></span>`;
        const b = document.createElement("button"); b.type = "button"; b.className = "ghost small";
        b.textContent = T("dv3.applyTpl");
        b.onclick = async () => {
          try {
            await api(`/api/templates/${row.id}/apply`, { method: "POST", body: JSON.stringify({ dp_id: S.dp.id }) });
            toast(T("dv3.appliedTpl")); await openProject(S.dp.id);
          } catch (e) { toast(e.message, true); }
        };
        const del = document.createElement("button"); del.type = "button"; del.className = "ghost small btn-danger";
        del.textContent = "✕";
        del.onclick = async () => {
          try { await api(`/api/templates/${row.id}`, { method: "DELETE" }); loadTemplates(); }
          catch (e) { toast(e.message, true); }
        };
        li.appendChild(b); li.appendChild(del);
        ul.appendChild(li);
      }
    } catch (e) { ul.innerHTML = `<li class="muted">—</li>`; }
  }
  function saveAsTemplate(kind, entity) {
    dialog({
      title: T("dv3.tplSave"),
      bodyHtml: `<label class="dv3-field"><span>${esc(T("dv3.tplName"))}</span><input name="name" required></label>`,
      okText: T("dv3.tplSave"),
      onOk: async (mask, close) => {
        const name = mask.querySelector("[name=name]").value.trim();
        if (!name) throw new Error(T("dv3.needTitle"));
        if (!S.dp.workspace_id) throw new Error(T("dv3.noWs"));
        const payload = kind === "character" ? entity : (S.dp.visual_bible || entity);
        await api(`/api/workspaces/${S.dp.workspace_id}/templates`,
          { method: "POST", body: JSON.stringify({ kind, name, payload }) });
        close(); toast(T("dv3.tplSaved")); loadTemplates();
      },
    });
  }

  // ---- SKL-01：匯入 S3 分鏡（貼上 → 解析預覽 → 套用）
  function importStoryboardDialog(dpId) {
    const isNew = dpId === "new";
    const d = dialog({
      title: T("dv3.sbTitle"),
      bodyHtml: `${isNew ? `<label class="dv3-field"><span>${esc(T("dv3.projTitle"))}</span><input name="title" placeholder="${esc(T("dv3.projTitlePh"))}"></label>` : ""}
        <label class="dv3-field"><span>${esc(T("dv3.sbLabel"))}</span><textarea name="text" rows="12" placeholder="${esc(T("dv3.sbPh"))}"></textarea></label>`,
      okText: T("dv3.sbPreview"),
      onOk: async (mask) => {
        const text = mask.querySelector("[name=text]").value;
        if (!text.trim()) throw new Error(T("dv3.sbNeedText"));
        const payload = { proposal_text: text, dry_run: true };
        if (isNew) payload.title = (mask.querySelector("[name=title]")?.value || "").trim();
        else payload.expected_revision = S.rev;
        const prev = await api(`/api/director/projects/${dpId}/storyboard-import`,
          { method: "POST", body: JSON.stringify(payload) });
        const counts = prev.counts || {};
        const summary = Object.keys(counts).length
          ? Object.entries(counts).map(([k, v]) => `${esc(T(`dv3.type.${k}`))} × ${v}`).join(" · ")
          : esc(T("dv3.sbEmpty"));
        const conflicts = prev.conflicts || [];
        const body = mask.querySelector(".wb-pop-body");
        body.innerHTML = `<p style="margin:0 0 6px;font-size:13px">${esc(T("dv3.sbPrevIntro"))}</p>
          <p style="margin:0 0 6px;font-size:13px"><strong>${summary}</strong></p>
          ${conflicts.length ? `<p class="muted" style="font-size:12px;margin:0">${esc(T("dv3.sbConflicts"))}：${conflicts.length}</p>` : ""}`;
        const foot = mask.querySelector(".wb-pop-f");
        const okBtn = foot.querySelector("[data-ok]");
        okBtn.textContent = T("dv3.sbApply");
        okBtn.disabled = false;  // dialog() 外層 onOk 停用後不再恢復——預覽換手動作要重開
        okBtn.onclick = async (e) => {
          const btn = e.target; btn.disabled = true;
          try {
            const out = await api(`/api/director/projects/${dpId}/storyboard-import`,
              { method: "POST", body: JSON.stringify({ ...payload, dry_run: false }) });
            d.close();
            if (isNew) { location.href = `/director/${out.project_id}`; return; }
            toast(`${T("dv3.sbDone")}（rev ${out.rev}）`);
            openProject(dpId);
          } catch (err) { toast(err.message || String(err), true); btn.disabled = false; }
        };
      },
    });
  }

  // ---- mobile 抽屜
  function setMview(view) {
    document.querySelectorAll("#dv3-mobile-nav [data-mview]").forEach((b) => b.classList.toggle("on", b.dataset.mview === view));
    const ws = $("dv3-ws");
    ws.dataset.mview = view;
  }

  // ---- ③ Creative Composer（第一層＝導演自有模式；gen_mode 隱藏＝D7；V3 不補讀 gen_mode）
  let CCP = null;
  const MODE_IDS = ["original", "adapt", "direct"];
  function ccpLabels() {
    return {
      tabNames: { original: T("dv3.modeOriginal"), adapt: T("dv3.modeAdapt"), direct: T("dv3.modeDirect") },
      placeholder: { original: T("dv3.inputPh"), adapt: T("dv3.inputPh"), direct: T("dv3.inputPh") },
      est: "",
      skillBtn: ["Skill", "Skill 選用（P1）"],
    };
  }
  function mountComposer() {
    if (!window.ReachComposer || !$("dv3-ccomp") || CCP) return;
    CCP = window.ReachComposer.mount($("dv3-ccomp"), {
      cfg: {},
      tabs: MODE_IDS.map((id) => ({ id })),
      kinds: { original: "text", adapt: "text", direct: "text" },
      modelKinds: ["text"],
      l2: { manage: false, hideWhenEmpty: true },   // 沒有附件不顯示素材列；有附件才出現
      l4: { style: false, camera: false },
      params: false,
      minRows: 2, maxRows: 6,   // 輸入區預設 2 行、自動長高上限 6 行
      validate: (m, s) => !!((s.text || "").trim()),
      onSubmit: (mode, s) => sendMessage(mode, s),
      labels: ccpLabels(),
    });
    try {
      const saved = localStorage.getItem("reach.dv3.model");
      if (saved) { const [providerId, modelId] = saved.split("|"); if (providerId && modelId) CCP.setModels({ text: { providerId, modelId } }); }
    } catch {}
    window.REACH && REACH.onLang && REACH.onLang(() => CCP && CCP.setLabels(ccpLabels()));
    api("/api/config").then((cfg) => CCP && CCP.refresh(cfg)).catch(() => {});
  }

  // ---- 入口
  document.addEventListener("DOMContentLoaded", () => {
    const m = location.pathname.match(DP_ID_RE);
    $("dv3-new").onclick = newProjectDialog;
    $("dv3-import-legacy").onclick = fromLegacyDialog;
    $("dv3-import-sb").onclick = () => importStoryboardDialog("new");
    $("dv3-import-sb-ws").onclick = () => importStoryboardDialog(S.dp ? S.dp.id : "new");
    $("dv3-back").onclick = () => { location.href = "/director"; };
    // UI-IMMERSIVE R4：導覽按鈕已移 topbar crumb（id 不變，e2e ⑫ 鍵盤導航沿用）
    $("dv3-go-home").onclick = () => { location.href = "/"; };
    $("dv3-go-list").onclick = () => { location.href = "/director"; };
    $("dv3-conv-new").onclick = newConvDialog;
    mountComposer();
    document.querySelectorAll("#dv3-tabs [data-tab]").forEach((b) => { b.onclick = () => switchTab(b.dataset.tab); });
    document.querySelectorAll("#dv3-mobile-nav [data-mview]").forEach((b) => { b.onclick = () => setMview(b.dataset.mview); });
    $("dv3-script-body").addEventListener("input", onScriptInput);
    $("dv3-shot-add").onclick = addShot;
    $("dv3-char-add").onclick = () => addEntity("characters");
    $("dv3-scene-add").onclick = () => addEntity("scenes");
    $("dv3-import-form").addEventListener("submit", runImport);
    $("dv3-diff-run").onclick = runDiff;
    $("dv3-tpl-save-char").onclick = () => {
      const chars = S.dp && S.dp.characters || [];
      if (!chars.length) { toast(T("dv3.noCast"), true); return; }
      saveAsTemplate("character", chars[0]);
    };
    $("dv3-tpl-save-vb").onclick = () => {
      if (!S.dp || !S.dp.visual_bible) { toast(T("dv3.noVb"), true); return; }
      saveAsTemplate("visual_bible", null);
    };
    if (m) openProject(m[1]); else renderList();
  });
})();
