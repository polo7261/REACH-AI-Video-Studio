# REACH Skill 工作台 — 唯讀原始碼分析報告

- **日期**：2026-11-28
- **分析對象**：REACH AI Video Studio 的 Skill 工作台原始碼（`app.py`、`static/workbench.js`、`templates/workbench.html`、`static/app.css`）。
- **方法**：全程唯讀分析；未修改原始碼、未刪除資料、未呼叫付費 AI 生成 API、未發送會改變專案內容的請求。
- **liblib.tv**：`https://www.liblib.tv/canvas?spaceId=…&projectId=…` 僅作為**視覺參考**；該站為需登入的 SPA，本報告未對其做登入後的行為分析。
- **證據標記**：✅ 已驗證（附 `file:line`）／🧩 推測（基於程式碼邏輯的合理推論，未經 runtime 觀察）。

---

## 0. REA MCP 連線狀態（先行確認）

**結論：REA MCP 未連線，且為刻意設計；本任務不採用 REA。**

- ✅ REA MCP server **刻意未註冊**。依 `~/.claude/skills/rea-cli/SKILL.md`：REA 的工具 schema 多達 207 個（約 856K tokens），註冊會吃光 context，故設計上只透過 CLI 呼叫。
- ✅ `rea` **不在 PATH**（`command -v rea` 無結果）；CLI 呼叫方式為 `npx -y rea-agents@6.7.0 <cmd> --format md --token-limit 3000`。
- ✅ REA（Reverse Engineering Anything）是**逆向工程工具**，引擎需 Ghidra/Hopper（本機未安裝），且不適合對「需登入的 SPA」做行為分析。
- ✅ 因此本報告改用**原始碼唯讀分析**（直接讀 REACH 工作台的 source），而非 REA 動態分析。這也符合社長後續選定的方向「REACH 工作台原始碼」。

---

## 1. Skill 工作台如何切換「AI 對話」與「劇本」

工作台有**兩套正交的切換機制**，容易混淆，分述如下。

### 1a. 版面模式（`st.mode`：dual／ai／doc）— 決定「左右欄」顯示範圍

| 模式 | 行為 | 入口 |
|---|---|---|
| `dual` | 左對話 + 右作品編輯器並排（可拖分欄線） | 預設；`templates/workbench.html:22`（`data-mode="dual"`） |
| `ai` | 只顯示左側 AI 對話 | `templates/workbench.html:23`（`data-mode="ai"`） |
| `doc` | 只顯示右側劇本／分鏡 | `templates/workbench.html:24`（`data-mode="doc"`） |

- ✅ 切換函式：`setMode(mode)` 於 `static/workbench.js:510`；實際套用樣式於 `applyLayout()`（`static/workbench.js:490-509`），以 `main.classList.toggle("mode-dual/ai/doc")` + 直接改 `gridTemplateColumns` 達成。
- ✅ 按鈕綁定：`static/workbench.js:518`（`#wb-bar [data-mode]`）。行動版另有 `#wb-mobile-nav [data-mview]`（`static/workbench.js:471`），把 `對話`/`作品` 對應到 `ai`/`doc`。
- ✅ 收合／展開對話區：`#wb-chat-toggle` → `setMode("doc")`（`static/workbench.js:541`）；`#wb-uncollapse` → `setMode("dual")`（`static/workbench.js:542`）。
- ✅ 模式狀態持久化：`store.set("reach.wb.mode", …)`（`static/workbench.js:510`），啟動時還原（`static/workbench.js:619-620`）。

### 1b. 文件 tab（`st.tab`：script／shots）— 決定「右欄」顯示劇本或分鏡表

- ✅ 切換函式：`setTab(t)` 於 `static/workbench.js:205`；tab 按鈕定義於 `templates/workbench.html:79-82`（`data-tab="script"` / `data-tab="shots"`）。
- ✅ `setTab(t)` 會**同時把 `st.edit = false`**（`static/workbench.js:205`），即切 tab 會退出編輯模式。
- ✅ 顯示邏輯集中在 `renderDoc()`（`static/workbench.js:252-314`）：`st.tab === "script"` 走劇本分支（`:259`），否則走分鏡表（`:267`）。

### 1c. AI 對話與劇本的「自動」連動（關鍵）

