# CANVAS-COMPOSER-01 — As-Is 稽核＋P0 規劃（唯讀，零程式碼變更）

- 日期：2026-12-08
- BASE_COMMIT：`3096bc9`（main）
- WORKTREE：`/Users/sky/REACH-AI-Video-Studio-CCOMP`
- BRANCH：`feat/canvas-creative-composer`
- 規格文件：**未隨任務附上**（訊息僅引用 §2/§9/§12/§15；8 張參考截圖亦未收到）——本報告以裁示段落＋代碼實證枚舉，§2 項目清單待社長補規格後對帳
- 範圍：只做稽核＋P0 規劃；不改程式碼、不 commit 程式碼（§1 唯讀裁示優先於規格 §15）

## AS_IS（現況稽核，均附 檔案:行號）

### 1. 畫布輸入與生成鏈路

| 元件 | 位置 | 說明 |
|---|---|---|
| 節點面板 textarea | `static/canvas.js:488`（`#cvp-prompt`） | 唯一輸入框；rows=3、`input` 即寫回節點並 save（`:496`）；無 Undo/Redo、無 @ 引用、無素材列、無附件 |
| 面板工具列 | `static/canvas.js:489-495`（`.cvp-bar`） | 模型鈕（`#cvp-model`，Popover 選單 `:498-509`）、模式鈕（`#cvp-mode`，`:510`）、參數鈕（`#cvp-params`→`openParams` `:518-549`）、生成鈕（`#cvp-run`，`:497`） |
| 模式目錄 | `static/canvas.js:31-34`（`MODES`） | video：t2v/i2v/flf；image：t2i/i2i；text/audio/compose 無模式 |
| 參數預設 | `static/canvas.js:36`（`DEFAULT_PARAMS`） | video：ratio/duration/resolution(+audio)；image：ratio；audio：voice；compose：transition/tdur/clips |
| 模型清單來源 | `static/canvas.js:251-259`（`modelsFor`） | `state.cfg.providers`（`/api/config`，`app.py:559-563`；附 `ratios`/`ratio_sizes`）→ **Provider Registry 單一來源已成立** |
| 生成請求 | `static/canvas.js:554-585`（`runNode`） | `POST /api/projects/<pid>/canvas/run`（`:567`）→ 輪詢 `GET /api/jobs/<jid>`（`:587`） |
| 全域輸入框 | **無** | 畫布沒有全域 Composer；輸入綁定單一選取節點 |
| Popover 系統 | `static/canvas.js:228-246`（`openPop`/`closePop`） | 定位＋點外關閉＋data-v 事件派發；可重用為共用 Popover 底座 |

### 2. 後端生成路由（`app.py`，對照 M4 預授權 §1.2 呼叫點總表）

| 路由 | 位置 | M4 盤點 # | Provider 呼叫 |
|---|---|---|---|
| `GET/PUT /api/projects/<pid>/canvas` | `app.py:2260`/`:2296` | —（非生成） | 畫布讀寫（`_clean_canvas` `:2220`） |
| `POST .../canvas/run`（compose） | `app.py:2510`→`_compose_run` `:2104` | #13 | `_tts_cached`（`:2197`）＋ffmpeg |
| `POST .../canvas/run`（text） | `api_canvas_run` `app.py:2583` | #14 | `providers.chat`（max_tokens=1500，`app.py:2589` 附近） |
| `POST .../canvas/run`（image） | `app.py:2593-2600` | #15 | `image_size_allowed`（M4-1 預檢）→ `providers.image`＋`download` |
| `POST .../canvas/run`（audio） | `app.py:2610` | #16 | `providers.tts`（prompt 截 2000 字） |
| `POST .../canvas/run`（video） | `app.py:2634` | #17 | `providers.video_create`（duration clamp 1–30、MiniMax-H3 特例 `:2637`） |
| `POST .../canvas/<nid>/adopt` | `app.py:2708`（R1 已稽核） | — | 單節點採用 AssetVersion |
| `POST .../canvas/<nid>/audio-plan` | `app.py:808` | — | 配音計畫 |

- 現有檢查：工作區 `project:write`；image 走 `image_size_allowed`（`config.py:399`）。**生成呼叫目前不記稽核、無額度/預授權**（M4 盤點 §1.2「可繞過 UI 直接觸發＝是」）。

### 3. Model Registry capabilities 現況（§9 前提）

- 機制：`config.py:386-396`（`model_capability`：未宣告＝寬鬆不擋）；唯一實作鍵＝`image.sizes`
  （`image_size_allowed` `config.py:399+`）；providers.json 僅 2 個模型宣告 `sizes`（`config.py` 內建註冊表 `:82,:84`）。
- `image.max_refs`／`video.durations`／`video.i2v`／`tts.speakers`：**僅存在於註解設計**（`config.py:388-389`），無實作。

### 4. AI 導演 Composer（以 `fix/director-structured-response-rendering` `3edc753` R3 版為準）

| 元件 | 位置 | 說明 |
|---|---|---|
| Composer 標記 | `templates/director3.html:68-83` | `.dv3-composer`：`.dv3-composer-top`（模式選單，R3 移上方）→ textarea（`#dv3-input`）→ `.dv3-composer-bar`（turn-state＋送出，右下） |
| 送出流程 | `static/director3.js:265-281`（`sendMessage`） | `POST /api/director/projects/<dp>/conversations/<conv>/turns` → 202 `{turn_id}` → `pollTurn`（`:283-299`，1.2s 輪詢）→ `renderTurnExtras`（question/proposal 操作區 `:311-332`） |
| Turn API 參數 | `app.py:4431-4443` | `text`／`mode`（original/adapt/direct）／`provider`／`model`／`attachment`／`attachment_name`；權限 `director:write`（PAT scope 支援） |
| 模型覆寫 | `app.py:4452-4456` 慣例 | body `model="prov|mid"` → `valid_choice("script",…)` 驗證後覆寫 `resolve("script")` |
| 邊界（裁示 §2.5） | — | 導演送出→turn→proposal→使用者 apply；**不直接觸發生成**（生成在 Workbench/Canvas 端，走 #13–#17 呼叫點） |

## GAP_ANALYSIS

| 缺口 | 端 | 規格依據（裁示引用） |
|---|---|---|
| 全域輸入框（Composer 第一層：模式列） | 前端 | §四層骨架 |
| 素材列（拖引用既有素材/AssetVersion） | 前端（＋後端引用契約待定） | §2.5 共用骨架 |
| 輸入區：自動長高、Undo/Redo、@ 引用 | 前端 | §2.5 共用 |
| Popover 系統共用化（現 canvas.js 內建，director3.js 無） | 前端 | §2.5 共用 |
| 模型選擇器共用（兩端來源同為 Provider Registry，但實作兩套：`cvp-model` vs `dv3` 無選擇器） | 前端 | §2.5 共用 |
| capabilities：`max_refs`/`durations`/`i2v`/`speakers`/`negative_prompt` | **後端**（NEEDS_APPROVAL） | §9、§12 |
| 生成請求接 M4 預授權（二次確認、額度、費用預估） | **後端**（依賴 M4 merge） | §4 跨案依賴 |
| Agent Mode（經 Director turn API） | 前端＋既有後端 | §2.5 邊界 |

## 三問（裁示 §2 a/b/c）

### a. 節點面板 textarea 與「全域 Composer」共存或取代

| 方案 | 說明 | 優 | 缺 |
|---|---|---|---|
| **共存（建議）** | 全域 Composer 服務「從零描述→新建節點/多節點編排」；選取節點時面板保留現有 `#cvp-prompt` 供微調該節點。共用元件抽出後，兩處嵌入同一骨架（面板模式不顯示第一層模式列） | 漸進、不破壞既有操作習慣；面板微調與全域創作是不同任務；風險低 | 短期存在兩個輸入位置，需導引（選取節點時聚焦面板、未選取時聚焦全域） |
| 取代 | 面板不再有 textarea，輸入一律走全域 Composer（自動指向選取節點） | 單一輸入介面，徹底符合「不得兩套輸入介面」字面 | 面板失去就地微調；節點級 prompt 編輯變繞路；回歸風險大 |

