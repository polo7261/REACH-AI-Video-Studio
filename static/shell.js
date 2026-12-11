// 共用外框：亮／暗主題、語系（繁／簡／英）、設定選單
(() => {
  const DICT = {
    "zh-Hant": {
      "nav.home": "首頁", "nav.projects": "專案", "nav.assets": "素材庫", "nav.skills": "Skill 庫", "nav.create": "創作",
      "nav.workbench": "Skill 工作台", "nav.director": "AI 導演", "nav.canvas": "無限畫布", "nav.timeline": "時間軸剪輯", "tag.soon": "即將推出",
      "nav.settings": "設定", "nav.api": "API 與網址", "nav.docs": "技術文件", "nav.logout": "登出",
            "acct.guest": "訪客", "acct.noLogin": "尚未登入", "acct.login": "登入", "acct.register": "申請帳號", "acct.keys": "API 與網址", "acct.plugin": "REACH Video Plugin", "acct.blender": "Blender 插件",
      "auth.title": "登入 REACH AI", "auth.email": "Email", "auth.password": "密碼", "auth.displayName": "顯示名稱", "auth.regSubmit": "送出申請", "auth.toLogin": "返回登入", "auth.pending": "已送出申請，管理員核准後即可登入", "auth.failed": "登入失敗", "auth.identityChanged": "帳號已變更，請重新操作", "auth.or": "或", "auth.google": "使用 Google 帳號註冊", "auth.googleSoon": "Google 帳號登入尚未開放，請先用 Email 註冊", "auth.reqBody": "出圖、出片與 AI 功能需要 REACH AI 帳戶。登入或申請帳號後即可開始生成。", "auth.later": "稍後再說", "auth.loading": "處理中…",
      "nav.plugins": "插件", "nav.pluginBlender": "Blender 插件", "nav.pluginCli": "reach-video Skill", "nav.pluginReach": "REACH Video Plugin", "tag.external": "外部", "tag.download": "下載",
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
      "reach.localNote": "REACH Video 跑在你自己的電腦（{addr}），MCP 透過 stdio 連線，不需對外開埠。",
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
      "reach.dlTitle": "下載 REACH Video", "reach.dlBody": "Plugin 隨附於 REACH Video App（MCP 進入點為 App 內的 reach_mcp.py，註冊後即用，不需另外安裝）。", "reach.dlBtn": "前往 GitHub 下載",
      "plugins.title": "Blender 插件下載", "plugins.sub": "在 Blender 內完成白模影片，一鍵上傳到 LibTV 生成成片。選擇你的作業系統版本（目前 0.1.26）。",
      "plugins.mac": "macOS 版", "plugins.win": "Windows 版（x64）",
      "plugins.nolinux": "官方目前未提供 Linux 版。安裝方式請參考安裝指南。",
      "plugins.single": "每個壓縮包僅適用單一平台：macOS 版只裝 macOS、Windows 版只裝 Windows（x64），不可互裝。目前版本 0.1.26。",
      "plugins.paidTitle": "⚠️ LibTV 為付費服務", "plugins.paidBody": "Blender 插件與本頁下載皆免費；但將影片送出 AI 成片，需自備 LibTV 付費會員方案（額度依方案而定）。請先評估再安裝。",
      "plugins.auto": "下載即自動安裝（一鍵腳本）", "plugins.autoHint": "下載腳本後執行：它會自己找 zip 與 Blender，安裝、啟用並驗證。",
      "plugins.useTitle": "使用說明",
      "plugins.use1": "安裝並啟用：執行上方的安裝腳本，或手動安裝——Blender → 編輯 → 偏好設定 → 外掛 → 安裝，選擇下載的 zip 後勾選啟用。",
      "plugins.use2": "開啟面板：在 3D 視窗按 N 展開右側欄，找到外掛面板。",
      "plugins.use3": "登入：依面板指示完成 LibTV 帳戶授權（需自備付費會員方案，成片依方案額度計費）。",
      "plugins.use4": "生成成片：白模影片完成後，從面板一鍵送出 LibTV 進行 AI 成片，進度與結果會顯示在面板中。",
      "plugins.useHint": "遇到安裝或授權問題，請參考上方安裝指南，或回報至 GitHub Issues。",
      "plugcli.title": "REACH Video Plugin", "plugcli.sub": "讓 Claude Code、Codex、Cline 等 Agent CLI 直接操作 REACH——建專案、規劃分鏡、管理畫布、查詢任務。",
      "plugcli.whatTitle": "這是什麼", "plugcli.whatBody": "reach-video CLI 是隨 App 附帶的命令列工具（單機版在 App 根目錄的 ./reach-video）；reach-video Skill 是給 Agent 讀的操作手冊（SKILL.md＋references／模型能力資料）。把 Skill 裝進你的 Agent，它就會在對的時機用對的指令呼叫 REACH，不自行捏造 HTTP 請求。",
      "plugcli.setupTitle": "使用法：三步接上你的 Agent",
      "plugcli.s1": "下載並解壓：把下方 zip 解壓，整個 reach-video 資料夾放進 Agent 的技能目錄：",
      "plugcli.s1cc": "Claude Code：~/.claude/skills/reach-video（或專案的 .claude/skills/）",
      "plugcli.s1dsh": "DSH／本工作室：~/.dsh/skills/reach-video",
      "plugcli.s1other": "其他 Agent CLI：放入其 skills 目錄，確認讀得到 SKILL.md",
      "plugcli.s2": "確認 CLI 連線：在 App 根目錄執行下方指令，看到 mode: local 即正常；Server 版先用 reach-video profile add 設定位址。",
      "plugcli.s3": "開工：對 Agent 說「用 reach-video 幫我建一個夜市小吃的 24 秒廣告專案」——它會建專案、規劃分鏡、寫 prompt，並回報任務狀態。",
      "plugcli.cmdTitle": "常用指令（已實作）",
      "plugcli.c1": "檢查連線、模式（local／server）與 Provider key 狀態", "plugcli.c2": "管理連線設定（Server 版用；只存 url 與 token 環境變數名稱）",
      "plugcli.c3": "讀取專案", "plugcli.c4": "以一句話建立專案；--dry-run 只規劃不送出",
      "plugcli.c5": "供應商／模型清單、key 狀態與 routing", "plugcli.c6": "查詢任務狀態",
      "plugcli.c7": "讀畫布、本地驗證 DAG、依拓撲自動排版", "plugcli.c8": "畫布節點讀寫（不觸發生成）",
      "plugcli.c9": "畫布連線讀寫（成環會被拒絕）",
      "plugcli.cmdNote": "生成類指令（image／video）規劃中——現階段生成請用 Web UI，或參考 /plugin 的 MCP 安裝頁。",
      "plugcli.dlTitle": "下載 Skill", "plugcli.dlBtn": "下載 reach-video Skill（zip）",
      "plugcli.dlNote": "zip 內含 SKILL.md、references/、data/，由伺服器即時打包、永遠是最新版。",
      "theme.toLight": "切換為亮色", "theme.toDark": "切換為暗色",
      "home.heroTitle": "一句話，開始一部片", "home.heroPh": "例：一名少女在雨夜的霓虹街道上追逐一枚飄走的紙鶴",
      "home.start": "開始創作", "home.tools": "創作工具", "home.models": "目前使用模型",
      "home.recent": "最近專案", "home.empty": "還沒有專案，從上方輸入一句話開始。",
      "home.zoneProjects": "專案", "home.zoneFree": "自由創作",
      "home.zoneEmpty": "此區目前沒有專案。", "home.tagUnstarted": "未開始",
      "home.tagReadonly": "唯讀",  // PUB-01：非成員的 public 專案
      "pub.label": "公開瀏覽", "pub.on": "公開", "pub.off": "私密",
      "pub.hint": "開啟後，未登入訪客可在此頁唯讀瀏覽本專案的影片與製作過程。",
      "pub.changed": "已更新瀏覽權限",
      "wb.nextStep": "下一步：無限畫布 →", "wb.continueCanvas": "繼續在畫布製作",
      "home.chooseWs": "無法判定工作區，進入 Studio 後可選擇工作區",
      "home.creating": "正在建立創作…", "home.mTitle": "正在準備你的故事",
      "home.stageCreate": "建立創作專案", "home.stageScript": "生成劇本與分鏡",
      "home.elapsed": "已執行時間", "home.created": "專案已建立", "home.createFailed": "建立失敗",
      "home.actOpen": "前往專案", "home.actBackground": "背景執行", "home.actRetry": "重試",
      "home.openModelSettings": "前往模型設定",
      "home.pending": "建立進行中，請稍候重試", "home.loginCancel": "已取消登入",
      "home.scriptQueued": "專案已建立，正在排入劇本與分鏡生成…",
      "home.scriptDone": "專案與分鏡已就緒",
      "home.zoneNovice": "新手區", "home.zonePro": "專業區",
      "home.refImg": "參考圖", "home.refSoon": "參考圖上傳即將推出", "home.refSoonTitle": "參考圖上傳即將推出",
      "home.ratio": "比例", "home.ratio169": "16:9 橫式", "home.ratio916": "9:16 直式", "home.ratio11": "1:1 方形",
      "home.duration": "片長", "home.durAuto": "智慧", "home.dur15": "15 秒", "home.dur30": "30 秒", "home.dur60": "60 秒",
      "home.style": "風格", "home.styleAuto": "智慧", "home.stCine": "電影寫實", "home.stAni": "動畫", "home.stDoc": "紀錄片",
      "home.stAd": "廣告感", "home.stRetro": "復古",
      "home.heroSub": "自動串接腳本、分鏡與配音，一句話生成完整影片",
      "home.inspLabel": "靈感試試：", "home.inspCyber": "賽博龐克雨夜", "home.inspMarket": "台灣夜市紀錄",
      "home.inspPet": "療癒系寵物日常", "home.inspForest": "暗黑奇幻森林",
      "home.heroSubPro": "自由配置節點流程、自訂模型與細部鏡頭參數",
      "home.workflow": "工作流", "home.wfAuto": "全自動", "home.wfBoard": "分鏡優先",
      "home.compute": "推論", "home.cpLocal": "本機優先", "home.cpCloud": "雲端極速",
      "life.preparing": "準備中", "life.scripting": "劇本與分鏡生成中", "life.awaiting": "等待操作",
      "life.done": "已完成", "life.failed": "生成失敗",
      "src.workbench": "工作台", "src.canvas": "畫布", "src.director": "導演",
      "tool.script": "劇本生成", "tool.character": "角色設計", "tool.keyframe": "分鏡出圖", "tool.video": "影片生成",
      "tool.tts": "旁白配音", "tool.edit": "智慧剪輯",
      "assets.title": "素材庫", "assets.sub": "所有專案產生與上傳的圖片、影片、音訊。",
      "assets.all": "全部", "assets.image": "圖片", "assets.video": "影片", "assets.audio": "音訊", "assets.empty": "尚無素材",
      "studio.title": "影片工作室", "api.title": "API 與網址", "docs.title": "技術文件",
      "common.creating": "建立中…", "common.needIdea": "請先輸入一句話故事",
      "common.ok": "確認", "common.cancel": "取消",
      "dv3.listTitle": "導演專案", "dv3.newProject": "新增導演專案", "dv3.fromLegacy": "從 Legacy 對話升級",
      "dv3.empty": "還沒有導演專案——新增一個，或從 Legacy 對話升級。",
      "dv3.cardShots": "鏡頭", "dv3.cardChars": "角色", "dv3.projTitle": "專案名稱", "dv3.projTitlePh": "例：雨夜追紙鶴",
      "dv3.create": "建立", "dv3.needTitle": "請輸入名稱", "dv3.legacyHint": "輸入 Legacy 導演專案（10 碼專案 id）與對話 id，升級為 V3 導演專案（冪等，重複執行回同一專案）。",
      "dv3.upgrade": "升級", "dv3.upgraded": "已升級為導演專案",
      "dv3.back": "← 專案列表", "dv3.conversations": "對話", "dv3.newConv": "新對話", "dv3.convTitle": "對話名稱",
      "dv3.untitled": "未命名", "dv3.noMsgs": "開始第一句對話。", "dv3.inputPh": "輸入指示…", "dv3.mode": "模式",
      "dv3.modeOriginal": "原創", "dv3.modeAdapt": "改編", "dv3.modeDirect": "直導", "dv3.send": "送出",
      "dv3.thinking": "AI 正在處理…", "dv3.running": "處理中…", "dv3.turnFailed": "本輪失敗",
      "dv3.applyAll": "套用全部", "dv3.applied": "已套用", "dv3.skipped": "衝突略過", "dv3.parseWarn": "回覆格式警告", "dv3.degraded": "模型未依協定回覆，分鏡未寫入", "dv3.rawReply": "原始回覆（收合）", "dv3.rawJson": "原始 JSON",
      "dv3.discard": "捨棄提案", "dv3.discarded": "已捨棄",
      "dv3.type.script": "劇本", "dv3.type.shots": "分鏡", "dv3.type.characters": "角色",
      "dv3.type.scenes": "場景", "dv3.type.visual_bible": "Visual Bible",
      "dv3.tabChat": "對話", "dv3.tabScript": "劇本", "dv3.tabShots": "分鏡", "dv3.tabCast": "角色場景",
      "dv3.tabPreview": "預覽", "dv3.tabImport": "匯入摘要", "dv3.tabDiff": "版本差異",
      "dv3.mSide": "專案", "dv3.mCenter": "工作區", "dv3.mProps": "屬性",
      "dv3.scriptFormat": "格式", "dv3.scriptPh": "FADE IN…",
      "dv3.saved": "已儲存", "dv3.saveFailed": "儲存失敗", "dv3.unsaved": "未儲存變更…",
      "dv3.conflict": "內容衝突", "dv3.conflictBody": "此專案已在其他分頁更新（revision 衝突），你的本機編輯已備份到這台瀏覽器。",
      "dv3.conflictHint": "「載入最新版」＝放棄本機編輯；或稍後重試（本機編輯仍在畫面上）。",
      "dv3.loadLatest": "載入最新版", "dv3.loadedLatest": "已載入最新版",
      "dv3.addShot": "新增鏡頭", "dv3.delShot": "刪除鏡頭", "dv3.noShots": "尚無鏡頭——由對話提案套用，或新增。",
      "dv3.fTitle": "標題", "dv3.fSeconds": "片長（duration_estimate）", "dv3.fCamera": "運鏡", "dv3.fPrompt": "提示詞",
      "dv3.fDesc": "描述", "dv3.fName": "名稱", "dv3.fAppear": "外觀", "dv3.fPersona": "性格", "dv3.fCostume": "服裝",
      "dv3.fLocation": "地點", "dv3.fTime": "時段", "dv3.fField": "欄位", "dv3.fromAI": "AI 提案",
      "dv3.confirmFact": "事實已核實", "dv3.factConfirmed": "已核實", "dv3.factOk": "已標記為已核實",
      "dv3.addChar": "新增角色", "dv3.addScene": "新增場景", "dv3.noCast": "尚無角色／場景。",
      "dv3.tabCastChars": "角色", "dv3.tabCastScenes": "場景",
      "dv3.estTotal": "估計總長", "dv3.scenesN": "場景", "dv3.noScript": "（尚無劇本）",
      "dv3.importFile": "上傳 .zip（內含 package.json）", "dv3.importJson": "或貼上 package.json",
      "dv3.importDry": "先模擬（dry run）", "dv3.importRun": "匯入", "dv3.imported": "匯入完成",
      "dv3.importWarn": "匯入附警告", "dv3.importEmpty": "請選擇 .zip 或貼上 JSON", "dv3.noImports": "尚無匯入紀錄。",
      "dv3.diffEntity": "實體", "dv3.diffRevA": "版本 A", "dv3.diffRevB": "版本 B（空＝現值）",
      "dv3.diffRun": "比對", "dv3.noDiff": "兩版內容相同。",
      "dv3.skills": "Skill 狀態", "dv3.noSkills": "未附 Skill。", "dv3.skillStale": "已改版", "dv3.skillFresh": "最新",
      "dv3.props": "屬性與工具", "dv3.aspect": "比例", "dv3.duration": "目標片長",
      "dv3.templates": "範本（workspace）", "dv3.tplSaveChar": "存角色為範本", "dv3.tplSaveVb": "存 Visual Bible 為範本",
      "dv3.tplSave": "存為範本", "dv3.tplName": "範本名稱", "dv3.tplSaved": "範本已儲存",
      "dv3.applyTpl": "套用", "dv3.appliedTpl": "範本已套用", "dv3.noTemplates": "尚無範本。",
      "dv3.noWs": "專案未屬於任何 workspace。", "dv3.noVb": "尚無 Visual Bible。",
      "dv3.facts": "事實確認", "dv3.factsHint": "分鏡／角色卡上對 fact 來源按「事實已核實」。",
      "dv3.importSb": "匯入 S3 分鏡", "dv3.sbTitle": "匯入 S3 分鏡",
      "dv3.sbLabel": "分鏡文字（S3 逐鏡塊或分鏡表）",
      "dv3.sbPh": "【鏡頭 1-01｜3.5s｜近景｜平視·緩慢推進】\\n【場景】…\\n【畫面】…\\n【資產】@人物 @場景",
      "dv3.sbNeedText": "請先貼上 S3 分鏡文字", "dv3.sbPreview": "解析預覽",
      "dv3.sbApply": "套用匯入", "dv3.sbPrevIntro": "解析結果（套用前預覽）：",
      "dv3.sbConflicts": "衝突", "dv3.sbDone": "已匯入", "dv3.sbEmpty": "沒有解析到任何鏡頭",
    },
    "zh-Hans": {
      "nav.home": "首页", "nav.projects": "项目", "nav.assets": "素材库", "nav.skills": "Skill 库", "nav.create": "创作",
      "nav.workbench": "Skill 工作台", "nav.director": "AI 导演", "nav.canvas": "无限画布", "nav.timeline": "时间轴剪辑", "tag.soon": "即将推出",
      "nav.settings": "设置", "nav.api": "API 与网址", "nav.docs": "技术文档", "nav.logout": "登出",
            "acct.guest": "访客", "acct.noLogin": "尚未登录", "acct.login": "登录", "acct.register": "申请帐号", "acct.keys": "API 与网址", "acct.plugin": "REACH Video Plugin", "acct.blender": "Blender 插件",
      "auth.title": "登录 REACH AI", "auth.email": "Email", "auth.password": "密码", "auth.displayName": "显示名称", "auth.regSubmit": "提交申请", "auth.toLogin": "返回登录", "auth.pending": "已提交申请，管理员核准后即可登录", "auth.failed": "登录失败", "auth.identityChanged": "账号已变更，请重新操作", "auth.or": "或", "auth.google": "使用 Google 帐号注册", "auth.googleSoon": "Google 帐号登录尚未开放，请先用 Email 注册", "auth.reqBody": "出图、出片与 AI 功能需要 REACH AI 帐户。登录或申请帐号后即可开始生成。", "auth.later": "稍后再说", "auth.loading": "处理中…",
      "nav.plugins": "插件", "nav.pluginBlender": "Blender 插件", "nav.pluginCli": "reach-video Skill", "nav.pluginReach": "REACH Video Plugin", "tag.external": "外部", "tag.download": "下载",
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
      "reach.localNote": "REACH Video 跑在你自己的电脑（{addr}），MCP 透过 stdio 连线，不需对外开埠。",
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
      "reach.dlTitle": "下载 REACH Video", "reach.dlBody": "Plugin 随附于 REACH Video App（MCP 进入点为 App 内的 reach_mcp.py，注册后即用，不需另外安装）。", "reach.dlBtn": "前往 GitHub 下载",
      "plugins.title": "Blender 插件下载", "plugins.sub": "在 Blender 内完成白模视频，一键上传到 LibTV 生成成片。选择你的操作系统版本（目前 0.1.26）。",
      "plugins.mac": "macOS 版", "plugins.win": "Windows 版（x64）",
      "plugins.nolinux": "官方目前未提供 Linux 版。安装方式请参考安装指南。",
      "plugins.single": "每个压缩包仅适用单一平台：macOS 版只装 macOS、Windows 版只装 Windows（x64），不可互装。目前版本 0.1.26。",
      "plugins.paidTitle": "⚠️ LibTV 为付费服务", "plugins.paidBody": "Blender 插件与本页下载皆免费；但将视频送出 AI 成片，需自备 LibTV 付费会员方案（额度依方案而定）。请先评估再安装。",
      "plugins.auto": "下载即自动安装（一键脚本）", "plugins.autoHint": "下载脚本后执行：它会自己找 zip 与 Blender，安装、启用并验证。",
      "plugins.useTitle": "使用说明",
      "plugins.use1": "安装并启用：执行上方的安装脚本，或手动安装——Blender → 编辑 → 偏好设置 → 插件 → 安装，选择下载的 zip 后勾选启用。",
      "plugins.use2": "打开面板：在 3D 视窗按 N 展开右侧栏，找到外挂面板。",
      "plugins.use3": "登录：依面板指示完成 LibTV 帐户授权（需自备付费会员方案，成片依方案额度计费）。",
      "plugins.use4": "生成成片：白模影片完成后，从面板一键送出 LibTV 进行 AI 成片，进度与结果会显示在面板中。",
      "plugins.useHint": "遇到安装或授权问题，请参考上方安装指南，或回报至 GitHub Issues。",
      "plugcli.title": "REACH Video Plugin", "plugcli.sub": "让 Claude Code、Codex、Cline 等 Agent CLI 直接操作 REACH——建项目、规划分镜、管理画布、查询任务。",
      "plugcli.whatTitle": "这是什么", "plugcli.whatBody": "reach-video CLI 是随 App 附带的命令行工具（单机版在 App 根目录的 ./reach-video）；reach-video Skill 是给 Agent 读的操作手册（SKILL.md＋references／模型能力资料）。把 Skill 装进你的 Agent，它就会在对的时机用对的指令呼叫 REACH，不自行捏造 HTTP 请求。",
      "plugcli.setupTitle": "使用法：三步接上你的 Agent",
      "plugcli.s1": "下载并解压：把下方 zip 解压，整个 reach-video 文件夹放进 Agent 的技能目录：",
      "plugcli.s1cc": "Claude Code：~/.claude/skills/reach-video（或项目的 .claude/skills/）",
      "plugcli.s1dsh": "DSH／本工作室：~/.dsh/skills/reach-video",
      "plugcli.s1other": "其他 Agent CLI：放入其 skills 目录，确认读得到 SKILL.md",
      "plugcli.s2": "确认 CLI 连线：在 App 根目录执行下方指令，看到 mode: local 即正常；Server 版先用 reach-video profile add 设定地址。",
      "plugcli.s3": "开工：对 Agent 说「用 reach-video 帮我建一个夜市小吃的 24 秒广告项目」——它会建项目、规划分镜、写 prompt，并回报任务状态。",
      "plugcli.cmdTitle": "常用指令（已实作）",
      "plugcli.c1": "检查连线、模式（local／server）与 Provider key 状态", "plugcli.c2": "管理连线设定（Server 版用；只存 url 与 token 环境变量名称）",
      "plugcli.c3": "读取项目", "plugcli.c4": "以一句话建立项目；--dry-run 只规划不送出",
      "plugcli.c5": "供应商／模型清单、key 状态与 routing", "plugcli.c6": "查询任务状态",
      "plugcli.c7": "读画布、本地验证 DAG、依拓扑自动排版", "plugcli.c8": "画布节点读写（不触发生成）",
      "plugcli.c9": "画布连线读写（成环会被拒绝）",
      "plugcli.cmdNote": "生成类指令（image／video）规划中——现阶段生成请用 Web UI，或参考 /plugin 的 MCP 安装页。",
      "plugcli.dlTitle": "下载 Skill", "plugcli.dlBtn": "下载 reach-video Skill（zip）",
      "plugcli.dlNote": "zip 内含 SKILL.md、references/、data/，由服务器即时打包、永远是最新版。",
      "theme.toLight": "切换为亮色", "theme.toDark": "切换为暗色",
      "home.heroTitle": "一句话，开始一部片", "home.heroPh": "例：一名少女在雨夜的霓虹街道上追逐一枚飘走的纸鹤",
      "home.start": "开始创作", "home.tools": "创作工具", "home.models": "当前使用模型",
      "home.recent": "最近项目", "home.empty": "还没有项目，从上方输入一句话开始。",
      "home.zoneProjects": "项目", "home.zoneFree": "自由创作",
      "home.zoneEmpty": "此区目前没有项目。", "home.tagUnstarted": "未开始",
      "home.tagReadonly": "只读",
      "pub.label": "公开浏览", "pub.on": "公开", "pub.off": "私密",
      "pub.hint": "开启后，未登录访客可在此页只读浏览本项目的影片与制作过程。",
      "pub.changed": "已更新浏览权限",
      "wb.nextStep": "下一步：无限画布 →", "wb.continueCanvas": "继续在画布制作",
      "home.chooseWs": "无法判定工作区，进入 Studio 后可选择工作区",
      "home.creating": "正在建立创作…", "home.mTitle": "正在准备你的故事",
      "home.stageCreate": "建立创作项目", "home.stageScript": "生成剧本与分镜",
      "home.elapsed": "已执行时间", "home.created": "项目已建立", "home.createFailed": "建立失败",
      "home.actOpen": "前往项目", "home.actBackground": "背景执行", "home.actRetry": "重试",
      "home.openModelSettings": "前往模型设定",
      "home.pending": "建立进行中，请稍候重试", "home.loginCancel": "已取消登录",
      "home.scriptQueued": "项目已建立，正在排入剧本与分镜生成…",
      "home.scriptDone": "项目与分镜已就绪",
      "home.zoneNovice": "新手区", "home.zonePro": "专业区",
      "home.refImg": "参考图", "home.refSoon": "参考图上传即将推出", "home.refSoonTitle": "参考图上传即将推出",
      "home.ratio": "比例", "home.ratio169": "16:9 横式", "home.ratio916": "9:16 直式", "home.ratio11": "1:1 方形",
      "home.duration": "片长", "home.durAuto": "智能", "home.dur15": "15 秒", "home.dur30": "30 秒", "home.dur60": "60 秒",
      "home.style": "风格", "home.styleAuto": "智能", "home.stCine": "电影写实", "home.stAni": "动画", "home.stDoc": "纪录片",
      "home.stAd": "广告感", "home.stRetro": "复古",
      "home.heroSub": "自动串接脚本、分镜与配音，一句话生成完整影片",
      "home.inspLabel": "灵感试试：", "home.inspCyber": "赛博庞克雨夜", "home.inspMarket": "台湾夜市纪录",
      "home.inspPet": "治愈系宠物日常", "home.inspForest": "暗黑奇幻森林",
      "home.heroSubPro": "自由配置节点流程、自定义模型与细部镜头参数",
      "home.workflow": "工作流", "home.wfAuto": "全自动", "home.wfBoard": "分镜优先",
      "home.compute": "推理", "home.cpLocal": "本机优先", "home.cpCloud": "云端极速",
      "life.preparing": "准备中", "life.scripting": "剧本与分镜生成中", "life.awaiting": "等待操作",
      "life.done": "已完成", "life.failed": "生成失败",
      "src.workbench": "工作台", "src.canvas": "画布", "src.director": "导演",
      "tool.script": "剧本生成", "tool.character": "角色设计", "tool.keyframe": "分镜出图", "tool.video": "视频生成",
      "tool.tts": "旁白配音", "tool.edit": "智能剪辑",
      "assets.title": "素材库", "assets.sub": "所有项目生成与上传的图片、视频、音频。",
      "assets.all": "全部", "assets.image": "图片", "assets.video": "视频", "assets.audio": "音频", "assets.empty": "暂无素材",
      "studio.title": "视频工作室", "api.title": "API 与网址", "docs.title": "技术文档",
      "common.creating": "创建中…", "common.needIdea": "请先输入一句话故事",
      "common.ok": "确认", "common.cancel": "取消",
      "dv3.listTitle": "导演项目", "dv3.newProject": "新增导演项目", "dv3.fromLegacy": "从 Legacy 对话升级",
      "dv3.empty": "还没有导演项目——新增一个，或从 Legacy 对话升级。",
      "dv3.cardShots": "镜头", "dv3.cardChars": "角色", "dv3.projTitle": "项目名称", "dv3.projTitlePh": "例：雨夜追纸鹤",
      "dv3.create": "建立", "dv3.needTitle": "请输入名称", "dv3.legacyHint": "输入 Legacy 导演项目（10 码项目 id）与对话 id，升级为 V3 导演项目（幂等，重复执行回同一项目）。",
      "dv3.upgrade": "升级", "dv3.upgraded": "已升级为导演项目",
      "dv3.back": "← 项目列表", "dv3.conversations": "对话", "dv3.newConv": "新对话", "dv3.convTitle": "对话名称",
      "dv3.untitled": "未命名", "dv3.noMsgs": "开始第一句对话。", "dv3.inputPh": "输入指示…", "dv3.mode": "模式",
      "dv3.modeOriginal": "原创", "dv3.modeAdapt": "改编", "dv3.modeDirect": "直导", "dv3.send": "送出",
      "dv3.thinking": "AI 正在处理…", "dv3.running": "处理中…", "dv3.turnFailed": "本轮失败",
      "dv3.applyAll": "套用全部", "dv3.applied": "已套用", "dv3.skipped": "冲突略过", "dv3.parseWarn": "回复格式警告", "dv3.degraded": "模型未依协定回复，分镜未写入", "dv3.rawReply": "原始回复（收合）", "dv3.rawJson": "原始 JSON",
      "dv3.discard": "舍弃提案", "dv3.discarded": "已舍弃",
      "dv3.type.script": "剧本", "dv3.type.shots": "分镜", "dv3.type.characters": "角色",
      "dv3.type.scenes": "场景", "dv3.type.visual_bible": "Visual Bible",
      "dv3.tabChat": "对话", "dv3.tabScript": "剧本", "dv3.tabShots": "分镜", "dv3.tabCast": "角色场景",
      "dv3.tabPreview": "预览", "dv3.tabImport": "汇入摘要", "dv3.tabDiff": "版本差异",
      "dv3.mSide": "项目", "dv3.mCenter": "工作区", "dv3.mProps": "属性",
      "dv3.scriptFormat": "格式", "dv3.scriptPh": "FADE IN…",
      "dv3.saved": "已储存", "dv3.saveFailed": "储存失败", "dv3.unsaved": "未储存变更…",
      "dv3.conflict": "内容冲突", "dv3.conflictBody": "此项目已在其他分页更新（revision 冲突），你的本机编辑已备份到这台浏览器。",
      "dv3.conflictHint": "「载入最新版」＝放弃本机编辑；或稍后重试（本机编辑仍在画面上）。",
      "dv3.loadLatest": "载入最新版", "dv3.loadedLatest": "已载入最新版",
      "dv3.addShot": "新增镜头", "dv3.delShot": "删除镜头", "dv3.noShots": "尚无镜头——由对话提案套用，或新增。",
      "dv3.fTitle": "标题", "dv3.fSeconds": "片长（duration_estimate）", "dv3.fCamera": "运镜", "dv3.fPrompt": "提示词",
      "dv3.fDesc": "描述", "dv3.fName": "名称", "dv3.fAppear": "外观", "dv3.fPersona": "性格", "dv3.fCostume": "服装",
      "dv3.fLocation": "地点", "dv3.fTime": "时段", "dv3.fField": "栏位", "dv3.fromAI": "AI 提案",
      "dv3.confirmFact": "事实已核实", "dv3.factConfirmed": "已核实", "dv3.factOk": "已标记为已核实",
      "dv3.addChar": "新增角色", "dv3.addScene": "新增场景", "dv3.noCast": "尚无角色／场景。",
      "dv3.tabCastChars": "角色", "dv3.tabCastScenes": "场景",
      "dv3.estTotal": "估计总长", "dv3.scenesN": "场景", "dv3.noScript": "（尚无剧本）",
      "dv3.importFile": "上传 .zip（内含 package.json）", "dv3.importJson": "或贴上 package.json",
      "dv3.importDry": "先模拟（dry run）", "dv3.importRun": "汇入", "dv3.imported": "汇入完成",
      "dv3.importWarn": "汇入附警告", "dv3.importEmpty": "请选择 .zip 或贴上 JSON", "dv3.noImports": "尚无汇入纪录。",
      "dv3.diffEntity": "实体", "dv3.diffRevA": "版本 A", "dv3.diffRevB": "版本 B（空＝现值）",
      "dv3.diffRun": "比对", "dv3.noDiff": "两版内容相同。",
      "dv3.skills": "Skill 状态", "dv3.noSkills": "未附 Skill。", "dv3.skillStale": "已改版", "dv3.skillFresh": "最新",
      "dv3.props": "属性与工具", "dv3.aspect": "比例", "dv3.duration": "目标片长",
      "dv3.templates": "范本（workspace）", "dv3.tplSaveChar": "存角色为范本", "dv3.tplSaveVb": "存 Visual Bible 为范本",
      "dv3.tplSave": "存为范本", "dv3.tplName": "范本名称", "dv3.tplSaved": "范本已储存",
      "dv3.applyTpl": "套用", "dv3.appliedTpl": "范本已套用", "dv3.noTemplates": "尚无范本。",
      "dv3.noWs": "项目未属于任何 workspace。", "dv3.noVb": "尚无 Visual Bible。",
      "dv3.facts": "事实确认", "dv3.factsHint": "分镜／角色卡上对 fact 来源按「事实已核实」。",
      "dv3.importSb": "导入 S3 分镜", "dv3.sbTitle": "导入 S3 分镜",
      "dv3.sbLabel": "分镜文字（S3 逐镜块或分镜表）",
      "dv3.sbPh": "【镜头 1-01｜3.5s｜近景｜平视·缓慢推进】\\n【场景】…\\n【画面】…\\n【资产】@人物 @场景",
      "dv3.sbNeedText": "请先贴上 S3 分镜文字", "dv3.sbPreview": "解析预览",
      "dv3.sbApply": "套用导入", "dv3.sbPrevIntro": "解析结果（套用前预览）：",
      "dv3.sbConflicts": "冲突", "dv3.sbDone": "已导入", "dv3.sbEmpty": "没有解析到任何镜头",
    },
    en: {
      "nav.home": "Home", "nav.projects": "Projects", "nav.assets": "Assets", "nav.skills": "Skills", "nav.create": "Create",
      "nav.workbench": "Skill Workbench", "nav.director": "AI Director", "nav.canvas": "Canvas", "nav.timeline": "Timeline", "tag.soon": "Soon",
      "nav.settings": "Settings", "nav.api": "APIs & Endpoints", "nav.docs": "Docs", "nav.logout": "Log out",
            "acct.guest": "Guest", "acct.noLogin": "Not signed in", "acct.login": "Sign in", "acct.register": "Request an account", "acct.keys": "APIs & Endpoints", "acct.plugin": "REACH Video Plugin", "acct.blender": "Blender Plugin",
      "auth.title": "Sign in to REACH AI", "auth.email": "Email", "auth.password": "Password", "auth.displayName": "Display name", "auth.regSubmit": "Submit request", "auth.toLogin": "Back to sign in", "auth.pending": "Request sent. You can sign in once an admin approves it.", "auth.failed": "Sign-in failed", "auth.identityChanged": "Account changed — please try again", "auth.or": "or", "auth.google": "Continue with Google", "auth.googleSoon": "Google sign-in is not available yet — please register with Email for now.", "auth.reqBody": "Image & video generation and AI features need a REACH AI account. Sign in or request an account to start.", "auth.later": "Later", "auth.loading": "Working…",
      "nav.plugins": "Plugins", "nav.pluginBlender": "Blender Plugin", "nav.pluginCli": "reach-video Skill", "nav.pluginReach": "REACH Video Plugin", "tag.external": "External", "tag.download": "Download",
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
      "reach.localNote": "REACH Video runs on your own machine ({addr}); MCP connects over stdio — no open ports.",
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
      "reach.dlTitle": "Download REACH Video", "reach.dlBody": "The plugin ships with the REACH Video app (the MCP entry point is reach_mcp.py inside the app — register it and go, no separate install).", "reach.dlBtn": "Download from GitHub",
      "plugins.title": "Blender Plugin Download", "plugins.sub": "Finish white-model videos in Blender, then send them to LibTV in one click. Pick your OS build (currently 0.1.26).",
      "plugins.mac": "macOS", "plugins.win": "Windows (x64)",
      "plugins.nolinux": "No official Linux build yet. See the install guide for setup.",
      "plugins.single": "Each archive fits exactly one platform: the macOS build installs on macOS only, the Windows build on Windows (x64) only — they are not interchangeable. Current version 0.1.26.",
      "plugins.paidTitle": "⚠️ LibTV is a paid service", "plugins.paidBody": "The Blender plugin and downloads on this page are free; sending videos out for AI finishing requires your own LibTV paid membership plan (quota varies by plan). Evaluate before installing.",
      "plugins.auto": "Auto-install after download (one-click script)", "plugins.autoHint": "Run the script after downloading: it locates the zip and Blender itself, installs, enables and verifies.",
      "plugins.useTitle": "Usage guide",
      "plugins.use1": "Install and enable: run the install script above, or install manually — Blender → Edit → Preferences → Add-ons → Install, pick the downloaded zip, then enable it.",
      "plugins.use2": "Open the panel: press N in the 3D viewport to expand the sidebar and find the add-on panel.",
      "plugins.use3": "Sign in: follow the panel to authorize your LibTV account (a paid plan is required; finishing is billed by plan quota).",
      "plugins.use4": "Finish: when your white-model video is done, send it to LibTV from the panel in one click; progress and results appear in the panel.",
      "plugins.useHint": "For install or authorization issues, see the install guide above or report on GitHub Issues.",
      "plugcli.title": "REACH Video Plugin", "plugcli.sub": "Let Claude Code, Codex, Cline and other Agent CLIs drive REACH directly—create projects, plan storyboards, manage the canvas, and track jobs.",
      "plugcli.whatTitle": "What is this", "plugcli.whatBody": "The reach-video CLI ships with the App (./reach-video in the App root); the reach-video Skill is the manual your Agent reads (SKILL.md plus references and model-capability data). Install the Skill and your Agent calls REACH with the right commands at the right time—no invented HTTP requests.",
      "plugcli.setupTitle": "How to use: connect your Agent in three steps",
      "plugcli.s1": "Download and unzip: unzip the zip below and drop the whole reach-video folder into your Agent's skills directory:",
      "plugcli.s1cc": "Claude Code: ~/.claude/skills/reach-video (or the project's .claude/skills/)",
      "plugcli.s1dsh": "DSH / this studio: ~/.dsh/skills/reach-video",
      "plugcli.s1other": "Other Agent CLIs: put it in their skills directory and make sure SKILL.md is readable",
      "plugcli.s2": "Verify the CLI: run the command below in the App root; seeing mode: local means you are connected. For the Server edition, set the address with reach-video profile add first.",
      "plugcli.s3": "Go: tell your Agent \"use reach-video to create a 24-second night-market food stall ad project\"—it creates the project, plans the storyboard, writes prompts, and reports job status.",
      "plugcli.cmdTitle": "Common commands (implemented)",
      "plugcli.c1": "Check connectivity, mode (local/server) and provider key status", "plugcli.c2": "Manage connection profiles (Server edition; stores only url and token env-var name)",
      "plugcli.c3": "Read projects", "plugcli.c4": "Create a project from one sentence; --dry-run plans without submitting",
      "plugcli.c5": "Provider/model list, key status and routing", "plugcli.c6": "Query job status",
      "plugcli.c7": "Read the canvas, validate the DAG locally, auto-layout by topology", "plugcli.c8": "Read/write canvas nodes (no generation)",
      "plugcli.c9": "Read/write canvas edges (cycles are rejected)",
      "plugcli.cmdNote": "Generation commands (image/video) are planned—for now use the Web UI, or see the MCP setup page at /plugin.",
      "plugcli.dlTitle": "Download the Skill", "plugcli.dlBtn": "Download reach-video Skill (zip)",
      "plugcli.dlNote": "The zip contains SKILL.md, references/ and data/, packed on the fly by the server—always the latest version.",
      "theme.toLight": "Switch to light", "theme.toDark": "Switch to dark",
      "home.heroTitle": "One sentence. One film.", "home.heroPh": "e.g. A girl chases a drifting paper crane down a neon street on a rainy night",
      "home.start": "Create", "home.tools": "Tools", "home.models": "Models in use",
      "home.recent": "Recent projects", "home.empty": "No projects yet — type an idea above to start.",
      "home.zoneProjects": "Projects", "home.zoneFree": "Freeform",
      "home.zoneEmpty": "No projects in this section yet.", "home.tagUnstarted": "Not started",
      "home.tagReadonly": "Read-only",
      "pub.label": "Public viewing", "pub.on": "Public", "pub.off": "Private",
      "pub.hint": "When on, signed-out visitors can view this project's films and production process on this page, read-only.",
      "pub.changed": "Viewing permission updated",
      "wb.nextStep": "Next: Canvas →", "wb.continueCanvas": "Continue on Canvas",
      "home.chooseWs": "Workspace unclear — open Studio to choose one",
      "home.creating": "Creating…", "home.mTitle": "Preparing your story",
      "home.stageCreate": "Create project", "home.stageScript": "Generate script & storyboard",
      "home.elapsed": "Elapsed", "home.created": "Project created", "home.createFailed": "Creation failed",
      "home.actOpen": "Open project", "home.actBackground": "Run in background", "home.actRetry": "Retry",
      "home.openModelSettings": "Open model settings",
      "home.pending": "Creation in progress — please retry shortly", "home.loginCancel": "Login cancelled",
      "home.scriptQueued": "Project created — script & storyboard queued",
      "home.scriptDone": "Project and storyboard ready",
      "home.zoneNovice": "Beginner", "home.zonePro": "Pro",
      "home.refImg": "Reference image", "home.refSoon": "Reference image upload is coming soon",
      "home.refSoonTitle": "Reference image upload is coming soon",
      "home.ratio": "Ratio", "home.ratio169": "16:9 landscape", "home.ratio916": "9:16 portrait", "home.ratio11": "1:1 square",
      "home.duration": "Length", "home.durAuto": "Smart", "home.dur15": "15s", "home.dur30": "30s", "home.dur60": "60s",
      "home.style": "Style", "home.styleAuto": "Smart", "home.stCine": "Cinematic", "home.stAni": "Animation",
      "home.stDoc": "Documentary", "home.stAd": "Commercial", "home.stRetro": "Retro",
      "home.heroSub": "Scripts, storyboards and voice-over, auto-chained — one line becomes a film",
      "home.inspLabel": "Try an idea:", "home.inspCyber": "Cyberpunk rainy night", "home.inspMarket": "Taiwan night market",
      "home.inspPet": "Healing pet daily", "home.inspForest": "Dark fantasy forest",
      "home.heroSubPro": "Arrange node flows, custom models and per-shot parameters",
      "home.workflow": "Workflow", "home.wfAuto": "Auto", "home.wfBoard": "Storyboard first",
      "home.compute": "Compute", "home.cpLocal": "Local first", "home.cpCloud": "Cloud turbo",
      "life.preparing": "Preparing", "life.scripting": "Scripting", "life.awaiting": "Awaiting you",
      "life.done": "Done", "life.failed": "Generation failed",
      "src.workbench": "Workbench", "src.canvas": "Canvas", "src.director": "Director",
      "tool.script": "Script", "tool.character": "Characters", "tool.keyframe": "Keyframes", "tool.video": "Video",
      "tool.tts": "Voice-over", "tool.edit": "Smart edit",
      "assets.title": "Assets", "assets.sub": "Images, videos and audio generated or uploaded across all projects.",
      "assets.all": "All", "assets.image": "Images", "assets.video": "Videos", "assets.audio": "Audio", "assets.empty": "No assets yet",
      "studio.title": "Video Studio", "api.title": "APIs & Endpoints", "docs.title": "Docs",
      "common.creating": "Creating…", "common.needIdea": "Please enter a one-line story first",
      "common.ok": "OK", "common.cancel": "Cancel",
      "dv3.listTitle": "Director Projects", "dv3.newProject": "New Director Project", "dv3.fromLegacy": "Upgrade from Legacy chat",
      "dv3.empty": "No director projects yet — create one, or upgrade a Legacy conversation.",
      "dv3.cardShots": "Shots", "dv3.cardChars": "Characters", "dv3.projTitle": "Project title", "dv3.projTitlePh": "e.g. Paper Crane Chase",
      "dv3.create": "Create", "dv3.needTitle": "Please enter a name", "dv3.legacyHint": "Enter a Legacy director project (10-char id) and conversation id to upgrade it into a V3 director project (idempotent).",
      "dv3.upgrade": "Upgrade", "dv3.upgraded": "Upgraded to a director project",
      "dv3.back": "← Projects", "dv3.conversations": "Conversations", "dv3.newConv": "New conversation", "dv3.convTitle": "Conversation title",
      "dv3.untitled": "Untitled", "dv3.noMsgs": "Start the first message.", "dv3.inputPh": "Type an instruction…", "dv3.mode": "Mode",
      "dv3.modeOriginal": "Original", "dv3.modeAdapt": "Adapt", "dv3.modeDirect": "Direct", "dv3.send": "Send",
      "dv3.thinking": "AI is working…", "dv3.running": "Working…", "dv3.turnFailed": "Turn failed",
      "dv3.applyAll": "Apply all", "dv3.applied": "Applied", "dv3.skipped": "Skipped (conflict)", "dv3.parseWarn": "Reply format warning", "dv3.degraded": "Model did not follow the envelope protocol; shots were not written.", "dv3.rawReply": "Raw reply (collapsed)", "dv3.rawJson": "Raw JSON",
      "dv3.discard": "Discard proposal", "dv3.discarded": "Discarded",
      "dv3.type.script": "Script", "dv3.type.shots": "Shots", "dv3.type.characters": "Characters",
      "dv3.type.scenes": "Scenes", "dv3.type.visual_bible": "Visual Bible",
      "dv3.tabChat": "Chat", "dv3.tabScript": "Script", "dv3.tabShots": "Shots", "dv3.tabCast": "Cast & Scenes",
      "dv3.tabPreview": "Preview", "dv3.tabImport": "Import", "dv3.tabDiff": "Version diff",
      "dv3.mSide": "Project", "dv3.mCenter": "Workspace", "dv3.mProps": "Props",
      "dv3.scriptFormat": "Format", "dv3.scriptPh": "FADE IN…",
      "dv3.saved": "Saved", "dv3.saveFailed": "Save failed", "dv3.unsaved": "Unsaved changes…",
      "dv3.conflict": "Content conflict", "dv3.conflictBody": "This project was updated in another tab (revision conflict); your local edits were backed up in this browser.",
      "dv3.conflictHint": "“Load latest” discards local edits; or retry later (local edits stay on screen).",
      "dv3.loadLatest": "Load latest", "dv3.loadedLatest": "Loaded the latest version",
      "dv3.addShot": "Add shot", "dv3.delShot": "Delete shot", "dv3.noShots": "No shots yet — apply a chat proposal, or add one.",
      "dv3.fTitle": "Title", "dv3.fSeconds": "Duration (duration_estimate)", "dv3.fCamera": "Camera", "dv3.fPrompt": "Prompt",
      "dv3.fDesc": "Description", "dv3.fName": "Name", "dv3.fAppear": "Appearance", "dv3.fPersona": "Personality", "dv3.fCostume": "Costume",
      "dv3.fLocation": "Location", "dv3.fTime": "Time of day", "dv3.fField": "Field", "dv3.fromAI": "AI proposal",
      "dv3.confirmFact": "Fact verified", "dv3.factConfirmed": "Verified", "dv3.factOk": "Marked as verified",
      "dv3.addChar": "Add character", "dv3.addScene": "Add scene", "dv3.noCast": "No characters or scenes yet.",
      "dv3.tabCastChars": "Characters", "dv3.tabCastScenes": "Scenes",
      "dv3.estTotal": "Est. total", "dv3.scenesN": "Scenes", "dv3.noScript": "(no script yet)",
      "dv3.importFile": "Upload .zip (containing package.json)", "dv3.importJson": "Or paste package.json",
      "dv3.importDry": "Dry run first", "dv3.importRun": "Import", "dv3.imported": "Import finished",
      "dv3.importWarn": "Import warnings", "dv3.importEmpty": "Choose a .zip or paste JSON", "dv3.noImports": "No imports yet.",
      "dv3.diffEntity": "Entity", "dv3.diffRevA": "Version A", "dv3.diffRevB": "Version B (empty = current)",
      "dv3.diffRun": "Compare", "dv3.noDiff": "The two versions are identical.",
      "dv3.skills": "Skill status", "dv3.noSkills": "No skills attached.", "dv3.skillStale": "Outdated", "dv3.skillFresh": "Fresh",
      "dv3.props": "Properties & tools", "dv3.aspect": "Aspect", "dv3.duration": "Target duration",
      "dv3.templates": "Templates (workspace)", "dv3.tplSaveChar": "Save character as template", "dv3.tplSaveVb": "Save Visual Bible as template",
      "dv3.tplSave": "Save as template", "dv3.tplName": "Template name", "dv3.tplSaved": "Template saved",
      "dv3.applyTpl": "Apply", "dv3.appliedTpl": "Template applied", "dv3.noTemplates": "No templates yet.",
      "dv3.noWs": "This project has no workspace.", "dv3.noVb": "No Visual Bible yet.",
      "dv3.facts": "Fact confirmation", "dv3.factsHint": "On shot/character cards, press “Fact verified” for fact-sourced items.",
      "dv3.importSb": "Import S3 storyboard", "dv3.sbTitle": "Import S3 storyboard",
      "dv3.sbLabel": "Storyboard text (S3 shot blocks or table)",
      "dv3.sbPh": "【Shot 1-01|3.5s|Close-up|Eye level·Slow push in】\\n【Scene】…\\n【Action】…\\n【Assets】@character @scene",
      "dv3.sbNeedText": "Paste S3 storyboard text first", "dv3.sbPreview": "Preview parse",
      "dv3.sbApply": "Apply import", "dv3.sbPrevIntro": "Parsed result (preview before apply):",
      "dv3.sbConflicts": "Conflicts", "dv3.sbDone": "Imported", "dv3.sbEmpty": "No shots parsed",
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
    // R2/S6：localNote 等字串的 {addr} 以頁尾實際服務位址（base.html 由後端注入）替換。
    const addr = ((document.querySelector(".side-bottom .ver")?.textContent || "").split("·")[1] || "").trim() || "127.0.0.1:35350";
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const s = t(el.dataset.i18n);
      el.textContent = s.includes("{addr}") ? s.split("{addr}").join(addr) : s;
    });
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
  document.getElementById("plugins-toggle")?.addEventListener("click", (e) => {
    const btn = e.currentTarget, menu = document.getElementById("plugins-menu");
    const open = menu.hidden;
    menu.hidden = !open; btn.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open));
  });

  const acctBtn = document.getElementById("acct-btn");
  const acctMenu = document.getElementById("acct-menu");
  const setAcct = (open) => { acctMenu.hidden = !open; acctBtn.setAttribute("aria-expanded", String(open)); };
  acctBtn?.addEventListener("click", (e) => { e.stopPropagation(); setAcct(acctMenu.hidden); });
  document.addEventListener("click", (e) => { if (acctMenu && !acctMenu.hidden && !e.target.closest(".menu-wrap")) setAcct(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && acctMenu && !acctMenu.hidden) { setAcct(false); acctBtn.focus(); } });
  // 「插件」主區域是連向 /plugin 的連結（base.html）；右側箭頭僅展開／收合子選單
  document.getElementById("plugins-chevron")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const wrap = document.getElementById("plugins-toggle"), menu = document.getElementById("plugins-menu");
    const open = menu.hidden;
    menu.hidden = !open; wrap?.classList.toggle("open", open); e.currentTarget.setAttribute("aria-expanded", String(open));
  });
  // 「設定」展開／收合子選單（API 與網址、技術文件）
  document.getElementById("settings-toggle")?.addEventListener("click", () => {
    const btn = document.getElementById("settings-toggle"), menu = document.getElementById("settings-menu");
    const open = menu.hidden;
    menu.hidden = !open; btn.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open));
  });
  // 登出時清除舊版 hero 草稿殘留 key（"reach:hero-idea" 與先前命名空間方案的 "reach:hero-idea:*"）。
  // 草稿暫存機制已依 D17 移除（登入改為原地重送），此清除僅為清掉舊版分頁可能殘留的資料。
  const DRAFT_PREFIX = "reach:hero-idea:";
  const draftClearAll = () => {
    try {
      const doomed = [DRAFT_PREFIX.slice(0, -1)];
      for (let i = 0; i < sessionStorage.length; i++) {
        const k = sessionStorage.key(i);
        if (k && k.startsWith(DRAFT_PREFIX)) doomed.push(k);
      }
      doomed.forEach((k) => { try { sessionStorage.removeItem(k); } catch (e) {} });
    } catch (e) {}
  };
  document.getElementById("logout-btn")?.addEventListener("click", async () => {
    try { await fetch("/api/auth/logout", { method: "POST", headers: { "X-Requested-With": "fetch" } }); } catch (e) {}
    draftClearAll();
    location.reload();  // 登出後留在此頁（匿名可瀏覽）
  });

  // 插件下載機制在 server 端：選單與按鈕連向 /download/blender（依 User-Agent 302 到對應平台 zip），
  // 無法判別的系統落到 /plugins 選擇頁。

  // 登入／註冊彈窗：表單直接內嵌，不再使用獨立 /login 頁
  let authMask = null;
  let activeOpts = null;  // 當前彈窗的 opts（onSuccess/onClose；外掛登入牆的取消通知用）
  let currentMaskToken = null;  // 彈窗實例 token：關閉/取代即失效，在途回應據此丟棄（D21）
  let loginChain = Promise.resolve();  // 跨彈窗登入序列化：前一個登入完整結束前，後到的登入不得送出（r6 finding / D22）
  const authPost = async (path, data) => {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" }, body: JSON.stringify(data) });
    const body = await r.json().catch(() => ({}));
    return { ok: r.ok, body };
  };
  const showAuth = (reg = false, opts = null) => {
    if (authMask) { const old = authMask; authMask = null; if (typeof old._teardown === "function") old._teardown();
      if (typeof activeOpts?.onClose === "function") activeOpts.onClose(); }  // 舊彈窗被取代：token 失效，並通知等待者（外掛登入牆）
    // onSuccess（hero 401 流程的登入後原地重送）與 token 綁定「這個」彈窗實例：
    // 關閉/取代後在途的登入回應不得觸發建立／reload，也不得誤用另一個彈窗的 callback
    // （Codex S1.1 r5 finding 3 / D21）。
    // onClose（feat/plugin-login-wall）：使用者取消（關窗／被新彈窗取代）時通知等待者，
    // 讓 api() 的等待 Promise reject、呼叫端按鈕恢復——登入成功的 close(true) 不觸發。
    activeOpts = opts || null;
    currentMaskToken = {};
    const token = currentMaskToken;
    const onSuccess = typeof opts?.onSuccess === "function" ? opts.onSuccess : null;
    const mask = document.createElement("div");
    authMask = mask;
    mask.className = "auth-mask";
    authMask.innerHTML =
      '<div class="auth-pop card" role="dialog" aria-modal="true" aria-label="auth" tabindex="-1">' +
      '<h3>' + t("auth.title") + '</h3>' +
      '<p class="muted">' + t("auth.reqBody") + '</p>' +
      '<form class="auth-form" id="auth-login">' +
      '<label>' + t("auth.email") + '<input name="email" type="email" autocomplete="email" required></label>' +
      '<label>' + t("auth.password") + '<input name="password" type="password" autocomplete="current-password" required></label>' +
      '<div class="auth-err" hidden></div>' +
      '<button class="auth-cta" type="submit">' + t("acct.login") + '</button>' +
      '</form>' +
      '<form class="auth-form" id="auth-reg" hidden>' +
      '<label>' + t("auth.displayName") + '<input name="display_name" autocomplete="nickname" required></label>' +
      '<label>' + t("auth.email") + '<input name="email" type="email" autocomplete="email" required></label>' +
      '<label>' + t("auth.password") + '<input name="password" type="password" autocomplete="new-password" minlength="12" required></label>' +
      '<div class="auth-err" hidden></div>' +
      '<button class="auth-cta" type="submit">' + t("auth.regSubmit") + '</button>' +
      '</form>' +
      '<div class="auth-or"><span>' + t("auth.or") + '</span></div>' +
      '<button type="button" class="auth-google" data-google>' +
      '<svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true"><path fill="#FFC107" d="M43.6 20.1H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.9 1.2 8 3l5.7-5.7C34.3 6.1 29.4 4 24 4 13 4 4 13 4 24s9 20 20 20 20-9 20-20c0-1.3-.1-2.7-.4-3.9z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.9 1.2 8 3l5.7-5.7C34.3 6.1 29.4 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.1H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C41.4 34.9 44 30 44 24c0-1.3-.1-2.7-.4-3.9z"/></svg>' +
      '<span>' + t("auth.google") + '</span>' +
      '</button>' +
      '<div class="auth-swap">' +
      '<button type="button" data-swap="reg">' + t("acct.register") + '</button>' +
      '<button type="button" data-swap="login" hidden>' + t("auth.toLogin") + '</button>' +
      '</div>' +
      '<button type="button" class="auth-later" id="auth-later">' + t("auth.later") + '</button>' +
      '</div>';
    document.body.appendChild(mask);
    // —— Modal 開啟期間鎖定背景（修正誤觸關窗）：遮罩點擊與 ESC 皆不關窗（僅「稍後再說」可主動關閉）、
    //    Tab 焦點困在彈窗內、彈窗外按鍵全鎖、捲動以 body position:fixed 鎖定（含 iOS 觸控捲動鏈）。
    const prevFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const savedBody = { position: document.body.style.position, top: document.body.style.top,
      left: document.body.style.left, right: document.body.style.right, width: document.body.style.width };
    const savedScrollY = window.scrollY;
    document.body.style.position = "fixed";
    document.body.style.left = "0"; document.body.style.right = "0";
    document.body.style.top = `-${savedScrollY}px`; document.body.style.width = "100%";
    const onDocKey = (e) => {
      if (!mask.isConnected) return;
      if (e.key === "Tab") {  // 焦點陷阱：Tab／Shift+Tab 只在彈窗內循環
        const focusables = [...mask.querySelectorAll("button, input, [href], select, textarea")]
          .filter((el) => !el.disabled && !el.closest("[hidden]"));
        if (!focusables.length) { e.preventDefault(); return; }
        const active = document.activeElement;
        if (!mask.contains(active)) { e.preventDefault(); (e.shiftKey ? focusables[focusables.length - 1] : focusables[0]).focus(); return; }
        const first = focusables[0], last = focusables[focusables.length - 1];
        if (e.shiftKey && active === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
        return;
      }
      const inPop = e.target instanceof Node && mask.contains(e.target);
      if (e.key === "Escape" || !inPop) { e.preventDefault(); e.stopPropagation(); }  // ESC 一律吞掉；彈窗外按鍵不影響背景
    };
    document.addEventListener("keydown", onDocKey, true);
    const teardown = () => {
      document.removeEventListener("keydown", onDocKey, true);
      mask.querySelectorAll('input[type="password"]').forEach((i) => { i.value = ""; });  // 清敏感欄位；憑證不落任何 storage
      mask.remove();
      document.body.style.position = savedBody.position; document.body.style.top = savedBody.top;
      document.body.style.left = savedBody.left; document.body.style.right = savedBody.right; document.body.style.width = savedBody.width;
      window.scrollTo({ top: savedScrollY, behavior: "instant" });
      if (prevFocus && prevFocus.isConnected) prevFocus.focus();
      if (authMask === mask) authMask = null;
    };
    mask._teardown = teardown;
    const close = (fromSuccess = false) => { currentMaskToken = null; teardown();
      if (!fromSuccess && typeof activeOpts?.onClose === "function") activeOpts.onClose();  // 外掛登入牆：取消時通知等待者
      if (authMask === null) activeOpts = null; };
    const mode = (m) => {
      mask.querySelector("#auth-login").hidden = m === "reg";
      mask.querySelector("#auth-reg").hidden = m !== "reg";
      mask.querySelector("[data-swap=reg]").hidden = m === "reg";
      mask.querySelector("[data-swap=login]").hidden = m !== "reg";
    };
    mode(reg ? "reg" : "login");
    // 初始焦點：桌機聚焦第一個輸入框；觸控裝置只聚焦容器（避免鍵盤立即彈出遮住彈窗）
    const firstInput = mask.querySelector(reg ? "#auth-reg input[name=display_name]" : "#auth-login input[name=email]");
    if (matchMedia("(hover: hover) and (pointer: fine)").matches && firstInput) firstInput.focus();
    else mask.querySelector(".auth-pop").focus();
    mask.addEventListener("click", (e) => {
      if (e.target.id === "auth-later") return close();  // 唯一主動關閉入口；點遮罩與 ESC 皆不關窗
      const swap = e.target.closest("[data-swap]");
      if (swap) return mode(swap.dataset.swap);
      if (e.target.closest("[data-google]")) {
        // 網頁 Google 登入：跳轉 Google，回來後由 auth／auth_error 參數提示（見檔尾）
        const back = location.pathname + location.search.replace(/([?&])(auth|auth_error)=[^&]*/g, "$1").replace(/[?&]+$/, "");
        location.href = "/oauth/login/google/web?next=" + encodeURIComponent(back || "/");
      }
    });
    let busy = false;  // 提交鎖（Codex S1.1 r5 finding 2 / D21）：送出中不得重複提交
    const wire = (sel, fn) => mask.querySelector(sel).addEventListener("submit", async (e) => {
      e.preventDefault();
      if (busy) return;
      busy = true;
      const btn = e.target.querySelector("[type=submit]");
      if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); btn.dataset.label = btn.textContent; btn.textContent = t("auth.loading"); }
      const err = e.target.querySelector(".auth-err");
      err.hidden = true;
      try {
        const fd = new FormData(e.target);
        const res = await fn(fd);
        if (token !== currentMaskToken) return;  // 回應抵達時彈窗已關閉/被取代 → 丟棄，不觸發任何 callback
        if (!res.ok) { err.textContent = res.body.error || t("auth.failed"); err.hidden = false; }
      } finally {
        busy = false;
        if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); if (btn.dataset.label) btn.textContent = btn.dataset.label; delete btn.dataset.label; }
      }
    });
    wire("#auth-login", async (fd) => {
      // 跨彈窗登入序列化（Codex S1.1 r6 finding / D22）：前一個登入完整結束後才送出，
      // 避免舊回應的 Set-Cookie 在新登入之後落地、使 callback 以舊 session 重送。
      // 鎖在彈窗關閉／被取代時保留，由 finally 釋放；排到時彈窗已關閉（token 失效）→ 不送出。
      const prev = loginChain;
      let release;
      loginChain = new Promise((r) => { release = r; });
      try {
        await prev;
        if (token !== currentMaskToken) return { ok: false, body: {} };
        const res = await authPost("/api/auth/login", { email: fd.get("email"), password: fd.get("password") });
        if (res.ok && token === currentMaskToken) {
          close(true);  // 登入成功：不觸發 onClose（等待者由 onSuccess 重送鏈接手）
          const uid = res.body?.user?.id;
          if (uid != null) {
            // 原地重送（hero 401 流程）：session cookie 已設，POST 帶 X-Requested-With 通過 CSRF；
            // onSuccess 由 token/提交鎖保證每個彈窗生命週期最多執行 1 次。
            if (onSuccess) onSuccess(uid);
            else location.reload();  // 重新載入以套用 g.user 登入態
          } else location.reload();  // 回應缺少 user.id：保守 fallback
        }
        return res;
      } finally { release(); }
    });
    wire("#auth-reg", async (fd) => {
      const res = await authPost("/api/auth/register", { email: fd.get("email"), password: fd.get("password"), display_name: fd.get("display_name") });
      if (res.ok && token === currentMaskToken) {
        // 外掛登入牆：註冊成功＝帳號為 pending，須待管理員核准——行內提示、不關彈窗、不重送
        //（pending 帳號 login 會被 service 拒（403「帳號待管理員核准後才能登入」），不會觸發 onSuccess）
        const err = mask.querySelector("#auth-reg .auth-err");
        err.textContent = res.body.message || t("auth.pending");
        err.hidden = false;
      }
      return res;
    });
  };
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-auth]");
    if (!b) return;
    setAcct(false);
    showAuth(b.dataset.auth === "register");
  });

  // F1-a：路由決策表（smart-project-router.md §2；後端 _routing 已算好 workspace/
  // restore_sid/restore_conv）與兩區分類的純邏輯在 static/project_route.js（node:test 共用）。
  // 用 globalThis 而非 window：project_route.js 的 UMD 掛在 globalThis；vm 假環境兩者不同。
  const route = globalThis.REACH_PROJECT_ROUTE;
  window.REACH = { t, get lang() { return lang; }, onLang(fn) { listeners.push(fn); }, showAuth,
    user: (typeof window.REACH_USER === "number" ? window.REACH_USER : null),  // PUB-01：匿名判定
    projectHref: route.projectHref, projectZone: route.projectZone, sourceLabel: (p) => route.sourceLabel(p, t) };
  applyLang();
  // 由私人頁面 302 到 /login 時直接開啟登入彈窗（登入成功後 login_page 會導回 next）。
  if (location.pathname === "/login") showAuth();
  // Google OAuth 取消／失敗回跳（?auth_error=…）：恢復登入彈窗（提示由檔尾 toast 顯示；成功回跳不開彈窗）
  else if (new URLSearchParams(location.search).get("auth_error")) showAuth();
})();