AI 回覆會**自動**把使用者切到對應 tab：

- ✅ 前端：`send()` 於 `static/workbench.js:194-195`，依後端回傳的 `last.updated`（字串陣列）判斷：
  - 若含 `shots` 且不含 `script` → `setTab("shots")`
  - 其他有 `updated` 的情況 → 依目前 tab 與內容切到 `script` 或 `shots`
- ✅ 後端：`api_wb_chat` 解析 AI 回覆後，把 `updated` 陣列（`"script"`／`"shots"`）寫入 assistant message（`app.py:2179-2186`、`app.py:2207-2208`）。
- ✅ 開啟工作階段時自動選 tab：`openSession()` 依「有劇本 → script、否則有分鏡 → shots」決定（`static/workbench.js:444`）。

> 🧩 推測：AI 產生分鏡後自動跳轉到「分鏡表」，可能把正在閱讀劇本的使用者「拉走」；屬體驗風險（見第 6 點）。

---

## 2. Project、Session、Skill、Work 的資料關係

✅ 資料模型（資訊架構）以 `static/workbench.js:1-2` 註解與 `app.py` 實作相互印證：

```
Project（專案）  ──1:N──►  Session（Skill 工作階段）
                              ├─ title   = Work（作品名稱）
                              ├─ skill   = Skill（技能 slug）
                              ├─ messages（AI 對話）
                              ├─ script（劇本）
                              ├─ shots（分鏡表，Session 私有）
                              └─ models / gen_mode
```

### 2a. Project（專案）與 Session（工作階段）

- ✅ Project 即 `plan`（dict），以檔案持久化（`load_project(pid)` / `save_project(plan)`）。
- ✅ Session 儲存於 `plan["workbench"]["sessions"]`；helper `_wb(plan)` 於 `app.py:1827-1828`（`plan.setdefault("workbench", {"sessions": {}})`）。
- ✅ Session id 為 8 位 hex（`uuid.uuid4().hex[:8]`，`app.py:1910`），格式由 `_WB_ID = re.compile(r"[a-f0-9]{8}")` 驗證（`app.py:1824`）。
- ✅ Session 初始欄位：`title / messages / script / shots / rev / created`（`app.py:1911-1912`）；`skill / models / gen_mode` 由共用的 `_director_settings()` 寫入（`app.py:1913-1914`）。

### 2b. Skill（技能）

- ✅ `SKILLS = ROOT / "skill"`（`app.py:38`）— Skill 是 `skill/` 目錄下的技能資料夾。
- ✅ Session 存的是 **skill slug**（`ss["skill"]`），顯示名 `skill_name` 由 `_skill_dirs()` 的 meta 取出（`app.py:1915-1916`）。
- ✅ `skill` 值經 `_director_settings()` 驗證，只接受 `_skill_dirs()` 裡存在的 slug（`app.py:1683-1693` 一帶；本報告未深入該函式，僅確認其做 skill/models/gen_mode 檢查）。
- ✅ AI 對話的 system prompt 會拼入 `_skill_prompt(ss["skill"])`（`app.py:2155-2156`）。

### 2c. Work（作品名稱）＝ `session.title`

- ✅ 作品名稱即 `ss.title`：標頭顯示於 `templates/workbench.html:69`（`#wb-work-name`），重新命名於 `renameTo()`（`static/workbench.js:339-347`）。
- ✅ 名稱**只改 session，不改專案**：UI 明示「採用只會改工作階段的作品名稱，不會變更專案名稱」（`static/workbench.js:244`）。

### 2d. Session 分鏡（`ss["shots"]`）≠ 專案分鏡（`plan["shots"]`）

- ✅ 兩者**分離**：Session 的 `shots` 是工作台私有、欄位較簡（`title/desc/camera/prompt/negative/motion/seconds/image/status`，由 `_wb_clean_shots()` 清洗，`app.py:1877-1889`）。
- ✅ 專案的 `plan["shots"]` 是正式分鏡表（欄位 `beat/start_seconds/duration_seconds/positive_prompt/…`），只在「建立專案」時由 `_wb_plan_shots()` 轉換產生（`app.py:2021-2038`）。

### 2e. 建立專案／送到畫布（to-project）