裁示「不得做出兩套輸入介面」指**共用元件**（同一骨架、同一 Popover、同一模型選擇器），非單一輸入位置；共存且共用骨架即符合。**待社長確認。**

### b. capabilities 需擴充的欄位（支撐 §9；標示目前有/沒有）

| 參數鍵 | 現況 | 用途（§9 上下文） |
|---|---|---|
| `image.sizes` | **有**（唯一實作，`config.py:399`） | 比例→尺寸預檢 |
| `image.max_refs` | **沒有**（註解設計 `config.py:388`） | i2i 參考圖數量上限（Composer 素材列需知上限） |
| `image.negative_prompt` | **沒有** | 負向詞支援與否（§12 參數面） |
| `video.durations` | **沒有**（註解 `config.py:389`） | 時長選單按模型過濾（現為 clamp 1–30＋H3 特例，`app.py:2637`） |
| `video.i2v` | **沒有** | i2v/flf 支援與否（模式鈕停用態） |
| `video.resolutions` | **沒有** | 768P/1080P 選單過濾 |
| `tts.speakers` | **沒有** | 聲音清單按模型過濾（現寫死 4 個，`canvas.js:35`） |
| `chat.max_tokens` | **沒有** | text 節點上限現在寫死 1500（`app.py:2589` 附近） |

### c. 生成請求的 REST 路由（對照 M4 預授權盤點）

見 AS_IS §2 表——畫布生成全走單一 `POST /api/projects/<pid>/canvas/run`（M4 呼叫點 #13–#17），
Compose 另經 `_compose_run`→`_tts_cached`。**Composer P0 不新增後端路由；未來若 Composer 直接
送生成（跳過節點），會新增呼叫點，必須併入 M4 預授權總表（NEEDS_APPROVAL）。**

## P0_PLAN（最小變更；前端為主）

### 共用元件抽出（每檔變更）

| 檔案 | 變更 | 端 |
|---|---|---|
| `static/composer.js`（**新**） | 四層骨架＋素材列＋輸入區（自動長高/Undo/Redo/@ 引用）＋Popover 系統＋模型選擇器；以 config API 注入 registry | 前端 |
| `static/composer.css`（**新**） | 共用樣式（相容 Light/Dark 變數） | 前端 |
| `static/canvas.js` | 面板改嵌共用骨架（面板態：隱藏第一層模式列）；移除內建 `openPop`/`modelsFor` 重複實作改呼叫共用 | 前端 |
| `templates/canvas.html` | 載入 composer.js/css；加全域 Composer 容器 | 前端 |
| `static/director3.js`＋`templates/director3.html` | **僅規劃不動**——導演接入待 Director 分支 merge 後另輪（前置條件 §2.5） | 前端 |
| 後端 | **P0 零後端變更**（模型清單走既有 `/api/config`） | — |

### 畫布接入（P0）

1. `canvas.html` 底部（或節點面板上方）掛全域 Composer 容器。
2. 全域送出→依情境新建 text 節點（prompt=輸入）→ 可選自動接 image/video 下游（不加；由使用者連線，避免越權編排）。
3. 生成仍走 `canvas/run`（不改後端）。

### 導演接入（P0 第二部分；前置＝Director merge）

1. `dv3-composer` 改嵌共用骨架：共用＝素材列/輸入區/Popover/模型選擇器；差異＝第一層模式（原創/改編/直導）＋第四層工具列＋送出動作。
2. 送出維持 `sendMessage`（turn API `text/mode/attachment`；模型覆寫走既有 `model="prov|mid"` 慣例）。
3. 邊界：送出→turn→proposal→apply；**不得直接觸發圖片/影片生成**、不得另建 Agent 執行路徑（Agent Mode＝turn API 既有能力）。

**P0 結論：若僅做「畫布接入＋共用元件抽出」＝零後端變更；任何 capabilities 擴充／Composer 直送生成＝NEEDS_APPROVAL。**

## DEPENDENCIES（不得自建替代品）

| 依賴 | 來源 | 影響階段 |
|---|---|---|
| M4 預授權（二次確認/額度/費用預估） | `feat/m4-preauth`（`docs/architecture/M4_PREAUTH_SPEC.md` §1.2 呼叫點總表） | P3；無點數制度（裁示） |
| Skill Router（唯讀瀏覽 UI 依賴） | ARCH-SKL-001 DEFERRED、`router-p1` 未合併 | P2 Skill Selector（只規劃瀏覽，不接路由） |
| Envelope 協定／模型參數紀律 | `fix/director-envelope-protocol`（`21ba805`，A/B 待跑） | §12 模型專屬參數 |
| Director 分支 merge | `fix/director-structured-response-rendering` `3edc753` 凍結待驗收 | 導演接入前置 |

## P1–P3_ROADMAP

| 階段 | 內容 | 前置 |
|---|---|---|
| P0 | 共用元件抽出＋畫布全域 Composer＋（merge 後）導演接入 | 本報告裁示；Director merge（導演部分） |
| P1 | 素材列接 AssetVersion（唯讀引用）、@ 引用實體（shot/character/scene） | P0；Director entities API（既有 `app.py:4377`） |
| P2 | Skill Selector（唯讀瀏覽 Skill Library，`skill/` 257 個；不接 Router） | P0；router-p1 merge 後才接觸發 |
| P3 | 生成二次確認＋額度/費用預估（走 M4 預授權；Composer 生成呼叫點併入總表） | P0＋M4 merge；NEEDS_APPROVAL |

## RISKS

1. 規格 §2/§9/§12/§15 原文未附——本報告為裁示枚舉，項目可能缺漏；實作前需對帳。
2. canvas.js（826 行）抽出共用元件的回歸面大：`openPop` 被 compose 面板/型別選單共用（`:239` 面板定位特例），抽出需保留該特例。
3. 兩端 CSS 變數體系一致（皆走 Design System），但 director3.css 有 R2 flat 版面假設；共用骨架需雙模式測試（面板嵌入 vs 全域嵌入）。
4. `providers.json` 僅 2 模型宣告 capabilities；擴充鍵位若採「未宣告＝寬鬆」，Composer 選單無法過濾＝功能名存實亡；資料補宣告屬契約面（NEEDS_APPROVAL）。

## OPEN_QUESTIONS

1. 規格全文與 8 張參考截圖未收到——請社長補附或確認以裁示段為準。
2. 共存 vs 取代（三問 a）待裁示；本計畫依共存＋共用骨架擬定。
3. 全域 Composer 送出後「不建節點、只提示詞預覽」是否需要？（影響 P0 送出動作設計）

## SCOPE_CONFIRMATION

本輪**零程式碼變更**：僅新增本報告（`docs/audit/canvas_creative_composer_report.md`）；
無程式碼 commit、無 merge、無 push。等待社長裁示後才可實作 P0。

---

# §2.5 擴充稽核：全站四處輸入介面（社長裁示 2026-12-08 第二輪）

> 目標：四處統一為**一個**共用元件，不得新增第 5 套。本節為唯讀稽核＋規劃更新；SCOPE_CONFIRMATION 不變（零程式碼變更）。

## 四處輸入介面總表（DOM／送出／後端／模型來源）

