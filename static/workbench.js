// Skill 工作台：左對話（含 AI 提問卡）、右作品編輯器（劇本／分鏡表）
// 資訊架構：Project（專案）／Session（Skill 工作階段）／Work（作品名稱＝session.title）／Skill（創作技能）
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const st = { pid: null, sid: null, ss: null, cfg: null, tab: "script", edit: false, editShot: null, busy: false, ask: null, saveT: null,
               projects: [], suggestIgnore: new Set(), mode: "dual", swap: false, split: 400, view: "card", openMode: "current",
               dirty: false, pendingPatch: null, chatModel: "" };
  const store = { get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} } };

  function toast(msg, isErr = false) {
    const t = document.createElement("div"); t.className = "toast" + (isErr ? " err" : ""); t.textContent = msg;
    document.body.appendChild(t); setTimeout(() => t.remove(), 4000);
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
      const err = new Error((body && body.error) || `HTTP ${res.status}`);
      err.status = res.status; err.body = body;
      throw err;
    }
    return body;
  }
  function handleConflict(err) {
    // 409：先把本地草稿（劇本/分鏡）快照到 localStorage，再讓使用者二選一
    let latest = null;
    try { latest = (err && err.body && err.body.session) || null; } catch {}
    if (st.ss && st.sid) {
      const draft = {};
      if (typeof st.ss.script === "string" && st.ss.script) draft.script = st.ss.script;
      if (Array.isArray(st.ss.shots) && st.ss.shots.length) draft.shots = st.ss.shots;
      if (Object.keys(draft).length) {
        try { store.set(`reach.wb.draft.${st.sid}`, { ...draft, at: Date.now() }); } catch {}
      }
    }
    const d = dialog({
      title: "內容衝突",
      okText: "載入最新版",
      bodyHtml: `<p style="margin:0 0 6px;font-size:13px">此工作階段已在其他分頁更新，你的本機編輯已先備份到這台瀏覽器（<code>reach.wb.draft.${esc(st.sid || "")}</code>）。要以哪一版為準？</p>
        <p class="muted" style="font-size:12px;margin:0">「載入最新版」＝放棄本機編輯、以其他分頁的內容為準；「保留我的草稿」＝以本機內容為準，下次儲存時覆蓋過去。</p>
        <div class="wb-pop-f" style="justify-content:flex-start"><button type="button" class="small btn-danger" data-keep>保留我的草稿</button></div>`,
      onOk: async (close) => {
        close();
        await openSession(st.sid, { flush: false });
        toast("已載入最新版；你的草稿已備份。");
      },
    });
    d.el.querySelector("[data-keep]").onclick = async () => {
      if (latest && typeof latest.rev === "number") { st.ss.rev = latest.rev; }
      clearTimeout(st.saveT); st.saveT = null; st.pendingPatch = null; st.dirty = false;
      setSaveState(null);  // 保留本機版＝沒有未送出的變更，header 不該殘留「未儲存變更…」
      d.close();
      toast("已保留你的草稿（下次儲存將以此為準）");
      updateHeader();
    };
  }
  async function putSession(patch) {
    const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}`, { method: "PUT", body: JSON.stringify({ ...patch, rev: st.ss && st.ss.rev }) });
    st.ss.rev = r.session.rev;
    st.ss.updated = r.session.updated;
    if ("script" in patch) st.ss.script = r.session.script;
    if ("shots" in patch) st.ss.shots = r.session.shots;
    if ("title" in patch) st.ss.title = r.session.title;
    if ("gen_mode" in patch) st.ss.gen_mode = r.session.gen_mode;
    if ("models" in patch) st.ss.models = r.session.models;
    syncSessionToComposer();
    return r;
  }
  // ---- 未儲存變更追蹤：save()/putShots() 記下最新 patch，導航前 flush 同步送出（防 5a 遺失）
  function rememberPending(patchFn) { st.pendingPatch = patchFn; st.dirty = true; setSaveState("未儲存變更…"); }
  function hasPendingSave() { return !!st.saveT && !!st.pendingPatch; }
  async function flushPendingSave() {
    if (!hasPendingSave()) return false;
    clearTimeout(st.saveT); st.saveT = null;
    const patchFn = st.pendingPatch; st.pendingPatch = null;
    try {
      await putSession(patchFn());
      st.dirty = false;
      setSaveState("已儲存"); setTimeout(() => setSaveState(null), 1600);
      return true;
    } catch (e) {
      st.pendingPatch = patchFn;  // 放回，之後可重試
      if (e.status === 409) toast("衝突：最新內容已由其他分頁更新；你的編輯仍在畫面上。", true);
      else toast(e.message, true);
      return false;
    }
  }
  function md(src) {
    const blocks = String(src || "").split(/```/);
    return blocks.map((b, i) => {
      if (i % 2) return `<pre><code>${esc(b.replace(/^[a-z]*\n/i, ""))}</code></pre>`;
      const lines = esc(b).split("\n"); let html = "", list = false;
      const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
      for (const ln of lines) {
        const h = ln.match(/^(#{1,6})\s+(.*)/), li = ln.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/);
        if (li) { if (!list) { html += "<ul>"; list = true; } html += `<li>${inline(li[1])}</li>`; continue; }
        if (list) { html += "</ul>"; list = false; }
        if (h) { const lv = Math.min(6, h[1].length + 2); html += `<h${lv}>${inline(h[2])}</h${lv}>`; }
        else if (/^\s*>\s?/.test(ln)) html += `<p class="muted">${inline(ln.replace(/^\s*&gt;\s?/, ""))}</p>`;
        else if (ln.trim()) html += `<p>${inline(ln)}</p>`;
      }
      if (list) html += "</ul>";
      return html;
    }).join("");
  }
  const modelName = (v) => (v || "").split("|")[1] || "";
  const projTitle = (pid) => (st.projects.find((p) => p.id === (pid || st.pid)) || {}).title || "—";
  // 分鏡卡縮圖／「產圖」按鈕；縮圖是卡片上的亮點，按鈕維持安靜的描邊樣式。點縮圖可就地展開該鏡編輯欄位。
  const shotImgHtml = (x, i) => x.image
    ? `<img src="/media/${st.pid}/${esc(x.image)}" alt="" loading="lazy" data-editimg="${i}" title="點擊編輯此分鏡"><button type="button" class="ghost small wb-shot-gen" data-gen="${i}">重新產圖</button>`
    : `<span class="wb-shot-img-ph" data-editimg="${i}" title="點擊編輯此分鏡">分鏡圖</span><button type="button" class="ghost small wb-shot-gen" data-gen="${i}">產圖</button>`;

  // ---------------------------------------------------------------- Dialog（共用）
  function dialog({ title, bodyHtml, okText = "確認", okClass = "", onOk, onCancel }) {
    const mask = document.createElement("div"); mask.className = "wb-mask";
    mask.innerHTML = `<div class="wb-pop card" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <h3>${esc(title)}</h3><div class="wb-pop-body">${bodyHtml}</div>
      <div class="wb-pop-err" hidden></div>
      <div class="wb-pop-f"><button type="button" class="ghost small" data-cancel>取消</button>
      <button type="button" class="small ${okClass}" data-ok>${esc(okText)}</button></div></div>`;
    document.body.appendChild(mask);
    const err = mask.querySelector(".wb-pop-err");
    const close = () => { mask.remove(); document.removeEventListener("keydown", key); };
    const key = (e) => { if (e.key === "Escape") { close(); onCancel && onCancel(); } };
    document.addEventListener("keydown", key);
    mask.addEventListener("click", (e) => { if (e.target === mask) { close(); onCancel && onCancel(); } });
    mask.querySelector("[data-cancel]").onclick = () => { close(); onCancel && onCancel(); };
    mask.querySelector("[data-ok]").onclick = async (e) => {
      const btn = e.currentTarget;
      try { await onOk(close, btn); } catch (ex) { err.textContent = ex.message || String(ex); err.hidden = false; }
    };
    const first = mask.querySelector("input, select, textarea"); first && first.focus();
    return { el: mask, close };
  }

  // ---------------------------------------------------------------- Header（專案／工作階段切換＋作品名稱＋狀態）
  const STATUS_TXT = { DRAFT: "草稿", IN_REVIEW: "審核中", APPROVED: "已核准", SUPERSEDED: "已取代" };
  function updateHeader() {
    if (st.pid) $("#wb-project").value = st.pid;
    if (st.ss) $("#wb-session").value = st.sid;
    $("#wb-work-name").textContent = st.ss ? (st.ss.title || "未命名作品") : "—";
    const p = st.projects.find((x) => x.id === st.pid);
    const cp = $("#wb-crumb-project");
    cp.textContent = p ? p.title : "—";
    cp.href = p ? `/studio?pid=${encodeURIComponent(p.id)}` : "/studio";
    const meta = $("#wb-doc-meta"), stEl = $("#wb-status");
    $("#wb-skill-name").textContent = st.ss ? (st.ss.skill_name || "自由創作") : "";
    if (st.ss) {
      const doc = st.ss.document || {};
      const n = (st.ss.shots || []).length;
      const statusTxt = STATUS_TXT[doc.status] || (doc.status ? doc.status : "草稿");
      const revTxt = doc.revision ? `第 ${doc.revision} 版` : "";
      stEl.textContent = [statusTxt, revTxt, n ? `${n} 鏡` : "無分鏡"].filter(Boolean).join(" · ");
      stEl.hidden = false; meta.hidden = false;
    } else { stEl.hidden = true; meta.hidden = true; }
    const ch = $("#wb-canvas-here");
    ch.textContent = "送入 Canvas…";
    ch.disabled = !st.pid || !st.ss;
    // D 社長裁定（fix/workbench-route）：工作台「下一步」按鈕——
    // 畫布已有內容（D2：有 node output 或非空 prompt；摘要欄 canvas_has_content）→
    // 「繼續在畫布製作」直接進 /canvas；還沒有 → 「送到無限畫布」（沿用送入 Canvas 流程）。
    // viewer 可看；無內容時點擊觸發寫入 → 後端 403 → 現有 toast 顯示提示。
    const nb = $("#wb-next-step");
    if (nb) {
      const T = window.REACH?.t || ((k) => k);
      nb.textContent = (p && p.canvas_has_content) ? T("wb.continueCanvas") : T("wb.nextStep");
    }
  }

  // ---------------------------------------------------------------- 左：設定列
  function renderSets() {
    const s = st.ss;
    if (!CCP) return;
    if (!s) { CCP.setPickChip(""); return; }
    const chips = [];
    chips.push(`<span class="wb-set skill"><i>Skill</i>${esc(s.skill_name || "自由創作")}</span>`);
    if (s.models && s.models.image) chips.push(`<span class="wb-set"><i>圖片</i>${esc(modelName(s.models.image))}</span>`);
    if (s.models && s.models.video) chips.push(`<span class="wb-set"><i>影片</i>${esc(modelName(s.models.video))}</span>`);
    CCP.setPickChip(chips.join(""));
    CCP.setGenMode(s.gen_mode || "manual");
  }
  // ---------------------------------------------------------------- 左：訊息
  function renderMsgs() {
    const box = $("#wb-msgs"), s = st.ss;
    if (!s) { box.innerHTML = ""; renderAsk(); return; }
    const ms = s.messages || [];
    if (!ms.length && !st.busy) {
      box.innerHTML = `<div class="wb-empty"><b>${esc(s.skill_name || "自由創作")}</b>說說你想拍什麼：題材、片長、風格、主角…<br>資訊不夠時，AI 會先用選項問你；確定後劇本與分鏡表會出現在右邊。</div>`;
    } else {
      box.innerHTML = ms.map((m, i) => {
        if (m.role === "user") return `<div class="wb-m user">${esc(m.content)}</div>`;
        const notes = (m.updated || []).map((k) => `<button type="button" data-goto="${k}"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>已更新${k === "script" ? "劇本" : "分鏡表"}</button>`).join("");
        const answered = m.questions && m.questions.length && i < ms.length - 1;
        return `<div class="wb-m ai"><span class="wb-ai-ava" aria-hidden="true"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg></span><div class="wb-ai-body"><div class="md">${md(m.text || (m.updated && m.updated.length ? "" : m.content))}</div>
          ${m.questions && m.questions.length ? `<div class="wb-asked">已詢問 ${m.questions.length} 題${answered ? "" : "（請在下方作答）"}：${m.questions.map((q) => `<b>${esc(q.q)}</b>`).join("、")}</div>` : ""}
          ${notes ? `<div class="wb-note">${notes}</div>` : ""}</div></div>`;
      }).join("") + (st.busy ? `<div class="wb-think"><i></i>AI 正在依 Skill 思考…（長劇本可能需要 1–2 分鐘）</div>` : "");
    }
    box.querySelectorAll("[data-goto]").forEach((b) => b.onclick = () => setTab(b.dataset.goto === "script" ? "script" : "shots"));
    box.scrollTop = box.scrollHeight;
    renderAsk();
  }

  // ---------------------------------------------------------------- 左：提問卡
  function renderAsk() {
    const el = $("#wb-ask"), ms = (st.ss && st.ss.messages) || [];
    const last = ms[ms.length - 1];
    const qs = !st.busy && last && last.role === "assistant" && last.questions && last.questions.length ? last.questions : null;
    if (!qs) { el.hidden = true; st.ask = null; return; }
    if (!st.ask || st.ask.key !== last.at + qs.length) st.ask = { key: last.at + qs.length, page: 0, ans: qs.map(() => ({ pick: null, other: "" })) };
    const a = st.ask, q = qs[a.page], ans = a.ans[a.page];
    el.hidden = false;
    el.innerHTML = `<div class="wb-ask-h"><span>${esc(q.q)}</span>
        ${qs.length > 1 ? `<small><button type="button" data-pg="-1" ${a.page ? "" : "disabled"}>‹</button>${a.page + 1}/${qs.length}<button type="button" data-pg="1" ${a.page < qs.length - 1 ? "" : "disabled"}>›</button></small>` : ""}</div>
      ${q.options.map((o, i) => `<button type="button" class="wb-opt ${ans.pick === i ? "on" : ""}" data-o="${i}"><em>${i + 1}</em>${esc(o)}</button>`).join("")}
      <div class="wb-opt ${ans.pick === -1 ? "on" : ""}" data-o="-1"><em>${q.options.length + 1}</em><input type="text" placeholder="其它，請直接輸入" value="${esc(ans.other)}"></div>
      <div class="wb-ask-f"><button type="button" class="ghost small" id="wb-skip">忽略</button>
        <button type="button" class="small" id="wb-go">${a.page < qs.length - 1 ? "下一題" : "繼續"}</button></div>`;
    el.querySelectorAll("button.wb-opt").forEach((b) => b.onclick = () => { ans.pick = +b.dataset.o; next(); });
    const inp = el.querySelector("input");
    inp.onfocus = () => { ans.pick = -1; el.querySelectorAll(".wb-opt").forEach((x) => x.classList.toggle("on", x.dataset.o === "-1")); };
    inp.oninput = () => { ans.other = inp.value; };
    inp.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); next(); } };
    el.querySelectorAll("[data-pg]").forEach((b) => b.onclick = () => { a.page += +b.dataset.pg; renderAsk(); });
    $("#wb-skip").onclick = () => send("先略過這些問題，請用合理的假設直接產出劇本與分鏡表，並標註你做了哪些假設。");
    $("#wb-go").onclick = next;
    function next() {
      if (a.page < qs.length - 1) { a.page++; renderAsk(); return; }
      const lines = qs.map((qq, i) => {
        const x = a.ans[i];
        const v = x.pick === -1 ? x.other.trim() : x.pick != null ? qq.options[x.pick] : "";
        return `${qq.q}\n→ ${v || "（由你決定）"}`;
      });
      send(lines.join("\n\n"));
    }
  }

  // ---------------------------------------------------------------- 送出（Creative Composer ②：送出走既有 chat API）
  async function send(text) {
    text = (text ?? (CCP ? CCP.getText() : "")).trim();
    if (!text || st.busy || !st.sid) return;
    st.busy = true; CCP && CCP.setSendDisabled(true);
    await flushPendingSave();  // 先把最後一筆編輯送出，之後的比對才有意義
    st.ss.messages = [...(st.ss.messages || []), { role: "user", content: text }];
    CCP && CCP.setText("");
    renderMsgs();
    // 記下送出時的內容；生成期間若使用者又編輯，回應後只合併 messages/rev，不覆蓋本地 script/shots
    const before = { script: st.ss.script, shots: JSON.stringify(st.ss.shots || []) };
    try {
      const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}/chat`, { method: "POST", body: JSON.stringify({ text, rev: st.ss && st.ss.rev, ...(st.chatModel ? { model: st.chatModel } : {}) }) });
      const localDirty = st.ss.script !== before.script || JSON.stringify(st.ss.shots || []) !== before.shots;
      st.ss.messages = r.session.messages;
      st.ss.rev = r.session.rev; st.ss.updated = r.session.updated;
      if (localDirty) {
        // 保留本機（生成期間使用者又編輯的內容仍在 st.ss 上，不覆蓋）
        toast("AI 已更新對話；你在生成期間的編輯已保留。");
      } else {
        st.ss.script = r.session.script; st.ss.shots = r.session.shots;
      }
      const last = st.ss.messages[st.ss.messages.length - 1];
      const editing = st.edit || st.editShot != null;
      if (editing) {  // 編輯中不強制跳轉，改在目標 tab 上提示紅點
        if (last.updated && last.updated.length) flagTabUpdate(last.updated);
        renderDoc();
      }
      else if (last.updated && last.updated.includes("shots") && !last.updated.includes("script")) setTab("shots");
      else if (last.updated && last.updated.length) setTab(st.tab === "shots" && last.updated.includes("shots") ? "shots" : "script");
      else renderDoc();
      refreshSessions();
    } catch (e) {
      if (e.status === 409 && e.body && e.body.conflict) { handleConflict(e); }
      else { st.ss.messages.pop(); CCP && CCP.setText(text); toast(e.message, true); }
    } finally { st.busy = false; CCP && CCP.setSendDisabled(false); renderMsgs(); updateHeader(); }
  }
  // AI 更新了某個 tab，但使用者正在編輯：在 tab 上掛紅點提示，使用者點過即清除
  function flagTabUpdate(keys) {
    document.querySelectorAll("#wb-tabs button").forEach((b) => {
      const k = b.dataset.tab;
      if (keys.includes(k) && k !== st.tab) b.classList.add("has-update");
    });
  }

  // ---------------------------------------------------------------- 右：作品編輯器（劇本／分鏡）
  function setTab(t) {
    st.tab = t;  // 編輯態（st.edit / st.editShot）刻意保留：切回來不丟焦點與游標
    document.querySelectorAll("#wb-tabs button").forEach((b) => { b.classList.toggle("on", b.dataset.tab === t); b.classList.remove("has-update"); b.setAttribute("aria-selected", String(b.dataset.tab === t)); });
    renderDoc();
  }
  function setSaveState(state) {
    const el = $("#wb-save-state");
    const btn = $("#wb-save-btn");
    if (!state) { el.hidden = true; if (btn) btn.hidden = true; return; }
    el.hidden = false; el.textContent = state;
    // 「未儲存變更…」時顯示手動儲存按鈕；其他狀態（已儲存／失敗）隱藏
    if (btn) btn.hidden = state !== "未儲存變更…";
  }
  function save(patch, quiet = true) {
    setSaveState("未儲存變更…");
    rememberPending(() => patch);
    clearTimeout(st.saveT);
    st.saveT = setTimeout(async () => {
      try {
        await putSession(patch);
        st.dirty = false; st.pendingPatch = null;
        setSaveState("已儲存"); setTimeout(() => setSaveState(null), 1600);
        if (!quiet) toast("已儲存");
      } catch (e) {
        if (e.status === 409) handleConflict(e);
        else { setSaveState("儲存失敗"); setTimeout(() => setSaveState(null), 2400); toast(e.message, true); }
      }
    }, 500);
  }
  function detectTitle(script) {
    const t = String(script || "");
    const m = t.match(/^#\s+(.{1,50})\s*$/m) || t.match(/^【(.{1,50})】/m);
    if (m) return m[1].replace(/[#*`]/g, "").trim();
    const first = t.split("\n").map((x) => x.trim()).find(Boolean);
    return first && first.length <= 40 && !/^[#>\-*`【]/.test(first) ? first : null;
  }
  // ---- 衝突備份草稿：409 時已把本機編輯存進 localStorage；開啟工作階段若備份與伺服器
  // 內容不同，顯示還原入口（之前是寫了沒人讀的死備份）。
  function draftBackup() {
    if (!st.sid) return null;
    try { return store.get(`reach.wb.draft.${st.sid}`, null); } catch { return null; }
  }
  function draftDiffers(b) {
    if (!b || !st.ss) return false;
    if (typeof b.script === "string" && b.script !== st.ss.script) return true;
    if (Array.isArray(b.shots) && JSON.stringify(b.shots) !== JSON.stringify(st.ss.shots || [])) return true;
    return false;
  }
  function dropDraftBackup() {
    try { localStorage.removeItem(`reach.wb.draft.${st.sid}`); } catch {}
    const el = $("#wb-draft-restore"); if (el) el.hidden = true;
  }
  function maybeShowDraftBackup() {
    const el = $("#wb-draft-restore"); if (!el) return;
    const b = draftBackup();
    if (!draftDiffers(b)) { el.hidden = true; return; }
    const at = b.at ? new Date(b.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";
    el.innerHTML = `<span>↺ 有本機備份草稿${at ? "（" + esc(at) + "）" : ""}，點此還原</span><em data-discard title="捨棄備份">✕</em>`;
    el.hidden = false;
  }
  function renderSuggest() {
    const el = $("#wb-suggest"), s = st.ss;
    const t = s && s.script ? detectTitle(s.script) : null;
    const key = s ? st.sid + "|" + t : "";
    if (!t || !s || t === s.title || st.suggestIgnore.has(key)) { el.hidden = true; return; }
    el.hidden = false;
    el.innerHTML = `<div class="wb-suggest-h">💡 AI 在劇本開頭偵測到標題，建議用作作品名稱</div>
      <div class="wb-suggest-cmp">
        <div class="wb-suggest-col"><span>Q：目前的作品名稱？</span><b>${esc(s.title || "未命名")}</b></div>
        <div class="wb-suggest-arrow" aria-hidden="true">→</div>
        <div class="wb-suggest-col new"><span>A：劇本裡的標題是…</span><b>${esc(t)}</b></div>
      </div>
      <div class="wb-suggest-note">採用只會改工作階段的作品名稱，不會變更專案名稱。</div>
      <div class="wb-suggest-f">
        <button type="button" class="ghost small" id="wb-suggest-no" aria-label="忽略建議">忽略</button>
        <button type="button" class="small" id="wb-suggest-yes">採用「${esc(t)}」</button>
      </div>`;
    $("#wb-suggest-yes").onclick = async () => { await renameTo(t); };
    $("#wb-suggest-no").onclick = () => { st.suggestIgnore.add(key); store.set("reach.wb.suggestIgnore", [...st.suggestIgnore]); renderSuggest(); };
  }
  function renderDoc() {
    const s = st.ss, body = $("#wb-doc");
    $("#wb-shot-n").textContent = s ? (s.shots || []).length : 0;
    $("#wb-edit").textContent = st.edit ? "完成" : "編輯";
    $("#wb-edit").hidden = !s;
    renderSuggest();
    if (!s) { body.innerHTML = `<div class="wb-blank"><b>尚未選擇工作階段</b>從左上角選擇專案與工作階段，或按「＋」開始。</div>`; return; }
    if (st.tab === "script") {
      if (!s.script) { body.innerHTML = `<div class="wb-blank"><b>劇本還沒產生</b>在左邊跟 AI 聊聊你的想法，<br>回答完它的提問後，劇本會出現在這裡。</div>`; return; }
      if (st.edit) {
        const ta = $("#wb-script-ta");
        if (ta && ta.value === s.script) return;  // 內容未變不重建，保留游標與焦點
        body.innerHTML = `<div class="wb-script"><textarea id="wb-script-ta">${esc(s.script)}</textarea></div>`;
        $("#wb-script-ta").oninput = (e) => { s.script = e.target.value; save({ script: s.script }); };
      } else body.innerHTML = `<div class="wb-script md">${md(s.script)}</div>`;
      return;
    }
    const shots = s.shots || [];
    if (!shots.length) { body.innerHTML = `<div class="wb-blank"><b>分鏡表還沒產生</b>劇本確定後，請 AI「依劇本拆成分鏡表」。<br>每一鏡都會附圖片提示詞與運鏡，可一鍵建立到畫布。</div>`; return; }
    const total = shots.reduce((t, x) => t + (+x.seconds || 0), 0);
    const F = (label, k, x, i, mono) => (st.edit || st.editShot === i)
      ? `<label class="wb-f"><span>${label}</span><textarea data-i="${i}" data-k="${k}" rows="${mono ? 3 : 2}">${esc(x[k])}</textarea></label>`
      : x[k] ? `<div class="wb-f"><span>${label}</span><div class="${mono ? "mono" : ""}">${esc(x[k])}</div></div>` : "";
    const num = (i) => `<span class="wb-shot-no">${String(i + 1).padStart(2, "0")}</span>`;
    const secView = (x) => `<span class="wb-shot-sec">${x.seconds} 秒</span>`;
    const shotTitle = (x, i) => esc(x.title || `分鏡 ${i + 1}`);
    const mvBtns = (x, i) => `<button type="button" data-mv="${i}:-1" title="上移" ${i ? "" : "disabled"}>↑</button><button type="button" data-mv="${i}:1" title="下移" ${i < shots.length - 1 ? "" : "disabled"}>↓</button><button type="button" data-del="${i}" title="刪除">✕</button>`;
    let inner;
    if (st.edit) {
      inner = shots.map((x, i) => `
      <div class="wb-shot">
        <div class="wb-shot-side">${num(i)}<input class="wb-sec" type="number" min="4" max="10" data-i="${i}" data-k="seconds" value="${x.seconds}" aria-label="秒數"></div>
        <div class="wb-shot-main">
          <div class="wb-shot-h"><input data-i="${i}" data-k="title" value="${shotTitle(x, i)}">${mvBtns(x, i)}</div>
          ${F("畫面", "desc", x, i)}${F("運鏡光線", "camera", x, i)}${F("圖片提示詞", "prompt", x, i, true)}${F("負面提示詞", "negative", x, i, true)}${F("影片運動", "motion", x, i, true)}
        </div>
      </div>`).join("") + `<button type="button" class="ghost" id="wb-add-shot">＋ 新增一鏡</button>`;
    } else if (st.view === "list") {
      inner = shots.map((x, i) => `<div class="wb-shot-row">${num(i)}<b>${shotTitle(x, i)}</b>${secView(x)}<span class="wb-shot-desc">${esc(x.desc || "")}</span>${x.image ? `<img class="wb-shot-row-img" src="/media/${st.pid}/${esc(x.image)}" alt="" loading="lazy">` : ""}<button type="button" class="ghost small wb-shot-gen" data-gen="${i}">${x.image ? "重新產圖" : "產圖"}</button></div>`).join("");
    } else {
      inner = shots.map((x, i) => st.editShot === i
        ? `<div class="wb-shot wb-shot-card wb-shot-edit">
            <div class="wb-shot-side">${num(i)}<input class="wb-sec" type="number" min="4" max="10" data-i="${i}" data-k="seconds" value="${x.seconds}" aria-label="秒數"></div>
            <div class="wb-shot-main">
              <div class="wb-shot-h"><input data-i="${i}" data-k="title" value="${shotTitle(x, i)}"></div>
              ${F("畫面", "desc", x, i)}${F("運鏡光線", "camera", x, i)}${F("圖片提示詞", "prompt", x, i, true)}${F("負面提示詞", "negative", x, i, true)}${F("影片運動", "motion", x, i, true)}
              <button type="button" class="ghost small" data-done="${i}">完成</button>
            </div>
            <div class="wb-shot-img" data-img="${i}">${shotImgHtml(x, i)}</div>
          </div>`
        : `<div class="wb-shot wb-shot-card">
            <div class="wb-shot-side">${num(i)}${secView(x)}</div>
            <div class="wb-shot-main">
              <div class="wb-shot-h"><b>${shotTitle(x, i)}</b></div>
              ${F("畫面", "desc", x, i)}${F("運鏡光線", "camera", x, i)}
              <button type="button" class="wb-shot-more" data-toggle="${i}" aria-expanded="false">展開提示詞</button>
              <div class="wb-shot-prompts" hidden>${F("圖片提示詞", "prompt", x, i, true)}${F("負面提示詞", "negative", x, i, true)}${F("影片運動", "motion", x, i, true)}</div>
            </div>
            <div class="wb-shot-img" data-img="${i}">${shotImgHtml(x, i)}</div>
          </div>`).join("");
    }
    body.innerHTML = `<div class="wb-shots">${st.edit ? `<div class="wb-shots-meta">共 ${shots.length} 鏡 · 約 ${total} 秒</div>` : `<div class="wb-shots-bar"><span class="wb-shots-meta">共 ${shots.length} 鏡 · 約 ${total} 秒</span><div class="wb-view" role="group" aria-label="分鏡顯示方式"><button type="button" data-view="card" class="${st.view === "card" ? "on" : ""}" aria-pressed="${st.view === "card"}">卡片</button><button type="button" data-view="list" class="${st.view === "list" ? "on" : ""}" aria-pressed="${st.view === "list"}">列表</button></div></div>`}${inner}</div>`;
    const putShots = () => { setSaveState("未儲存變更…"); rememberPending(() => ({ shots: s.shots })); clearTimeout(st.saveT); st.saveT = setTimeout(() => putSession({ shots: s.shots }).then(() => { updateHeader(); st.dirty = false; st.pendingPatch = null; setSaveState("已儲存"); setTimeout(() => setSaveState(null), 1600); }).catch((e) => { if (e.status === 409) handleConflict(e); else { setSaveState("儲存失敗"); setTimeout(() => setSaveState(null), 2400); toast(e.message, true); } }), 600); };
    if (st.edit) {
      body.querySelectorAll("[data-k]").forEach((el) => el.oninput = () => { const x = s.shots[+el.dataset.i]; x[el.dataset.k] = el.dataset.k === "seconds" ? Math.max(4, Math.min(10, +el.value || 5)) : el.value; putShots(); });
      body.querySelectorAll("[data-mv]").forEach((b) => b.onclick = () => { const [i, d] = b.dataset.mv.split(":").map(Number); [s.shots[i], s.shots[i + d]] = [s.shots[i + d], s.shots[i]]; putShots(); renderDoc(); });
      body.querySelectorAll("[data-del]").forEach((b) => b.onclick = () => { s.shots.splice(+b.dataset.del, 1); putShots(); renderDoc(); });
      $("#wb-add-shot").onclick = () => { s.shots.push({ title: `分鏡 ${s.shots.length + 1}`, seconds: 5, desc: "", camera: "", prompt: "", negative: "", motion: "" }); putShots(); renderDoc(); };
    } else {
      body.querySelectorAll("[data-editimg]").forEach((el) => el.onclick = () => { st.editShot = st.editShot === +el.dataset.editimg ? null : +el.dataset.editimg; renderDoc(); });
      body.querySelectorAll("[data-done]").forEach((b) => b.onclick = () => { st.editShot = null; renderDoc(); });
      body.querySelectorAll("[data-k]").forEach((el) => el.oninput = () => { const x = s.shots[+el.dataset.i]; x[el.dataset.k] = el.dataset.k === "seconds" ? Math.max(4, Math.min(10, +el.value || 5)) : el.value; putShots(); });
      body.querySelectorAll("[data-toggle]").forEach((b) => b.onclick = () => { const box = b.nextElementSibling; const open = box.hidden; box.hidden = !open; b.setAttribute("aria-expanded", String(open)); b.textContent = open ? "收合提示詞" : "展開提示詞"; });
      body.querySelectorAll("[data-view]").forEach((b) => b.onclick = () => { st.view = b.dataset.view; st.editShot = null; store.set("reach.wb.view", st.view); renderDoc(); });
      body.querySelectorAll("[data-gen]").forEach((b) => b.onclick = () => genShotImage(+b.dataset.gen));
    }
  }

  // ---------------------------------------------------------------- 分鏡「產圖」
  async function genShotImage(i) {
    const s = st.ss, shots = s && s.shots;
    if (!s || !shots || !shots[i]) return;
    const btn = document.querySelector(`[data-gen="${i}"]`);
    if (btn) { btn.disabled = true; btn.textContent = "產圖中…"; }
    try {
      const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}/shots/${i}/image`, { method: "POST", body: JSON.stringify({}) });
      shots[i].image = r.shot.image;
      shots[i].status = r.shot.status;
      if (typeof r.rev === "number") st.ss.rev = r.rev;
      const img = document.querySelector(`[data-img="${i}"]`);
      if (img) {
        img.innerHTML = shotImgHtml(shots[i], i);
        img.querySelector("[data-gen]").onclick = () => genShotImage(i);
        img.querySelector("[data-editimg]").onclick = () => { st.editShot = st.editShot === i ? null : i; renderDoc(); };
      }
      else renderDoc();
      toast("分鏡圖已產生");
    } catch (e) {
      if (e.status === 409) handleConflict();
      else toast(e.message, true);
      if (btn) { btn.disabled = false; btn.textContent = shots[i].image ? "重新產圖" : "產圖"; }
    }
  }

  // ---------------------------------------------------------------- 作品名稱重新命名
  async function renameTo(t) {
    t = String(t || "").trim().slice(0, 60);
    if (!t || !st.sid || t === st.ss.title) return;
    try {
      await putSession({ title: t });
      updateHeader(); renderSuggest(); refreshSessions();
      toast(`作品名稱已改為「${t}」`);
    } catch (e) { if (e.status === 409) handleConflict(); else throw e; }
  }
  $("#wb-rename").onclick = () => {
    if (!st.ss) return;
    const b = $("#wb-work-name");
    if (b.dataset.editing) return;
    b.dataset.editing = "1";
    const old = st.ss.title || "";
    const inp = document.createElement("input");
    inp.type = "text"; inp.value = old; inp.maxLength = 60;
    inp.setAttribute("aria-label", "作品名稱");
    inp.style.cssText = "font-size:15px;font-weight:700;max-width:280px";
    b.replaceWith(inp); inp.focus(); inp.select();
    const done = async (commit) => {
      delete b.dataset.editing;
      const v = inp.value.trim();
      inp.replaceWith(b);
      if (commit && v && v !== old) { try { await renameTo(v); } catch (e) { toast(e.message, true); } }
      else updateHeader();
    };
    inp.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); done(true); } if (e.key === "Escape") { e.preventDefault(); done(false); } };
    inp.onblur = () => done(true);
  };

  // ---------------------------------------------------------------- 匯出／送到畫布
  $("#wb-export").onclick = () => {
    const m = $("#wb-more-menu"); m && (m.hidden = true);
    const s = st.ss; if (!s) return;
    const shots = (s.shots || []).map((x, i) => `## 分鏡 ${i + 1}：${x.title}（${x.seconds} 秒）\n- 畫面：${x.desc}\n- 運鏡光線：${x.camera}\n- 圖片提示詞：${x.prompt}\n- 負面提示詞：${x.negative}\n- 影片運動：${x.motion}`).join("\n\n");
    const blob = new Blob([`${s.script || ""}\n\n---\n\n# 分鏡表\n\n${shots}\n`], { type: "text/markdown" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `${s.title || "skill"}-劇本分鏡.md`; a.click(); URL.revokeObjectURL(a.href);
    toast("已匯出劇本與分鏡表");
  };
  async function toProject(mode) {
    const s = st.ss, shots = (s && s.shots) || [];
    if (!shots.length) { toast("還沒有分鏡表", true); return; }
    if (mode !== "new") {
      await doToProject(mode, {});
      return;
    }
    const suggested = detectTitle(s.script);
    const defaultWork = s.title && s.title !== (s.skill_name || "自由創作") ? s.title : (suggested || s.title || "");
    const defProject = defaultWork || suggested || s.title || "";
    const d = dialog({
      title: "從此作品建立專案",
      okText: "建立專案",
      bodyHtml: `
        <label class="wb-df">作品名稱<input id="wb-d-work" value="${esc(defaultWork)}" placeholder="例：雨天的黃傘" maxlength="60"></label>
        <label class="wb-df">新專案名稱<input id="wb-d-title" value="${esc(defProject)}" placeholder="預設同作品名稱" maxlength="60"></label>
        <label class="wb-df">來源專案<input value="${esc(projTitle())}" disabled></label>
        <div class="wb-df-radios" role="radiogroup" aria-label="搬移方式">
          <label><input type="radio" name="wb-copy" value="copy" checked><div><b>複製</b>：新專案取得分鏡與劇本副本，來源專案完整保留此工作階段。（預設）</div></label>
          <label><input type="radio" name="wb-copy" value="move"><div><b>搬移</b>：此工作階段（含對話、劇本、分鏡）整組移到新專案，來源專案不再保留。</div></label>
        </div>`,
      onOk: async (close, btn) => {
        const work = $("#wb-d-work", btn.closest(".wb-pop")).value.trim();
        const title = $("#wb-d-title", btn.closest(".wb-pop")).value.trim() || work;
        if (!title) throw new Error("請填新專案名稱");
        const move = d.el.querySelector('input[name=wb-copy]:checked')?.value === "move";
        btn.disabled = true; btn.textContent = "建立中…";
        if (work && work !== s.title) { try { await renameTo(work); } catch (e) {} }
        await doToProject("new", { title, move });
        close();
      },
    });
  }
  async function doToProject(mode, extra) {
    try {
      const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}/to-project`, { method: "POST", body: JSON.stringify({ mode, ...extra }) });
      if (r.created) store.set("reach.wb.last", { pid: r.pid, sid: r.sid });
      const t = document.createElement("div"); t.className = "toast";
      if (r.updated) t.textContent = r.message || "分鏡已更新：同步到既有節點。";
      else if (r.already) t.textContent = r.message || "此作品已送過此畫布（同一版本），已略過重複節點。";
      else t.innerHTML = (r.created ? `已${r.moved ? "搬移並建立" : "複製"}專案「${esc(r.title)}」：${r.shots} 個分鏡` : `已加入 ${r.shots} 組「圖片 → 影片」節點`)
        + `　<a href="/canvas?pid=${encodeURIComponent(r.pid)}" style="color:inherit;text-decoration:underline">開啟畫布 →</a>`
        + (r.created ? `　<a href="/studio?pid=${encodeURIComponent(r.pid)}" style="color:inherit;text-decoration:underline">專案工作室 →</a>` : "");
      document.body.appendChild(t); setTimeout(() => t.remove(), 9000);
      if (r.created && r.moved) setTimeout(async () => { await flushPendingSave(); location.href = `/workbench?pid=${encodeURIComponent(r.pid)}&sid=${encodeURIComponent(r.sid)}`; }, 1500);
      else if (r.created) { await refreshProjects(); st.pid = r.pid; $("#wb-project").value = r.pid; await openSession(r.sid); }
      else { await refreshProjects(); renderDoc(); updateHeader(); }  // codex r1 P2-2：刷新摘要——canvas_has_content 翻 true，下一步按鈕切「繼續在畫布製作」
    } catch (e) { toast(e.message, true); }
  }
  // ---------------------------------------------------------------- 送入 Canvas（來源＋三目標＋預覽）
  async function sendToCanvas() {
    const s = st.ss, shots = (s && s.shots) || [];
    if (!s) { toast("請先選擇工作階段", true); return; }
    if (!shots.length) { toast("還沒有分鏡表", true); return; }
    await flushPendingSave();
    const others = st.projects.filter((p) => p.id !== st.pid);
    const otherOpts = others.map((p) => `<option value="${esc(p.id)}">${esc(p.title)}</option>`).join("");
    const doc = s.document || {};
    const statusLabel = STATUS_TXT[doc.status] || (doc.status ? doc.status : "草稿");
    const d = dialog({
      title: "送入 Canvas",
      okText: "送入 Canvas",
      bodyHtml: `
        <div class="wb-pv-src">
          <div><span>來源作品</span><b>${esc(s.title || "未命名作品")}</b></div>
          <div><span>Skill</span><b>${esc(s.skill_name || "自由創作")}</b></div>
          <div><span>狀態</span><b>${esc(statusLabel)}${doc.revision ? ` · 第 ${doc.revision} 版` : ""}</b></div>
          <div><span>分鏡</span><b>${shots.length} 鏡</b></div>
        </div>
        <div class="wb-df-radios" role="radiogroup" aria-label="目標畫布">
          <label><input type="radio" name="wb-c-target" value="current" checked><div><b>目前專案</b>：加入〈${esc(projTitle())}〉的畫布</div></label>
          <label><input type="radio" name="wb-c-target" value="other" ${others.length ? "" : "disabled"}><div><b>其他既有專案</b>
            <select id="wb-c-other" ${others.length ? "" : "disabled"} style="width:100%;margin-top:4px">${others.length ? otherOpts : `<option value="">（無其他專案）</option>`}</select></div></label>
          <label><input type="radio" name="wb-c-target" value="new"><div><b>建立新專案</b>
            <input id="wb-c-newname" placeholder="新專案名稱（預設同作品名稱）" style="width:100%;margin-top:4px" maxlength="60"></div></label>
        </div>
        <div class="wb-pv" id="wb-c-preview"><span class="muted">計算中…</span></div>`,
      onOk: async (close, btn) => {
        const mode = d.el.querySelector('input[name=wb-c-target]:checked')?.value;
        const extra = {};
        if (mode === "other") { extra.target_project_id = $("#wb-c-other", d.el).value; if (!extra.target_project_id) throw new Error("請選擇目標專案"); }
        if (mode === "new") { extra.title = $("#wb-c-newname", d.el).value.trim() || s.title || "Skill 專案"; }
        btn.disabled = true; btn.textContent = "送入中…";
        await doToProject(mode, extra);
        close();
      },
    });
    const el = d.el;
    const cur = () => el.querySelector('input[name=wb-c-target]:checked')?.value;
    const sync = () => {
      const v = cur();
      $("#wb-c-other", el).disabled = v !== "other";
      $("#wb-c-newname", el).disabled = v !== "new";
      loadPreview(el, v);
    };
    el.querySelectorAll('input[name=wb-c-target]').forEach((r) => r.onchange = sync);
    $("#wb-c-other", el).onchange = () => loadPreview(el, "other");
    $("#wb-c-newname", el).oninput = () => cur() === "new" && loadPreview(el, "new");
    sync();
  }
  async function loadPreview(el, mode) {
    const box = $("#wb-c-preview", el);
    box.innerHTML = `<span class="muted">計算中…</span>`;
    const body = { mode };
    if (mode === "other") body.target_project_id = $("#wb-c-other", el).value;
    if (mode === "new") { const t = $("#wb-c-newname", el).value.trim(); if (t) body.title = t; }
    try {
      const { preview } = await api(`/api/projects/${st.pid}/workbench/${st.sid}/to-project/preview`, { method: "POST", body: JSON.stringify(body) });
      renderPreview(box, preview);
    } catch (e) {
      box.innerHTML = `<span class="wb-pv-err">${esc(e.message)}</span>`;
    }
  }
  function renderPreview(box, p) {
    const cross = p.cross_project ? `<em class="wb-pv-cross">跨專案</em>` : "";
    const conf = (p.conflicts && p.conflicts.length) ? p.conflicts.map((c) => `<li>${esc(c)}</li>`).join("") : "<li>無衝突</li>";
    box.innerHTML = `
      <div class="wb-pv-grid">
        <div><span>目標</span><b>${esc(p.target.project_title)}${cross}</b></div>
        <div><span>版本</span><b>第 ${p.source.revision} 版</b></div>
        <div><span>分鏡</span><b>${p.source.shot_count} 鏡</b></div>
        <div><span>新增節點</span><b>${p.new_nodes}</b></div>
        <div><span>更新節點</span><b>${p.updated_nodes}</b></div>
        <div><span>費用</span><b>${esc(p.cost)}</b></div>
      </div>
      <ul class="wb-pv-conf">${conf}</ul>`;
  }
  async function refreshProjects() { const { projects } = await api("/api/projects"); st.projects = projects || []; return st.projects; }
  // 專案下拉：有工作階段的排前面並帶計數，其餘歸「其他專案」——避免誤入沒有內容的專案
  function projectOptions(selectedPid) {
    const opt = (p) => `<option value="${esc(p.id)}" ${p.id === selectedPid ? "selected" : ""}>${esc(p.title)}${p.wb ? ` · ${p.wb} 工作階段` : ""}</option>`;
    const withS = st.projects.filter((p) => (p.wb || 0) > 0);
    const rest = st.projects.filter((p) => !(p.wb > 0));
    const grp = (label, arr) => (arr.length ? `<optgroup label="${label}">${arr.map(opt).join("")}</optgroup>` : "");
    return grp("有工作階段", withS) + grp("其他專案", rest);
  }
  const pickProjectWithSessions = () => (st.projects.find((p) => (p.wb || 0) > 0) || st.projects[0] || {}).id || null;
  $("#wb-canvas").onclick = () => { const m = $("#wb-more-menu"); m && (m.hidden = true); toProject("new"); };
  $("#wb-canvas-here").onclick = () => sendToCanvas();
  $("#wb-next-step").onclick = () => {
    if (!st.pid) { toast("請先選擇專案", true); return; }
    const p = st.projects.find((x) => x.id === st.pid);
    if (p && p.canvas_has_content) {
      location.href = `/canvas?pid=${encodeURIComponent(st.pid)}`;
      return;
    }
    sendToCanvas();  // 沿用現有「送入 Canvas」流程（viewer 寫入被拒 → toast 提示）
  };
  $("#wb-edit").onclick = () => { st.edit = !st.edit; st.editShot = null; renderDoc(); };
  window.REACH?.onLang?.(() => { const b = $("#wb-next-step");
    if (b) { const T = window.REACH.t; const p = st.projects.find((x) => x.id === st.pid);
      b.textContent = (p && p.canvas_has_content) ? T("wb.continueCanvas") : T("wb.nextStep"); } });
  document.querySelectorAll("#wb-tabs button").forEach((b) => b.onclick = () => setTab(b.dataset.tab));

  // ---------------------------------------------------------------- 工作階段
  async function refreshSessions() {
    const { sessions } = await api(`/api/projects/${st.pid}/workbench`);
    $("#wb-session").innerHTML = sessions.length ? sessions.map((x) => `<option value="${x.id}" ${x.id === st.sid ? "selected" : ""}>${esc(x.title)}${x.shots ? ` · ${x.shots} 鏡` : ""}</option>`).join("") : `<option value="">（尚無工作階段）</option>`;
    return sessions;
  }
  // ---------------------------------------------------------------- 對話模型切換（送 chat 時以 body.model 覆寫全域路由）
  const wbModelBtn = $("#wb-model-btn"), wbModelMenu = $("#wb-model-menu");
  const wbChatModels = () => !st.cfg ? [] : st.cfg.providers.flatMap((p) => p.models.filter((m) => m.kind === "text" && m.status !== "license").map((m) => ({ v: `${p.id}|${m.id}`, id: m.id, p, m })));
  function renderModelChip() {
    if (!$("#wb-model")) return;
    const list = wbChatModels();
    const cur = st.chatModel || (st.cfg ? `${st.cfg.routing.script.provider}|${st.cfg.routing.script.model}` : "");
    const hit = list.find((x) => x.v === cur);
    $("#wb-model").textContent = hit ? hit.id : (cur.split("|")[1] || "模型");
  }
  function renderModelMenu() {
    const route = st.cfg ? `${st.cfg.routing.script.provider}|${st.cfg.routing.script.model}` : "";
    wbModelMenu.innerHTML = `<button type="button" role="menuitem" data-v="" class="${!st.chatModel ? "on" : ""}">跟隨全域路由（${esc(route.split("|")[1] || "—")}）</button>`
      + wbChatModels().map((x) => `<button type="button" role="menuitem" data-v="${esc(x.v)}" class="${st.chatModel === x.v ? "on" : ""}">${esc(x.id)}<em class="chip ${x.m.status === "ok" ? "ok" : ""}">${x.m.status === "ok" ? "已實測" : "未實測"}</em></button>`).join("");
    wbModelMenu.querySelectorAll("[data-v]").forEach((b) => b.onclick = () => {
      st.chatModel = b.dataset.v;
      store.set("reach.wb.chatModel", st.chatModel || null);
      renderModelChip();
      wbModelMenu.hidden = true; wbModelBtn.setAttribute("aria-expanded", "false");
      toast(st.chatModel ? `對話模型：${st.chatModel.split("|")[1]}` : "對話模型：跟隨全域路由");
    });
  }
  wbModelBtn.onclick = (e) => {
    e.stopPropagation();
    // 行內樣式釘住向上彈出，避免舊快取 CSS 仍往下開
    Object.assign(wbModelMenu.style, { top: "auto", bottom: "calc(100% + 6px)", left: "0", right: "auto" });
    wbModelMenu.hidden = !wbModelMenu.hidden;
    wbModelBtn.setAttribute("aria-expanded", String(!wbModelMenu.hidden));
    if (!wbModelMenu.hidden) renderModelMenu();
  };
  document.addEventListener("click", (e) => { if (!wbModelMenu.hidden && !e.target.closest(".menu-wrap")) { wbModelMenu.hidden = true; wbModelBtn.setAttribute("aria-expanded", "false"); } });
  async function openSession(sid, opts = {}) {
    if (opts.flush !== false) await flushPendingSave();  // 切換工作階段前送出最後一筆編輯
    const { session } = await api(`/api/projects/${st.pid}/workbench/${sid}`);
    st.sid = sid; st.ss = session; st.ask = null; st.edit = false; st.editShot = null; st.dirty = false; st.pendingPatch = null;
    history.replaceState(null, "", `/workbench?pid=${st.pid}&sid=${sid}`);
    store.set("reach.wb.last", { pid: st.pid, sid });
    renderSets(); renderMsgs(); updateHeader();
    maybeShowDraftBackup();
    setTab(session.script ? "script" : (session.shots || []).length ? "shots" : "script");
    syncSessionToComposer();
    CCP && CCP.focus();
  }
  async function createSession(opts = {}) {
    const { session } = await api(`/api/projects/${st.pid}/workbench`, { method: "POST", body: JSON.stringify(opts) });
    await refreshSessions(); await openSession(session.id); await refreshSessions();
    return session;
  }
  $("#wb-session").onchange = (e) => e.target.value && openSession(e.target.value);
  // 刪除目前工作階段（後端 DELETE 已存在；按鈕由 js 插入 wb-head，template 不動）
  // 手動儲存按鈕：立即送出 pending patch，不等 500ms debounce
  (function initSaveBtn() {
    const btn = $("#wb-save-btn"); if (!btn) return;
    btn.addEventListener("click", async () => {
      if (!st.sid || !hasPendingSave()) return;
      btn.disabled = true; btn.textContent = "儲存中…";
      await flushPendingSave();
      btn.disabled = false; btn.textContent = "儲存";
    });
  })();

  // 還原／捨棄衝突備份草稿（chip 事件，元素在 template header）
  (function initDraftRestore() {
    const el = $("#wb-draft-restore"); if (!el) return;
    el.addEventListener("click", async (e) => {
      if (e.target.closest("[data-discard]")) { dropDraftBackup(); toast("已捨棄本機備份草稿"); return; }
      const b = draftBackup(); if (!b || !st.ss) return;
      if (typeof b.script === "string") st.ss.script = b.script;
      if (Array.isArray(b.shots)) st.ss.shots = b.shots;
      dropDraftBackup();
      renderDoc(); renderMsgs(); updateHeader();
      setTab(typeof b.script === "string" && b.script ? "script" : "shots");
      save({ ...(typeof b.script === "string" ? { script: st.ss.script } : {}),
             ...(Array.isArray(b.shots) ? { shots: st.ss.shots } : {}) }, false);
    });
  })();

  (function initSessionDelete() {
    const sel = $("#wb-session");
    const field = sel.closest(".wb-head-field") || sel.parentElement;
    const btn = document.createElement("button");
    btn.type = "button"; btn.className = "icon-btn xs"; btn.id = "wb-session-del";
    btn.title = "刪除目前工作階段"; btn.setAttribute("aria-label", "刪除目前工作階段");
    btn.innerHTML = `<svg class="ico" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v6M14 11v6"/></svg>`;
    field.insertAdjacentElement("afterend", btn);
    btn.onclick = deleteSession;
  })();
  async function deleteSession() {
    if (!st.ss || !st.sid) return;
    const title = st.ss.title || "未命名";
    const d = dialog({
      title: "刪除工作階段",
      okText: "刪除",
      bodyHtml: `<p style="margin:0;font-size:13px">確定刪除「<b>${esc(title)}</b>」？其對話、劇本與分鏡表將一併移除，此操作無法復原。</p>`,
      onOk: async (close, btnEl) => {
        btnEl.disabled = true; btnEl.textContent = "刪除中…";
        clearTimeout(st.saveT); st.saveT = null; st.pendingPatch = null; st.dirty = false;
        await api(`/api/projects/${st.pid}/workbench/${st.sid}`, { method: "DELETE" });
        try { localStorage.removeItem(`reach.wb.draft.${st.sid}`); } catch {}
        close();
        toast(`已刪除「${title}」`);
        st.ss = null; st.sid = null;
        const sessions = await refreshSessions();
        if (sessions.length) await openSession(sessions[0].id);
        else { $("#wb-session").innerHTML = `<option value="">（尚無工作階段）</option>`; renderEmptySession(); updateHeader(); }
      },
    });
    d.el.querySelector("[data-ok]").classList.add("btn-danger");
  }
  // 切換專案：目前分頁（預設）或新分頁；只帶 pid，不重複建立 Session（新分頁會開啟既有工作階段）
  $("#wb-project").onchange = async (e) => {
    if (!e.target.value) return;
    const url = `/workbench?pid=${encodeURIComponent(e.target.value)}`;
    if (st.openMode === "tab") { await flushPendingSave(); window.open(url, "_blank"); e.target.value = st.pid; }
    else {
      e.target.value = st.pid;  // 尚未真的離開，先把 select 顯示拉回原專案
      await flushPendingSave();  // 導航前送出最後一筆編輯（失敗仍會跳轉，內容已留在伺服器畫面外備份）
      location.href = url;
    }
  };

  // ---------------------------------------------------------------- ＋：選擇 Skill／開始新工作階段
  const newBtn = $("#wb-new"), newMenu = $("#wb-new-menu");
  newBtn.onclick = (e) => { e.stopPropagation(); newMenu.hidden = !newMenu.hidden; newBtn.setAttribute("aria-expanded", String(!newMenu.hidden)); };
  document.addEventListener("click", (e) => { if (newMenu && !newMenu.hidden && !e.target.closest(".menu-wrap")) { newMenu.hidden = true; newBtn.setAttribute("aria-expanded", "false"); } });

  // ---------------------------------------------------------------- 更多選單（匯出／建立專案）
  const moreBtn = $("#wb-more"), moreMenu = $("#wb-more-menu");
  moreBtn.onclick = (e) => { e.stopPropagation(); moreMenu.hidden = !moreMenu.hidden; moreBtn.setAttribute("aria-expanded", String(!moreMenu.hidden)); };
  document.addEventListener("click", (e) => { if (moreMenu && !moreMenu.hidden && !e.target.closest(".menu-wrap")) { moreMenu.hidden = true; moreBtn.setAttribute("aria-expanded", "false"); } });

  // ---------------------------------------------------------------- 行動版切換（對話／作品）＝ 版面模式
  document.querySelectorAll("#wb-mobile-nav [data-mview]").forEach((b) => b.onclick = () => setMode(b.dataset.mview === "doc" ? "doc" : "ai"));
  $("#wb-new-blank").onclick = async () => {
    newMenu.hidden = true;
    if (!st.pid) { toast("請先選擇或建立專案", true); return; }
    dialog({
      title: "開始新工作階段（自由創作）", okText: "開始", bodyHtml:
        `<label class="wb-df">作品名稱<input id="wb-d-work" placeholder="預設：自由創作，之後可重新命名" maxlength="60"></label>
         <p class="muted" style="font-size:12px;margin:4px 0 0">將在專案「${esc(projTitle())}」中建立。</p>`,
      onOk: async (close, btn) => {
        const w = $("#wb-d-work", btn.closest(".wb-pop")).value.trim();
        btn.disabled = true; btn.textContent = "建立中…";
        await createSession(w ? { title: w } : {});
        close(); toast("已開始新工作階段");
      },
    });
  };
  $("#wb-new-skill").onclick = () => { newMenu.hidden = true; location.href = "/skills/"; };

  // ---------------------------------------------------------------- 版面模式（雙欄／只看 AI／只看劇本）與拖曳
  function applyLayout() {
    const main = $("#wb-main"); if (!main) return;
    main.classList.toggle("mode-dual", st.mode === "dual");
    main.classList.toggle("mode-ai", st.mode === "ai");
    main.classList.toggle("mode-doc", st.mode === "doc");
    main.classList.toggle("swap", st.swap);
    main.style.gridTemplateColumns = st.mode === "dual" ? (st.swap ? `1fr 8px ${st.split}px` : `${st.split}px 8px 1fr`) : "1fr";
    document.querySelectorAll("#wb-bar [data-mode]").forEach((b) => {
      b.classList.toggle("on", b.dataset.mode === st.mode);
      b.setAttribute("aria-pressed", String(b.dataset.mode === st.mode));
    });
    const swapBtn = $("#wb-swap");
    swapBtn.disabled = st.mode !== "dual";
    swapBtn.setAttribute("aria-pressed", String(st.swap));
    $("#wb-chat-toggle").hidden = st.mode !== "dual";
    $("#wb-uncollapse").hidden = st.mode !== "doc";
    document.querySelectorAll("#wb-mobile-nav [data-mview]").forEach((b) => {
      b.classList.toggle("on", (b.dataset.mview === "doc") === (st.mode === "doc"));
    });
  }
  function setMode(mode) { st.mode = mode; store.set("reach.wb.mode", mode); applyLayout(); }
  function applySplit(px) {
    // 左右對稱：兩欄最小都保留 280px，拖到中間即左右等寬
    st.split = Math.max(280, Math.min(px, window.innerWidth - 280));
    store.set("reach.wb.split", st.split);
    applyLayout();
  }
  const splitDir = () => (st.swap ? -1 : 1);
  document.querySelectorAll("#wb-bar [data-mode]").forEach((b) => b.onclick = () => setMode(b.dataset.mode));
  $("#wb-swap").onclick = () => { st.swap = !st.swap; store.set("reach.wb.swap", st.swap); applyLayout(); };
  // ---------------------------------------------------------------- 工作台開啟方式（目前分頁／新分頁）
  function applyOpenMode() {
    const b = $("#wb-openmode"); if (!b) return;
    b.classList.toggle("on", st.openMode === "tab");
    b.setAttribute("aria-pressed", String(st.openMode === "tab"));
  }
  $("#wb-openmode").onclick = () => { st.openMode = st.openMode === "tab" ? "current" : "tab"; store.set("reach.wb.openMode", st.openMode); applyOpenMode(); };
  $("#wb-split").addEventListener("pointerdown", (e) => {
    if (st.mode !== "dual") return;
    e.preventDefault();
    const startX = e.clientX, startW = $("#wb-chat-col").getBoundingClientRect().width, d = splitDir();
    const move = (ev) => applySplit(startW + d * (ev.clientX - startX));
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  });
  $("#wb-split").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const step = (e.key === "ArrowRight" ? 16 : -16) * splitDir();
    applySplit($("#wb-chat-col").getBoundingClientRect().width + step);
  });
  $("#wb-chat-toggle").onclick = () => setMode("doc");
  $("#wb-uncollapse").onclick = () => setMode("dual");

  // ---------------------------------------------------------------- 離開保護：有未儲存變更時提示，並用 keepalive 盡力送出
  window.addEventListener("beforeunload", (e) => {
    if (!st.dirty || !hasPendingSave()) return;
    try {  // 一般 fetch 會被頁面卸載取消，keepalive 才送得出去
      const patch = st.pendingPatch();
      fetch(`/api/projects/${st.pid}/workbench/${st.sid}`, { method: "PUT", headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" }, body: JSON.stringify({ ...patch, rev: st.ss && st.ss.rev }), keepalive: true });
    } catch {}
    e.preventDefault();
    e.returnValue = "";  // 觸發瀏覽器原生「確定離開？」確認
  });

  // ---------------------------------------------------------------- 空狀態
  function renderEmptyProject() {
    $("#wb-project").innerHTML = ""; $("#wb-session").innerHTML = "";
    $("#wb-work-name").textContent = "—"; $("#wb-status").hidden = true;
    $("#wb-doc-meta").hidden = true; $("#wb-skill-name").textContent = "";
    $("#wb-msgs").innerHTML = `<div class="wb-empty"><b>還沒有專案</b>先建立一個專案，或直接從 Skill 庫開始新的工作階段。</div>`;
    $("#wb-doc").innerHTML = `<div class="wb-blank"><b>尚未有專案</b>建立專案後，這裡會顯示劇本與分鏡表。</div>`;
    CCP && CCP.setPickChip("");
  }
  function renderEmptySession() {
    $("#wb-work-name").textContent = "—"; $("#wb-status").hidden = true;
    $("#wb-doc-meta").hidden = true; $("#wb-skill-name").textContent = "";
    $("#wb-msgs").innerHTML = `<div class="wb-empty"><b>尚無工作階段</b>按「＋」開始，或從 Skill 庫選擇技能。</div>`;
    $("#wb-doc").innerHTML = `<div class="wb-blank"><b>尚未選擇工作階段</b>從左上角選擇專案與工作階段，或按「＋」開始。</div>`;
  }

  // ---------------------------------------------------------------- Skill 庫啟動：歸屬確認
  async function confirmIncoming(incoming) {
    const skillLabel = incoming.skill_name || "自由創作";
    const defName = (incoming.text || "").slice(0, 16) || skillLabel;
    const opts = projectOptions(null);
    const d = dialog({
      title: "開始新工作階段",
      okText: "確認開始",
      bodyHtml: `
        <p style="margin:0 0 8px;font-size:13px">Skill：<b>${esc(skillLabel)}</b></p>
        <div class="wb-df-radios" role="radiogroup" aria-label="歸屬專案">
          <label><input type="radio" name="wb-target" value="existing" ${st.projects.length ? "checked" : "disabled"}><div>加入既有專案
            <select id="wb-d-target" ${st.projects.length ? "" : "disabled"} style="width:100%;margin-top:4px">${opts}</select></div></label>
          <label><input type="radio" name="wb-target" value="new" ${st.projects.length ? "" : "checked"}><div>建立新專案
            <input id="wb-d-newname" placeholder="新專案名稱，例：${esc(defName)}" style="width:100%;margin-top:4px" maxlength="60" ${st.projects.length ? "disabled" : ""}></div></label>
        </div>
        <label class="wb-df">作品名稱<input id="wb-d-work" placeholder="預設：自由創作，之後可重新命名" maxlength="60"></label>`,
      onOk: async (close, btn) => {
        const mode = d.el.querySelector('input[name=wb-target]:checked')?.value;
        let pid;
        if (mode === "new") {
          const name = $("#wb-d-newname", d.el).value.trim() || defName;
          btn.disabled = true; btn.textContent = "建立中…";
          const r = await api("/api/projects", { method: "POST", body: JSON.stringify({ idea: incoming.text || skillLabel, title: name, creation_source: "workbench" }) });
          pid = r.plan.id; st.projects = [...st.projects, { id: pid, title: r.plan.title }];
        } else {
          pid = $("#wb-d-target", d.el).value;
          if (!pid) throw new Error("請選擇目標專案");
        }
        const w = $("#wb-d-work", d.el).value.trim();
        st.pid = pid;
        $("#wb-project").innerHTML = projectOptions(pid);
        btn.disabled = true; btn.textContent = "建立中…";
        await createSession({ skill: incoming.skill || "", models: incoming.models || {}, gen_mode: incoming.gen_mode || "manual", ...(w ? { title: w } : {}) });
        close(); updateHeader();
        if (incoming.text) send(incoming.text);
      },
      onCancel: () => { renderEmpty(); },
    });
    const sync = () => {
      const v = d.el.querySelector('input[name=wb-target]:checked')?.value;
      d.el.querySelector("#wb-d-target").disabled = v !== "existing";
      d.el.querySelector("#wb-d-newname").disabled = v !== "new";
      if (v === "new") d.el.querySelector("#wb-d-newname").focus();
    };
    d.el.querySelectorAll('input[name=wb-target]').forEach((r) => r.onchange = sync);
    return d;
  }
  async function renderEmpty() { await refreshProjects(); if (!st.projects.length) renderEmptyProject(); else { st.pid = pickProjectWithSessions(); $("#wb-project").innerHTML = projectOptions(st.pid); const sessions = await refreshSessions(); sessions.length ? await openSession(sessions[0].id) : renderEmptySession(); } }

  // ---------------------------------------------------------------- Creative Composer（CANVAS-COMPOSER-01 ②）
  let CCP = null;
  const WB_CCP_LABELS = {
    "zh-Hant": { tabNames: { prompt: "提示詞", agent: "Agent 對話" }, toolNames: { skill: "Skill", quote: "智慧引用", tpl: "範本", aiw: "AI 幫寫", i18n: "翻譯", exp: "展開" },
      addAsset: "新增參考素材（P1 提供）", manageAsset: ["素材管理", "素材管理（P1 提供）"], toolP1: "P1 提供",
      genModeTitle: "二次確認設定（手動／自動）", gmManual: ["手動", "AI 先提出假設並在結尾詢問，確認後再執行"], gmAuto: ["自動", "AI 不反問，直接產出完整可執行的結果"],
      chooseModel: "選擇模型", modelBtnTip: "選擇模型", styleBtn: ["風格", "風格庫 P1 提供"], cameraBtn: ["鏡頭", "鏡頭工具 P1 提供"], paramsBtn: ["參數", "生成參數"],
      est: "資源預估：待 M4 預授權", agentBar: {}, searchModel: "搜尋模型", modelFoot: "模型清單來自 Provider Registry；狀態為 Registry 實測標記", noModel: "沒有符合的模型",
      kindNames: { text: "文字模型", image: "圖片模型", video: "影片模型" },
      paramRatio: "比例", paramRes: "解析度", paramCount: "生成數量", paramNewNode: "生成時新增節點",
      whyRes: "解析度能力鍵尚未進 Registry（NEEDS_APPROVAL）", whyCount: "生成數量能力鍵尚未進 Registry（NEEDS_APPROVAL）",
      status: { ok: "可用", untested: "未實測", license: "未授權", quota: "額度受限" },
      placeholder: { prompt: "描述想法，或回覆 AI 的問題…（⌘+Enter 送出）", agent: "描述想法，或回覆 AI 的問題…（⌘+Enter 送出）" } },
    "zh-Hans": { tabNames: { prompt: "提示词", agent: "Agent 对话" }, toolNames: { skill: "Skill", quote: "智慧引用", tpl: "範本", aiw: "AI 帮寫", i18n: "翻译", exp: "展开" },
      addAsset: "新增参考素材（P1 提供）", manageAsset: ["素材管理", "素材管理（P1 提供）"], toolP1: "P1 提供",
      genModeTitle: "二次确认设定（手动／自动）", gmManual: ["手动", "AI 先提出假设并在结尾询问，确认后再执行"], gmAuto: ["自动", "AI 不反问，直接产出完整可执行的结果"],
      chooseModel: "选择模型", modelBtnTip: "选择模型", styleBtn: ["风格", "风格库 P1 提供"], cameraBtn: ["镜头", "镜头工具 P1 提供"], paramsBtn: ["参数", "生成参数"],
      est: "资源预估：待 M4 预授权", agentBar: {}, searchModel: "搜索模型", modelFoot: "模型清单来自 Provider Registry；状态为 Registry 实测标记", noModel: "没有符合的模型",
      kindNames: { text: "文字模型", image: "图片模型", video: "视频模型" },
      paramRatio: "比例", paramRes: "解析度", paramCount: "生成数量", paramNewNode: "生成时新增节点",
      whyRes: "解析度能力键尚未进 Registry（NEEDS_APPROVAL）", whyCount: "生成数量能力键尚未进 Registry（NEEDS_APPROVAL）",
      status: { ok: "可用", untested: "未实测", license: "未授权", quota: "额度受限" },
      placeholder: { prompt: "描述想法，或回复 AI 的问题…（⌘+Enter 发送）", agent: "描述想法，或回复 AI 的问题…（⌘+Enter 发送）" } },
    "en": { tabNames: { prompt: "Prompt", agent: "Agent Chat" }, toolNames: { skill: "Skill", quote: "Smart Quote", tpl: "Template", aiw: "AI Write", i18n: "Translate", exp: "Expand" },
      addAsset: "Add reference asset (P1)", manageAsset: ["Manage assets", "Manage assets (P1)"], toolP1: "Coming in P1",
      genModeTitle: "Confirmation mode (manual / auto)", gmManual: ["Manual", "AI proposes assumptions and asks before executing"], gmAuto: ["Auto", "AI proceeds directly without asking"],
      chooseModel: "Choose model", modelBtnTip: "Choose model", styleBtn: ["Style", "Style library (P1)"], cameraBtn: ["Camera", "Camera tools (P1)"], paramsBtn: ["Params", "Generation params"],
      est: "Est. usage: pending M4 pre-auth", agentBar: {}, searchModel: "Search models", modelFoot: "Model list from Provider Registry; status reflects registry testing", noModel: "No matching models",
      kindNames: { text: "Text models", image: "Image models", video: "Video models" },
      paramRatio: "Aspect", paramRes: "Resolution", paramCount: "Count", paramNewNode: "Create node on generate",
      whyRes: "Resolution capability key not in Registry yet (NEEDS_APPROVAL)", whyCount: "Count capability key not in Registry yet (NEEDS_APPROVAL)",
      status: { ok: "Ready", untested: "Untested", license: "Unlicensed", quota: "Quota-limited" },
      placeholder: { prompt: "Describe your idea, or reply to the AI… (⌘+Enter to send)", agent: "Describe your idea, or reply to the AI… (⌘+Enter to send)" } },
  };
  function mountComposer() {
    if (!window.ReachComposer || !$("#wb-ccomp")) return;
    const lang = (window.REACH && REACH.lang) || "zh-Hant";
    CCP = window.ReachComposer.mount($("#wb-ccomp"), {
      cfg: {},
      tabs: [{ id: "prompt", label: "提示詞" }, { id: "agent", label: "Agent 對話" }],
      kinds: { prompt: "image", agent: "image" },   // ② 兩模式的模型選擇器皆編輯 session 生成模型（圖片/影片）
      modelKinds: ["image", "video"],
      l2: { manage: false },
      genMode: {
        value: (st.ss && st.ss.gen_mode) || "manual",
        onChange: (v) => { if (st.sid) putSession({ gen_mode: v }).then(renderSets).catch((e) => toast(e.message, true)); else { st.ss = st.ss || {}; st.ss.gen_mode = v; } },
      },
      onModelChange: (mode, byKind) => {
        if (!st.sid) return;
        const wire = {};
        Object.entries(byKind || {}).forEach(([k, v]) => { if (v && v.providerId) wire[k] = v.providerId + "|" + v.modelId; });
        putSession({ models: wire }).then(renderSets).catch((e) => toast(e.message, true));
      },
      validate: (mode, s) => !!((s.text || "").trim()),
      onSubmit: (mode, s) => send(s.text),
      labels: WB_CCP_LABELS[lang] || WB_CCP_LABELS["zh-Hant"],
    });
    // 對話模型 chip（既有 menu-wrap DOM 節點搬入 L2 右槽；事件綁定在腳本載入時已完成）
    const holder = $("#wb-model-chip-holder");
    if (holder && holder.firstElementChild) CCP.setL2Right(holder.firstElementChild);
    window.REACH && REACH.onLang && REACH.onLang((l) => CCP.setLabels(WB_CCP_LABELS[l] || WB_CCP_LABELS["zh-Hant"]));
  }
  function syncSessionToComposer() {
    if (!CCP || !st.ss) return;
    const byKind = {};
    Object.entries(st.ss.models || {}).forEach(([k, v]) => { if (v) { const [pid, mid] = String(v).split("|"); byKind[k] = { providerId: pid, modelId: mid }; } });
    CCP.setModels(byKind);
    CCP.setGenMode(st.ss.gen_mode || "manual");
  }

  // ---------------------------------------------------------------- 啟動
  async function boot() {
    mountComposer();
    const [cfg, list] = await Promise.all([api("/api/config"), api("/api/projects")]);
    st.cfg = cfg; st.projects = list.projects || [];
    CCP && CCP.refresh(cfg);
    st.suggestIgnore = new Set(store.get("reach.wb.suggestIgnore", []));
    st.chatModel = store.get("reach.wb.chatModel", "");
    st.view = store.get("reach.wb.view", "card");
    renderModelChip();
    st.split = store.get("reach.wb.split", 0);
    if (!(st.split >= 280)) st.split = 400;
    const savedMode = store.get("reach.wb.mode", "dual");
    st.mode = ["dual", "ai", "doc"].includes(savedMode) ? savedMode : "dual";
    st.swap = !!store.get("reach.wb.swap", false);
    st.openMode = store.get("reach.wb.openMode", "current");
    applyLayout(); applyOpenMode();
    const q = new URLSearchParams(location.search), last = store.get("reach.wb.last", {});
    let incoming = null;
    try { incoming = JSON.parse(sessionStorage.getItem("reach.workbench.new") || "null"); sessionStorage.removeItem("reach.workbench.new"); } catch {}
    if (incoming) {
      const qpid = q.get("pid");
      if (qpid && st.projects.some((p) => p.id === qpid)) {  // 深連結明確指定 → 直接歸屬
        st.pid = qpid;
       
        $("#wb-project").innerHTML = projectOptions(qpid);
        await createSession({ skill: incoming.skill || "", models: incoming.models || {}, gen_mode: incoming.gen_mode || "manual" });
        if (incoming.text) send(incoming.text);
      } else {
        await confirmIncoming(incoming);  // 未確認目標前不寫入任何專案
      }
      return;
    }
    let pid = q.get("pid") || null;
    if (pid && !st.projects.some((p) => p.id === pid)) pid = null;
    if (!pid) {
      const lastP = last.pid ? st.projects.find((p) => p.id === last.pid) : null;
      pid = (lastP && (lastP.wb || 0) > 0 ? lastP.id : null) || pickProjectWithSessions();
    }
    if (!st.projects.length) { renderEmptyProject(); return; }
    st.pid = pid;
    $("#wb-project").innerHTML = projectOptions(pid);
   
    const sessions = await refreshSessions();
    const sid = q.get("sid") || (last.pid === pid ? last.sid : null);
    if (sid && sessions.some((x) => x.id === sid)) await openSession(sid);
    else if (sessions.length) await openSession(sessions[0].id);
    else renderEmptySession();
    updateHeader();
  }
  boot().catch((e) => { toast(e.message, true); renderEmptyProject(); });
})();
