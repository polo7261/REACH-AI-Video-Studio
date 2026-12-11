(() => {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k) => window.REACH.t(k);
  const STEP_KEY = { script: "tool.script", character: "tool.character", keyframe: "tool.keyframe", video: "tool.video", tts: "tool.tts" };
  let cfg = null, projects = [];

  function toast(msg, isErr = false) {
    const el = document.createElement("div");
    el.className = `toast${isErr ? " err" : ""}`;
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 3200);
  }

  // ---- NOVICE-01：新手區｜專業區切換（記住上次選擇，localStorage 需 try/catch）----
  // 專業區 → 直接導向 /director（AI 導演），不顯示新手表單；再次進首頁若上次選專業區 → 同樣導向。
  // HOME-COMPOSER P1：靈感提示詞（一鍵帶入輸入框）
  const INSPIRATION = {
    cyberpunk: "賽博龐克風格的雨夜都市，霓虹燈光在濕漉漉的街道上折射，一名偵探追逐著身影",
    nightmarket: "台灣夜市走讀：從臭豆腐攤的熱氣到套圈圈的歡呼，捕捉市集的人情與煙火",
    pet: "療癒系寵物日常：一隻橘貓從午睡醒來，追陽光、打翻水杯、最後窩回沙發角落",
    forest: "暗黑奇幻森林：霧氣繚繞的古樹之間，發光的白鹿引導迷路的旅人走向出口",
  };

  const ZONE_KEY = "reach.home.zone";
  // HOME-COMPOSER P2：新手區／專業區改為同一表單原地切換（照設計 demo）。
  // 專業區：副標換「自由配置節點流程…」＋展開「工作流／推論」膠囊；送出後仍進 /studio 專業流程。
  // 記住上次選擇：上次是 pro → 進頁直接還原 pro 模式（不跳轉，可切回）。
  let zone = (() => { try { return localStorage.getItem(ZONE_KEY); } catch { return null; } })() === "pro" ? "pro" : "novice";

  function goZone(z) {
    zone = z;
    try { localStorage.setItem(ZONE_KEY, z); } catch { /* 隱私模式等：不擋切換 */ }
    const nov = $("#zone-novice"), pro = $("#zone-pro");
    nov.classList.toggle("active", z === "novice");
    nov.setAttribute("aria-selected", String(z === "novice"));
    pro.classList.toggle("active", z === "pro");
    pro.setAttribute("aria-selected", String(z === "pro"));
    const sub = $("#hero-sub");
    if (sub) sub.textContent = t(z === "pro" ? "home.heroSubPro" : "home.heroSub");
    const extra = $("#hc-pro-extra");
    if (extra) {
      extra.hidden = z !== "pro";
      extra.classList.toggle("flex", z === "pro");  // display:flex 才會與其他膠囊同排
    }
    moveIndicatorTo(z === "pro" ? pro : nov, true);
  }
  $("#zone-novice").addEventListener("click", () => goZone("novice"));
  $("#zone-pro").addEventListener("click", () => goZone("pro"));

  // HOME-COMPOSER P2：膠囊跟隨滑鼠——橘色塊平滑滑到 hover 的 tab，離開滑回 active
  const indicator = $("#zone-indicator");
  const tabNovice = $("#zone-novice"), tabPro = $("#zone-pro");
  const tabsBox = $(".zone-tabs");
  function moveIndicatorTo(tab, instant = false) {
    if (!indicator || !tab || !tabsBox) return;
    if (instant) indicator.style.transition = "none";
    // offsetLeft／offsetWidth 相對 offsetParent（.zone-tabs）padding box，邊框＋padding 自動含入，無手寫常數
    indicator.style.width = `${tab.offsetWidth}px`;
    indicator.style.transform = `translateX(${tab.offsetLeft}px)`;
    if (instant) requestAnimationFrame(() => { indicator.style.transition = ""; });
  }
  function activeTab() { return tabNovice.classList.contains("active") ? tabNovice : tabPro; }
  if (indicator) {
    // 初始定位（字體載入後寬度可能變，載入完成再校一次）
    moveIndicatorTo(activeTab(), true);
    if (document.fonts?.ready) document.fonts.ready.then(() => moveIndicatorTo(activeTab(), true));
    window.addEventListener("resize", () => moveIndicatorTo(activeTab(), true));
    [tabNovice, tabPro].forEach((tab) => {
      tab.addEventListener("mouseenter", () => moveIndicatorTo(tab));
      tab.addEventListener("focus", () => moveIndicatorTo(tab));
    });
    tabsBox.addEventListener("mouseleave", () => moveIndicatorTo(activeTab()));
  }
  goZone(zone);  // HOME-COMPOSER P2：還原上次模式（indicator 定位、副標、專業膠囊）
  // HOME-COMPOSER：參考圖改禁用圖示＋tooltip（#hero-ref disabled，無需事件）

  // 匿名送出 → 401：開啟登入彈窗並帶 onSuccess；登入成功後 shell.js 呼叫 onSuccess(uid) 以
  // 表單目前的值原地重送。重送帶 X-Expected-User（D23）與同一個 Idempotency-Key（START-01 P0-3）。
  // CSRF：POST 帶 X-Requested-With 即通過 gate 的 header 檢查（_csrf_ok），登入回應已設
  // session cookie，重送不需任何 token、不放寬 CSRF。

  // START-01 P0-3：冪等鍵——每次「新提交」產生一個 key；同一段輸入的重送（401 登入後重送、
  // 錯誤重試）沿用同一個 key；輸入改變才換 key。
  const newIdemKey = () => (crypto.randomUUID ? crypto.randomUUID() : `k-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`);
  let create = null;  // { key, idea }

  // NOVICE-01：失敗才在首頁顯示錯誤與重試（成功直接跳轉 Studio，不再停在首頁進度視窗）。
  function showFormError(msg, retryFn = null) {
    const box = $("#hero-err");
    if (!box) return;
    box.hidden = false;
    box.innerHTML = "";
    const span = document.createElement("span");
    span.textContent = msg;
    box.appendChild(span);
    if (retryFn) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "ghost small";
      b.textContent = t("home.actRetry");
      b.addEventListener("click", retryFn);
      box.appendChild(b);
    }
    const link = document.createElement("a");  // R2/S5：失敗訊息附「前往模型設定」
    link.href = "/api-page"; link.className = "ghost small";
    link.textContent = t("home.openModelSettings");
    box.appendChild(link);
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
    create = { key, idea };
    const errBox = $("#hero-err");
    if (errBox) errBox.hidden = true;
    try {
      const res = await fetch("/api/projects", {
        method: "POST",
        headers: {
          "Content-Type": "application/json", "X-Requested-With": "fetch",
          "Idempotency-Key": key,
          ...(typeof expectedUid === "string" || typeof expectedUid === "number" ? { "X-Expected-User": String(expectedUid) } : {}),
        },
        body: JSON.stringify({
          idea,
          auto_proposal: true,  // NOVICE-01：先發展 AI 創作提案（採用後才寫劇本）
          zone,  // HOME-COMPOSER P2：novice｜pro（後端現階段僅記錄，流程整合第二階段）
          workflow: zone === "pro" ? ($("#hc-workflow").value || "全自動") : undefined,
          compute: zone === "pro" ? ($("#hc-compute").value || "本機優先") : undefined,
          ratio: $("#hero-ratio").value || "16:9",
          duration: $("#hero-duration").value || "auto",  // "auto" 或秒數
          style: $("#hero-style").value || "auto",        // "auto" 或風格名稱
        }),
      });
      if (res.status === 401) {
        window.REACH?.showAuth?.(false, {
          onSuccess: (uid) => start(uid, key),
          onClose: () => { showFormError(t("home.loginCancel"), () => start(null, create?.key)); restoreBtn(); },
        });
        return;  // 登入中維持 disabled；onSuccess → start 重設、onClose → restoreBtn
      }
      if (res.status === 409) {
        const errBody = await res.json().catch(() => ({}));
        if (errBody.error === "identity_changed") {  // 帳號已變更：不保留，重新開始
          toast(t("auth.identityChanged"), true); location.reload(); return;
        }
        if (errBody.code === "idempotency_pending") {  // 另一個請求正在建立
          showFormError(`${t("home.pending")}（retry_after ${errBody.retry_after ?? "—"}s）`, () => start(null, create?.key));
        } else {  // 同鍵不同內容 → 換新 key 後可重試（輸入已與原鍵內容不同）
          create.key = newIdemKey();
          showFormError(errBody.error || t("home.createFailed"), () => start(null, create?.key));
        }
        restoreBtn();
        return;
      }
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
      // NOVICE-01：建立成功（提案 job 已在背景排入）→ 直接跳轉 Studio；提案進度在 Studio 顯示。
      location.href = `/studio?pid=${encodeURIComponent(body.plan.id)}`;
    } catch (err) {
      showFormError(err.message, () => start(null, create?.key));
      restoreBtn();
    }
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

  // HOME-COMPOSER P1：靈感一鍵帶入
  document.querySelectorAll(".hi-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      const ta = $("#hero-idea");
      ta.value = INSPIRATION[pill.dataset.insp] || "";
      ta.focus();
    });
  });
  window.REACH.onLang(() => {
    renderModels(); renderRecent();
    const ref = $("#hero-ref"); if (ref) ref.title = t("home.refSoonTitle");
  });

  fetch("/api/config").then((r) => r.json()).then((d) => { cfg = d; renderModels(); }).catch(() => { $("#model-strip").innerHTML = ""; });
  fetch("/api/projects").then((r) => r.json()).then((d) => { projects = d.projects || []; renderRecent(); }).catch(() => { $("#recent").innerHTML = ""; });
})();