| # | 介面 | DOM | 送出流程 | 後端路由 | 模型清單來源 |
|---|---|---|---|---|---|
| 1 | 畫布節點面板 | `static/canvas.js:488`（`#cvp-prompt`）＋`.cvp-bar :489-495` | `runNode` `:554`→`POST .../canvas/run` `:567`→`pollJob` `:578`（5s×180 輪詢） | `app.py:2510` `api_canvas_run`（#13–#17 呼叫點收斂） | `/api/config` providers（`app.py:559`）＝Provider Registry ✅ |
| 2 | AI 導演（R3 版） | `templates/director3.html:68-83`（`.dv3-composer`：模式上方→`#dv3-input`→右下送出） | `sendMessage` `static/director3.js:265-281`→202 `{turn_id}`→`pollTurn` `:283`（1.2s 輪詢）→`renderTurnExtras` `:311` | `app.py:4431` `api_director_turn_start`（`text/mode/provider/model/attachment/attachment_name`；`director:write`） | 無 UI 選擇器：`resolve("script")`＋body `model="prov\|mid"` 覆寫（`app.py:4452-4456`）；registry 同源 ✅ |
| 3 | Skill 工作台 | `#wb-text`（textarea）＋`wb-set` chips `static/workbench.js:191-197`（Skill／圖片模型／影片模型／模式 ⇄） | `⌘+Enter` `:263`→`send` `:265`→`POST .../workbench/<sid>/chat` `:275`（附 `st.chatModel` 覆寫；`rev` 樂觀鎖） | `app.py:4102` `api_wb_chat`（`project:write`；`resolve("script")`＋同款 model 覆寫 `:4121-4124`） | `/api/config`＝Provider Registry ✅ |
| 4 | Skill 庫首頁 | `templates/skills.html:129`（`#pin` 大輸入框）＋`tb-model :132`（模型 Popover `pop-model`）＋`tb-mode`（生成模式）＋`skp-send :138` | `send()` `:271-276`：**不直接送後端**——打包 `{skill, models, gen_mode, text}` 進 `sessionStorage['reach.workbench.new']` `:274`→`location.href='/workbench'` | 間接：workbench `createSession` `static/workbench.js:736-737`→`POST /api/projects/<pid>/workbench`（`app.py:3493`） | `allModels()` `:298`＝`CFG.providers`（Provider Registry ✅） |

**結論：四處模型清單皆源自 Provider Registry（`/api/config`）；無第二來源。** 差異在呈現（Popover 樣式三套：`cvp` 內建 `openPop`、skills `.skp-pop`、director 無）與送出動作。

## 既有「手動／自動」生成模式稽核（＝規格 §11 託管模式既有實作）

| 面向 | 事實（檔案:行號） |
|---|---|
| 前端狀態 | `skills.html:279`——`GMODE=store.get('reach.gen.mode','manual')`（localStorage，預設 manual）；模型選擇 `reach.gen.models`（per-kind） |
| 傳遞 | `send()` 把 `gen_mode` 包進 `sessionStorage['reach.workbench.new']`（`:274`）→ workbench 讀取後 `createSession({gen_mode})`（`workbench.js:992-999`） |
| 後端儲存 | `app.py:2961-2966`——session settings 持久化 `gen_mode`，**白名單驗證**（非 auto 即 manual，`:2966`） |
| 執行位置 | **後端 prompt 組裝**：`app.py:3174`（legacy chat 同款）——`auto`→system 加「生成模式：自動。不要反問使用者，直接產出完整可執行的結果」；`manual`→「可先列出假設並在結尾詢問」。**不是 agent 迴圈、不自主呼叫 Provider**；切換走 `PUT /workbench/<sid>`（`workbench.js:197-200`；允許鍵 `app.py:3540-3563`） |
| 契約對照 | `gen_mode ∈ {manual, auto}`；語意＝「提問紀律」（先問 vs 少問直接產出），非「託管執行」。**§11 若定義更強的託管（AI 連續執行工具/生成），現行實作僅覆蓋提問紀律面——差異需在計畫標註，不得另建模式**（裁示） |
| 導演側 | 同一慣例已存在：`_director_settings(body, d)`（`app.py:3480` 共用檢查）＋V3 turn 組裝讀同一 settings（`gen_mode` auto/manual 兩句） |

**沿用方式**：共用 Composer 的「生成模式」控制項直接綁此契約（localStorage 快取＋session 持久化＋後端 prompt 紀律），不改語意、不新增值。

## Markdown 渲染器統一方案（只提案，不實作）

| 現況 | 位置 | 能力 | 風險 |
|---|---|---|---|
| 手寫 `md()` | `static/workbench.js:107-121` | esc 優先→有限支援（**、inline code、h1-h6、清單、quote、``` 區塊）；無表格/連結 | 維護成本；行為與 Director 不一致（同內容兩種呈現） |
| marked＋DOMPurify | `static/director3.js:243-247`（vendor 本地，R1） | 完整 Markdown（GFM 表格/連結）；sanitized | marked 較寬鬆（連結 href 經 DOMPurify 過濾） |

**提案（統一）**：以 Director 的 `marked.parse＋DOMPurify.sanitize` 為唯一渲染路徑——抽 `static/md.js`（`renderAiBody` 進駐＋vendor 載入失敗退回 `esc()` 的既有防線），workbench `md()` 改呼叫、原實作移除。理由：①單一行為、單一消毒點；②vendor 已本地化＋sha256 記錄（R1 完成）；③workbench 的 esc-first 語意可由「DOMPurify 允許清單」等價覆蓋。**風險**：workbench 現有訊息的渲染快照/截圖若 pin 了 `md()` 的輸出（粗體 vs 標題的細節差異）會有像素差異——接入時依新基線規則**先回報再更新**。屬 P1（隨頁面接入一起，避免單獨為渲染器開輪）。

## P0_PLAN（按頁面分列＋接入順序＋回歸風險）

**共用元件（第 0 步，先行）**：`static/composer.js`＋`static/composer.css`（新）——四層骨架、素材列、輸入區（自動長高/Undo/Redo/@ 引用/⌘+Enter）、Popover 系統、模型選擇器；registry 由 `/api/config` 注入。各頁以 config 傳入「差異」：第一層模式清單、第四層工具列、送出 callback。

| 順序 | 頁面 | 接入內容 | 送出後走向（邊界不變） | 回歸風險 |
|---|---|---|---|---|
| 1 | **畫布** | 節點面板嵌共用骨架（面板態：隱藏第一層模式列）；新增全域 Composer（送出→新建 text 節點，生成仍走 `canvas/run`） | 既有 `canvas/run`（#13–#17） | 高——`openPop` 面板定位特例（`canvas.js:239`）被 compose/型別選單共用；`runAll`/`audio-plan` 鏈路需全回歸 |
| 2 | **Skill 庫首頁** | `#pin`＋`tb-model`＋`tb-mode`＋`skp-send` 改嵌共用（第四層＝Skill 選擇＋模型＋生成模式） | 既有 `sessionStorage→/workbench` 契約（`skills.html:274`，不改） | 中——三語 i18n（`tc/sc/en :169-171`）、⌘+Enter 路由提示、`PICK` 選取態 |
| 3 | **Skill 工作台** | `#wb-text`＋`wb-set` chips 改嵌共用（第四層＝Skill／模型 chips／模式 ⇄；`st.chatModel` 覆寫） | 既有 `workbench/<sid>/chat`（`rev` 樂觀鎖不變） | 中——`putSession` 409 衝突流程（`:96-103`）、chips 模型覆寫、`md()` 換渲染器的視覺差異（依新基線規則先回報） |
| 4 | **AI 導演** | `.dv3-composer` 改嵌共用（第一層＝原創/改編/直導；第四層＝turn-state＋送出；attachment 既有參數保留） | 既有 turn API→proposal→apply；**只產草稿、不直接生成** | 中——R2 flat 幾何斷言（`assertLayout`）、`dv3-composer` padding 假設（chat pane 刻意 0）、turn 輪詢 |