- ✅ `api_wb_to_project`（`app.py:2075-2117`）兩種模式：
  - `mode=current`：把 Session 分鏡**加到目前專案畫布**（`_wb_canvas_nodes()`，`app.py:2041-2072`，圖片→影片→合成節點），不搬 Session。
  - `mode=new`：**建立新專案**（`pipeline.make_plan`），寫入 `new["script"]["source"] = "workbench"` 與 `skill`（`app.py:2106`）；預設 `moved=True` 時把 Session **從來源專案移除**（`app.py:2113-2116`），`copy=true` 則保留。
- ✅ 前端對應：`doToProject()`（`static/workbench.js:412-425`）呼叫該端點，`r.created && r.moved` 時 1.5 秒後整頁跳轉（`static/workbench.js:421`）。

---

## 3. 前端 JavaScript 事件、API 請求與回應

### 3a. API 端點對照表（✅ 皆已驗證）

| 方法與路徑 | 後端 | 前端呼叫處 | 用途 |
|---|---|---|---|
| GET `/api/config` | — | `workbench.js:612`（boot） | 取得設定（含 routing 模型名） |
| GET `/api/projects` | — | `:612`（boot）、`:426`（refreshProjects）、`:583`（確認歸屬建新專案） | 專案清單 |
| POST `/api/projects` | — | `:583`（confirmIncoming mode=new） | 建立新專案 |
| GET `/api/projects/<pid>/workbench` | `app.py:1892` | `:434`（refreshSessions） | 列出該專案 sessions |
| POST `/api/projects/<pid>/workbench` | `app.py:1903` | `:448`（createSession）、`:593`（confirmIncoming） | 建立 session |
| GET `/api/projects/<pid>/workbench/<sid>` | `app.py:1925` | `:439`（openSession） | 讀取單一 session |
| PUT `/api/projects/<pid>/workbench/<sid>` | `app.py:1937` | `:30`（putSession） | 手動存劇本／分鏡／標題／模型 |
| POST `…/workbench/<sid>/chat` | `app.py:2131` | `:191`（send） | 送 AI 對話 |
| POST `…/workbench/<sid>/shots/<int:index>/image` | `app.py:1967` | `:323`（genShotImage） | 分鏡卡「產圖」 |
| POST `…/workbench/<sid>/to-project` | `app.py:2075` | `:414`（doToProject） | 建專案／加畫布 |
| DELETE `…/workbench/<sid>` | `app.py:2120` | **無前端呼叫** | 刪除 session（目前無 UI 入口） |

### 3b. 主要前端事件（✅ 皆已驗證）

- 送出對話：`#wb-send` click（`workbench.js:181`）＋ textarea `Ctrl/Cmd+Enter`（`:182`）→ `send()`（`:183`）。
- 劇本編輯：`#wb-script-ta` `oninput`（`:263`）→ `save({script})`（500ms debounce）。
- 分鏡欄位編輯：`[data-k]` `oninput`（`:305`）→ 改 `s.shots[i][k]` → `put()`（600ms debounce，`:304`）。
- 分鏡上移/下移/刪除/新增：`[data-mv]`／`[data-del]`／`#wb-add-shot`（`:306-308`）。
- 產圖：`[data-gen]` click（`:312`）→ `genShotImage()`（`:317`）。
- 切 tab：`#wb-tabs button`（`:430`）→ `setTab()`。
- 切模式：`#wb-bar [data-mode]`（`:518`）→ `setMode()`；左右交換 `#wb-swap`（`:519`）。
- 分欄拖曳：`#wb-split` `pointerdown`（`:527`）＋方向鍵（`:535`）。
- 切專案：`#wb-project` `onchange`（`:454`）；切 session：`#wb-session` `onchange`（`:452`）。
- 重新命名：`#wb-rename`（`:348`）。

### 3c. 請求／回應封裝與併發控制

- ✅ `api()` 封裝 fetch，統一帶 `X-Requested-With: fetch`；401 → `REACH.showAuth()`；非 2xx → throw（`workbench.js:14-24`）。
- ✅ **樂觀併發控制（Optimistic Concurrency）**：每次 PUT/POST 帶 `rev`（`workbench.js:30`）；後端 `_wb_conflict()` 在 client 送整數 `rev` 且與目前不符時回 `409 conflict`（`app.py:1841-1848`）。
- ✅ `rev` 每次成功寫入 +1（`app.py:1962`、`app.py:2006`、`app.py:2211`）；前端收到回應更新 `st.ss.rev`（`workbench.js:31`）。
- ✅ `api_wb_chat` 在 AI 生成**完成後會重新載入並再驗一次 rev**（`app.py:2188-2198`），避免覆寫生成期間其他分頁的編輯。

