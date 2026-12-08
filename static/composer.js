/* CANVAS-COMPOSER-01 P0：Creative Composer 共用元件（framework-free）。
   四層版面（補充 A）＋Prompt/Agent 模式切換（B）＋C-01 模型選擇器＋C-04 生成參數。
   約束：模型清單只來自 cfg（Provider Registry，D1）；參數依 capabilities 顯示，
   未宣告者停用＋原因（D2）；資源預估只預留位置（D6）；所有圖示 SVG（不使用 Emoji）。
   Popover：ESC／點外關閉、Viewport 防溢出、獨立捲動、鍵盤可聚焦（§13）。 */
(() => {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  /* ── SVG 圖示庫（統一 18px，線性風格）── */
  const I = {
    prompt: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h16M4 12h10M4 18h7"/></svg>',
    agent: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="7" width="16" height="12" rx="3"/><circle cx="9.5" cy="13" r="1.2" fill="currentColor" stroke="none"/><circle cx="14.5" cy="13" r="1.2" fill="currentColor" stroke="none"/><path d="M12 7V4M8 4h8"/></svg>',
    quote: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/></svg>',
    template: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="2"/><path d="M4 9h16M9 9v11"/></svg>',
    magic: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="m15 4 1 2.2L18.2 7.3l-2.2 1L15 10.5l-1-2.2-2.2-1 2.2-1zM4 20l9.5-9.5M18 14l.8 1.7 1.7.8-1.7.8-.8 1.7-.8-1.7-1.7-.8 1.7-.8z"/></svg>',
    translate: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3 5h10M8 3v2M11 5c-1 4-4 7-7 8.5M6 8c1.5 3 4 5 7 6"/><path d="m13 20 4-9 4 9M14.5 17h5"/></svg>',
    expand: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3H3v6M15 21h6v-15"/><path d="M3 3l7 7M21 21l-7-7"/></svg>',
    plus: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    model: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M12 2.8 20.5 7.5v9L12 21.2 3.5 16.5v-9z"/><path d="M3.5 7.5 12 12l8.5-4.5M12 12v9.2"/></svg>',
    style: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M12 3l2.4 5.3 5.6.6-4.2 3.9 1.2 5.7L12 15.6 7 18.5l1.2-5.7L4 8.9l5.6-.6z"/></svg>',
    camera: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><rect x="3" y="7" width="13" height="11" rx="2.5"/><path d="m16 11 5-3v9l-5-3z"/></svg>',
    params: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M5 7.5h14M5 12h14M5 16.5h14"/><circle cx="9" cy="7.5" r="1.8" fill="var(--panel)"/><circle cx="15" cy="12" r="1.8" fill="var(--panel)"/><circle cx="8" cy="16.5" r="1.8" fill="var(--panel)"/></svg>',
    skill: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7"/><path d="M8 16h8"/><path d="M18 2.5l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z"/></svg>',
    assets: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
    up: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5.5 11.5 12 5l6.5 6.5"/></svg>',
    ck: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 5 5 9-10"/></svg>',
    hand: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M18 11V6a2 2 0 0 0-4 0v5M14 10V4a2 2 0 0 0-4 0v6M10 10.5V6a2 2 0 0 0-4 0v8"/><path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.9-6-2.4l-3.6-3.6a2 2 0 0 1 2.8-2.8L6 14"/></svg>',
    auto: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/><path d="m8.5 12 2.5 2.5 4.5-5"/></svg>',
    kind: {
      text: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 6h16M4 12h12M4 18h8"/></svg>',
      image: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg>',
      video: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><rect x="3" y="5" width="13" height="14" rx="3"/><path d="m16 10 5-3v10l-5-3z"/></svg>',
      tts: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
      music: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><circle cx="7" cy="18" r="3"/><circle cx="17" cy="16" r="3"/><path d="M10 18V5l10-2v13"/></svg>',
    },
  };

  // F5：模型開發商 logo（Registry model_vendor 指定；無資料＝通用 kind 圖示）
  // 單色版＝官方 logo path inline（currentColor 跟隨主題；simple-icons 收錄之官方圖形）
  const VENDOR_SVG = {
    minimax: '<svg viewBox="0 1.92 24 20.16" fill="currentColor" role="img" aria-label="MiniMax"><path d="M11.43 3.92a.86.86 0 1 0-1.718 0v14.236a1.999 1.999 0 0 1-3.997 0V9.022a.86.86 0 1 0-1.718 0v3.87a1.999 1.999 0 0 1-3.997 0V11.49a.57.57 0 0 1 1.139 0v1.404a.86.86 0 0 0 1.719 0V9.022a1.999 1.999 0 0 1 3.997 0v9.134a.86.86 0 0 0 1.719 0V3.92a1.998 1.998 0 1 1 3.996 0v11.788a.57.57 0 1 1-1.139 0zm10.572 3.105a2 2 0 0 0-1.999 1.997v7.63a.86.86 0 0 1-1.718 0V3.923a1.999 1.999 0 0 0-3.997 0v16.16a.86.86 0 0 1-1.719 0V18.08a.57.57 0 1 0-1.138 0v2a1.998 1.998 0 0 0 3.996 0V3.92a.86.86 0 0 1 1.719 0v12.73a1.999 1.999 0 0 0 3.996 0V9.023a.86.86 0 1 1 1.72 0v6.686a.57.57 0 0 0 1.138 0V9.022a2 2 0 0 0-1.998-1.997"/></svg>',
    deepseek: '<svg viewBox="0 3.17 24 17.66" fill="currentColor" role="img" aria-label="DeepSeek"><path d="M23.748 4.651c-.254-.124-.364.113-.512.233-.051.04-.094.09-.137.137-.372.397-.806.657-1.373.626-.829-.046-1.537.214-2.163.848-.133-.782-.575-1.248-1.247-1.548-.352-.155-.708-.311-.955-.65-.172-.24-.219-.509-.305-.774-.055-.16-.11-.323-.293-.35-.2-.031-.278.136-.356.276-.313.572-.434 1.202-.422 1.84.027 1.436.633 2.58 1.838 3.393.137.094.172.187.129.323-.082.28-.18.553-.266.833-.055.179-.137.218-.328.14a5.5 5.5 0 0 1-1.737-1.179c-.857-.828-1.631-1.743-2.597-2.46a12 12 0 0 0-.689-.47c-.985-.957.13-1.743.387-1.836.27-.098.094-.433-.778-.428-.872.003-1.67.295-2.687.685a3 3 0 0 1-.465.136 9.6 9.6 0 0 0-2.883-.101c-1.885.21-3.39 1.1-4.497 2.622C.082 8.776-.231 10.854.152 13.02c.403 2.284 1.568 4.175 3.36 5.653 1.857 1.533 3.997 2.284 6.438 2.14 1.482-.085 3.132-.284 4.994-1.86.47.234.962.328 1.78.398.629.058 1.235-.031 1.705-.129.735-.155.684-.836.418-.961-2.155-1.004-1.682-.595-2.112-.926 1.095-1.295 2.768-3.598 3.284-6.733.05-.346.115-.834.108-1.114-.004-.171.035-.238.23-.257a4.2 4.2 0 0 0 1.545-.475c1.397-.763 1.96-2.016 2.093-3.517.02-.23-.004-.467-.247-.588M11.58 18.168c-2.088-1.642-3.101-2.183-3.52-2.16-.39.024-.32.472-.234.763.09.288.207.487.371.74.114.167.192.416-.113.603-.673.416-1.842-.14-1.897-.168-1.361-.801-2.5-1.86-3.301-3.306-.775-1.393-1.225-2.888-1.299-4.482-.02-.385.094-.522.477-.592a4.7 4.7 0 0 1 1.53-.038c2.131.311 3.946 1.264 5.467 2.774.868.86 1.525 1.887 2.202 2.89.72 1.066 1.494 2.082 2.48 2.915.348.291.626.513.892.677-.802.09-2.14.109-3.055-.615zm1.001-6.44a.306.306 0 0 1 .415-.287.3.3 0 0 1 .113.074.3.3 0 0 1 .086.214c0 .17-.136.307-.308.307a.303.303 0 0 1-.306-.307m3.11 1.596c-.2.081-.4.151-.591.16a1.25 1.25 0 0 1-.798-.254c-.274-.23-.47-.358-.551-.758a1.7 1.7 0 0 1 .015-.588c.07-.327-.007-.537-.238-.727-.188-.156-.426-.199-.689-.199a.6.6 0 0 1-.254-.078.253.253 0 0 1-.114-.358 1 1 0 0 1 .192-.21c.356-.202.767-.136 1.146.016.352.144.618.408 1.001.782.392.451.462.576.685.915.176.264.336.536.446.848.066.194-.02.353-.25.45"/></svg>',
    bytedance: '<svg viewBox="0 1.47 24 21.06" fill="currentColor" role="img" aria-label="ByteDance"><path d="M19.8772 1.4685L24 2.5326v18.9426l-4.1228 1.0563V1.4685zm-13.3481 9.428l4.115 1.0641v8.9786l-4.115 1.0642v-11.107zM0 2.572l4.115 1.0642v16.7354L0 21.428V2.572zm17.4553 5.6205v11.107l-4.1228-1.0642V9.2568l4.1228-1.0642z"/></svg>',
  };
  // 彩色版＝官方 favicon 原圖（官方未提供單色版）
  const VENDOR_IMG = {
    tongyi: "/static/brand/tongyi.png",
    lightricks: "/static/brand/lightricks.png",
  };
  // F5-3：視覺校正 scale（static/brand/manifest.json；載入後重繪開啟中的選單）
  let VENDOR_SCALE = {};
  fetch("/static/brand/manifest.json").then((r) => r.json()).then((m) => {
    VENDOR_SCALE = m.vendors || {};
    if (!pop.hidden) drawL4();
  }).catch(() => {});
  // M4 P1b：剩餘額度（後端資料源 /api/settings/preauth——不得前端計算，社長裁示範圍 5）
  let preauthState = null;
  fetch("/api/settings/preauth", { headers: { "X-Requested-With": "fetch" } }).then((r) => (r.ok ? r.json() : null)).then((s) => {
    preauthState = s;
    if (!pop.hidden) drawL4();
  }).catch(() => {});
  const estLabel = (fallback, kind) => {
    if (!preauthState || !preauthState.remaining) return fallback;
    const k = kind === "tts" ? "audio" : kind;
    const left = preauthState.remaining[k];
    if (left === null || left === undefined) return "資源預估：需核准";
    return `資源預估：剩餘 ${left} 次`;
  };
  const vendorIconHtml = (vendor, cls) => {
    const scale = VENDOR_SCALE[vendor]?.scale ?? 1;
    const sz = Math.round(22 * scale * 10) / 10;
    if (VENDOR_SVG[vendor]) return VENDOR_SVG[vendor].replace('viewBox', `style="width:${sz}px;height:${sz}px" class="${cls}" viewBox`);
    if (VENDOR_IMG[vendor]) return `<img class="${cls}" style="width:${sz}px;height:${sz}px" src="${esc(VENDOR_IMG[vendor])}" alt="${esc(vendor)}">`;
    return "";
  };
  const RATIO_SHAPES = { "16:9": [22, 12], "9:16": [12, 22], "4:3": [20, 15], "1:1": [17, 17], "3:4": [15, 20], "21:9": [24, 10] };
  const shapeSvg = (r) => {
    const [w, h] = RATIO_SHAPES[r] || [18, 18];
    return `<svg width="${w + 6}" height="${h + 6}" viewBox="0 0 ${(w + 6)} ${(h + 6)}"><rect class="ccp-shape" x="3" y="3" width="${w}" height="${h}" rx="2"/></svg>`;
  };

  const STATUS_LABEL = { ok: "可用", untested: "未實測", license: "未授權", quota: "額度受限" };

  /* 預設文案（zh-Hant）；頁面以 labels/setLabels 覆蓋（多語系由頁面注入） */
  const DEFAULT_LABELS = {
    addAsset: "新增參考素材（P1 提供）",
    manageAsset: ["素材管理", "素材管理（P1 提供）"],
    toolP1: "P1 提供",
    genModeTitle: "二次確認設定（手動／自動）",
    gmManual: ["手動", "先列出假設並在結尾詢問，確認後再執行"],
    gmAuto: ["自動", "不要反問，直接產出完整可執行的結果"],
    chooseModel: "選擇模型",
    modelBtnTip: "選擇模型",
    styleBtn: ["風格", "風格庫 P1 提供"],
    cameraBtn: ["鏡頭", "鏡頭工具 P1 提供"],
    skillBtn: ["Skill", "Skill 選用：畫布待 Agent API（GAP）"],
    paramsBtn: ["參數", "生成參數"],
    est: "資源預估：待 M4 預授權",
    submit: "送出",
    agentBar: {
      material: ["新增素材", "素材引用 P1 提供"],
      skill: ["創作技能", "Skill 選擇器 P2 提供"],
      style: ["風格", "風格庫 P1 提供"],
      assets: ["專案資產", "專案資產引用 P1 提供"],
    },
    searchModel: "搜尋模型",
    modelFoot: "模型清單來自 Provider Registry；狀態為 Registry 實測標記",
    kindNames: { text: "文字模型", image: "圖片模型", video: "影片模型", tts: "語音模型", music: "音樂模型" },
    paramRatio: "比例", paramRes: "解析度", paramCount: "生成數量", paramNewNode: "生成時新增節點",
    noModel: "沒有符合的模型",
    whyRes: "解析度能力鍵尚未進 Registry（NEEDS_APPROVAL）",
    whyCount: "生成數量能力鍵尚未進 Registry（NEEDS_APPROVAL）",
    status: STATUS_LABEL,
    tabNames: {},      // {modeId: 顯示名稱}（多語系）
    toolNames: {},     // {toolId: 顯示名稱}（多語系）
    placeholder: {},   // {modeId: placeholder}（多語系）
  };
  function deepMerge(base, patch) {
    for (const k of Object.keys(patch || {})) {
      const v = patch[k];
      if (v && typeof v === "object" && !Array.isArray(v) && base[k] && typeof base[k] === "object" && !Array.isArray(base[k])) deepMerge(base[k], v);
      else base[k] = v;
    }
    return base;
  }
  /* 第一層右側工具的預設圖示（照原型：圖示＋文字） */
  const TOOL_ICON = { skill: I.skill, quote: I.quote, tpl: I.template, aiw: I.magic, i18n: I.translate, exp: I.expand, material: I.plus };

  function modelList(cfg, kind) {
    return (cfg?.providers || []).flatMap((p) =>
      (p.models || []).filter((m) => m.kind === kind && m.status !== "license" && m.status !== "quota")
        .map((m) => ({ provider: p, model: m, key: p.id + "|" + m.id })));
  }

  /**
   * ReachComposer.mount(root, opts)
   * opts:
   *   cfg          /api/config body（Provider Registry 單一來源）
   *   tabs         [{id,label}]（例：prompt/agent；導演頁傳自有模式）
   *   tools        [{id,label,icon,disabled,tip,onclick}]（第一層右側）
   *   kinds        {modeId: 'image'|'video'|'text'|'tts'|'music'|'script'}（該模式的模型 kind）
   *   modelKinds   ['image','video',...]（模型選擇器內的 kind 切換；單一 kind 可省）
   *   agentBar     ['material','skill','style','assets','estimate','submit']（Agent 模式第四層）
   *   params       {carry:bool} carry=true → 參數由呼叫端於 onSubmit 自行傳遞
   *   genMode      {value:'manual'|'auto', onChange, modes?:[...]} → 二次確認設定（D6）；
   *                modes 省略＝所有模式顯示；缺省整個 genMode＝隱藏（D7 導演頁）。
   *                補充 B：一般只在 Agent 模式顯示，由呼叫端傳 modes 限定。
   *   placeholder  {modeId: text}
   *   onSubmit     (modeId, state)；state={text, model:{providerId,modelId,kind}, modelsByKind, params}
   */
  function mount(root, opts) {
    const o = Object.assign({ tabs: [], tools: [], kinds: {}, modelKinds: null, agentBar: null, params: {}, labels: {}, l2: {} }, opts);
    const L = deepMerge({ ...DEFAULT_LABELS, agentBar: { ...DEFAULT_LABELS.agentBar }, kindNames: { ...DEFAULT_LABELS.kindNames }, status: { ...DEFAULT_LABELS.status } }, o.labels || {});
    const cfg = o.cfg || { providers: [] };
    const modes = o.tabs.map((t) => t.id);
    const modeState = {};   // 每模式獨立狀態（B：切換不遺失）
    modes.forEach((id) => { modeState[id] = { text: "", model: null, modelsByKind: {}, params: null, modelKind: (o.modelKinds && o.modelKinds[0]) || null }; });
    let mode = (o.mode && modes.includes(o.mode)) ? o.mode : modes[0];
    const modelKind = () => modeState[mode].modelKind;
    const defParams = () => ({ ratio: "16:9", resolution: "2K", count: 1, newNode: true });
    modes.forEach((id) => { modeState[id].params = defParams(); });

    root.classList.add("ccp-host");
    root.innerHTML = `
      <div class="ccp">
        <div class="ccp-l1">
          <div class="ccp-tabs"></div>
          <div class="ccp-l1-tools"></div>
        </div>
        <div class="ccp-l2">
          <button type="button" class="ccp-add" data-l2="add" disabled>${I.plus}</button>
          <div class="ccp-l2-chips"></div>
          <span class="ccp-l2-right"><button type="button" class="ccp-tool" data-l2="manage" disabled></button></span>
        </div>
        <div class="ccp-l3"><textarea rows="2" spellcheck="false"></textarea></div>
        <div class="ccp-l4"></div>
      </div>
      <div class="ccp-pop" hidden></div>`;

    const $ = (s) => root.querySelector(s);
    const ta = $(".ccp-l3 textarea");
    const pop = $(".ccp-pop");
    
    /* ── 第一層 ── */
    const tabsEl = $(".ccp-tabs");
    function buildTabs() {
      tabsEl.innerHTML = o.tabs.map((t) => `<button type="button" class="ccp-tab${t.id === mode ? " on" : ""}" data-mode="${esc(t.id)}" ${t.disabled ? `disabled title="${esc(t.note || "即將支援")}"` : ""}>${esc((L.tabNames && L.tabNames[t.id]) || t.label)}</button>`).join("");
      tabsEl.querySelectorAll(".ccp-tab").forEach((b) => {
        b.onclick = () => { if (b.disabled) return; switchMode(b.dataset.mode); };
      });
    }
    buildTabs();

    const toolsEl = $(".ccp-l1-tools");
    function drawL2() {
      const l2row = $(".ccp-l2");
      if (o.l2 && o.l2.hideWhenEmpty) {
        // 空列判定：chips 無內容，且右槽除（可隱藏的）管理鈕外無其他內容
        const chips = l2row.querySelector(".ccp-l2-chips"), right = l2row.querySelector(".ccp-l2-right");
        if (chips && right) {
          const rightHas = [...right.children].some((c) => !(c.dataset && c.dataset.l2 === "manage") && !c.hidden);
          l2row.hidden = !chips.children.length && !rightHas;
        }
      }
      const add = $('[data-l2="add"]');
      if (add) add.title = L.addAsset;
      const m = $('[data-l2="manage"]');
      if (m) {   // setL2Right 搬入節點時會清掉 manage 鈕（如 wb 對話模型 chip）——重繪需容錯
        m.hidden = o.l2 && o.l2.manage === false;
        m.textContent = L.manageAsset[0];
        m.title = L.manageAsset[1];
      }
    }
    function drawTools() {
      const syncToolsVis = () => { toolsEl.hidden = !toolsEl.children.length; };
      const gmVisible = o.genMode && (!o.genMode.modes || o.genMode.modes.includes(mode));
      const gm = gmVisible ? `<button type="button" class="ccp-tool ccp-keep" data-tool="genmode" title="${esc(L.genModeTitle)}">${o.genMode.value === "auto" ? I.auto : I.hand}<span>${esc(o.genMode.value === "auto" ? L.gmAuto[0] : L.gmManual[0])}</span></button>` : "";
      toolsEl.innerHTML = gm + o.tools.map((t) =>
        `<button type="button" class="ccp-tool" data-tool="${esc(t.id)}" ${t.disabled ? "disabled" : ""} title="${esc(t.tip || (t.disabled ? L.toolP1 : ""))}">${t.icon || TOOL_ICON[t.id] || ""}<span>${esc((L.toolNames && L.toolNames[t.id]) || t.label)}</span></button>`).join("");
      toolsEl.querySelectorAll("[data-tool]").forEach((b) => {
        const t = o.tools.find((x) => x.id === b.dataset.tool);
        if (b.dataset.tool === "genmode") b.onclick = () => togglePop("genmode", b);
        else if (t && t.onclick) b.onclick = t.onclick;
      });
      syncToolsVis();
    }

    /* ── 第三層：自動長高＋每模式狀態 ── */
    const grow = () => {
      ta.style.height = "auto";
      const cs = getComputedStyle(ta);
      const lh = parseFloat(cs.lineHeight) || 19.5, padV = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
      const min = o.minRows ? lh * o.minRows + padV : 44;
      const max = o.maxRows ? Math.max(min, lh * o.maxRows + padV) : 240;
      ta.style.height = Math.min(max, Math.max(min, ta.scrollHeight)) + "px";
    };
    ta.addEventListener("input", () => { modeState[mode].text = ta.value; grow(); drawL4(); refreshSend(); o.onInput?.(ta.value, ta); });
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); submit(); }
    });

    function switchMode(next) {
      if (next === mode) return;
      modeState[mode].text = ta.value;   // 保存現模式內容
      mode = next;
      ta.value = modeState[mode].text;
      grow(); drawTabs(); drawTools(); drawL4(); closePop(); refreshSend();
      o.onModeChange?.(mode);
    }
    function drawTabs() {
      buildTabs();
      const ph = (L.placeholder && L.placeholder[mode]) || (o.placeholder && o.placeholder[mode]) || "…";
      ta.placeholder = ph;
    }

    /* ── 第四層 ── */
    const l4 = $(".ccp-l4");
    function selModelInfo() {
      const st = modeState[mode];
      let sel = st.model || null;
      if (!sel) {
        // 未挑選時：僅在「模式本業 kind」顯示 Registry 預設（如 Prompt 模式帶 routing 預設）；
        // 其他模式（如 Agent，D5：模型由 Agent 或使用者指定）顯示「選擇模型」，不偷跑預設
        const mk = modelKind();
        if (o.kinds[mode] === mk) sel = st.modelsByKind[mk] || null;
      }
      if (!sel) return null;
      const p = (cfg.providers || []).find((x) => x.id === sel.providerId);
      const m = p && (p.models || []).find((x) => x.id === sel.modelId);
      return p && m ? { provider: p, model: m } : null;
    }
    function modelLabel() {
      const info = selModelInfo();
      if (!info) return L.chooseModel;
      return info.model.label || info.model.id;   // Registry 顯示名（label）優先，無則 id
    }
    function modelBtnTitle() {
      const info = selModelInfo();
      return info ? `${info.provider.name} · ${info.model.id}` : L.modelBtnTip;
    }
    function ratioAvail(kind, model) {
      // D2：僅 image.sizes 有宣告 → 該模型的比例選項由 sizes 過濾；未宣告 → 全停用＋原因
      const rmap = cfg.ratio_sizes || {};
      if (kind !== "image") return { enabled: false, allow: null, why: "目前 Registry 僅宣告圖片 sizes 能力，此模型未提供比例能力（擴充屬 NEEDS_APPROVAL）" };
      const sizes = model && model.capabilities && model.capabilities.sizes;
      if (!Array.isArray(sizes) || !sizes.length) return { enabled: false, allow: null, why: "此模型未宣告 sizes 能力（NEEDS_APPROVAL 待擴充），比例暫停用" };
      const allow = Object.keys(rmap).filter((r) => sizes.includes(rmap[r]));
      return { enabled: allow.length > 0, allow, why: allow.length ? null : "此模型宣告的 sizes 不符合任何常用比例" };
    }
    function drawL4() {
      if (mode === "agent" && Array.isArray(o.agentBar)) {
        const icons = { material: I.plus, skill: I.skill, style: I.style, assets: I.assets };
        const items = o.agentBar.map((id) => {
          if (id === "submit") return "";
          const ent = L.agentBar[id] || [id, ""];
          return `<button type="button" class="ccp-tool" data-l4="${esc(id)}" title="${esc(ent[1])}" disabled>${icons[id] || ""}<span>${esc(ent[0])}</span></button>`;
        }).join("");
        l4.innerHTML = items + `<span class="ccp-est">${esc(estLabel(L.est, "text"))}</span>` + sendBtn();
      } else {
        const kind = curKind();
        const list = modelList(cfg, kind);
        const st = modeState[mode];
        const sel = st.model || st.modelsByKind[modelKind()];
        const selModel = sel && list.find((x) => x.key === sel.providerId + "|" + sel.modelId);
        // F5：按鈕圖示跟所選模型的開發商走；無 vendor 資料＝通用方塊圖示
        const selVendor = selModel && (selModel.model.model_vendor || selModel.provider.model_vendor);
        const selIcon = (selVendor && (VENDOR_SVG[selVendor] || VENDOR_IMG[selVendor]))
          ? vendorIconHtml(selVendor, "ccp-mbrand-l4") : I.model;
        const ra = ratioAvail(kind === "script" ? "text" : kind, selModel?.model);
        const hasRatioOpt = ra.enabled;
        const pl = paramsLabel(ra);
        const pText = (o.paramsLabel && o.paramsLabel()) || pl || L.paramsBtn[0];
        l4.innerHTML = `
          <button type="button" class="ccp-tool" data-l4="model" title="${esc(modelBtnTitle())}">${selIcon}<span class="ccp-mbtn">${esc(modelLabel())}</span></button>
          ${o.l4 && o.l4.skill ? `<button type="button" class="ccp-tool" data-l4="skill" disabled title="${esc(o.l4.skillNote || "Skill（P1）")}">${I.skill}<span>${esc(L.skillBtn ? L.skillBtn[0] : "Skill")}</span></button>` : ""}
          ${o.l4 && o.l4.style === false ? "" : `<button type="button" class="ccp-tool" data-l4="style" title="${esc(L.styleBtn[1])}" disabled>${I.style}<span>${esc(L.styleBtn[0])}</span></button>`}
          ${o.l4 && o.l4.camera === false ? "" : `<button type="button" class="ccp-tool" data-l4="camera" title="${esc(L.cameraBtn[1])}" disabled>${I.camera}<span>${esc(L.cameraBtn[0])}</span></button>`}
          ${o.params === false ? "" : `<button type="button" class="ccp-tool ${hasRatioOpt ? "on" : ""}" data-l4="params" title="${esc(L.paramsBtn[1])}">${I.params}<span>${esc(pText)}</span></button>`}
          ${o.tightL4 ? `<button type="button" class="ccp-tool ccp-more" data-l4="more" title="更多" hidden>${I.more || "⋯"}</button>` : ""}
          <span class="ccp-est">${esc(estLabel(L.est, kind))}</span>
          ${sendBtn()}`;
        l4.querySelectorAll("[data-l4]").forEach((b) => {
          b.onclick = () => {
            const id = b.dataset.l4;
            if (id === "model") togglePop("model", b);
            else if (id === "params") { if (o.onParams) { closePop(); o.onParams(b); } else togglePop("params", b); }
            else if (id === "more") o.onMore?.(b);
          };
        });
      }
    }
    function sendBtn() {
      return `<button type="button" class="ccp-send" data-l4="submit" title="送出">${I.up}</button>`;
    }
    l4.addEventListener("click", (e) => {
      const b = e.target.closest('[data-l4="submit"]');
      if (b) submit();
    });
    function curKind() {
      const k = o.kinds[mode] || (modelKind() || "text");
      return k === "script" ? "text" : k;
    }
    function paramsLabel(ra) {
      // 只顯示實際生效的參數：解析度／數量能力鍵尚未進 Registry → 不顯示（社長修復 #6）
      const p = modeState[mode].params;
      const parts = [];
      if (ra && ra.enabled) parts.push(p.ratio);
      return parts.length ? parts.join(" · ") : null;
    }

    /* ── Popover 底座（§13：防溢出／ESC／點外／鍵盤） ── */
    function openPop(anchor, html, onMount) {
      pop.innerHTML = html;
      pop.hidden = false;
      const r = anchor.getBoundingClientRect(), host = root.getBoundingClientRect();
      const pw = Math.min(430, Math.max(240, pop.offsetWidth || 260));
      let left = r.left - host.left;
      left = Math.max(6, Math.min(left, host.width - pw - 6));
      const ph = pop.offsetHeight || 200;
      const spaceBelow = window.innerHeight - r.bottom;
      let top;
      if (spaceBelow < ph + 12 && r.top - host.top > ph + 12) { pop.style.bottom = (host.bottom - r.top + 6) + "px"; pop.style.top = "auto"; }
      else { top = r.bottom - host.top + 6; pop.style.top = top + "px"; pop.style.bottom = "auto"; }
      pop.style.left = left + "px";
      const q = pop.querySelector(".ccp-q");
      if (q) setTimeout(() => q.focus(), 0);
      if (onMount) onMount(pop);
    }
    function closePop() { pop.hidden = true; pop.innerHTML = ""; pop.dataset.for = ""; }
    function togglePop(name, anchor) {
      if (!pop.hidden && pop.dataset.for === name) { closePop(); return; }
      pop.dataset.for = name;
      if (name === "model") drawModelPop(anchor);
      else if (name === "params") drawParamsPop(anchor);
      else if (name === "genmode") drawGenModePop(anchor);
    }
    const onDocDown = (e) => { if (!pop.hidden && !e.target.closest(".ccp-pop") && !e.target.closest("[data-l4],.ccp-keep")) closePop(); };
    const onDocKey = (e) => { if (e.key === "Escape" && !pop.hidden) closePop(); };
    document.addEventListener("mousedown", onDocDown);
    document.addEventListener("keydown", onDocKey);

    /* ── C-01 模型選擇器 ── */
    function drawModelPop(anchor) {
      const kinds = (o.modelKinds || [curKind()]).filter(Boolean);
      const st0 = modeState[mode];
      // #2：開啟選單時，Tab 自動切到目前所選模型所屬的 kind；無所選則用該模式既有 kind
      const cand = (st0.model && st0.model.kind) || st0.modelKind || kinds[0];
      st0.modelKind = kinds.includes(cand) ? cand : kinds[0];
      const kindTabs = kinds.length > 1
        ? `<div class="ccp-kindrow">${kinds.map((k) => `<button type="button" class="ccp-kind ${k === modelKind() ? "on" : ""}" data-kind="${esc(k)}">${esc(L.kindNames[k] || (k + "模型"))}</button>`).join("")}</div>` : "";
      openPop(anchor, `${kindTabs}<input class="ccp-q" placeholder="${esc(L.searchModel)}"><div class="ccp-list"></div><div class="ccp-foot">${esc(L.modelFoot)}</div>`, (w) => {
        const listEl = w.querySelector(".ccp-list"), q = w.querySelector(".ccp-q");
        // #2：開啟／切 kind 後，捲動至目前選中的模型並置中（✓ 標示須在可見範圍）
        const scrollToSelected = () => {
          const onRow = listEl.querySelector(".ccp-mrow.on");
          if (onRow) listEl.scrollTop = Math.max(0, onRow.offsetTop - listEl.clientHeight / 2 + onRow.clientHeight / 2);
        };
        const render = () => {
          const kw = (q.value || "").trim().toLowerCase();
          const items = modelList(cfg, modelKind()).filter((x) =>
            !kw || (x.model.id + " " + x.provider.name + " " + (x.model.note || "")).toLowerCase().includes(kw));
          listEl.innerHTML = items.length ? items.map((x) => {
            const st = modeState[mode];
            const sel = st.model || st.modelsByKind[modelKind()];
            const on = sel && sel.providerId === x.provider.id && sel.modelId === x.model.id;
            const capKeys = x.model.capabilities ? Object.keys(x.model.capabilities) : [];
            const CAP_LABEL = { sizes: "比例", max_refs: "參考圖上限", durations: "時長", i2v: "圖生影片", speakers: "聲音清單", negative_prompt: "負向詞" };
            const caps = capKeys.map((k) => CAP_LABEL[k.split(".")[1] || k] || k).join("・");
            const scope = x.provider.scope === "local" ? '<span class="ccp-chip local">LOCAL</span>' : '<span class="ccp-chip">CLOUD</span>';
            const stl = L.status[x.model.status] || STATUS_LABEL[x.model.status] || x.model.status;
            // M4 額度偵測（fb45c44）：quota_kind 區分「未開通」與「額度不足」（移植自 canvas.js 舊模型選單）
            const quotaChip = x.model.status === "quota"
              ? (x.model.quota_kind === "not_provisioned"
                ? '<span class="ccp-chip err">未開通</span>'
                : '<span class="ccp-chip warn">額度不足</span>')
              : `<span class="ccp-chip ${esc(x.model.status)}">${esc(stl)}</span>`;
            const mname = x.model.label || x.model.id;   // Registry 顯示名（label）優先；原始 id 於 title tooltip
            // F5：開發商 logo 依 Registry model_vendor（provider 備用）；單色 inline 跟隨主題、彩色為官方原圖；無資料 → 通用 kind 圖示
            const vendor = x.model.model_vendor || x.provider.model_vendor;
            const vicon = vendorIconHtml(vendor, "ccp-mbrand");
            const micon = `<span class="ccp-mtile">${vicon || I.kind[x.model.kind] || I.model}</span>`;
            return `<button type="button" class="ccp-mrow ${on ? "on" : ""}" data-key="${esc(x.key)}" title="${esc(x.provider.name + " · " + x.model.id)}">
              ${micon}
              <span class="ccp-mmeta"><span class="ccp-mname">${esc(mname)}</span>
                  <span class="ccp-msub"><span class="ccp-msub-p">${esc(x.provider.name)}</span>${scope}
                  ${quotaChip}${caps ? `<span class="cap">${esc(caps)}</span>` : ""}</span>
              </span><span class="ccp-mck">${I.ck}</span></button>`;
          }).join("") : `<div class="ccp-empty">${esc(L.noModel)}</div>`;
          listEl.querySelectorAll(".ccp-mrow").forEach((b) => {
            b.onclick = () => {
              const [pid, mid] = b.dataset.key.split("|");
              const st = modeState[mode];
              st.model = { providerId: pid, modelId: mid, kind: modelKind() };
              st.modelsByKind[modelKind()] = st.model;
              drawL4(); closePop();
              o.onModelChange?.(mode, JSON.parse(JSON.stringify(st.modelsByKind)));
            };
          });
        };
        w.querySelectorAll(".ccp-kind").forEach((b) => { b.onclick = () => { modeState[mode].modelKind = b.dataset.kind; drawModelPop(anchor); }; });
        q.oninput = render;
        render();
        scrollToSelected();
      });
    }

    /* ── C-04 生成參數 ── */
    const KIND_LABEL = { text: "文字", image: "圖片", video: "影片", tts: "語音", music: "音樂", script: "劇本" };
    function drawParamsPop(anchor) {
      const st = modeState[mode], p = st.params;
      const kind = curKind();
      const list = modelList(cfg, kind);
      const sel = st.model || st.modelsByKind[modelKind()];
      const selModel = sel && list.find((x) => x.key === sel.providerId + "|" + sel.modelId);
      const ra = ratioAvail(kind === "script" ? "text" : kind, selModel?.model);
      const ratios = Object.keys(RATIO_SHAPES).filter((r) => (cfg.ratios || Object.keys(RATIO_SHAPES)).includes(r));
      const ratioOpts = ratios.map((r) => {
        const allowed = ra.enabled && (!ra.allow || ra.allow.includes(r));
        const on = ra.enabled && p.ratio === r;
        return `<button type="button" class="ccp-opt ${on ? "on" : ""}" data-ratio="${esc(r)}" ${allowed ? "" : "disabled"} title="${ra.enabled ? esc(r) : esc(ra.why || r)}">${shapeSvg(r)}<span>${esc(r)}</span></button>`;
      }).join("");
      const resOpts = ["1K", "2K", "4K"].map((v) =>
        `<button type="button" class="ccp-opt" data-res="${v}" disabled title="${esc(L.whyRes)}">${v}</button>`).join("");
      const cntOpts = [1, 2, 4].map((v) =>
        `<button type="button" class="ccp-opt" data-cnt="${v}" disabled title="${esc(L.whyCount)}">${v}</button>`).join("");
      openPop(anchor, `
        <div class="ccp-sec"><b>${esc(L.paramRatio)}</b><div class="ccp-opts">${ratioOpts}</div>
          ${ra.enabled ? "" : `<div class="ccp-why">${esc(ra.why || "")}</div>`}</div>
        <div class="ccp-sec"><b>${esc(L.paramRes)}</b><div class="ccp-opts">${resOpts}</div><div class="ccp-why">${esc(L.whyRes)}</div></div>
        <div class="ccp-sec"><b>${esc(L.paramCount)}</b><div class="ccp-opts">${cntOpts}</div><div class="ccp-why">${esc(L.whyCount)}</div></div>
        <div class="ccp-toggle"><span class="lbl">${esc(L.paramNewNode)}</span><button type="button" class="ccp-sw ${p.newNode ? "on" : ""}" data-newnode aria-label="${esc(L.paramNewNode)}"></button></div>`,
        (w) => {
          w.querySelectorAll("[data-ratio]").forEach((b) => { b.onclick = () => { p.ratio = b.dataset.ratio; drawL4(); closePop(); }; });
          w.querySelector("[data-newnode]").onclick = (e) => { p.newNode = !p.newNode; e.target.classList.toggle("on", p.newNode); };
        });
    }

    /* ── gen_mode（二次確認設定，D6） ── */
    function drawGenModePop(anchor) {
      if (!o.genMode) return;
      const items = [
        ["manual", I.hand, L.gmManual[0], L.gmManual[1]],
        ["auto", I.auto, L.gmAuto[0], L.gmAuto[1]],
      ];
      openPop(anchor, items.map(([k, ic, t, d]) =>
        `<button type="button" class="ccp-gm ${o.genMode.value === k ? "on" : ""}" data-gm="${k}">${ic}<span><span class="t">${t}</span><br><span class="d">${d}</span></span><span class="ck">${I.ck}</span></button>`).join(""),
        (w) => {
          w.querySelectorAll("[data-gm]").forEach((b) => {
            b.onclick = () => { o.genMode.value = b.dataset.gm; o.genMode.onChange?.(b.dataset.gm); drawTools(); closePop(); };
          });
        });
    }

    /* ── 送出 ── */
    let sendOk = false, sendBusy = false;
    function refreshSend() {
      sendOk = o.validate ? !!o.validate(mode, modeState[mode]) : !!ta.value.trim();
      const b = l4.querySelector('[data-l4="submit"]');
      if (b) b.disabled = sendBusy || !sendOk;
    }
    function submit() {
      const st = modeState[mode];
      refreshSend();
      if (!sendOk) return;
      const sel = st.model || Object.values(st.modelsByKind)[0] || null;
      o.onSubmit?.(mode, {
        text: ta.value.trim(),
        model: sel,
        modelsByKind: { ...st.modelsByKind },
        params: { ...st.params },
      });
    }

    /* ── 對外 API ── */
    drawL2(); drawTools(); drawTabs(); drawL4(); grow(); refreshSend();
    return {
      setText(v) { ta.value = v; modeState[mode].text = v; grow(); drawL4(); refreshSend(); },
      getText() { return ta.value; },
      setPickChip(html) { $(".ccp-l2-chips").innerHTML = html; drawL2(); },
      /** ④ 畫布：上游節點縮圖列（唯讀晶片；{img?, video?, text?, label}） */
      setAssets(items) {
        $(".ccp-l2-chips").innerHTML = (items || []).map((a) => {
          const thumb = a.video
            ? `<video src="${esc(a.video)}#t=0.5" muted preload="metadata"></video>`
            : a.img ? `<img src="${esc(a.img)}" alt="">` : "";
          return `<span class="ccp-asset" title="${esc(a.text || a.label)}">${thumb || (a.text ? I.text : I.assets)}<span>${esc(a.label)}</span></span>`;
        }).join("");
      },
      focus() { ta.focus(); },
      /** 頁面側狀態（如已選 Skill）變更後重算送出鈕；validate 需把它納入計算 */
      refreshSend,
      /** 注入各模式的已選模型：{kind: {providerId, modelId}} */
      setModels(byKind) {
        modes.forEach((id) => { Object.assign(modeState[id].modelsByKind, byKind || {}); });
        drawL4(); refreshSend();
      },
      refresh(cfg2) { Object.assign(cfg, cfg2 || {}); drawL4(); refreshSend(); },
      /** ④ 畫布：卸載（移除 document 層監聽；root 清空由頁面自理） */
      destroy() {
        document.removeEventListener("mousedown", onDocDown);
        document.removeEventListener("keydown", onDocKey);
        root.innerHTML = "";
      },
      /** ② 工作台：L2 右槽交給頁面（如對話模型 chip）；頁面自行綁事件 */
      setL2Right(html) {
        const el = $(".ccp-l2-right");
        if (html == null) { el.innerHTML = ""; } else if (typeof html === "string") el.innerHTML = html;
        else { el.innerHTML = ""; el.appendChild(html); }   // 支援搬移既有 DOM 節點（保留事件綁定）
        drawL2();
      },
      /** ② 工作台：session gen_mode 變更後同步 L1 顯示 */
      setGenMode(v) { if (o.genMode) { o.genMode.value = v; drawTools(); } },
      /** ② 工作台：送出進行中鎖定送出鈕（busy） */
      setSendDisabled(b) { sendBusy = !!b; refreshSend(); },
      /** 多語系：頁面注入文案（深層合併）；開啟中的 Popover 一併關閉 */
      setLabels(patch) {
        deepMerge(L, patch || {});
        drawL2(); drawTools(); drawTabs(); drawL4(); refreshSend();
        if (!pop.hidden) closePop();
      },
      state() { return modeState[mode]; },
    };
  }

  window.ReachComposer = { mount };
})();