**導演接入前置：`fix/director-structured-response-rendering`（`3edc753`）merge 進 main 之後**（裁示）；此順序即為接入順序裁示建議，可由社長調整。

**NEEDS_APPROVAL 標記（承接前節）**：capabilities 擴充（§9 欄位）、Composer 直送生成（新增 M4 呼叫點）——本節 P0 四頁接入**皆不含**這兩項，維持零後端變更。

## 補充 OPEN_QUESTIONS

4. §11 託管模式的完整定義未附——現行 `gen_mode` 僅覆蓋「提問紀律」；若 §11 含 AI 連續執行，需另案擴充（不得另建模式的前提下，擴充 `gen_mode` 契約需 NEEDS_APPROVAL）。
5. 四處接入是否一次全做（P0 一輪）或按順序分輪驗收——影響回歸測試的批次規劃。

---

# 裁示記錄與計畫修訂（2026-12-08 第三輪）

## 裁示 → 修訂對照

| 裁示 | 修訂 |
|---|---|
| 1. 接入順序：共用元件 → ①Skill 庫首頁 → ②Skill 工作台 → ③AI 導演（等 3edc753 merge）→ ④畫布（最高風險放最後） | 前節 P0 順序表**以本順序為準**（畫布由 1 移 4） |
| 2. gen_mode 沿用契約、不另建模式；查證 auto 是否自動觸發生成 | 查證完成——**無任何自動觸發路徑**（證據見下）；skills.html `autD` 標示與行為不符 → **列 P0 修正項** |
| 3. Markdown 統一排 P1、隨頁面接入；基線變動先回報 | 前節提案定案為 P1；新基線規則已記 |
| 4. capabilities 擴充／直送生成 | 維持 NEEDS_APPROVAL，本輪不做 |
| 5. 規格全文與截圖稍後補附；**補附前不得開始 P0 實作** | P0 凍結待規格 |

## 查證：auto 模式是否自動觸發產圖/影片（結論：否）

`gen_mode=="auto"` 的**全部**消費點僅三處，皆為 system prompt 組裝（提問紀律），無 Provider 生成呼叫：

| 消費點 | 行為 |
|---|---|
| `app.py:3174-3175`（legacy director chat） | system 加「生成模式：自動。不要反問使用者，直接產出完整可執行的結果。」 |
| `app.py:4135-4136`（workbench chat） | system 加「使用者偏好：盡量少提問，資訊不足時用合理假設直接產出，並在說明中標註假設。」 |
| `app.py:2966` | 白名單驗證（非 auto 即 manual），非行為觸發 |

- 工作台 chat 區（app.py:4102 起）唯一的 Provider 呼叫＝`providers.chat`（`app.py:4142`）；該區的 `providers.image`（`app.py:3603`）屬 `api_wb_shot_image`（`POST .../shots/<int:index>/image`），僅由分鏡卡「產圖」按鈕觸發（`workbench.js:474`），與 gen_mode 無關。
- V3 turn 服務層（`reach_video/services/director.py`）**0 筆** gen_mode 引用——V3 turn 目前未消費 gen_mode（差異點記入 OPEN_QUESTION）。
- 對照 M4 預授權 §1.2：#13–#17（canvas/run 系）與工作台產圖呼叫點的觸發來源皆為**明確 REST/UI 動作**，無 gen_mode 條件分支。

## P0 修正項（新增）：skills.html `autD` 文案與行為不符

- 現況：`templates/skills.html:169`（tc）`autD:'AI 直接呼叫模型生成'`、`:170`（sc）`'AI 直接调用模型生成'`、`:171`（en）`'AI generates directly'`——暗示會自動呼叫模型，實際僅 prompt 紀律。
- 修正（三語同步）：tc「AI 不反問、直接產出劇本與分鏡」、sc「AI 不反问、直接产出剧本与分镜」、en「AI asks no questions and drafts the script and shots directly」。
- 一併檢視的相鄰文案（不動，僅記錄）：`workbench.js:197` chip「自動（少提問）」——正確，不需改；`static/director_legacy.js:230`「自動生成」——legacy 頁面，屆 Director merge 後隨 legacy 退役路線處理。

## 補充 OPEN_QUESTION

6. V3 turn（services/director.py）未消費 gen_mode——導演接入（P0 第 3 步）時，共用 Composer 的生成模式控制項在導演頁要「隱藏」還是「補上 V3 對 gen_mode 的消費」（後端契約不變、僅讀既有 settings）——待社長裁示。

---

# 規格到齊後對帳（2026-12-08 第三輪：規格全文＋補充 A–E＋5 截圖已入 `docs/specs/ccomp/`）

規格全文與補充 A–E 已讀；補充優先。與本報告原 P0_PLAN 的差異（無需再裁示項，依補充 E 直接執行）：

| # | 原 P0_PLAN | 定案（補充 E／D 為準） |
|---|---|---|
| 1 | P0 含素材列抽出與功能 | 素材列**版面**保留（第二層）、實際功能 P1；＋新增素材鈕 P0 停用＋說明 |
| 2 | 接入頁＝畫布＋導演 | **①Skill 庫首頁 → ②Skill 工作台 → ③導演（等 DIRRENDER merge）→ ④畫布**；每頁停等社長驗收 |
| 3 | 未列模式切換 | Prompt／Agent 對話 Tab 進 P0；每模式各自保留未送出內容（B）；Agent 選擇器 P0 隱藏（D5）；①② 的 Agent 送出走既有 handoff／chat 路徑，④ Agent 送出走 turn API |
| 4 | 未列二次確認 | gen_mode（手動／自動）控制項進 P0（D6 沿用既有契約；導演頁隱藏，D7）；資源預估只預留位置不顯示數字 |
| 5 | 第一層右側工具未列 | 智慧引用／範本／AI 幫寫／翻譯／展開＝A 版面一部分；P0 以停用鈕＋「P1 提供」提示呈現 |
| 6 | 模型/參數選單無細節 | C-01＝搜尋＋清單（名稱/供應商/能力/服務狀態/勾選），來源限 Provider Registry（D1）；C-04＝比例（4 圖示）/解析度（1K/2K/4K）/數量（1/2/4）/生成時新增節點開關；僅 `image.sizes` 有宣告 → 其餘停用＋原因（D2） |
| 7 | 全域送出→新建 text 節點 | 畫布輪再定；④要求各節點類型分別配置第一層 Tab 與第四層工具列（依 capabilities） |
| 8 | — | 風格/鏡頭預覽圖 P0 占位（D3）；鏡頭濾鏡須標類型（D4）——皆 P1，僅留存約束 |

P0 新增檔案：`static/composer.js`（共用元件）、`static/composer.css`；零後端變更。

---

# P0 實作輪 1：共用元件＋①Skill 庫首頁（待社長驗收）

## 變更範圍

| 檔案 | 內容 |
|---|---|
| `static/composer.js`（新） | `ReachComposer.mount(root, opts)`：四層版面（A）、Prompt/Agent 模式切換＋每模式獨立未送出狀態（B）、C-01 模型選擇器（搜尋＋kind 切換＋名稱/供應商/CLOUD·LOCAL/狀態/能力/勾選，來源限 Provider Registry）、C-04 生成參數（比例形狀圖示×6、解析度、數量、生成時新增節點開關）、gen_mode 二次確認控制項（D6）、Popover 底座（ESC／點外／防溢出／獨立捲動）；全 SVG 圖示 |
| `static/composer.css`（新） | 共用樣式，全 Design System 變數（Light/Dark 自動）；`.ccp-host{position:relative}` 為 Popover 定位容器 |
| `templates/skills.html` | `.skp-box` 內改掛 Composer；移除舊 `#pin`/`#send`/`tb-model`/`tb-mode`/`pop-model`/`pop-mode` 及其 JS（drawModel/drawMode/drawChips/allModels 共 ~110 行）；保留 Skill 選擇 Popover（掛第一層工具）與 `/` 快速觸發（改由 composer `onInput`）；送出契約不變（`sessionStorage['reach.workbench.new']`：skill/skill_name/models/gen_mode/text，**新增** composer_params/composer_mode）；19 行死樣式移除 |