// 成員管理：側欄「成員管理」待核准數量徽章（僅 admin 以上的頁面有 #members-badge；每 60 秒更新）
(() => {
  const badge = document.getElementById("members-badge");
  if (!badge) return;
  const toggle = document.getElementById("settings-toggle");
  async function refresh() {
    try {
      const r = await fetch("/api/admin/users", { headers: { "X-Requested-With": "fetch" } });
      if (!r.ok) return;
      const n = ((await r.json()).users || []).filter((u) => u.status === "pending").length;
      badge.hidden = !n; badge.textContent = n ? `${n} 待核准` : "";
      if (toggle) {
        let dot = toggle.querySelector(".mem-dot");
        if (n && !dot) { dot = document.createElement("span"); dot.className = "mem-dot"; dot.title = `${n} 筆待核准`;
          dot.style.cssText = "width:7px;height:7px;border-radius:50%;background:#dc2626;display:inline-block;margin-left:6px"; toggle.insertBefore(dot, toggle.querySelector(".chev")); }
        if (!n && dot) dot.remove();
      }
    } catch { /* 離線／未登入：略過 */ }
  }
  window.REACH_refreshMembersBadge = refresh;
  refresh(); setInterval(refresh, 60000);
})();


// 網頁 Google 登入回來的結果提示（?auth=google_ok|pending、?auth_error=google_*），顯示後從網址移除
(() => {
  const q = new URLSearchParams(location.search);
  const ok = q.get("auth"), err = q.get("auth_error");
  if (!ok && !err) return;
  const MSG = {
    google_ok: "已用 Google 帳號登入",
    pending: "已收到申請，管理員核准後即可用 Google 帳號登入",
    google_unconfigured: "伺服器尚未設定 Google 登入（GOOGLE_CLIENT_ID／SECRET）",
    google_unreachable: "連不到 Google，請稍後再試",
    google_cancelled: "已取消 Google 登入",
    google_state: "登入逾時或驗證失敗，請重新操作",
    google_verify: "Google 身分驗證失敗（請確認網址與 Google Console 的重新導向 URI 一致）",
    google_email_unverified: "此 Google 帳號的 Email 尚未驗證",
    google_closed: "目前未開放註冊，請向管理員索取邀請連結",
    google_disabled: "此帳號已被停用，請聯絡管理員",
    google_bound_other: "這個 Email 的帳號已綁定另一個 Google 帳號",
    google_full: "待核准申請已達上限，請聯絡管理員",
    google_db: "伺服器錯誤，請稍後再試",
  };
  const text = MSG[err || ok] || (err ? "Google 登入失敗：" + err : "");
  const bad = !!err;
  const box = document.createElement("div");
  box.setAttribute("role", "status");
  box.textContent = text;
  box.style.cssText = `position:fixed;left:50%;top:16px;transform:translateX(-50%);z-index:10000;padding:10px 16px;border-radius:8px;
    font-size:13.5px;color:#fff;background:${bad ? "#991b1b" : ok === "pending" ? "#92400e" : "#166534"};box-shadow:0 6px 18px rgba(0,0,0,.25)`;
  document.body.appendChild(box);
  setTimeout(() => box.remove(), 6000);
  q.delete("auth"); q.delete("auth_error");
  const rest = q.toString();
  history.replaceState(history.state, "", location.pathname + (rest ? "?" + rest : "") + location.hash);
})();
