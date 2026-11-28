// Skill 工作台：左對話（含 AI 提問卡）、右作品編輯器（劇本／分鏡表）
// 資訊架構：Project（專案）／Session（Skill 工作階段）／Work（作品名稱＝session.title）／Skill（創作技能）
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const st = { pid: null, sid: null, ss: null, cfg: null, tab: "script", edit: false, busy: false, ask: null, saveT: null,
               projects: [], suggestIgnore: new Set(), collapsed: false };
  const store = { get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} } };

  function toast(msg, isErr = false) {
    const t = document.createElement("div"); t.className = "toast" + (isErr ? " err" : ""); t.textContent = msg;
    document.body.appendChild(t); setTimeout(() => t.remove(), 4000);
  }
  async function api(path, opt = {}) {
    const res = await fetch(path, { headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" }, ...opt });
    let body = null; try { body = await res.json(); } catch { body = null; }
    if (!res.ok) { if (res.status === 401) window.REACH?.showAuth?.(); throw new Error((body && body.error) || `HTTP ${res.status}`); }
    return body;
  }
  function md(src) {
    const blocks = String(src || "").split(/```/);
    return blocks.map((b, i) => {
      if (i % 2) return `<pre><code>${esc(b.replace(/^[a-z]*\n/i, ""))}</code></pre>`;
      const lines = esc(b).split("\n"); let html = "", list = false;
      const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
      for (const ln of lines) {
        const h = ln.match(/^(#{1,4})\s+(.*)/), li = ln.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/);
        if (li) { if (!list) { html += "<ul>"; list = true; } html += `<li>${inline(li[1])}</li>`; continue; }
        if (list) { html += "</ul>"; list = false; }
        if (h) { const lv = Math.min(4, h[1].length + 2); html += `<h${lv}>${inline(h[2])}</h${lv}>`; }
        else if (/^\s*>\s?/.test(ln)) html += `<p class="muted">${inline(ln.replace(/^\s*&gt;\s?/, ""))}</p>`;
        else if (ln.trim()) html += `<p>${inline(ln)}</p>`;
      }
      if (list) html += "</ul>";
      return html;
    }).join("");
  }
  const modelName = (v) => (v || "").split("|")[1] || "";
  const projTitle = (pid) => (st.projects.find((p) => p.id === (pid || st.pid)) || {}).title || "—";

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
  function updateHeader() {
    if (st.pid) $("#wb-project").value = st.pid;
    if (st.ss) $("#wb-session").value = st.sid;
    $("#wb-work-name").textContent = st.ss ? (st.ss.title || "未命名作品") : "—";
    const stEl = $("#wb-status");
    if (st.ss) {
      const n = (st.ss.shots || []).length, has = !!st.ss.script;
      stEl.textContent = [has ? "有劇本" : "無劇本", n ? `${n} 鏡` : "無分鏡"].join(" · ");
      stEl.hidden = false;
    } else stEl.hidden = true;
    $("#wb-canvas-here").textContent = `加入〈${esc(projTitle())}〉畫布`;
    $("#wb-canvas-here").disabled = !st.pid;
  }

  // ---------------------------------------------------------------- 左：設定列
  function renderSets() {
    const s = st.ss, el = $("#wb-sets");
    if (!s) { el.innerHTML = ""; return; }
    const chips = [];
    chips.push(`<span class="wb-set skill"><i>Skill</i>${esc(s.skill_name || "自由創作")}</span>`);
    if (s.models && s.models.image) chips.push(`<span class="wb-set"><i>圖片</i>${esc(modelName(s.models.image))}</span>`);
    if (s.models && s.models.video) chips.push(`<span class="wb-set"><i>影片</i>${esc(modelName(s.models.video))}</span>`);
    chips.push(`<span class="wb-set btn" id="wb-mode" title="切換生成模式"><i>模式</i>${s.gen_mode === "auto" ? "自動（少提問）" : "手動（先提問）"} ⇄</span>`);
    el.innerHTML = chips.join("");
    $("#wb-mode").onclick = async () => {
      try { const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}`, { method: "PUT", body: JSON.stringify({ gen_mode: s.gen_mode === "auto" ? "manual" : "auto" }) }); st.ss = r.session; renderSets(); }
      catch (e) { toast(e.message, true); }
    };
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
        const notes = (m.updated || []).map((k) => `<button type="button" data-goto="${k}">✓ 已更新${k === "script" ? "劇本" : "分鏡表"}</button>`).join("");
        const answered = m.questions && m.questions.length && i < ms.length - 1;
        return `<div class="wb-m ai"><div class="md">${md(m.text || (m.updated && m.updated.length ? "" : m.content))}</div>
          ${m.questions && m.questions.length ? `<div class="wb-asked">❓ 已詢問 ${m.questions.length} 題${answered ? "" : "（請在下方作答）"}：${m.questions.map((q) => `<b>${esc(q.q)}</b>`).join("、")}</div>` : ""}
          ${notes ? `<div class="wb-note">${notes}</div>` : ""}</div>`;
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

  // ---------------------------------------------------------------- 送出
  $("#wb-send").onclick = () => send();
  $("#wb-text").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); send(); } });
  async function send(text) {
    text = (text ?? $("#wb-text").value).trim();
    if (!text || st.busy || !st.sid) return;
    st.busy = true; $("#wb-send").disabled = true;
    st.ss.messages = [...(st.ss.messages || []), { role: "user", content: text }];
    if (text === $("#wb-text").value.trim()) $("#wb-text").value = "";
    renderMsgs();
    try {
      const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}/chat`, { method: "POST", body: JSON.stringify({ text }) });
      st.ss = r.session;
      const last = st.ss.messages[st.ss.messages.length - 1];
      if (last.updated && last.updated.includes("shots") && !last.updated.includes("script")) setTab("shots");
      else if (last.updated && last.updated.length) setTab(st.tab === "shots" && last.updated.includes("shots") ? "shots" : "script");
      else renderDoc();
      refreshSessions();
    } catch (e) {
      st.ss.messages.pop(); $("#wb-text").value = text; toast(e.message, true);
    } finally { st.busy = false; $("#wb-send").disabled = false; renderMsgs(); updateHeader(); }
  }

  // ---------------------------------------------------------------- 右：作品編輯器（劇本／分鏡）
  function setTab(t) { st.tab = t; st.edit = false; document.querySelectorAll("#wb-tabs button").forEach((b) => { b.classList.toggle("on", b.dataset.tab === t); b.setAttribute("aria-selected", String(b.dataset.tab === t)); }); renderDoc(); }
  function save(patch, quiet = true) {
    clearTimeout(st.saveT);
    st.saveT = setTimeout(async () => {
      try { const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}`, { method: "PUT", body: JSON.stringify(patch) }); st.ss.script = r.session.script; if (!quiet) toast("已儲存"); }
      catch (e) { toast(e.message, true); }
    }, 500);
  }
  function detectTitle(script) {
    const t = String(script || "");
    const m = t.match(/^#\s+(.{1,50})\s*$/m) || t.match(/^【(.{1,50})】/m);
    if (m) return m[1].replace(/[#*`]/g, "").trim();
    const first = t.split("\n").map((x) => x.trim()).find(Boolean);
    return first && first.length <= 40 && !/^[#>\-*`【]/.test(first) ? first : null;
  }
  function renderSuggest() {
    const el = $("#wb-suggest"), s = st.ss;
    const t = s && s.script ? detectTitle(s.script) : null;
    const key = s ? s.updated + "|" + t : "";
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
    $("#wb-suggest-yes").onclick = async () => { await renameTo(t); el.hidden = true; };
    $("#wb-suggest-no").onclick = () => { st.suggestIgnore.add(key); el.hidden = true; };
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
        body.innerHTML = `<div class="wb-script"><textarea id="wb-script-ta">${esc(s.script)}</textarea></div>`;
        $("#wb-script-ta").oninput = (e) => { s.script = e.target.value; save({ script: s.script }); };
      } else body.innerHTML = `<div class="wb-script md">${md(s.script)}</div>`;
      return;
    }
    const shots = s.shots || [];
    if (!shots.length) { body.innerHTML = `<div class="wb-blank"><b>分鏡表還沒產生</b>劇本確定後，請 AI「依劇本拆成分鏡表」。<br>每一鏡都會附圖片提示詞與運鏡，可一鍵建立到畫布。</div>`; return; }
    const total = shots.reduce((t, x) => t + (+x.seconds || 0), 0);
    const F = (label, k, x, i, mono) => st.edit
      ? `<label class="wb-f"><span>${label}</span><textarea data-i="${i}" data-k="${k}" rows="${mono ? 3 : 2}">${esc(x[k])}</textarea></label>`
      : x[k] ? `<div class="wb-f"><span>${label}</span><div class="${mono ? "mono" : ""}">${esc(x[k])}</div></div>` : "";
    body.innerHTML = `<div class="wb-shots"><div class="muted" style="font-size:12.5px">共 ${shots.length} 鏡 · 約 ${total} 秒</div>` + shots.map((x, i) => `
      <div class="wb-shot">
        <div class="wb-shot-no">${String(i + 1).padStart(2, "0")}<small>${st.edit ? `<input class="wb-sec" type="number" min="4" max="10" data-i="${i}" data-k="seconds" value="${x.seconds}">` : `${x.seconds} 秒`}</small></div>
        <div>
          <div class="wb-shot-h">${st.edit ? `<input data-i="${i}" data-k="title" value="${esc(x.title)}">
              <button type="button" data-mv="${i}:-1" title="上移" ${i ? "" : "disabled"}>↑</button><button type="button" data-mv="${i}:1" title="下移" ${i < shots.length - 1 ? "" : "disabled"}>↓</button><button type="button" data-del="${i}" title="刪除">✕</button>`
            : `<b>${esc(x.title || `分鏡 ${i + 1}`)}</b>`}</div>
          ${F("畫面", "desc", x, i)}${F("運鏡光線", "camera", x, i)}${F("圖片提示詞", "prompt", x, i, true)}${F("負面提示詞", "negative", x, i, true)}${F("影片運動", "motion", x, i, true)}
        </div>
      </div>`).join("") + (st.edit ? `<button type="button" class="ghost" id="wb-add-shot">＋ 新增一鏡</button>` : "") + "</div>";
    if (st.edit) {
      const put = () => { clearTimeout(st.saveT); st.saveT = setTimeout(() => api(`/api/projects/${st.pid}/workbench/${st.sid}`, { method: "PUT", body: JSON.stringify({ shots: s.shots }) }).then(() => updateHeader()).catch((e) => toast(e.message, true)), 600); };
      body.querySelectorAll("[data-k]").forEach((el) => el.oninput = () => { const x = s.shots[+el.dataset.i]; x[el.dataset.k] = el.dataset.k === "seconds" ? Math.max(4, Math.min(10, +el.value || 5)) : el.value; put(); });
      body.querySelectorAll("[data-mv]").forEach((b) => b.onclick = () => { const [i, d] = b.dataset.mv.split(":").map(Number); [s.shots[i], s.shots[i + d]] = [s.shots[i + d], s.shots[i]]; put(); renderDoc(); });
      body.querySelectorAll("[data-del]").forEach((b) => b.onclick = () => { s.shots.splice(+b.dataset.del, 1); put(); renderDoc(); });
      $("#wb-add-shot").onclick = () => { s.shots.push({ title: `分鏡 ${s.shots.length + 1}`, seconds: 5, desc: "", camera: "", prompt: "", negative: "", motion: "" }); put(); renderDoc(); };
    }
  }

  // ---------------------------------------------------------------- 作品名稱重新命名
  async function renameTo(t) {
    t = String(t || "").trim().slice(0, 60);
    if (!t || !st.sid || t === st.ss.title) return;
    const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}`, { method: "PUT", body: JSON.stringify({ title: t }) });
    st.ss = r.session; updateHeader(); renderSuggest(); refreshSessions();
    toast(`作品名稱已改為「${t}」`);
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
          <label><input type="radio" name="wb-copy" value="0" checked><div><b>搬移</b>：此工作階段（含對話、劇本、分鏡）整組移到新專案，來源專案不再保留。</div></label>
          <label><input type="radio" name="wb-copy" value="1"><div><b>複製</b>：新專案取得分鏡與劇本副本，來源專案完整保留此工作階段。</div></label>
        </div>`,
      onOk: async (close, btn) => {
        const work = $("#wb-d-work", btn.closest(".wb-pop")).value.trim();
        const title = $("#wb-d-title", btn.closest(".wb-pop")).value.trim() || work;
        if (!title) throw new Error("請填新專案名稱");
        const copy = d.el.querySelector('input[name=wb-copy]:checked')?.value === "1";
        btn.disabled = true; btn.textContent = "建立中…";
        if (work && work !== s.title) { try { await renameTo(work); } catch (e) {} }
        await doToProject("new", { title, copy });
        close();
      },
    });
  }
  async function doToProject(mode, extra) {
    try {
      const r = await api(`/api/projects/${st.pid}/workbench/${st.sid}/to-project`, { method: "POST", body: JSON.stringify({ mode, ...extra }) });
      if (r.created) store.set("reach.wb.last", { pid: r.pid, sid: r.sid });
      const t = document.createElement("div"); t.className = "toast";
      t.innerHTML = (r.created ? `已${r.moved ? "搬移並建立" : "複製"}專案「${esc(r.title)}」：${r.shots} 個分鏡` : `已加入 ${r.shots} 組「圖片 → 影片」節點`)
        + `　<a href="/canvas?pid=${encodeURIComponent(r.pid)}" style="color:inherit;text-decoration:underline">開啟畫布 →</a>`
        + (r.created ? `　<a href="/studio?pid=${encodeURIComponent(r.pid)}" style="color:inherit;text-decoration:underline">專案工作室 →</a>` : "");
      document.body.appendChild(t); setTimeout(() => t.remove(), 9000);
      if (r.created && r.moved) setTimeout(() => { location.href = `/workbench?pid=${encodeURIComponent(r.pid)}&sid=${encodeURIComponent(r.sid)}`; }, 1500);
      else if (r.created) { await refreshProjects(); st.pid = r.pid; $("#wb-project").value = r.pid; await openSession(r.sid); }
      else renderDoc();
    } catch (e) { toast(e.message, true); }
  }
  async function refreshProjects() { const { projects } = await api("/api/projects"); st.projects = projects || []; return st.projects; }
  $("#wb-canvas").onclick = () => toProject("new");
  $("#wb-canvas-here").onclick = () => toProject("current");
  $("#wb-edit").onclick = () => { st.edit = !st.edit; renderDoc(); };
  document.querySelectorAll("#wb-tabs button").forEach((b) => b.onclick = () => setTab(b.dataset.tab));

  // ---------------------------------------------------------------- 工作階段
  async function refreshSessions() {
    const { sessions } = await api(`/api/projects/${st.pid}/workbench`);
    $("#wb-session").innerHTML = sessions.length ? sessions.map((x) => `<option value="${x.id}" ${x.id === st.sid ? "selected" : ""}>${esc(x.title)}${x.shots ? ` · ${x.shots} 鏡` : ""}</option>`).join("") : `<option value="">（尚無工作階段）</option>`;
    return sessions;
  }
  async function openSession(sid) {
    const { session } = await api(`/api/projects/${st.pid}/workbench/${sid}`);
    st.sid = sid; st.ss = session; st.ask = null; st.edit = false;
    history.replaceState(null, "", `/workbench?pid=${st.pid}&sid=${sid}`);
    store.set("reach.wb.last", { pid: st.pid, sid });
    renderSets(); renderMsgs(); updateHeader();
    setTab(session.script ? "script" : (session.shots || []).length ? "shots" : "script");
    $("#wb-text").focus();
  }
  async function createSession(opts = {}) {
    const { session } = await api(`/api/projects/${st.pid}/workbench`, { method: "POST", body: JSON.stringify(opts) });
    await refreshSessions(); await openSession(session.id); await refreshSessions();
    return session;
  }
  $("#wb-session").onchange = (e) => e.target.value && openSession(e.target.value);
  $("#wb-project").onchange = (e) => { if (e.target.value) location.href = `/workbench?pid=${encodeURIComponent(e.target.value)}`; };

  // ---------------------------------------------------------------- ＋：選擇 Skill／開始新工作階段
  const newBtn = $("#wb-new"), newMenu = $("#wb-new-menu");
  newBtn.onclick = (e) => { e.stopPropagation(); newMenu.hidden = !newMenu.hidden; newBtn.setAttribute("aria-expanded", String(!newMenu.hidden)); };
  document.addEventListener("click", (e) => { if (newMenu && !newMenu.hidden && !e.target.closest(".menu-wrap")) { newMenu.hidden = true; newBtn.setAttribute("aria-expanded", "false"); } });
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

  // ---------------------------------------------------------------- 收合與拖曳
  function applySplit(px) {
    const w = Math.max(280, Math.min(px, window.innerWidth * 0.6));
    $("#wb").style.gridTemplateColumns = `${w}px 6px 1fr`;
    store.set("reach.wb.split", w);
  }
  $("#wb-split").addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const startX = e.clientX, startW = $("#wb-chat-col").getBoundingClientRect().width;
    const move = (ev) => applySplit(startW + ev.clientX - startX);
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  });
  $("#wb-split").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    applySplit($("#wb-chat-col").getBoundingClientRect().width + (e.key === "ArrowRight" ? 16 : -16));
  });
  function setCollapsed(v) {
    st.collapsed = v;
    $("#wb").classList.toggle("collapsed", v);
    $("#wb-chat-toggle").title = v ? "展開對話區" : "收合對話區";
    $("#wb-uncollapse").hidden = !v;
    store.set("reach.wb.collapsed", v);
  }
  $("#wb-chat-toggle").onclick = () => setCollapsed(!st.collapsed);
  $("#wb-uncollapse").onclick = () => setCollapsed(false);

  // ---------------------------------------------------------------- 空狀態
  function renderEmptyProject() {
    $("#wb-project").innerHTML = ""; $("#wb-session").innerHTML = "";
    $("#wb-work-name").textContent = "—"; $("#wb-status").hidden = true;
    $("#wb-msgs").innerHTML = `<div class="wb-empty"><b>還沒有專案</b>先建立一個專案，或直接從 Skill 庫開始新的工作階段。</div>`;
    $("#wb-doc").innerHTML = `<div class="wb-blank"><b>尚未有專案</b>建立專案後，這裡會顯示劇本與分鏡表。</div>`;
    $("#wb-sets").innerHTML = "";
  }
  function renderEmptySession() {
    $("#wb-msgs").innerHTML = `<div class="wb-empty"><b>尚無工作階段</b>按「＋」開始，或從 Skill 庫選擇技能。</div>`;
    $("#wb-doc").innerHTML = `<div class="wb-blank"><b>尚未選擇工作階段</b>從左上角選擇專案與工作階段，或按「＋」開始。</div>`;
  }

  // ---------------------------------------------------------------- Skill 庫啟動：歸屬確認
  async function confirmIncoming(incoming) {
    const skillLabel = incoming.skill_name || "自由創作";
    const defName = (incoming.text || "").slice(0, 16) || skillLabel;
    const opts = st.projects.map((p) => `<option value="${esc(p.id)}">${esc(p.title)}</option>`).join("");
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
          const r = await api("/api/projects", { method: "POST", body: JSON.stringify({ idea: incoming.text || skillLabel, title: name }) });
          pid = r.plan.id; st.projects = [...st.projects, { id: pid, title: r.plan.title }];
        } else {
          pid = $("#wb-d-target", d.el).value;
          if (!pid) throw new Error("請選擇目標專案");
        }
        const w = $("#wb-d-work", d.el).value.trim();
        st.pid = pid;
        $("#wb-project").innerHTML = st.projects.map((p) => `<option value="${esc(p.id)}" ${p.id === pid ? "selected" : ""}>${esc(p.title)}</option>`).join("");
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
  async function renderEmpty() { await refreshProjects(); if (!st.projects.length) renderEmptyProject(); else { st.pid = st.projects[0].id; $("#wb-project").innerHTML = st.projects.map((p) => `<option value="${esc(p.id)}" ${p.id === st.pid ? "selected" : ""}>${esc(p.title)}</option>`).join(""); const sessions = await refreshSessions(); sessions.length ? await openSession(sessions[0].id) : renderEmptySession(); } }

  // ---------------------------------------------------------------- 啟動
  async function boot() {
    const [cfg, list] = await Promise.all([api("/api/config"), api("/api/projects")]);
    st.cfg = cfg; st.projects = list.projects || [];
    $("#wb-model").textContent = `對話模型：${cfg.routing.script.model}`;
    const savedSplit = store.get("reach.wb.split", 0);
    if (savedSplit >= 280) applySplit(savedSplit);
    setCollapsed(!!store.get("reach.wb.collapsed", false));
    const q = new URLSearchParams(location.search), last = store.get("reach.wb.last", {});
    let incoming = null;
    try { incoming = JSON.parse(sessionStorage.getItem("reach.workbench.new") || "null"); sessionStorage.removeItem("reach.workbench.new"); } catch {}
    if (incoming) {
      const qpid = q.get("pid");
      if (qpid && st.projects.some((p) => p.id === qpid)) {  // 深連結明確指定 → 直接歸屬
        st.pid = qpid;
        $("#wb-project").innerHTML = st.projects.map((p) => `<option value="${esc(p.id)}" ${p.id === qpid ? "selected" : ""}>${esc(p.title)}</option>`).join("");
        await createSession({ skill: incoming.skill || "", models: incoming.models || {}, gen_mode: incoming.gen_mode || "manual" });
        if (incoming.text) send(incoming.text);
      } else {
        await confirmIncoming(incoming);  // 未確認目標前不寫入任何專案
      }
      return;
    }
    let pid = q.get("pid") || last.pid;
    if (pid && !st.projects.some((p) => p.id === pid)) pid = null;
    if (!pid && st.projects.length) pid = st.projects[0].id;
    if (!st.projects.length) { renderEmptyProject(); return; }
    st.pid = pid;
    $("#wb-project").innerHTML = st.projects.map((p) => `<option value="${esc(p.id)}" ${p.id === pid ? "selected" : ""}>${esc(p.title)}</option>`).join("");
    const sessions = await refreshSessions();
    const sid = q.get("sid") || (last.pid === pid ? last.sid : null);
    if (sid && sessions.some((x) => x.id === sid)) await openSession(sid);
    else if (sessions.length) await openSession(sessions[0].id);
    else renderEmptySession();
    updateHeader();
  }
  boot().catch((e) => { toast(e.message, true); renderEmptyProject(); });
})();