## 約束 D 落實

- D1：模型清單僅 `cfg.providers`（`/api/config`）；零寫死
- D2：比例依 `capabilities.sizes` 過濾（image-01 → 16:9/9:16/4:3/1:1 可用、3:4/21:9 停用）；未宣告 sizes／解析度／數量 → 停用＋「NEEDS_APPROVAL 待擴充」原因文字
- D6：gen_mode 手動/自動沿用既有 localStorage＋送出 payload 契約；資源預估僅顯示「待 M4 預授權」佔位、無數字
- D5：Agent 模式送出走既有 handoff（`composer_mode:'agent'` 標記）；Agent 選擇器未渲染
- P1 項呈現：素材列（＋新增素材停用）、智慧引用/範本/AI 幫寫/翻譯/展開（停用＋tooltip「P1 提供」）、風格/鏡頭（停用＋tooltip「P1 提供」）

## 驗證（Playwright 實測 @35394，Chrome headless）

- 版面幾何：第一層工具無重疊；第四層齊位；送出鈕 36px 圓形（未輸入＝停用灰）
- 能力驅動：選 `image-01`（有 sizes）→ 比例 4 選項全可點；未選/無宣告模型 → 停用＋原因
- 模式切換：Prompt→Agent→Prompt，文字保留 ✓
- 長提示詞輸入：自動長高 ✓
- Mobile 390px：無水平溢出、第四層自動換行（收納至 More Menu 屬 §13，現以換行處理——P1 可再收）
- Light/Dark：兩主題對比正常
- Console Error / PageError：**0**

## 已知限制（P1 處理）

1. composer 標籤暫固定繁中（i18n 接線 P1）
2. `composer_params` 已隨 payload 傳遞，下游（workbench）尚未消費——P1 接線；本頁參數為「保留設定」語意
3. Undo/Redo、@ 引用、素材列實功能＝P1（補充 E）

預覽：http://127.0.0.1:35394/skills（帳號 preview@reach.test / Ccomp-Preview1!）

---

# P0 輪 1 修正（社長實機檢視不通過 → 9 項修正，疊在 0cddbd3 上）

| # | 問題 | 根因 | 修正 |
|---|---|---|---|
| 1 | 模型清單每項咖啡色實心底 | `app.css` 全域 `button{background:var(--accent)}`（Light 主題 accent=#c2603f）；composer reset 寫 `.ccp button`，Popover 是 `.ccp` 的兄弟層吃不到 | reset 改 `.ccp-host :where(button)`（涵蓋 Popover＋specificity 歸零）；項目預設透明、hover `--panel-2` 淡底、選中僅勾選記號 |
| 2 | kind Tab 選中咖啡字疊咖啡底 | 同上外洩 | 同上 reset；選中改「加粗＋accent 底線、無底色」 |
| 3 | L1 工具缺圖示、文字黏在一起 | tools 未帶 icon、gap 2px | composer 內建 TOOL_ICON（skill/quote/tpl/aiw/i18n/exp）；gap 12px；停用工具 title=「P1 提供」（實測 5 個停用工具皆有） |
| 4 | 模式 Tab 選中不明確 | 舊樣式為藥丸底 | 改「加粗＋2px accent 底線」（Light/Dark 實測 computed：fw 700＋border-bottom 2px） |
| 5 | 送出鈕不是實心圓 | reset（0,1,1）蓋過 `.ccp-send`（0,1,0）→ 背景透明；另 `CCP.refresh()`（config 載入）重繪後未重算停用態 | `:where()` 修 specificity；refresh/setModels/setLabels 一律補 `refreshSend()`；停用態＝實心圓 opacity .38（可見）、啟用＝實心 accent 圓 |
| 6 | 參數鈕停用仍顯示「2K」 | paramsLabel 寫死組合 | 只顯示實際生效參數：無模型→「參數」；選 image-01→「16:9」；解析度/數量能力未進 Registry → 不顯示；停用選項也不標選中記號 |
| 7 | 模型名稱顯示 | Registry 無 per-model 顯示名欄位（僅 id/kind/status/note/capabilities） | 支援 `model.label` 優先、fallback id；模型鈕與清單列 title tooltip＝「供應商 · 原始 id」；名稱/供應商過長省略號 |
| 8 | Composer 標籤寫死繁中 | P0 未接 i18n | `setLabels()` API＋skills 頁 `CCP_I18N` 三語字典；onLang 注入；實測 UI 語系選單切 EN/SC：Tab/工具/placeholder/模型 popover/參數 popover 全隨語系 |
| 9 | autD 三語未修 | drawMode 刪除後 man/manD/aut/autD/mode/mdl/none 鍵無使用 | 未用鍵全刪；文案改由 CCP_I18N.gmManual/gmAuto 承接，語義與 composer 一致（手動＝先列假設結尾詢問；自動＝不反問直接產出） |

## 驗證（Playwright @35394＋影像自審）

- 影像自審（vision 逐張檢查）：Dark/Light 模型 popover（透明底＋勾選選中＋kind Tab 底線）、Dark/Light 參數 popover（單一選中、無誤導標記、停用原因可讀）、Dark/Light 整頁（Tab 加粗底線、工具圖示＋文字、36px 實心圓送出鈕）、genmode popover——全數通過
- 互動回歸：模式切換文字保留 ✓；送出→sessionStorage handoff（skill/models/gen_mode/text/composer_params/composer_mode）→ 落 /workbench ✓；停用鈕 tooltip ✓；模型列/模型鈕 tooltip ✓
- 送出鈕生命週期：初始 disabled（實心圓 0.38）→ 輸入後 enabled（1.0）→ handoff ✓（此為輪 1 未測到的回歸，已修）
- Console/PageError：0

---

# P0 輪 2：①驗收通過後 4 點小修（疊在 5b54069 上）

| # | 修正 | 實測 |
|---|---|---|
| 1 | Agent 模式模型鈕不再顯示從未挑選的 Registry 預設（D5：模型由 Agent 或使用者指定）——未挑選顯示「選擇模型」，挑選後與 Prompt 模式同一 `label||id` 路徑顯示 | agent 未挑選＝「選擇模型」、挑選後＝「MiniMax-Hailuo-02」✓。註：Registry 尚無 per-model 顯示名欄位，按鈕顯示所選模型 id；Registry 加 `label` 欄即自動生效 |
| 2 | 模型選單開啟時 Tab 自動切到目前所選模型所屬 kind | prompt 選影片模型後重開→停在「影片模型」✓ |
| 3 | gen_mode 控制項依補充 B 只在 Agent 模式顯示（`genMode.modes` 限定；D7 導演頁仍以缺省隱藏） | prompt 模式 0 顆、agent 模式有「手動」✓。**頁面例外（已記錄）**：「Skill」工具在 Skill 庫首頁兩種模式都保留（此頁兩模式都以 Skill 為入口）；其他頁面照補充 B |
| 4 | Dark 截圖補齊：模型選單／Skill 選單／參數選單（已存檔並影像自審） | d1-dark-model/skill/params.png；agent 模式未選模型時參數全停用＋原因、無誤導選中 ✓ |

實作調整：`modelKind` 改為 per-mode 狀態（`modeState[mode].modelKind`），模型選擇器與 L4 顯示跟隨各模式；`switchMode` 補 `drawTools()`。

---

# P0 輪 3：② Skill 工作台（疊在 c9acfa0 上）