---

## 4. 哪些操作會「重新載入整個頁面」

**大部分操作都是原地重新渲染，不是整頁 reload。** 整頁導航/重載僅限以下少數：

| 操作 | 行為 | 證據 |
|---|---|---|
| 登入成功 | `location.reload()` | `static/shell.js:392` |
| 登出 | `location.reload()` | `static/shell.js:319` |
| 切換專案（目前分頁模式） | `location.href = /workbench?pid=…` | `static/workbench.js:457` |
| 切換專案（新分頁模式） | `window.open(url, "_blank")` | `static/workbench.js:457` |
| 建立專案且「搬移」成功 | 1.5s 後 `location.href = /workbench?pid=…&sid=…` | `static/workbench.js:421` |
| 從 Skill 庫選擇新技能 | `location.href = "/skills/"` | `static/workbench.js:487` |

✅ **原地更新（非整頁 reload）** 的機制：

- `renderDoc()`（劇本/分鏡，`workbench.js:252`）、`renderMsgs()`（對話）、`renderSets()`、`applyLayout()`（版面）。
- `openSession()` 用 `history.replaceState` 改 URL（`workbench.js:441`），**不觸發整頁重載**。
- 切換 tab／模式／分欄拖曳／重新命名／產圖／編輯劇本與分鏡，都不會 reload 頁面。

---

## 5. 哪些操作可能導致「使用者編輯內容遺失」

這是本報告最需注意的一節。以下依**已驗證機制**與**推測發生條件**分列。

### 5a. 未 flush 的 debounce 在頁面導航時遺失 — ✅ 已驗證（高風險）

- ✅ 劇本存檔採 500ms debounce：`save()` 的 `setTimeout(..., 500)`（`workbench.js:211-224`）。
- ✅ 分鏡存檔採 600ms debounce：`put()` 的 `setTimeout(..., 600)`（`workbench.js:304`）。
- ✅ 導航動作（切專案 `:457`、搬移成功跳轉 `:421`、登出 `shell.js:319`、登入 `shell.js:392`）**都沒有先 flush `st.saveT`**。
- 🧩 推測（但機率不低）：使用者打字後 **0.5～0.6 秒內**立刻切專案/登出/觸發搬移跳轉，pending 的 `setTimeout` 尚未執行即因頁面卸載而**丟失最後一次編輯**。

> 這是唯一一個「資料真的會消失」的高風險情境。範圍僅限 debounce 視窗內的最後一筆輸入。

### 5b. 併發衝突（409）→ `handleConflict()` 直接 reload — ✅ 已驗證

- ✅ `handleConflict()`（`workbench.js:25-28`）在 409 時顯示 toast，並 `openSession(sid)` **重新載入伺服器版本**。
- ✅ 這會**覆蓋本分頁所有尚未送出的本地編輯**（含記憶體中的 `s.shots`/`s.script` 與 pending debounce）。
- ✅ 觸發點：任何 PUT/POST/chat/產圖的回應是 409 時（`workbench.js:199`、`:220`、`:332`、`:346`）。
- 🧩 推測：這是「有意的衝突處理」（避免靜默覆寫其他分頁），但 UX 上是**靜默丟棄**本地編輯，未提供「保留我的版本／合併」選項。

### 5c. `send()` 結束後 `st.ss = r.session` 整份覆寫 — ✅ 已驗證（中等風險，條件見下）

- ✅ `send()` 收到回覆後直接 `st.ss = r.session`（`workbench.js:192`），**以伺服器物件整份取代本地物件**。
- ✅ 若使用者在 AI 生成期間（可能長達數分鐘，`app.py:2169` `timeout=300`）繼續編輯劇本/分鏡：
  - 已 debounce 成功送出的編輯：後端 `api_wb_chat` 生成後會**重新載入**再寫入（`app.py:2189-2198`），故這些編輯會被保留。✅
  - 🧩 **尚未觸發 debounce 的最後一筆**（在 chat 回傳抵達前 ≤0.5/0.6s 內打的字）：本地 `s` 指向舊物件，`st.ss = r.session` 後舊物件的這筆可能被丟棄。

