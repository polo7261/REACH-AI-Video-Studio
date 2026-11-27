// 共用外框：亮／暗主題、語系（繁／簡／英）、設定選單
(() => {
  const DICT = {
    "zh-Hant": {
      "nav.home": "首頁", "nav.projects": "專案", "nav.assets": "素材庫", "nav.skills": "Skill 庫", "nav.create": "創作",
      "nav.workbench": "Skill 工作台", "nav.director": "AI 導演", "nav.canvas": "無限畫布", "nav.timeline": "時間軸剪輯", "tag.soon": "即將推出",
      "nav.settings": "設定", "nav.api": "API 與網址", "nav.docs": "技術文件",
      "nav.plugins": "插件", "nav.pluginBlender": "Blender 插件", "nav.pluginReach": "REACH Video Plugin", "tag.external": "外部", "tag.download": "下載",
      "tag.paid": "付費", "tag.soon": "待推出",
      "reach.heroTitle": "REACH Video Plugin，讓你的 Agent 開始創作",
      "reach.heroSub": "透過 REACH Video Plugin，讓 Agent 自動生成分鏡、圖片與影片。", "reach.guide": "使用指南",
      
      "reach.s1Title": "複製並傳送以下內容給你的", "reach.s1HintPre": "讓你的", "reach.s1HintPost": "為你裝好 MCP 連線",
      "reach.promptHead": "幫我安裝 REACH Video Plugin，讓我可以在這裡創作影片與圖像。",
      "reach.promptHeadOmp": "幫我在 omp 中連接 REACH Video MCP，讓我可以在這裡創作影片與圖像。",
      "reach.promptOmp": "在 `~/.omp/agent/mcp.json` 加入：",
      "reach.promptHeadCodebuddy": "幫我在 CodeBuddy 中連接 REACH Video MCP，讓我可以在這裡創作影片與圖像。",
      "reach.promptCodebuddy": "在 CodeBuddy 的 MCP 設定（mcpServers）加入：",
      "reach.promptHeadOpenclaw": "幫我在 OpenClaw 中連接 REACH Video MCP，讓我可以在這裡創作影片與圖像。",
      "reach.promptOpenclaw": "在 OpenClaw 的 MCP 設定（mcpServers）加入：",
      "reach.promptCmd": "註冊 MCP server：執行", "reach.promptVerify": "完成 REACH Video 帳戶授權後，先用 list_projects 測試連線",
      "reach.promptTail": "就緒後告訴我，可以開始創作了。",
      "reach.copy": "複製", "reach.copied": "已複製", "reach.copyFail": "無法存取剪貼簿",
      "reach.s2Title": "連接 REACH Video 帳戶，開始創作", "reach.s2Hint": "完成 REACH Video 帳戶授權後，讓 Agent 幫你生成分鏡、圖片、影片，或整理創作素材。",
      "reach.toolCreate": "一句話故事 → 劇本分鏡 plan", "reach.toolList": "列出所有專案", "reach.toolGet": "取得專案 plan 與時間軸",
      "reach.toolImage": "生成圖片（依全域 routing 選模型）", "reach.toolVideo": "建立影片生成任務，回傳 task_id", "reach.toolTask": "查詢任務狀態與結果網址",
      "reach.keyHint1": "外部生成引擎需自備 API Key，於", "reach.keyHintLink": "「API 與網址」", "reach.keyHint2": "設定。",
      "reach.localNote": "REACH Video 跑在你自己的電腦（127.0.0.1:35350），MCP 透過 stdio 連線，不需對外開埠。",
      "reach.demoTitle": "看看 REACH Video Plugin 能做什麼",
      "reach.cap1": "一句話生成分鏡", "reach.cap2": "全模型出圖出片", "reach.cap3": "任務追蹤與素材",
      "reach.demoAsk": "為我的夜市小吃頻道做一支 24 秒廣告：雨夜霓虹的攤位街道，音樂用輕盈流動的鋼琴。",
      "reach.demoPlan": "我會先建立專案與分鏡，再規劃攤位街道的運鏡與光影、炒鍋特寫的連續視覺，最後配上與節奏同步的鋼琴配樂。",
      "reach.demoStep1": "以 create_project 產生劇本與分鏡 plan", "reach.demoStep2": "為每個分鏡生成關鍵圖，統一霓虹色調與質感",
      "reach.demoStep3": "呼叫 generate_video 生成影片，get_task 追蹤進度",
      "reach.demoRunBy": "透過 REACH Video Plugin 執行",
      "reach.demoRunBody": "先在 REACH 畫布生成攤位場景圖與人物參考圖，統一雨夜霓虹的藍紫對比；用街道反光呼應鍋氣高光，保留自然景深與輕盈運動感。",
      "reach.demoAudio": "音訊", "reach.demoResults": "生成結果",
      "reach.demoShot1": "Shot 1 · 街道跟拍", "reach.demoShot2": "Shot 3 · 夜市攤位特寫",
      "reach.footTitle": "讓 REACH Video 進入你的 Agent 工作流",
      "reach.footSub": "支援主流 Agent CLI，幾秒就能把你的 Agent 連上 REACH Video——影片、圖片、角色，隨需而至。",
      "plugins.title": "Blender 插件下載", "plugins.sub": "在 Blender 內完成白模影片，一鍵上傳到 LibTV 生成成片。選擇你的作業系統版本（目前 0.1.26）。",
      "plugins.mac": "macOS 版", "plugins.win": "Windows 版（x64）",
      "plugins.nolinux": "官方目前未提供 Linux 版。安裝方式請參考安裝指南。",
      "plugins.single": "每個壓縮包僅適用單一平台：macOS 版只裝 macOS、Windows 版只裝 Windows（x64），不可互裝。目前版本 0.1.26。",
      "plugins.paidTitle": "⚠️ LibTV 為付費服務", "plugins.paidBody": "Blender 插件與本頁下載皆免費；但將影片送出 AI 成片，需自備 LibTV 付費會員方案（額度依方案而定）。請先評估再安裝。",
      "plugins.auto": "下載即自動安裝（一鍵腳本）", "plugins.autoHint": "下載腳本後執行：它會自己找 zip 與 Blender，安裝、啟用並驗證。",
      "theme.toLight": "切換為亮色", "theme.toDark": "切換為暗色",
      "home.heroTitle": "一句話，開始一部片", "home.heroPh": "例：一名少女在雨夜的霓虹街道上追逐一枚飄走的紙鶴",
      "home.start": "開始創作", "home.tools": "創作工具", "home.models": "目前使用模型", "home.edit": "調整",
      "home.recent": "最近專案", "home.viewAll": "查看全部", "home.empty": "還沒有專案，從上方輸入一句話開始。",
      "tool.script": "劇本生成", "tool.character": "角色設計", "tool.keyframe": "分鏡出圖", "tool.video": "影片生成",
      "tool.tts": "旁白配音", "tool.edit": "智慧剪輯",
      "assets.title": "素材庫", "assets.sub": "所有專案產生與上傳的圖片、影片、音訊。",
      "assets.all": "全部", "assets.image": "圖片", "assets.video": "影片", "assets.audio": "音訊", "assets.empty": "尚無素材",
      "studio.title": "影片工作室", "api.title": "API 與網址", "docs.title": "技術文件",
      "common.creating": "建立中…", "common.needIdea": "請先輸入一句話故事",
    },
    "zh-Hans": {
      "nav.home": "首页", "nav.projects": "项目", "nav.assets": "素材库", "nav.skills": "Skill 库", "nav.create": "创作",
      "nav.workbench": "Skill 工作台", "nav.director": "AI 导演", "nav.canvas": "无限画布", "nav.timeline": "时间轴剪辑", "tag.soon": "即将推出",
      "nav.settings": "设置", "nav.api": "API 与网址", "nav.docs": "技术文档",
      "nav.plugins": "插件", "nav.pluginBlender": "Blender 插件", "nav.pluginReach": "REACH Video Plugin", "tag.external": "外部", "tag.download": "下载",
      "tag.paid": "付费", "tag.soon": "待推出",
      "reach.heroTitle": "REACH Video Plugin，让你的 Agent 开始创作",
      "reach.heroSub": "透过 REACH Video Plugin，让 Agent 自动生成分镜、图片与视频。", "reach.guide": "使用指南",
      
      "reach.s1Title": "复制并发送以下内容给你的", "reach.s1HintPre": "让你的", "reach.s1HintPost": "为你装好 MCP 连线",
      "reach.promptHead": "帮我安装 REACH Video Plugin，让我可以在这里创作视频与图像。",
      "reach.promptHeadOmp": "帮我在 omp 中连接 REACH Video MCP，让我可以在这里创作视频与图像。",
      "reach.promptOmp": "在 `~/.omp/agent/mcp.json` 加入：",
      "reach.promptHeadCodebuddy": "帮我在 CodeBuddy 中连接 REACH Video MCP，让我可以在这里创作视频与图像。",
      "reach.promptCodebuddy": "在 CodeBuddy 的 MCP 配置（mcpServers）加入：",
      "reach.promptHeadOpenclaw": "帮我在 OpenClaw 中连接 REACH Video MCP，让我可以在这里创作视频与图像。",
      "reach.promptOpenclaw": "在 OpenClaw 的 MCP 配置（mcpServers）加入：",
      "reach.promptCmd": "注册 MCP server：执行", "reach.promptVerify": "完成 REACH Video 账户授权后，先用 list_projects 测试连线",
      "reach.promptTail": "就绪后告诉我，可以开始创作了。",
      "reach.copy": "复制", "reach.copied": "已复制", "reach.copyFail": "无法访问剪贴板",
      "reach.s2Title": "连接 REACH Video 账户，开始创作", "reach.s2Hint": "完成 REACH Video 账户授权后，让 Agent 帮你生成分镜、图片、视频，或整理创作素材。",
      "reach.toolCreate": "一句话故事 → 剧本分镜 plan", "reach.toolList": "列出所有项目", "reach.toolGet": "取得项目 plan 与时间轴",
      "reach.toolImage": "生成图片（依全局 routing 选模型）", "reach.toolVideo": "创建视频生成任务，回传 task_id", "reach.toolTask": "查询任务状态与结果网址",
      "reach.keyHint1": "外部生成引擎需自备 API Key，于", "reach.keyHintLink": "「API 与网址」", "reach.keyHint2": "设置。",
      "reach.localNote": "REACH Video 跑在你自己的电脑（127.0.0.1:35350），MCP 透过 stdio 连线，不需对外开埠。",
      "reach.demoTitle": "看看 REACH Video Plugin 能做什么",
      "reach.cap1": "一句话生成分镜", "reach.cap2": "全模型出图出片", "reach.cap3": "任务追踪与素材",
      "reach.demoAsk": "为我的夜市小吃频道做一支 24 秒广告：雨夜霓虹的摊位街道，音乐用轻盈流动的钢琴。",
      "reach.demoPlan": "我会先建立项目与分镜，再规划摊位街道的运镜与光影、炒锅特写的连续视觉，最后配上与节奏同步的钢琴配乐。",
      "reach.demoStep1": "以 create_project 产生剧本与分镜 plan", "reach.demoStep2": "为每个分镜生成关键图，统一霓虹色调与质感",
      "reach.demoStep3": "调用 generate_video 生成视频，get_task 追踪进度",
      "reach.demoRunBy": "透过 REACH Video Plugin 执行",
      "reach.demoRunBody": "先在 REACH 画布生成摊位场景图与人物参考图，统一雨夜霓虹的蓝紫对比；用街道反光呼应锅气高光，保留自然景深与轻盈运动感。",
      "reach.demoAudio": "音频", "reach.demoResults": "生成结果",
      "reach.demoShot1": "Shot 1 · 街道跟拍", "reach.demoShot2": "Shot 3 · 夜市摊位特写",
      "reach.footTitle": "让 REACH Video 进入你的 Agent 工作流",
      "reach.footSub": "支援主流 Agent CLI，几秒就能把你的 Agent 连上 REACH Video——视频、图片、角色，随需而至。",
      "plugins.title": "Blender 插件下载", "plugins.sub": "在 Blender 内完成白模视频，一键上传到 LibTV 生成成片。选择你的操作系统版本（目前 0.1.26）。",
      "plugins.mac": "macOS 版", "plugins.win": "Windows 版（x64）",
      "plugins.nolinux": "官方目前未提供 Linux 版。安装方式请参考安装指南。",
      "plugins.single": "每个压缩包仅适用单一平台：macOS 版只装 macOS、Windows 版只装 Windows（x64），不可互装。目前版本 0.1.26。",
      "plugins.paidTitle": "⚠️ LibTV 为付费服务", "plugins.paidBody": "Blender 插件与本页下载皆免费；但将视频送出 AI 成片，需自备 LibTV 付费会员方案（额度依方案而定）。请先评估再安装。",
      "plugins.auto": "下载即自动安装（一键脚本）", "plugins.autoHint": "下载脚本后执行：它会自己找 zip 与 Blender，安装、启用并验证。",
      "theme.toLight": "切换为亮色", "theme.toDark": "切换为暗色",
      "home.heroTitle": "一句话，开始一部片", "home.heroPh": "例：一名少女在雨夜的霓虹街道上追逐一枚飘走的纸鹤",
      "home.start": "开始创作", "home.tools": "创作工具", "home.models": "当前使用模型", "home.edit": "调整",
      "home.recent": "最近项目", "home.viewAll": "查看全部", "home.empty": "还没有项目，从上方输入一句话开始。",
      "tool.script": "剧本生成", "tool.character": "角色设计", "tool.keyframe": "分镜出图", "tool.video": "视频生成",
      "tool.tts": "旁白配音", "tool.edit": "智能剪辑",
      "assets.title": "素材库", "assets.sub": "所有项目生成与上传的图片、视频、音频。",
      "assets.all": "全部", "assets.image": "图片", "assets.video": "视频", "assets.audio": "音频", "assets.empty": "暂无素材",
      "studio.title": "视频工作室", "api.title": "API 与网址", "docs.title": "技术文档",
      "common.creating": "创建中…", "common.needIdea": "请先输入一句话故事",
    },
    en: {
      "nav.home": "Home", "nav.projects": "Projects", "nav.assets": "Assets", "nav.skills": "Skills", "nav.create": "Create",
      "nav.workbench": "Skill Workbench", "nav.director": "AI Director", "nav.canvas": "Canvas", "nav.timeline": "Timeline", "tag.soon": "Soon",
      "nav.settings": "Settings", "nav.api": "APIs & Endpoints", "nav.docs": "Docs",
      "nav.plugins": "Plugins", "nav.pluginBlender": "Blender Plugin", "nav.pluginReach": "REACH Video Plugin", "tag.external": "External", "tag.download": "Download",
      "tag.paid": "Paid", "tag.soon": "Coming soon",
      "reach.heroTitle": "REACH Video Plugin. Let your Agent start creating.",
      "reach.heroSub": "Generate storyboards, images and videos automatically with the REACH Video Plugin. ", "reach.guide": "User guide",
      
      "reach.s1Title": "Copy and send this to your", "reach.s1HintPre": "Let your", "reach.s1HintPost": "set up the MCP connection for you",
      "reach.promptHead": "Install the REACH Video Plugin for me, so I can create videos and images here.",
      "reach.promptHeadOmp": "Connect REACH Video MCP in omp for me, so I can create videos and images here.",
      "reach.promptOmp": "Add to `~/.omp/agent/mcp.json`:",
      "reach.promptHeadCodebuddy": "Connect REACH Video MCP in CodeBuddy for me, so I can create videos and images here.",
      "reach.promptCodebuddy": "Add to your CodeBuddy MCP config (mcpServers):",
      "reach.promptHeadOpenclaw": "Connect REACH Video MCP in OpenClaw for me, so I can create videos and images here.",
      "reach.promptOpenclaw": "Add to your OpenClaw MCP config (mcpServers):",
      "reach.promptCmd": "Register the MCP server:", "reach.promptVerify": "After authorizing your REACH Video account, test the connection with list_projects",
      "reach.promptTail": "Tell me when ready, and we can start creating.",
      "reach.copy": "Copy", "reach.copied": "Copied", "reach.copyFail": "Clipboard unavailable",
      "reach.s2Title": "Connect your REACH Video account, start creating", "reach.s2Hint": "After authorizing your REACH Video account, ask your Agent to generate storyboards, images, videos, or organize creative assets.",
      "reach.toolCreate": "One-line story → storyboard plan", "reach.toolList": "List all projects", "reach.toolGet": "Get a project plan and timeline",
      "reach.toolImage": "Generate images (model from global routing)", "reach.toolVideo": "Create a video job, returns task_id", "reach.toolTask": "Poll job status and result URL",
      "reach.keyHint1": "External engines need your own API key — set it in ", "reach.keyHintLink": "APIs & Endpoints", "reach.keyHint2": ".",
      "reach.localNote": "REACH Video runs on your own machine (127.0.0.1:35350); MCP connects over stdio — no open ports.",
      "reach.demoTitle": "See what the REACH Video Plugin can do",
      "reach.cap1": "Storyboards from one line", "reach.cap2": "Images & video, all models", "reach.cap3": "Job tracking & assets",
      "reach.demoAsk": "Make a 24-second ad for my night-market food channel: neon stall street on a rainy night, with a light, flowing piano track.",
      "reach.demoPlan": "I'll create the project and storyboard first, then plan the stall street camera moves and lighting plus a consistent visual for the wok close-ups, and finish with piano music synced to the rhythm.",
      "reach.demoStep1": "Generate the script and storyboard plan with create_project",
      "reach.demoStep2": "Generate keyframes for each shot with a consistent neon palette",
      "reach.demoStep3": "Call generate_video to render, tracking progress with get_task",
      "reach.demoRunBy": "Executed via the REACH Video Plugin",
      "reach.demoRunBody": "Generate the stall scene shot and character references on the REACH canvas first, keeping the blue-purple neon contrast of a rainy night; echo the wok-hei highlights with street reflections, preserving natural depth of field and light motion.",
      "reach.demoAudio": "Audio", "reach.demoResults": "Results",
      "reach.demoShot1": "Shot 1 · Street tracking", "reach.demoShot2": "Shot 3 · Market stall close-up",
      "reach.footTitle": "Bring REACH Video into your Agent workflow",
      "reach.footSub": "Works with mainstream Agent CLIs — connect your Agent to REACH Video in seconds. Video, images, characters — on demand.",
      "plugins.title": "Blender Plugin Download", "plugins.sub": "Finish white-model videos in Blender, then send them to LibTV in one click. Pick your OS build (currently 0.1.26).",
      "plugins.mac": "macOS", "plugins.win": "Windows (x64)",
      "plugins.nolinux": "No official Linux build yet. See the install guide for setup.",
      "plugins.single": "Each archive fits exactly one platform: the macOS build installs on macOS only, the Windows build on Windows (x64) only — they are not interchangeable. Current version 0.1.26.",
      "plugins.paidTitle": "⚠️ LibTV is a paid service", "plugins.paidBody": "The Blender plugin and downloads on this page are free; sending videos out for AI finishing requires your own LibTV paid membership plan (quota varies by plan). Evaluate before installing.",
      "plugins.auto": "Auto-install after download (one-click script)", "plugins.autoHint": "Run the script after downloading: it locates the zip and Blender itself, installs, enables and verifies.",
      "theme.toLight": "Switch to light", "theme.toDark": "Switch to dark",
      "home.heroTitle": "One sentence. One film.", "home.heroPh": "e.g. A girl chases a drifting paper crane down a neon street on a rainy night",
      "home.start": "Create", "home.tools": "Tools", "home.models": "Models in use", "home.edit": "Edit",
      "home.recent": "Recent projects", "home.viewAll": "View all", "home.empty": "No projects yet — type an idea above to start.",
      "tool.script": "Script", "tool.character": "Characters", "tool.keyframe": "Keyframes", "tool.video": "Video",
      "tool.tts": "Voice-over", "tool.edit": "Smart edit",
      "assets.title": "Assets", "assets.sub": "Images, videos and audio generated or uploaded across all projects.",
      "assets.all": "All", "assets.image": "Images", "assets.video": "Videos", "assets.audio": "Audio", "assets.empty": "No assets yet",
      "studio.title": "Video Studio", "api.title": "APIs & Endpoints", "docs.title": "Docs",
      "common.creating": "Creating…", "common.needIdea": "Please enter a one-line story first",
    },
  };
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* 無痕或受限環境 */ } },
  };
  const root = document.documentElement;
  let lang = DICT[store.get("reach.lang")] ? store.get("reach.lang") : "zh-Hant";
  const listeners = [];
  const t = (key) => (DICT[lang] && DICT[lang][key]) || DICT["zh-Hant"][key] || key;

  function applyLang() {
    root.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
    document.querySelectorAll("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
    document.querySelectorAll("#lang-menu [data-lang]").forEach((b) => {
      const on = b.dataset.lang === lang;
      b.classList.toggle("on", on); b.setAttribute("aria-checked", String(on));
    });
    syncThemeTitle();
    listeners.forEach((fn) => fn(lang));
  }

  function syncThemeTitle() {
    const btn = document.getElementById("theme-toggle");
    if (btn) btn.title = t(root.dataset.theme === "light" ? "theme.toDark" : "theme.toLight");
  }

  document.getElementById("theme-toggle")?.addEventListener("click", () => {
    root.dataset.theme = root.dataset.theme === "light" ? "dark" : "light";
    store.set("reach.theme", root.dataset.theme);
    syncThemeTitle();
  });
  // 語系：圖示按鈕 → 簡約下拉選單
  const langBtn = document.getElementById("lang-btn");
  const langMenu = document.getElementById("lang-menu");
  const setMenu = (open) => { langMenu.hidden = !open; langBtn.setAttribute("aria-expanded", String(open)); };
  langBtn?.addEventListener("click", (e) => { e.stopPropagation(); setMenu(langMenu.hidden); });
  langMenu?.addEventListener("click", (e) => {
    const b = e.target.closest("[data-lang]");
    if (!b) return;
    lang = b.dataset.lang; store.set("reach.lang", lang); applyLang(); setMenu(false);
  });
  document.addEventListener("click", (e) => { if (langMenu && !langMenu.hidden && !e.target.closest(".menu-wrap")) setMenu(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && langMenu && !langMenu.hidden) { setMenu(false); langBtn.focus(); } });
  document.getElementById("settings-toggle")?.addEventListener("click", (e) => {
    const btn = e.currentTarget, menu = document.getElementById("settings-menu");
    const open = menu.hidden;
    menu.hidden = !open; btn.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open));
  });
  document.getElementById("plugins-toggle")?.addEventListener("click", (e) => {
    const btn = e.currentTarget, menu = document.getElementById("plugins-menu");
    const open = menu.hidden;
    menu.hidden = !open; btn.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open));
  });

  // 插件下載機制在 server 端：選單與按鈕連向 /download/blender（依 User-Agent 302 到對應平台 zip），
  // 無法判別的系統落到 /plugins 選擇頁。

  // 生成前登入檢查：任何「生成」動作收到 401 時，跳出註冊／登入視窗
  let authMask = null;
  const showAuth = () => {
    if (authMask) return;
    authMask = document.createElement("div");
    authMask.className = "auth-mask";
    authMask.innerHTML =
      '<div class="auth-pop card" role="dialog" aria-modal="true" aria-label="auth">' +
      '<h3>' + t("auth.reqTitle") + '</h3>' +
      '<p class="muted">' + t("auth.reqBody") + '</p>' +
      '<div class="auth-pop-btns">' +
      '<a class="auth-cta" href="/login?next=' + encodeURIComponent(location.pathname + location.search) + '">' + t("acct.login") + '</a>' +
      '<a class="auth-cta ghost" href="/login">' + t("acct.register") + '</a>' +
      '</div>' +
      '<button type="button" class="auth-later" id="auth-later">' + t("auth.later") + '</button>' +
      '</div>';
    document.body.appendChild(authMask);
    const close = () => { authMask?.remove(); authMask = null; };
    authMask.addEventListener("click", (e) => { if (e.target === authMask || e.target.id === "auth-later") close(); });
  };

  window.REACH = { t, get lang() { return lang; }, onLang(fn) { listeners.push(fn); }, showAuth };
  applyLang();
})();