## 變更範圍

| 檔案 | 內容 |
|---|---|
| `templates/workbench.html` | `.wb-input`（textarea＋送出列）改為 `#wb-ccomp` 掛載點；`#wb-sets` 隱藏（資訊改入 composer L2）；對話模型 chip（menu-wrap）放 `#wb-model-chip-holder`（腳本載入時綁定事件，boot 時整節點搬入 composer L2 右槽）；載入 composer.css/js |
| `static/workbench.js` | `mountComposer()`：兩 Tab（提示詞／Agent 對話，皆送既有 chat API）＋模型選擇器（image/video，編輯 session 生成模型）＋genMode（兩模式顯示——此頁兩模式都是對話，onChange→`putSession({gen_mode})`）＋onModelChange→`putSession({models})`；`syncSessionToComposer()` 於 openSession/putSession 後同步；`send()` 改讀 composer 文字、busy 鎖 `setSendDisabled`、失敗回填、成功清空；三語 labels＋onLang 重注入 |
| `static/composer.js` | 新 API：`setL2Right(html|node)`（② 對話模型 chip）、`setGenMode(v)`（session 同步）、`setSendDisabled(b)`（busy，與 refreshSend 的 sendOk 並存）；`opts.l2.manage=false` 隱藏素材管理 |
| `static/composer.css` | `.wb-input-ccp` 去容器框（卡片樣式由 .ccp 提供） |

## 契約

- 送出：`POST /api/projects/<pid>/workbench/<sid>/chat`（既有端點，body `text/rev`；`model`（對話模型）沿用頁面既有 chip）
- gen_mode：`PUT .../workbench/<sid>` `{gen_mode, rev}`（session settings 契約，APPROVED→DRAFT 語義照舊）
- models：`PUT .../workbench/<sid>` `{models, rev}`（wire 格式 `kind:"provider|model"`）
- L2 chips：Skill／圖片／影片 session 資訊（沿用 `wb-set` 樣式）

## 驗證（Playwright＋影像自審 @35394）

- ①→② 流程：skills 送出 → `/workbench` → 確認對話框（建立新專案）→ session 建立 → composer 顯示 session 模型 ✓
- 模型挑選 → PUT models（`rev` 正確遞增）→ chips 即時更新 ✓；genmode 切換 → PUT gen_mode → L1 顯示「自動」✓
- ⌘+Enter 送出 → chat POST（text/rev）→ composer 清空 ✓；busy 鎖送出鈕 ✓
- Dark/Light 整頁＋模型選單＋對話模型選單截圖自審通過（wb-dark-page/wb-light-page/wb-dark-model/wb-light-model/wb-dark-chatmodel.png）
- Console/PageError：0

## 備註

- 預覽 server 已帶 `APP_ENV=development`＋`REACH_MOCK_CHAT`（Mock 回覆；workbench 路徑不解析 envelope 文字，訊息顯示原始 JSON 字串——測試環境副作用，非產品行為）
- 對話模型 chip 為頁面既有控制項（文字模型＋跟隨全域路由），整節點搬入 L2 右槽，事件與向上彈出行為不變

---

# P0 輪 4：①小修複查（社長截圖 04:07；疊在 a47986d 上）

| # | 裁示 | 處置 |
|---|---|---|
| 1 | 模型按鈕顯示名稱：確認 Registry 是否有顯示名欄位 | **已確認：Registry 缺 display name**——`PROVIDERS[*].models[*]` 僅 `id/kind/status/note/capabilities`（`reach_video/config.py`），無顯示名欄位。處置：按鈕維持顯示 id；前端不寫死名稱（程式已優先讀 `model.label`，Registry 未來加欄位即自動生效）。**列為資料缺口：Registry 缺 per-model display name 欄位**（擴充屬後端變更，NEEDS_APPROVAL） |
| 2 | 選單開啟時自動捲動到目前選中的模型並顯示 ✓ | 修正：`drawModelPop` 開啟／切 kind 後 `scrollToSelected()`——選中列捲動至清單中央（`.ccp-list{position:relative}` 使 offsetTop 以清單為基準）。實測：選第 9 列模型重開→scrollTop 0→344、✓ 在可見範圍 ✓ |
| 3 | gen_mode 只在 Agent 模式 | 前輪已修（社長確認 OK） |
| 4 | Dark 模式截圖（模型／Skill／參數選單各一張） | 補齊：fix-dark-model/skill/params.png（已影像自審，隨回報附上） |

Skill 選單截圖的「底部裁切」為既有捲動式清單（max-height+scroll）被截圖 clip 裁到，非跑版。

---

# P0 輪 5：SUPPLEMENT_F 視覺語言套用（F1）＋F5 預留（疊在 4e5af3a 上）

- 新增規格檔：`docs/specs/ccomp/SUPPLEMENT_F_canvas.md`（F5 已精簡版）＋參考圖 06–10（第三方截圖，僅借視覺語言與排列）
- **F1 套用範圍：從 ② 起的 Composer**（共用元件，① 連帶更新——F1 規格即「全站 Composer 與畫布工具一致」）：
  - 線性 SVG 統一筆畫：`stroke-width` 2/2.2/2.4 → **1.7**（全元件一致）
  - 膠囊工具列：`.ccp-tool` 圓角 8px → **999px**＋1px 邊框（對照 ref 07 dock 語言；hover/選中邊框加深）；主要動作維持實心圓形（`[data-l4="submit"]`）
  - 淡色選中底：kind Tab、模型列（`.ccp-mrow.on`）、genmode 選項由底線/透明 → **`var(--tint-accent)` 底塊**（參數選項原本已是 tint-accent）
- **F5 預留（P0）**：模型列圖示優先讀 Registry `provider_icon`（provider 或 model 層），無資料 → 通用 kind 圖示。**Registry 該欄位屬後端資料變更，列 NEEDS_APPROVAL**；欄位未加前畫面無變化。官方 SVG 存 `static/brand/`＋`SOURCES.md` 待欄位定案後逐家處理
- **F3 遵守**：未新增點數制度、未新增行銷宣稱；資源預估維持「待 M4 預授權」
- F2 畫布元件（06–08）留待 ④
- 驗證：模型選單 Dark/Light（選中列淡色底＋✓＋Tab 淡色膠囊）、L4 工具列 Dark/Light 特寫（膠囊邊框清晰）皆影像自審通過；Console 0

---

# P0 輪 6：F5 model_vendor 施行（社長 2026-12-08 核准；疊在 c6e078d 上）

## 變更

| 檔案 | 內容 |
|---|---|
| `reach_video/config.py` | Registry 新增 `model_vendor`：**38 個模型逐一標記**（provider 層僅備用預設）；`public_config` provider 輸出加 `model_vendor`（models 本就整包直出）。不動 Provider 呼叫邏輯 |
| `static/composer.js` | 模型列圖示：`model.model_vendor`（provider 層備用）→ `VENDOR_ICON` 白名單（僅 static/brand/ 已收錄者）→ 無對應檔或無欄位＝通用 kind 圖示。前端不依名稱猜 |
| `static/composer.css` | `.ccp-mbrand`：高 16px、寬自適應（max 44px）——寬字標（MiniMax/DeepSeek SVG）不再被壓成小色塊 |
| `static/brand/` | 新目錄：bytedance.png、minimax.svg、deepseek.svg、tongyi.png、lightricks.png、liblib.png＋SOURCES.md（來源網址＋下載日期） |
| `docs/specs/ccomp/SUPPLEMENT_F_canvas.md` | F5 更新為社長最新版（logo 跟模型走；模型層逐一標記） |

## 模型 → vendor 對照（供社長核對）

