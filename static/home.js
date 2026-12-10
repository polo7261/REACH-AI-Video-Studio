(() => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k) => window.REACH.t(k);
  const STEP_KEY = { script: "tool.script", character: "tool.character", keyframe: "tool.keyframe", video: "tool.video", tts: "tool.tts" };
  let cfg = null, projects = [];

  function toast(msg, isErr = false) {
    const el = document.createElement("div");
    el.className = "toast" + (isErr ? " err" : ""); el.textContent = msg;
    document.body.appendChild(el); setTimeout(() => el.remove(), isErr ? 6000 : 3000);
  }

  // 匿名送出 → 401：開啟登入彈窗並帶 onSuccess；登入成功後 shell.js 呼叫 onSuccess(uid) 以
  // textarea 目前的值原地重送，取代先前的草稿暫存＋reload（D17 簡化方案）。重送帶
  // X-Expected-User（D23）與同一個 Idempotency-Key（START-01 P0-3）。
  // CSRF：POST 帶 X-Requested-With 即通過 gate 的 header 檢查（_csrf_ok），登入回應已設
  // session cookie，重送不需任何 token、不放寬 CSRF。

  // START-01 P0-3：冪等鍵——每次「新提交」產生一個 key；同一段輸入的重送（401 登入後重送、
  // 網路錯誤重試）沿用同一個 key；輸入改變才換 key。
  const newIdemKey = () => (crypto.randomUUID ? crypto.randomUUID() : `k-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`);
  let create = null;  // { key, idea, pid, modal }

  const fmtSec = (sec) => `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(Math.floor(sec % 60)).padStart(2, "0")}`;

  // START-01 P0-4：建立進度彈窗。沿用 shell.js auth-pop 的 card 樣式與「點遮罩／ESC 不關閉」
  // 實作（cfabab4）；暖色系（--warn）與明暗主題變數。P0 階段清單只有「建立創作專案」。
  function openCreateModal(idea) {
    const mask = document.createElement("div");
    mask.className = "auth-mask";
    mask.innerHTML = `
      <div class="start-pop card" role="dialog" aria-modal="true" aria-label="create-progress" tabindex="-1">
        <h3>${esc(t("home.mTitle"))}</h3>
        <p class="start-idea" data-start-idea>${esc(idea)}</p>
        <ol class="start-stages" data-start-stages></ol>
        <div class="start-elapsed muted"><span>${esc(t("home.elapsed"))}</span> <b class="mono" data-start-elapsed>00:00</b></div>
        <div class="start-state" data-start-state></div>
        <div class="start-err" data-start-err hidden></div>
        <div class="start-actions">
          <button type="button" class="auth-cta" data-open disabled>${esc(t("home.actOpen"))}</button>
          <button type="button" class="ghost" data-bg>${esc(t("home.actBackground"))}</button>
          <button type="button" class="ghost" data-retry hidden>${esc(t("home.actRetry"))}</button>
        </div>
      </div>`;
    document.body.appendChild(mask);
    mask.querySelector(".start-pop").focus();
    const t0 = Date.now();
    const timer = setInterval(() => {
      const el = mask.querySelector("[data-start-elapsed]");
      if (el) el.textContent = fmtSec((Date.now() - t0) / 1000);  // 前端計時，只顯示
    }, 1000);
    // 點遮罩、按 ESC 不關閉（沿用 auth-pop；吞掉事件不影響背景）
    const onDocKey = (e) => {
      if (!mask.isConnected) return;
      if (e.key === "Escape" || !(e.target instanceof Node) || !mask.contains(e.target)) { e.preventDefault(); e.stopPropagation(); }
    };
    document.addEventListener("keydown", onDocKey, true);
    const swallow = (e) => { if (e.target instanceof Node && !mask.querySelector(".start-pop").contains(e.target)) { e.preventDefault(); e.stopPropagation(); } };
    mask.addEventListener("click", swallow, true);
    const stages = new Map();  // key → { label, state }
    const stagesEl = mask.querySelector("[data-start-stages]");
    const stateEl = mask.querySelector("[data-start-state]");
    const errEl = mask.querySelector("[data-start-err]");
    const openBtn = mask.querySelector("[data-open]");
    const retryBtn = mask.querySelector("[data-retry]");
    const bgBtn = mask.querySelector("[data-bg]");
    const renderStages = () => {
      stagesEl.innerHTML = [...stages.entries()].map(([k, s]) =>
        `<li class="st-${esc(s.state)}"><span class="st-dot"></span><span>${esc(s.label)}</span></li>`).join("");
    };
    let onClose = null;
    let retryFn = null;
    const close = () => {
      clearInterval(timer);
      document.removeEventListener("keydown", onDocKey, true);
      mask.remove();
      if (onClose) onClose();
    };
    bgBtn.addEventListener("click", close);  // 「背景執行」：關彈窗、留首頁
    const handle = {
      root: mask,
      setOnClose(fn) { onClose = fn || null; },
      setRetry(fn) { retryFn = fn || null; },
      setIdea(v) { mask.querySelector("[data-start-idea]").textContent = v; },
      setStage(key, label, state) { stages.set(key, { label, state }); renderStages(); },
      clearError() { errEl.hidden = true; errEl.textContent = ""; retryBtn.hidden = true; },
      setFailed(msg) {
        errEl.hidden = false; errEl.textContent = msg;
        const link = document.createElement("a");  // R2/S5：失敗訊息附「前往模型設定」
        link.href = "/api-page"; link.textContent = t("home.openModelSettings");
        errEl.appendChild(document.createElement("br"));
        errEl.appendChild(link);
        retryBtn.hidden = false;
        stateEl.textContent = t("home.createFailed");
      },
      setNote(txt) { stateEl.textContent = txt; },  // 中性狀態文字（專案已建立／等待登入…）
      allowOpen(pid) {
        openBtn.disabled = false;
        openBtn.onclick = () => { location.href = `/studio?pid=${encodeURIComponent(pid)}`; };
      },
      close,
    };
    retryBtn.addEventListener("click", () => { if (retryFn) retryFn(); });
    return handle;
  }

  async function start(expectedUid = null, key = null) {
    const idea = $("#hero-idea").value.trim();
    if (!idea) { toast(t("common.needIdea"), true); $("#hero-idea").focus(); return; }
    const btn = $("#hero-start");
    const label = btn.querySelector("span");
    btn.disabled = true;
    label.textContent = t("home.creating");
    // 新提交（無 key／輸入已改變）→ 新 key；重送沿用同一個 key
    if (!key || !create || create.idea !== idea) key = newIdemKey();
    if (!create || create.idea !== idea || !(create.modal && create.modal.root.isConnected)) {
      if (create?.modal) create.modal.close();
      create = { key, idea, pid: null, modal: openCreateModal(idea) };
    } else {
      create.key = key;
    }
    const m = create.modal;
    m.setStage("create", t("home.stageCreate"), "running");
    m.clearError();
    try {
      const res = await fetch("/api/projects", {
        method: "POST",
        headers: {
          "Content-Type": "application/json", "X-Requested-With": "fetch",
          "Idempotency-Key": key,
          ...(typeof expectedUid === "string" || typeof expectedUid === "number" ? { "X-Expected-User": String(expectedUid) } : {}),
        },
        body: JSON.stringify({ idea, auto_script: true }),  // START-01 P1-6：建立後即排背景劇本生成
      });
      if (res.status === 401) {
        m.setNote(t("auth.loading"));  // 等待登入；登入成功後 onSuccess 原地重送（同一個 key）
        window.REACH?.showAuth?.(false, {
          onSuccess: (uid) => start(uid, key),
          onClose: () => { m.setFailed(t("home.loginCancel")); m.setRetry(() => start(null, create?.key)); restoreBtn(); },
        });
        return;
      }
      if (res.status === 409) {
        const errBody = await res.json().catch(() => ({}));
        if (errBody.error === "identity_changed") {  // 帳號已變更：不保留，重新開始
          toast(t("auth.identityChanged"), true); location.reload(); return;
        }
        if (errBody.code === "idempotency_pending") {  // 另一個請求正在建立
          m.setFailed(`${t("home.pending")}（retry_after ${errBody.retry_after ?? "—"}s）`);
        } else {  // 同鍵不同內容 → 換新 key 後可重試（輸入已與原鍵內容不同）
          create.key = newIdemKey();
          m.setFailed(errBody.error || t("home.createFailed"));
        }
        m.setRetry(() => start(null, create?.key));
        restoreBtn();
        return;
      }
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
      create.pid = body.plan.id;
      m.setStage("create", t("home.stageCreate"), "done");
      if (body.job) {
        // START-01 P1-6：auto_script——專案已建立，第二階段「生成劇本與分鏡」以
        // GET /api/jobs/<jid> 輪詢只顯示；彈窗關閉（或離開頁面）後停止輪詢，不影響 job。
        m.setNote(t("home.scriptQueued"));
        pollScriptStage(m, body.job.id);
      } else {
        m.setNote(t("home.created"));  // 不自動跳轉（P0-5）
      }
      m.allowOpen(body.plan.id);
      m.setRetry(() => start(null, create?.key));  // 建立階段失敗重送沿用同一把鍵
      restoreBtn();
      refreshRecent();  // 新專案立即插入「最近專案」
    } catch (err) {
      m.setFailed(err.message);
      m.setRetry(() => start(null, create?.key));
      restoreBtn();
    }
  }

  // START-01 P1-6：輪詢 script job（只顯示）。彈窗已關（root 不在 DOM）即停止；離開頁面
  // 時 JS 結束同樣停止——job 由後端背景 worker 繼續，不受前端影響。
  function pollScriptStage(m, jid) {
    m.setStage("script", t("home.stageScript"), "running");
    const tick = async () => {
      if (!(m.root && m.root.isConnected)) return;
      let st = null, msg = "";
      try {
        const b = await fetch(`/api/jobs/${encodeURIComponent(jid)}`).then((r) => r.json());
        st = b.job?.state; msg = b.job?.message || "";
      } catch { st = "unknown"; }
      if (!(m.root && m.root.isConnected)) return;
      if (st === "succeeded") {
        m.setStage("script", t("home.stageScript"), "done");
        m.setNote(t("home.scriptDone"));
        refreshRecent();
        return;
      }
      if (st === "error" || st === "failed") {
        m.setStage("script", t("home.stageScript"), "failed");
        m.setFailed(msg || t("home.createFailed"));  // job.message 已是中文失敗原因
        const pid = create?.pid;
        m.setRetry(() => pid && retryScript(pid));
        return;
      }
      setTimeout(tick, 3000);
    };
    tick();
  }

  // START-01 P1-6：劇本階段失敗的重試——沿用原專案重排（P1-3），不新增專案。
  async function retryScript(pid) {
    const m = create?.modal;
    if (!m || !(m.root && m.root.isConnected)) return;
    m.setStage("script", t("home.stageScript"), "running");
    m.clearError();
    try {
      const res = await fetch(`/api/projects/${encodeURIComponent(pid)}/script/jobs`, {
        method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" }, body: "{}",
      });
      const b = await res.json();
      if (!res.ok) throw new Error(b.error || `HTTP ${res.status}`);
      pollScriptStage(m, b.job.id);
    } catch (err) { m.setFailed(err.message); }
  }

  function restoreBtn() {
    const btn = $("#hero-start");
    btn.disabled = false;
    btn.querySelector("span").textContent = t("home.start");
  }

  function renderModels() {
    if (!cfg) return;
    $("#model-strip").innerHTML = cfg.steps.map((s) => {
      const r = cfg.routing[s.id];
      const p = cfg.providers.find((x) => x.id === r.provider) || {};
      return `<a class="model-chip" href="/api-page">
        <span class="muted">${esc(t(STEP_KEY[s.id] || s.label))}</span>
        <b class="mono">${esc(r.model)}</b>
        <span class="chip ${p.scope === "local" ? "warn" : "use"}">${p.scope === "local" ? "LOCAL" : "CLOUD"}</span></a>`;
    }).join("");
  }

  // F1-a：首頁「最近專案」分兩區——「專案」（creation_source=studio）與
  // 「自由創作」（workbench／canvas／director，unknown 標「未開始」）。
  // 兩區各自依更新時間排序（後端已依 mtime 排序，保持原順序）、各自顯示最近 8 筆；
  // 沒資料的區塊顯示空狀態，不整區消失。卡片導向依後端 workspace 決策表。
  const RECENT_N = 8;

  // START-01 P2-2：專案卡片真實狀態（後端推導 lifecycle → 既有 chip 樣式）
  const LIFE_CHIP = { preparing: "warn", scripting: "warn", awaiting: "", done: "ok", failed: "err" };

  function lifeChip(p) {
    const life = p.lifecycle || "awaiting";
    return `<span class="chip ${LIFE_CHIP[life] || ""} rzone-tag">${esc(t(`life.${life}`))}</span>`;
  }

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
        <span class="rthumb">${p.cover ? `<img src="/media/${esc(p.id)}/${esc(p.cover)}" alt="" loading="lazy">`
          : p.cover_video ? `<video src="/media/${esc(p.id)}/${esc(p.cover_video)}" preload="metadata" muted playsinline></video>`
          : '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3z"/></svg>'}</span>
        <span class="rmeta"><b>${esc(p.title)}</b>
          <span class="muted">${esc((p.created_at || "").slice(0, 10))} · ${p.shots} 鏡 · ${p.images} 圖 / ${p.videos} 片</span>
          <span class="rmeta-tags">${lifeChip(p)}${tag}${ro}</span>
        </span>
      </a>`;
  }

  function zoneSection(title, items) {
    return `
      <div class="sec-row"><h2 class="sec">${esc(title)}</h2></div>
      <div class="recent">${items.length
        ? items.map(zoneHtml).join("")
        : `<div class="muted">${esc(t("home.zoneEmpty"))}</div>`}</div>`;
  }

  let lifeTimer = null;
  // START-01 P2-2：有 preparing／scripting 的專案 → 首頁每 5 秒重抓一次清單（只顯示）；
  // 沒有就不輪詢。
  function scheduleLifeRefresh() {
    clearTimeout(lifeTimer);
    const active = (projects || []).some((p) => p.lifecycle === "preparing" || p.lifecycle === "scripting");
    if (!active) return;
    lifeTimer = setTimeout(async () => { await refreshRecent(); scheduleLifeRefresh(); }, 5000);
  }

  function renderRecent() {
    const box = $("#recent");
    // 兩區恆顯示（各含空狀態），不因無資料整區消失（r1 finding）
    const byZone = { projects: [], free: [] };
    (projects || []).forEach((p) => byZone[window.REACH.projectZone(p)].push(p));
    box.innerHTML = zoneSection(t("home.zoneProjects"), byZone.projects.slice(0, RECENT_N))
      + zoneSection(t("home.zoneFree"), byZone.free.slice(0, RECENT_N));
    scheduleLifeRefresh();
  }

  async function refreshRecent() {
    try {
      const d = await fetch("/api/projects").then((r) => r.json());
      projects = d.projects || [];
      renderRecent();
    } catch { /* 保持現狀 */ }
  }

  $("#hero-start").addEventListener("click", () => start());  // 明確無參數：不可把 Event 物件當 expectedUid（r8 finding）
  $("#hero-idea").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) start(); });
  window.REACH.onLang(() => { renderModels(); renderRecent(); });

  fetch("/api/config").then((r) => r.json()).then((d) => { cfg = d; renderModels(); }).catch(() => { $("#model-strip").innerHTML = ""; });
  fetch("/api/projects").then((r) => r.json()).then((d) => { projects = d.projects || []; renderRecent(); }).catch(() => { $("#recent").innerHTML = ""; });
})();