### 5d. `setTab()` 退出編輯模式，遺失「焦點/游標」（非資料）— ✅ 已驗證

- ✅ `setTab()` 設 `st.edit = false`（`workbench.js:205`）→ `renderDoc()` 重建 DOM。
- ✅ 分鏡欄位已寫入記憶體 `s.shots[i][k]`（`workbench.js:305`），切 tab 時**值仍在記憶體且 debounce 仍會送出**，故**不遺失資料**。
- 🧩 但 textarea 的**游標位置與焦點**會被 reset（尤其使用者正編輯劇本時切到分鏡表再切回，游標回到起點）。屬體驗問題。

### 5e. 長生成期間的雙重 rev 檢查 — ✅ 已驗證（保護性機制，副作用見下）

- ✅ `api_wb_chat` 生成前檢查一次 rev（`app.py:2144`），生成後重新載入再檢查一次（`app.py:2196`），成功避免覆寫他分頁編輯。
- 🧩 副作用：若生成期間他分頁真的改了，本分頁會收到 409 → `handleConflict()`（見 5b），**這次 AI 回覆與本分頁本地編輯一併丟棄**，使用者需重送。

> 小結：**「確定會丟資料」的主情境只有 5a（debounce 未 flush 就導航）**；5b/5c 為「有條件遺失」，且多半與多分頁併發或長生成交錯發生；5d/5e 主要是體驗與流程問題。

---

## 6. 可改善的互動與操作流程（建議，未實作）

以下為基於上述分析提出的改善方向，**屬建議而非已套用的變更**：

1. **導航前 flush pending save**：在 `#wb-project` onchange、`to-project` 跳轉、`beforeunload` 中先 `clearTimeout(st.saveT)` 並同步送出 `putSession()`；並加 `beforeunload` 提示「有未儲存變更」。
2. **衝突改為「保留/合併」，不要靜默 reload**：`handleConflict()` 前先把本地草稿快照到 `localStorage`，衝突時提供「載入最新版／保留我的草稿」選擇，而非直接 `openSession()` 丟棄。
3. **`send()` 合併而非整份覆寫**：`st.ss = r.session` 改為「只更新 messages 與 rev，保留本地尚未送出的 script/shots 欄位」，避免長生成期間的編輯被沖掉。
4. **保留編輯焦點與游標**：`renderDoc()` 只在內容真正變更時重建 textarea；編輯模式切 tab 時不清 `st.edit`，或至少還原游標位置。
5. **AI 自動切 tab 更克制**：`send()` 的 `setTab()`（`workbench.js:194-195`）在「使用者正編輯中」時不要強制跳轉，改為輕量提示（例如 tab 上出現紅點）。
6. **補上或移除死端點**：`DELETE /api/projects/<pid>/workbench/<sid>`（`app.py:2120`）目前**沒有 UI 入口**，屬死碼；要嘛補「刪除工作階段（附確認）」介面，要嘛移除。
7. **儲存狀態與離開保護**：現有 `setSaveState()`（`workbench.js:206-210`）只顯示「儲存中/已儲存」，可再補「未儲存變更」狀態 + 離開頁面前確認。
8. **長生成的可取消性**：`timeout=300` 的 chat（`app.py:2169`）目前前端無法中途取消，可考慮提供「停止生成」與更明確的進行中狀態。

---

## 附錄：關於「[Image #13] 左邊的圖是哪來」

- ✅ 該截圖經像素分析確認為 **liblib.tv（LibTV）的 canvas 頁面**（淺色主題＋全寬藍色 header），**不是** REACH 工作台（REACH 的淺色主題是米白＋橘、深色主題是深灰＋藍）。
- 🧩 因本環境無法把截圖影像內容傳遞給 AI（`Read` PNG 回傳 `[Unsupported Image]`），**左側圖的具體 `<img>` src / 檔案來源無法僅憑截圖判定**。
- 要精確回答「左邊的圖從哪來」，需下列任一資訊：使用者對該圖按右鍵 →「檢查」貼出 `<img src>`，或告知左側是哪個面板（素材庫／分鏡縮圖／參考圖）。