| Provider（服務商） | 模型 | model_vendor（開發商） | logo |
|---|---|---|---|
| 阿里雲 MaaS | qwen3.7-plus／qwen3.6-flash／qwen3.8-max／wan2.7-image／wan3.0-video／qwen-audio-3.0-tts-plus／qwen-image-3.0-pro | tongyi | 官方 favicon PNG（官網無 SVG） |
| 阿里雲 MaaS | glm-5.2 | zhipu | 未取得→通用圖示 |
| MiniMax（中國站） | MiniMax-M2.5／image-01／image-01-live／speech-2.5-hd-preview／MiniMax-H3／MiniMax-H3-Highspeed／MiniMax-Hailuo-02／music-1.5 | minimax | 官方 SVG ✓ |
| 地端 Wan2.2 | wan2.2-ti2v-5b | tongyi | 同上 |
| 地端 LTXV | ltxv-2b-0.9.x | lightricks | 官方 favicon PNG |
| 地端 BlueMagpie | bluemagpie-48k | openformosa | 未取得→通用圖示 |
| LibTV | seedream-5.0-pro | bytedance | 官方 favicon PNG |
| LibTV | star-video2.5 | liblib | 官方 favicon PNG（icon 轉存） |
| 火山方舟 Agent Plan | doubao-seedream-5.5／-5-0-pro／-5.0-flash、doubao-seedance-2.5／-2.5-flash／-2.0、doubao-seed-2.1-pro | bytedance | 官方 favicon PNG |
| 火山方舟 Ark | doubao-seedream-5-5-261028／-5-0-flash-260915／-5-0-pro-260628／-4-5-251128、doubao-seedance-2-5-flash-261115／-2-5-260628／-2-0-mini-260615、doubao-seed-2-1-pro-260915 | bytedance | 官方 favicon PNG |
| 火山方舟 Ark | deepseek-v4-pro-ga-260813 | deepseek | 官方 SVG ✓ |
| 火山方舟 Ark | glm-5-3-flash-260828 | zhipu | 未取得→通用圖示 |

範例符合裁示：火山方舟上的 deepseek-v4 → DeepSeek logo；doubao-seedream → 豆包（字節）logo；wan（雲端＋地端）→ 通義萬相 logo。

## 驗證

- /api/config：38 模型全數帶 `model_vendor`（0 缺漏，腳本核對）
- 模型選單 Dark/Light×圖片/影片 Tab 截圖自審：各列廠商 logo 正確、寬字標高 16 清楚、選中列淡底＋✓、無跑版；Console 0

---

# P0 輪 7：logo 底框樣式（ref 11；疊在 00bf47b 上）

依社長 5 點裁示＋參考圖 11-ref-model-logo-tile.png（已複製到 docs/specs/ccomp/）：

1. **底框**：40px 圓角方塊（radius 10px、`--panel-2` 底＋`--line` 1px 邊框）；logo 本體 24px 置中；與兩行文字垂直置中（DOM 實測 tile 40×40）
2. **單色版**：minimax／deepseek／bytedance 採官方 logo path inline SVG（`fill="currentColor"` 跟隨主題，simple-icons 收錄之官方圖形，未自行重繪改色）；tongyi／lightricks／liblib 官方未提供單色版 → 彩色官方 favicon 原圖（符合 fallback）；zhipu／openformosa 未取得 → 通用圖示
3. **方形符號版**：MiniMax 換聲波符號（棄用 wordmark）、DeepSeek 換鯨魚符號（棄用 wordmark）；其餘原即符號版
4. **L4 模型按鈕**：顯示目前所選模型的 vendor logo（18px 單色 inline／彩色 img），無 vendor 資料才用通用方塊圖示；setModels/挑選後 drawL4 均重繪
5. **字級**：模型名稱 13.5 → 15px（供應商行維持 12px）

## vendor 資產清單

| vendor | 檔案 | 單色/彩色 | 來源 |
|---|---|---|---|
| minimax | inline SVG（`VENDOR_SVG.minimax`，官方 path） | 單色 currentColor | simple-icons（官方圖形收錄）；官方 favicon 僅 32px ICO |
| deepseek | inline SVG（`VENDOR_SVG.deepseek`） | 單色 currentColor | 同上 |
| bytedance | inline SVG（`VENDOR_SVG.bytedance`） | 單色 currentColor | 同上 |
| tongyi | `static/brand/tongyi.png`（64×64） | 彩色 | tongyi.aliyun.com favicon（g.alicdn.com） |
| lightricks | `static/brand/lightricks.png`（32×32） | 彩色 | lightricks.com favicon |
| liblib | `static/brand/liblib.png`（48×48） | 彩色 | liblib.art favicon |
| zhipu／openformosa | — | — | 未取得→通用圖示 |

驗證：Dark/Light×圖片/影片 Tab＋L4 按鈕特寫共 6 張截圖自審（單色跟隨主題、彩色清楚、tile 40×40、名稱字級加大、無跑版）；搜尋過濾回歸（wan→1 列）；Console 0

---

# P0 輪 8：logo 統一（社長 5 點；疊在 dd0d024 上）

1. **viewBox 裁邊**：三個 inline SVG（minimax/deepseek/bytedance）以瀏覽器 `getBBox()` 實測圖形邊界重設 viewBox（minimax y 1.92–22.08、deepseek y 3.17–20.83、bytedance y 1.47–22.53）；路徑與形狀未動
2. **固定尺寸**：tile 40×40、radius 10（不變）；logo 統一 22×22 contain 置中，不得超出
3. **視覺校正**：`static/brand/manifest.json`（vendors[vendor].scale，0.8–1.0）：minimax/deepseek/bytedance 0.85、liblib 0.9、lightricks 0.95、tongyi 1.0；composer 載入後顯示尺寸＝22×scale，載入完成重繪
4. **單色統一**：彩色 PNG（tongyi/lightricks/liblib）CSS 單色化跟隨主題——`filter: grayscale(1)`（Light）、`grayscale(1) invert(1)`（Dark）；原檔未動；L4 按鈕同規則
5. **底框**：每列都有（`.ccp-mtile`，`--panel-2` 底）；Dark 邊框升為 `--line-hover` 增加可見度

驗證：Dark/Light×圖片/影片 Tab 截圖＋與 ref 11 並排比對（f7-vs-ref.png）——底框風格、單色置中、整排視覺大小、文字層級一致；Console 0

---

# P0 輪 9：vendor 釐清（社長三點補充；疊在 eb1f93e 上）

1. **liblib 非開發商**：star-video2.5 的 `model_vendor` liblib → **bytedance**（依 LibTV catalog_note「Seedance 2.5 生片」判定；供社長確認）。`VENDOR_IMG.liblib`／manifest 條目／`static/brand/liblib.png` 已移除
2. **vendor==provider 全數重新確認**：38 模型中僅 minimax 供應商同時為開發商（MiniMax 中國站＝官方自營 API，合理保留）；其餘（aliyun→tongyi/zhipu、volcano(-plan)→bytedance/deepseek/zhipu、libtv→bytedance、地端→tongyi/lightricks/openformosa）皆為「服務商 ≠ 開發商」，無供應商充當開發商的殘留
3. **來源清單**：見 `static/brand/SOURCES.md`（已更新：位置 inline/檔案、格式 SVG/PNG、官方來源網址；「有官方 SVG 的不用 PNG」已遵守——minimax/deepseek/bytedance 用官方 SVG path，tongyi/lightricks 官網無 SVG 才收 PNG）

## 模型 id → model_vendor → 供應商 對照（38 模型全表）

| 供應商 | 模型 id | kind | model_vendor（開發商） |
|---|---|---|---|
| 阿里雲 MaaS | qwen3.7-plus | text | tongyi |
| 阿里雲 MaaS | glm-5.2 | text | zhipu |
| 阿里雲 MaaS | qwen3.6-flash | text | tongyi |
| 阿里雲 MaaS | qwen3.8-max | text | tongyi |
| 阿里雲 MaaS | wan2.7-image | image | tongyi |
| 阿里雲 MaaS | wan3.0-video | video | tongyi |
| 阿里雲 MaaS | qwen-audio-3.0-tts-plus | tts | tongyi |
| 阿里雲 MaaS | qwen-image-3.0-pro | image | tongyi |
| MiniMax（中國站） | MiniMax-M2.5 | text | minimax |
| MiniMax（中國站） | image-01 | image | minimax |
| MiniMax（中國站） | image-01-live | image | minimax |
| MiniMax（中國站） | speech-2.5-hd-preview | tts | minimax |
| MiniMax（中國站） | MiniMax-H3 | video | minimax |
| MiniMax（中國站） | MiniMax-H3-Highspeed | video | minimax |
| MiniMax（中國站） | MiniMax-Hailuo-02 | video | minimax |
| MiniMax（中國站） | music-1.5 | music | minimax |
| 地端 Wan2.2 | wan2.2-ti2v-5b | video | tongyi |
| 地端 LTXV 2B | ltxv-2b-0.9.x | video | lightricks |
| 地端 BlueMagpie | bluemagpie-48k | tts | openformosa |
| LibTV | seedream-5.0-pro | image | bytedance |
| LibTV | star-video2.5 | video | bytedance（依 catalog_note 判定，請確認） |
| 火山方舟 Agent Plan | doubao-seedream-5.5 | image | bytedance |
| 火山方舟 Agent Plan | doubao-seedream-5-0-pro | image | bytedance |
| 火山方舟 Agent Plan | doubao-seedream-5.0-flash | image | bytedance |
| 火山方舟 Agent Plan | doubao-seedance-2.5 | video | bytedance |
| 火山方舟 Agent Plan | doubao-seedance-2.5-flash | video | bytedance |
| 火山方舟 Agent Plan | doubao-seedance-2.0 | video | bytedance |
| 火山方舟 Agent Plan | doubao-seed-2.1-pro | text | bytedance |
| 火山方舟 Ark | doubao-seedream-5-5-261028 | image | bytedance |
| 火山方舟 Ark | doubao-seedream-5-0-flash-260915 | image | bytedance |
| 火山方舟 Ark | doubao-seedream-5-0-pro-260628 | image | bytedance |
| 火山方舟 Ark | doubao-seedream-4-5-251128 | image | bytedance |
| 火山方舟 Ark | doubao-seedance-2-5-flash-261115 | video | bytedance |
| 火山方舟 Ark | doubao-seedance-2-5-260628 | video | bytedance |
| 火山方舟 Ark | doubao-seedance-2-0-mini-260615 | video | bytedance |
| 火山方舟 Ark | doubao-seed-2-1-pro-260915 | text | bytedance |
| 火山方舟 Ark | deepseek-v4-pro-ga-260813 | text | deepseek |
| 火山方舟 Ark | glm-5-3-flash-260828 | text | zhipu |

---

# P0 輪 10：④ 畫布（社長核准後施行；疊在 e05f68e 上）

## 變更

| 檔案 | 內容 |
|---|---|
| `static/canvas.js` | `renderPanel()` 改嵌共用 composer（選節點才掛載、切換先 `destroy()`）：F4 四節點類型各自配置——**文字**：單 Tab「提示詞」、無參數鈕、L4＝文字模型；**圖片**：Tab 文生圖／參考圖生圖＋圖片模型＋比例（capabilities.sizes）；**影片**：Tab 文生影片／首幀生成影片／首尾幀生成影片（停用「即將支援」）＋影片模型＋畫布自身參數（時長/解析度/聲音，經 `onParams`）；**配音**：單 Tab「配音」＋TTS 模型＋聲音選單（`onParams`）。prompt→`onInput` 存 `n.prompt`；模式→`onModeChange` 存 `n.mode`；模型→`onModelChange` 存 `n.model`；送出→`runNode`（running 時 validate=false 鎖送出）。`zoomStep()`＋−/＋/％ 視圖控制接線 |
| `templates/canvas.html` | 載入 composer.css/js（canvas.js 之前）；F2-06 視圖控制膠囊（置中/−/％/＋，沿用既有縮放數學，錨點＝視窗中心；快捷鍵面板與小地圖留 P1） |
| `static/composer.js` | `destroy()`（移除 document 監聽，畫布反覆掛載不堆疊）；Tab `disabled` 支援；`opts.mode`（初始模式）、`opts.onModeChange`；`opts.params===false`（隱藏參數鈕）、`opts.onParams`（參數鈕交給頁面選單）、`opts.paramsLabel`（參數鈕文字） |
| `static/app.css` | `.cv-zoom-pill` 膠囊；`.ccp-tab:disabled` |

## 契約

- composer 只改前端呈現：`n.model/n.mode/n.prompt/n.params` 與 `PUT /api/projects/<pid>/canvas` 既有契約不變；執行走既有 `POST /canvas/run`

## 驗證（Playwright @35394＋影像自審）

- 四節點類型面板：Tab／模型鈕／參數鈕配置全部正確（video: flf 停用；text: 無參數鈕；audio: 聲音清單經畫布自身選單）✓
- 模型挑選 → PUT canvas（body 帶 `minimax\|image-01`）→ 重載後仍是 image-01 ✓
- 文字節點送出 → `POST /canvas/run` → 節點「完成」（REACH_MOCK_CHAT，零 Provider 成本）✓
- 縮放：120% →（＋＋−）→ 150%（×1.25²/1.25，數學正確）✓
- Dark/Light 整頁＋模型選單（40px 底框＋vendor logo）自審通過；Console 0
- 未驗證：圖片/影片/配音節點的真實 Provider 生成（測試隔離；Mock 僅覆蓋 chat）

---

# P0 輪 11：④ 畫布六點裁示落實（社長指示；疊在 b4a1a99 上）

1. **同一共用元件**：canvas 面板即 `ReachComposer`（與 Skill 庫首頁同一 mount）——四層版面、膠囊工具列、40px logo 底框模型選單、內建 P1 停用鈕（風格／鏡頭）全部一致；僅 cvp-top（上游資訊）為畫布頁層級資訊列
2. **錨定沿用現況**：選中節點 → 底部置中 `cv-panel`；未選中 → 既有提示列（`cv-dock`）不變
3. **四節點類型配置**（輪 10 已做，輪 11 截圖複核）：文字（單 Tab、無參數鈕）／圖片（文生圖／參考圖生圖＋比例 capabilities）／影片（三 Tab、首尾幀停用＋時長/解析度/聲音）／配音（單 Tab＋聲音選單）
4. **L2 素材列**：新增 `CCP.setAssets()`——自動帶入上游節點：影片→`<video>` 縮圖、圖片→`<img>` 縮圖、文字→文字圖示＋節點名（title 帶內容預覽）；「上游文字內容自動帶入」placeholder 保留
5. **不擋畫布操作**：面板在 `#cv` 層（`cv-world` transform 之外）；Popover 於 47%／155% 縮放皆完整未裁切（面板有 `translateX(-50%)` 但 pop 以視窗座標定位，縮放不影響）
6. **視圖控制 F1 膠囊**：`.cv-zoom-pill`（置中／−／％／＋）✓（輪 10 已做，複核通過）

## 驗證（Playwright＋影像自審，Console 0）

- 截圖 10 張：四節點 × Light/Dark＋模型 Popover @47%／@155%（`/tmp/ccomp-preview/cv-*.png`）——L2 上游晶片（文字＋圖片縮圖）、Tab 停用態、L4 各節點配置、Popover 完整性全部通過
- L2 晶片與 Popover 位置：50% 與 150% 兩端點皆無裁切、無阻擋畫布拖曳層級問題
