# CANVAS-SHELL-01 R2 報告（feat/canvas-creative-composer）

- Base Commit：`63e0f23`（④ 畫布六點裁示後）
- 規格：`docs/specs/ccomp/CANVAS-SHELL-01_R2_SPEC.md`（社長 2026-12-08）
- 分支：沿用 `feat/canvas-creative-composer`（裁示 #1，不另開 feat/canvas-immersive-shell）

## 一、As-Is 稽核（唯讀，檔案:行號）

| 項目 | 位置 | 現況 |
|---|---|---|
| 全域 Sidebar | `templates/base.html:17-94`（`.layout` grid `220px 1fr`＝`static/app.css:78`） | 占 220px |
| 全域 Topbar（語言/主題/帳號） | `templates/base.html:48-95`（`static/app.css:110`，sticky 占高） | 占 64px 級高度 |
| 浸沒先例（workbench，伺服器端 body class） | `templates/workbench.html:5`＋`static/app.css:584-585` | `body.wb-immersive`：aside 隱藏、layout 1fr；與 DIRRENDER `dv3-immersive`（DIRRENDER/app.py:349-352、director3.html:5）同一機制 |
| Canvas 路由 | `app.py:312-313` | `render_template("canvas.html")` |
| 畫布容器 | `static/app.css:312` | `.cv` 高度 `calc(100vh - 64px)` |
| 專案工具列（現 cv-bar） | `templates/canvas.html:5-17` | 專案 select＋執行整條流程＋合成分鏡＋儲存狀態（橫條，非浮動） |
| 縮放控制 | `templates/canvas.html:26-40` | 左下膠囊（fit／−／％／＋） |
| 底部 dock | `templates/canvas.html:41-46` | 新增節點鈕＋長篇提示文字 |
| Composer 面板 | `static/canvas.js` renderPanel（選節點顯示）、`static/app.css:364-366` | 底部**置中**浮動；未選節點→整個隱藏 |
| 專案下拉 | `static/canvas_projects.js:1-10`（dropdownProjects） | 僅專案列表/切換 |
| 刪除專案 API | `app.py:992-993`（`DELETE /api/projects/<pid>`，`project:delete`） | 存在（hard delete） |
| 搜尋節點／選取工具／框選／自動排列／多選 | `static/canvas.js`（grep marquee/multi/search/arrange 無結果） | **不存在** |
| 重新命名／移動至資料夾／分享／畫布設定／專案資源 | `app.py`（grep rename/patch/folder/share 無結果） | **不存在** |
| Minimap | 無 | **不存在** |
| 畫布 Agent API | `app.py`（僅 `/canvas/run` 逐節點執行） | **不存在** |

## 二、既有元件重用清單

- Creative Composer（`static/composer.js/css`，①②④共用）——原封重用，僅加 tabs `note`（停用原因文字）
- 專案 select（`#cv-project`）＋載入鏈（canvas_projects/loader/context/save.js）——原封搬移
- 執行整條流程／合成分鏡（`#cv-run-all`／`#cv-compose`）——原封搬移
- 縮放控制（fit/−/％/＋，`zoomStep()`）——原封搬移（移到右下）
- 語言/主題/帳號（base.html topbar）——不重建；以 CSS 讓 topbar 在畫布頁變為右上透明浮層（按鈕與 shell.js 綁定全保留）
- 刪除專案——沿用 `DELETE /api/projects/<pid>`＋權限（403→toast）＋confirm()

## 三、修改範圍（最小變更）

| 檔案 | 變更 |
|---|---|
| `app.py:312-313` | `render_template("canvas.html", immersive=True)`——伺服器端先帶 body class，避免閃爍（比照 DIRRENDER；**DIRRENDER merge 後統一成同一套機制**——見「待辦註記」） |
| `templates/canvas.html` | body_class block；cv-bar 拆成左上 `cv-top-left`（首頁＋專案選單＋更多選單＋儲存狀態）與右上 `cv-top-right`（執行整條流程＋合成分鏡）；dock 精簡（＋＋「?」快捷鍵說明）；縮放控制移右下 |
| `static/app.css` | `body.cv-immersive`：aside 隱藏、layout 1fr、topbar 變右上透明浮層、main/cv 全 viewport（100dvh）；`cv-panel` 左下停靠＋收合態；`cv-view` 右下 |
| `static/canvas.js` | 未選節點→面板顯示收合 pill「選取節點以編輯」；選中→完整 composer＋收合鈕（折疊不卸載，草稿保留）；更多選單（刪除專案）；「?」說明 popover；tabs 加 Agent（停用＋GAP 原因） |
| `static/composer.js` | buildTabs 停用 title 支援 `t.note`（停用原因） |

## 四、GAP 清單（不做按鈕、不假造）

1. **§7A/§8 專案級 Agent 對話**：畫布無 Agent API → Agent Tab 停用＋title 說明「畫布尚未提供專案級 Agent API（GAP）」；未選節點顯示「選取節點以編輯」
2. **§4 分享／移動至資料夾／重新命名／畫布設定／專案資源**：無既有功能 → 不做按鈕
3. **§9 搜尋節點／選取工具／框選／自動排列／多選（§7F）**：無既有功能 → 不做按鈕
4. **§10 Minimap**：無 → 不做

## 五、待辦註記

- DIRRENDER（`fix/director-structured-response-rendering`）merge 之後：`dv3-immersive`／`wb-immersive`／`cv-immersive` 三份 body-class 機制統一成同一套（本輪依裁示先在畫布自實作 `cv-immersive`）。

## 六、驗證

見下方「Playwright 驗證記錄」。

## 七、回滾方案

單一 commit 範圍：revert 該 commit 即回 `63e0f23`（app.py 路由、canvas.html、app.css、canvas.js、composer.js tab note）。無資料/契約變更（PUT/GET canvas、node/edge 格式未動）。

## 八、MERGE_GATE

READY_FOR_REVIEW（本地驗證通過；未 merge、未 push）

## 六、Playwright 驗證記錄（@35394，REACH_DATA_DIR 暫存＋Mock）

| § | 項目 | 結果 |
|---|---|---|
| 1-3 | body class `cv-immersive`、aside 隱藏、layout 1 欄、`.cv` 滿 viewport（1440×900 實測 = viewport） | ✓ |
| 4 | 左上：首頁連結（`/`）＋專案 select＋更多選單＋儲存狀態 | ✓ |
| 5 | 右上：執行整條流程／合成分鏡＋語言/主題/帳號（topbar 讀取既有 DOM，shell.js 綁定不變） | ✓ |
| 6 | 未選節點＝左下 pill「選取節點以編輯」；選中＝面板停靠 left/bottom 16px；**zoom/pan 時面板座標不變** | ✓ |
| 7-8 | tabs 依節點類型＋Agent Tab 停用（title＝GAP 原因）；N20↔N21 切換 prompt 不污染、回訪草稿保留 | ✓ |
| 10 | 收合→body 隱藏（薄條）；展開→草稿仍在（收合不卸載 composer） | ✓ |
| 11 | 新增/刪除節點（鍵盤 Delete）、拖曳/連線（既有 handler 未動） | ✓ |
| 12 | 執行整條流程／合成分鏡按鈕存在且可點；**未實跑整條流程**（會觸發真實 Provider 生成；單節點 Mock 執行已於④輪 10 驗證） | △（未驗證真實執行） |
| 13 | 縮放控制右下 16px（fit/−/％/＋） | ✓ |
| 14 | 重載後節點/縮放/收合 pill 狀態正常 | ✓ |
| 15 | 返回首頁：aside 恢復、body class 清空 | ✓ |
| 16 | Light/Dark 截圖（左上/右上/左下/收合態） | ✓ |
| 17 | 1280×800／1440×900／1920×1080／2560×1440 四解析度無水平溢出；Console 0 | ✓ |
| 18 | /skills、/workbench（wb-immersive 自身）、/director、/studio 均正常 Sidebar | ✓ |

**暫態註記**：一輪解析度循環中出現兩次 `Cannot read properties of null (reading 'nodes')`（載入競態，R2 未動載入路徑）；後續三輪完整重跑（含同序列）無法重現，Console 乾淨。列為既有 load race 觀察項，不在本輪範圍。

---

## 九、R3 輪（2026-12-08 畫布總整理）結果

範圍：CANVAS_MASTER_BRIEF §4.3 收合動畫、§4.5/§4.6 L4 可配置與溢出、§7.1 小地圖、§7.2 畫布設定、§2 nowrap、§3 右上錯位修正。

### 變更檔案
| 檔案 | 內容 |
|---|---|
| `static/composer.js` | `o.l4`（skill/style/camera 三鍵可關）＋`DEFAULT_LABELS.skillBtn`；未傳 `o.l4` 行為不變（①②不受影響） |
| `static/canvas.js` | `cvSet`（localStorage `reach.canvas.settings`：composerStart/autoExpand/showSize/showEdges/minimap）；44px 收合膠囊（idle「選取節點以編輯」＋GAP title；selected＝節點圖示＋名稱）；`cvp-enter`(380ms)/`cvp-exit`(260ms) transform+opacity 動畫＋`foldComposer`/`unfoldComposer` 中途反向；`select()` autoExpand；右下視圖膠囊（連線/設定/小地圖/fit/縮放/%重設）；小地圖 200×120（節點框＋視窗框＋pointerdown 拖曳平移）；畫布設定對話框（一般/檢視/快捷鍵）；`openPop` 錨定改「觸發按鈕上方」（§4.6 不得浮畫布中央）；placeholder §4.5 文案 |
| `templates/canvas.html` | `#cv-mini`+svg、`#cv-edges/#cv-settings/#cv-mini-btn`、尺寸 chip、設定對話框骨架 |
| `static/app.css` | `.cvp-pill` 44px、`.cvp-enter/.cvp-exit`+reduced-motion fallback、`.cv-mini*`、`.cvx-*`（對話框）、`.cv-panel .ccp-l4{flex-wrap:wrap}`+`.ccp-est{margin-right:auto}`、`.cv-save nowrap`、`#cv-edges.off`、cv-top-right top:60px（殘字修正） |

### 驗證記錄（@35394，1440×900 為主；截圖 `/tmp/ccomp-preview/mb-*.png`、錄影 `vid2/*.webm`）
| § | 項目 | 結果 |
|---|---|---|
| §2 | 「已儲存」nowrap；左上元素齊 | ✓ |
| §3 | topbar top:12 / cv-top-right top:60 分層，殘字不再重疊（3x 截圖確認） | ✓ |
| §4.2 | idle pill 44px@16/16「選取節點以編輯」；selected pill「影片節點 1」 | ✓ |
| §4.3 | 收合 260ms/展開 380ms 漸進動畫（影格條驗證有中間態）；動畫中途反向（exit class 掛上後點 pill 平滑還原）；reduced-motion 走淡入淡出 fallback | ✓ |
| §4.5 | text：模型/Skill(停用)/送出＋Agent Tab 停用；audio：模型/參數/送出（無風格鏡頭）；image/video：含風格/鏡頭/參數 | ✓ |
| §4.5 | placeholder：text「描述要產生的劇本、分鏡或提示詞…」、image「…畫面…」、video「…影片…」、audio「輸入要配音的文字；上游文字節點的內容會自動帶入」 | ✓ |
| §4.6 | L4 溢出：est 換行左置、送出固定卡片內右下（dark/light × 4 節點 8 張截圖） | ✓ |
| §4.6 | Popover 錨定：47%/157% 參數選單皆貼按鈕上方 gap 6px（修正前 157% 浮畫布中央＝已修）；音色選單貼按鈕 | ✓ |
| §7.1 | 小地圖 4 節點框＋視窗框；pointerdown 拖曳即時平移（錄影影格漸進同步） | ✓ |
| §7.2 | 設定對話框：分類 一般/檢視/快捷鍵；composerStart/autoExpand/showSize/showEdges/minimap 全生效；全部重設/取消/儲存；主題/語言沿用 shell 機制 | ✓ |
| §G | 連線切換 display none＋鈕 off 態；% 點擊重設 100%；尺寸 chip 顯示/隱藏 | ✓ |
| §11 | 收合/展開/中途反向＋小地圖拖曳 錄影（webm→影格自審） | ✓ |
| §11 | 四解析度 1280/1440/1920/2560：L4 1280 一行收下、2560 面板不過寬 | ✓ |
| §15 | 節點拖曳（fit 後真實滑鼠）✓；port 拖曳連線 4→5 edges ✓；help popover ✓ | ✓ |
| 回歸 | /skills、/workbench、/director、/studio 全 200 | ✓ |

### §9 待補資料狀態
1. **vendor 對照表（38 模型）**：已於前輪提交（`e05f68e` 統一 star-video2.5→bytedance 等）；本輪無 vendor 變更。
2. **SOURCES.md**：已補齊。
3. **「首頁 Composer 模型鈕顯示選擇模型」**：查證為**刻意設計**——`composer.js:226-244`：Prompt（模式本業）顯示 Registry routing 預設（實測 /skills 顯示 `doubao-seedream-5-5-261028`）；Agent 模式依 D5 決策顯示「選擇模型」（模型由 Agent/使用者指定，不偷跑預設）。非退步。

### GAP（不假造）
- 專案級 Agent API、分享/資料夾/改名、搜尋/框選/自動排列/多選、Minimap 跨裝置同步：維持原 GAP 記錄。
- 暫態：`Cannot read properties of null (reading 'nodes'/'viewport')` 載入競態——本輪多輪測試各出現 0–1 次，乾淨單流程重跑皆無法重現；既有 load race 觀察項（本輪未動載入路徑）。

### MERGE_GATE
READY_FOR_REVIEW（本地驗證通過；未 merge、未 push；等社長驗收）

---

## 十、R4 輪（2026-12-08 社長複檢修正＋影片合成第五型）

### 首輪複檢三修正
| # | 項目 | 實作 | 驗證 |
|---|---|---|---|
| 1 | 送出固定 L4 同行最右；放不下時次要項收進 More | `.cv-panel .ccp-l4{flex-wrap:nowrap}`＋auto margin 改掛 submit（est 隱藏時仍貼右）；`fitL4()` 逐級收納（資源預估→More → 參數圖示化 → 風格/鏡頭圖示化）＋MutationObserver 隨 drawL4 重測；模型名稱 120px 省略 | 1440/1280 影片節點：submit 同行、右緣差 0px、無溢出、est 於 More 內（點開顯示「資源預估：待 M4 預授權」）；text 節點 est 維持 inline |
| 2 | 連線切換圖示改「連線＋斜線」＋動態 tooltip | canvas.html 改 3 圓點＋斜線 SVG（ref 16）；`applyEdgeVis()` 依 `cvSet.showEdges` 設 title/aria-label「隱藏連線／顯示連線」；**附帶修正 `#cv-edges` id 撞名**（svg 容器改 `#cv-edges-svg`、按鈕 `#cv-edges-btn`） | 圖示 3 dots＋slash、膠囊第一個；切換 title 正確、edges display 跟動 |
| 3 | Composer 展開時被遮節點自動平移（不改縮放；收合不移回） | `ensureNodeVisible()`：視覺 rect 量測，清出方向取位移小者（右移優先、需仍在視窗內）；340ms cubic ease 動畫；reduced-motion 直接跳；`waitStable` 等面板高度穩定＋3 次複檢收斂 | 節點 [102,525,198,591] vs 面板 top 605：完整露出、縮放不變（30%）、收合後視角保持 |

### 影片合成（第五種節點類型，§4.5 補列）
| 需求 | 實作 | 驗證 |
|---|---|---|
| 頂部節點名＋進度 | `renderComposePanel` 進度改「N／M 段已生成」 | 0/1/5 段實測：「尚未連接影片節點」「1／1」「5／5」 |
| 兩行片段卡 | `.cmp-row` 重構為 `.cmp-l1`（序號/縮圖/標題/狀態）＋`.cmp-l2`（頭/尾/聲音來源/台詞鈕/勾選/排序）；handler 選擇器（data-k/data-mv/data-lines/.cmp-orig）全保留＝業務邏輯未動 | row1=[cmp-no,cmp-th,cmp-t]、row2=[trim,trim,orig,lbtn,on,sort]、twoLines=true |
| 底部工具列 | 既有（轉場/角色聲音/AI 配音/預估＋合成最右主要鈕） | barBtns=[硬切,角色聲音·1,AI 配音,合成]、goRightmost=true |
| 清單捲動＋高度 ≤ viewport | `.cv-panel.cvp-wide{max-height:calc(100vh - 48px);display:flex}`＋`.cmp-list{flex:1;min-height:0}` | fitsViewport=true |
| 加寬 720px | `.cv-panel.cvp-wide{width:min(720px, calc(100vw - 48px))}`（非合成節點移除 class） | pw=720 |
| 狀態文字 nowrap | `.cmp-t small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}`＋title tooltip | statusNowrap=true、statusFits=true |

截圖：`/tmp/ccomp-preview/cmp{0,1,5}-{dark,light}.png`（6 張；0 段＝空清單引導＋合成停用、1 段＝1／1、5 段＝5／5 全縮圖 24.0s）。

### 連線繞圈（目標在來源左側）
`git diff 63e0f23..HEAD`：`edgePath`/`renderEdges` 零變更（僅 select() context 行）→ **既有行為，列觀察項**，本輪不修。

### 暫態
- `fit()` 在載入競態下 `state.canvas` null → 加 `if (!ns || !ns.length) return` 防禦。
- `Cannot read 'nodes'` 競態：乾淨重跑 0 次重現，維持觀察項。

### §4.5 總表（第五列補上）
| 節點 | Tabs | L4 | placeholder |
|---|---|---|---|
| 文字 | 提示詞／Agent(停用) | 模型、Skill(停用)、送出 | 描述要產生的劇本、分鏡或提示詞… |
| 圖片 | 文生圖／參考圖生圖／Agent(停用) | 模型、風格、鏡頭、參數、送出 | 描述你想要生成的畫面… |
| 影片 | 文生影片／首幀／首尾幀／Agent(停用) | 模型、風格、鏡頭、參數、送出 | 描述你想要生成的影片… |
| 配音 | 配音／Agent(停用) | 模型、參數(音色)、送出 | 輸入要配音的文字；上游文字節點的內容會自動帶入 |
| **影片合成** | （無 Tab；專屬面板） | 頂部進度＋兩行片段卡＋底部轉場/角色聲音/AI 配音/合成 | —（面板寬 720px、清單內部捲動） |

### MERGE_GATE
READY_FOR_REVIEW（本地驗證通過；未 merge、未 push；等社長驗收）

---

## 十一、R5 輪（2026-12-08 社長二檢三點）

| # | 需求 | 實作 | 驗證 |
|---|---|---|---|
| 1 | 片段清單最大高、Composer 總高 ≤ viewport 60%，內部捲動、頂/底工具列固定 | `.cv-panel.cvp-wide{max-height:min(calc(100vh - 48px), 60vh)}`＋`.cvp-top/.cvp-bar{flex:none}`＋`.cmp-list{flex:1;min-height:0}`（既有） | 12 段實測（1440×900）：面板高 540＝60%、清單捲動（scrollTop 721 後末段可見）、頂 y=357／底 y=871 捲動前後不動；`cmp12-dark.png`、`cmp12-scrolled.png` |
| 2 | 寬面板不碰底部 Dock（≥16px）；空間不足縮面板或 Dock 讓位 | `layoutDock()`：cvp-wide 時 Dock 左緣 = 面板右緣+16（`transform:none`）；右側需讓出視圖膠囊（vw−16−pillW−16−dockW−16 上限），超過時面板寬縮至 min(720, 上限−16)、下限 480；非寬面板還原置中；resize 重算 | 1280×800：面板 720×480（60%）、dock gap **16px**、不碰膠囊、全在 viewport；1440×900 同驗 gap 16。截圖 `cmp12-1280-dock.png` |
| 3 | 連線繞圈（影片節點 2～12 → 合成）是否既有 | `git show main:static/canvas.js` 的 `edgePath` 與本分支 **diff 為空（完全一致）**：`C(x1+dx,y1)(x2-dx,y2)` 控制點在目標位於左側時跨越→迴圈 | **既有行為，列觀察項**，本輪不修；108% 放大截圖 `edge-loop-zoomed.png`（曲線自輸出埠先向右繞半圈再回折向左） |

### MERGE_GATE
READY_FOR_REVIEW（本地驗證通過；未 merge、未 push；等社長驗收）

---

## 十二、R6 輪（2026-12-08 社長三檢三點）

| # | 需求 | 實作 | 驗證 |
|---|---|---|---|
| 1 | 所有節點類型（含影片合成）Composer 右上角收合鍵 | renderComposePanel cvp-top 補 `#cvp-fold`（同款 `icon-btn sm cvp-fold`、⌄ 圖示、tooltip「收合」＋aria-label）→ `foldComposer(n.id)`；一般節點 fold 鈕補 aria-label；展開鈕補 aria-label | 合成展開態 fold=true、點擊 → `cvp-folded`＋pill「影片合成」✓ |
| 2 | 合成面板卡片底色/外框/陰影消失（清單浮在畫布上） | **根因**：`ccpFolded=true`（composerStart=collapse 或曾收合）時選 compose 節點 → 面板掛 `cvp-folded`（透明、無框、padding 0）卻渲染整份清單。**修法**：抽出 `renderFoldedPill(n)`，compose 折疊時走同一條 pill 路徑；展開才渲染完整卡片 | 修正後：expanded bg=rgb(20,24,29)＋1px 框＋陰影＋清單卡內捲動 ✓；folded=pill「影片合成」（透明＋膠囊）✓ |
| 3 | 收合膠囊對稱＋貼合內容 | `.cvp-pill{width:fit-content; gap:8px; padding:0 16px}`；`max-width:300px` 省略＋title 既有 | 實測 118×44、padL=padR=17（16+1px 框）、gap=8 ✓；未沿用展開寬度 ✓ |

### 附帶
- `cv.setPointerCapture()` 補 try/catch（合成事件／罕見釋放時序下不拋未捕捉錯誤）。
- 收合/展開動畫錄影：`/tmp/ccomp-preview/vid4/*.webm`（1440×900，含影片合成收合→展開→中途反向→再展開＋一般節點收合/展開；影格 f_012=展開態、f_017=收合膠囊態，錄影中 dock 亦隨面板還原置中）。
- 截圖：`fix6-compose-foldbtn.png`（合成展開＋收合鍵）、`fix6-pill-node.png`（已選節點膠囊 118×44）、`fix6-pill-idle.png`（未選節點膠囊）。

### MERGE_GATE
READY_FOR_REVIEW（本地驗證通過；未 merge、未 push；等社長驗收）

---

## 十三、R7 輪（2026-12-08 社長四檢：底部一排統一）

| # | 需求 | 實作 | 實測（1440×900，Dark/Light 一致） |
|---|---|---|---|
| 1 | 左下膠囊／中央 Dock／右下視圖列外框統一 36px | `.cvp-pill{height:36px}`、`.cv-dock{padding:3px 12px 3px 3px}`（3+28+3+2border=36）、`.cv-zoom-pill{padding:3px 8px}`（3+28+3+2=36） | pill=36、dock=36、zoomPill=36 ✓（原 44/50/38） |
| 2 | 底邊 16px 對齊＋垂直中線對齊 | 三者皆 `bottom:16px`、內部 `align-items:center` | bottom=884（900−16）、cy=866 三者相同 ✓ |
| 3 | 圖示按鈕 28px、Dock ＋ 28px 圓角方塊、圖示 16px、文字 13px | `.cv-view/.cv-dock .icon-btn.sm{28px}`、`.cv-dock-add{28px;border-radius:8px}`、`.cv-view/.cv-dock svg.ico＋.cvp-pill svg{16px}`、`.cv-zoom-reset/.cv-hint{13px}` | dockAdd/help/fit=28×28 ✓ |
| 4 | 膠囊左右內距對稱（0 14px） | `.cvp-pill{padding:0 14px}` | ✓（同 R6 對稱機制） |
| 5 | 右上執行整條流程／合成分鏡統一 34px（32–36 區間，與 header 帳號列一致） | `.cv-top-right .ghost{height:34px; inline-flex center}` | top-right=[34,34]、header 按鈕=34 ✓ |

截圖：`r7-annotated-{dark,light}.png`（底部一排特寫＋黃/橘量測標註：h=36、btn=28、bottom=884、cy=866）、`r7-full-{dark,light}.png`。

### MERGE_GATE
READY_FOR_REVIEW（本地驗證通過；未 merge、未 push；等社長驗收）

---

## 十四、R8 輪（2026-12-08 社長五檢：合成面板縮小一半）

| # | 需求 | 實作 | 實測 |
|---|---|---|---|
| 1 | 單行精簡列高約 40px：把手｜序號｜縮圖 40×24｜名稱（省略＋tooltip）｜秒數｜聲音（精簡下拉 ≤76px）｜勾選｜⋯ | `.cmp-li{height:40px}`；名稱單行省略＋title（未生成註記併入 tooltip）；秒數欄 tabular-nums；未生成顯示「略過」 | rowH=40、thumb=40×24、12 列 ✓ |
| 2 | 頭／尾收進「⋯」，列下展開編輯，一次一列 | `state.openMore`（單一 id）；`.cmp-more` 展開區含頭/尾 number inputs＋台詞鈕（lines editor 內嵌其下）；AI 配音後自動展開第一段有台詞的 ⋯ | moreEditors=1、trims=2、台詞鈕=1 ✓ |
| 3 | 拖曳把手排序＋Alt＋↑／↓，移除上下箭頭，放置指示線 | `.cmp-handle` pointer 拖曳（`p.clips` splice 重排＝沿用原 data-mv 語義）；指示線 `inset 2px accent`（上方/下方）；列邊緣自動捲動（24px 觸發帶）；`.cmp-row` tabindex＋Alt+Arrow 鍵盤替代（focus 跟隨） | 拖曳 row0→尾部：順序實變 ✓；mid-drag `.cmp-drop-above` 落在可見列＋scrollTop 217 ✓；Alt+↑ swap、focus 1→0、Alt+↓ 還原 ✓；`.cmp-mv[data-mv]` 數量=0 ✓ |
| 4 | 面板寬約 520、高 ≤35% viewport、內部捲動、頂/底固定 | `.cvp-wide{width:min(520px,100vw-48px);max-height:min(100vh-48px,35vh)}`；layoutDock want 720→520 | 520×315（=35vh）✓、listScrolls ✓、頂/底 flex:none ✓ |
| 5 | 1px 分隔線＋hover/選中淡底 | `.cmp-row{border-bottom:1px var(--line)}`、`:hover,.sel{accent 7% mix}` | hover 實測 `rgb(0.43 0.66 0.996 / 0.07)` ✓ |
| 6 | 業務邏輯不動 | `p.clips` 欄位（id/on/cut_in/cut_out/orig/lines）、total()、orig/trim/lines/AI 配音/轉場/合成 handler 選擇器全保留 | node --check ✓、互動測試 0 error |

Light 主題面板解析 `rgb(251,249,244)` ✓（先前一張誤判已用裁切複審排除）。

截圖：`r8-12seg-{dark,light}.png`、`r8-more-{dark,light}.png`（⋯展開）、`r8-1seg-dark.png`（1 段）、`r8-drop-indicator.png`（拖曳指示線）、`r8-light-panel-crop.png`。
錄影：`vid5/*.webm`（拖曳＋鍵盤＋捲動）、`vid6/*.webm`（含自動捲動的完整拖曳）。

### MERGE_GATE
READY_FOR_REVIEW（本地驗證通過；未 merge、未 push；等社長驗收）

---

## 十六、R9b 輪（2026-12-08 社長裁示後重做 ③）

1. **revert**：`543326d` → revert `dd4107f`（保留歷史參考，未 reset）。
2. **merge main**：DIRRENDER＋UI-IMMERSIVE 已進 main（`8890f7a`）→ `git merge main` → **`7839b6b`，零衝突**（CCOMP 動 canvas 區、DIRRENDER 動 director 區，無重疊）。
3. **以 merge 後導演頁重做 ③**（邏輯沿 543326d；**未加 .dv3-center 修正**——沉浸式版面 `body.dv3-immersive .dv3-center{overflow:hidden;max-height:100%}` 已約束）：
   - director3.html：form → `#dv3-ccomp` host＋composer.css/js（marked/purify vendor 保留在前）
   - director3.js：mountComposer（tabs 原創/改編/直導、gen_mode 隱藏＝D7、l4=[model,submit]、kinds text、模型記憶 `reach.dv3.model`）、sendMessage(mode, s) → POST turns {text, mode, provider, model}、建議按鈕 CCP.setText＋submit、onLang→setLabels
   - app.css：移除舊 `.dv3-composer textarea/bar/.dv3-mode` 規則（避免 descendant 污染 CCP）；turn-state 樣式保留
4. **驗證**（port 35394）：
   - director：tabs=原創/改編/直導、genmode=0、l4=[model,submit]、L4 bottom 855 ≤ 900（沉浸式版面內）、docScroll=0
   - 送出：202＋body 帶 provider/model（aliyun|qwen3.7-plus）→ Mock 回覆渲染；saved=`aliyun|qwen3.7-plus`；reload 還原 label ✓
   - i18n：EN「Original/Adapt/Direct」往返 ✓
   - **四頁回歸 0 error**：/skills（ccp ✓）、/workbench（ccp ✓）、/canvas（16 nodes、合成 12 列、520px、把手 12 ✓＝R8 完好）、/director ✓
5. 截圖：`r9b-director-dark.png`（沉浸式＋composer 四層）、`r9b-canvas-regression.png`（merge 後 R8 回歸）。

### ⚠️ 截圖基線變動（先回報，未更新）
DIRRENDER 的 `tests/e2e_director_render.spec.js` 8 張 baseline（`d9dc4b5` 生成）不含 Creative Composer——director 頁對話窗格底部多出 composer 四層（高約 217px），對話區縮短。**待社長核准後重生成 baselines。**

### MERGE_GATE
READY_FOR_REVIEW（未 merge、未 push；等社長驗收＋baseline 裁示）

---

## 十七、R10 輪（2026-12-08 ③驗收通過後：導演頁 Composer 精簡）

社長裁示：精簡導演頁 Composer（原 217px），目標無附件時總高 ≤ 140px。

| # | 項目 | 實作 | 實測 |
|---|---|---|---|
| 1 | 第二層素材列 | composer.js `o.l2.hideWhenEmpty`：chips 無內容且右槽除管理鈕外無內容 → 整列 `hidden`；`setPickChip`/`setL2Right` 後重評（有附件即重現）。導演頁啟用 | l2 hidden=true ✓；skills/workbench（未啟用）l2 照舊 ✓ |
| 2 | 第一層右側工具 | `drawTools` 末尾 `toolsEl.hidden = !toolsEl.children.length`（無可見工具整槽隱藏；導演頁無 tools→不顯示） | tools hidden=true ✓；workbench genmode 1 照舊 ✓ |
| 3 | 輸入區行數 | composer.js `o.minRows`/`o.maxRows`（以 computed line-height+padding 換算 px）；導演頁 2–6 行 | 預設 ta=50px（2 行）；8 行輸入 → 125px 封頂（6 行）；清空回 2 行 ✓ |
| 4 | 總高 ≤ 140 | `#dv3-ccomp` scoped 精簡（host pad 4、ccp pad 3/10 gap 6、tab pad 2、send 30×30、ta line-height 1.35 pad 6/8）——**僅導演頁生效，他頁不受影響** | **138.2px**（dark/light/mobile 一致）✓ |

送出煙霧：202 ✓；i18n 往返 ✓；0 pageerror。四頁回歸：skills ✓、workbench（genmode/素材列照舊）✓、canvas（N24 真實點擊 → 12 列/520px，0 error；合成事件 pointerdown 偶發 flake 為既有已知問題）✓、director ✓。
截圖：`r10-director-dark.png`、`r10-director-light.png`、`r10-director-dark-mobile.png`（mobile：composer 完整、ws 內部捲動可達＝DIRRENDER 行動版堆疊既有行為）。

### 截圖基線變動清單（待核准，未更新）
`tests/e2e_director_v3.spec.js` 10 張 baseline 中，**僅 2 張受影響**（其餘 8 張視圖不含對話窗格）：
- `mobile-ws-dark-directorv3-darwin.png`
- `mobile-ws-light-directorv3-darwin.png`
（mobile-ws 顯示 #dv3-center 預設對話分頁 → 底部新增 138px composer、對話區縮短；desktop-ws-shots/script 截圖時對話分頁為 hidden，不受影響；desktop-list/mobile-side 亦不含。）

### ⚠️ 功能測試破損（NEEDS_APPROVAL，未改）
M3-05 `turn restore`（serial，非截圖）用舊選擇器 `page.fill("#dv3-input")`＋`page.click("#dv3-send")` → 元素已移除，**此測試會失敗**。建議改為 composer 對應操作（`#dv3-ccomp textarea` 填字＋點 `[data-l4='submit']`），待社長核准後一併更新。

### MERGE_GATE
READY_FOR_REVIEW（基線 2 張＋M3-05 選擇器更新待核准）

---

## 十八、R10b 輪（2026-12-08 核准後：基線＋測試選擇器更新＋全套實測）

### 1. 截圖基線重生成（已核准執行）
- 先於 pristine 狀態（fresh DB＋seedProject 後、M3-05 未跑）重生成 `-g "mobile"` → **mobile-ws-{dark,light} 位元組與原基線完全相同**（mobile 視角 center 於 fold 下，截圖本來就不含 composer）→ **基線無實質變更、未入 commit**。mobile-side 亦位元組相同。
- 教訓：基線重生成須與測試同序（screenshots 先於 M3-05 寫入）；污染狀態下重生成會產生假差異（第一次誤 regen 已還原）。

### 2. 測試選擇器更新（已核准執行）
`git grep tests/` 對 `#dv3-input`／`#dv3-send`／`dv3-mode-sel` = **0 殘留**：
- `e2e_director_r2.spec.js`：180-181、200-201、223-224、232-233、246-247 → `#dv3-ccomp textarea`＋`[data-l4='submit']`；E.1/E.2（270-271）改用 `.ccp-tab.on`（斷言語義不變：模式在輸入框上方／送出右下／nowrap／單行高）
- `e2e_director_render.spec.js`：43-44、50-51（XSS 測試恢復有效，實測通過）
- `e2e_director_v3.spec.js`：119-120、139-140（M3-05）

### 3. 附帶修正（發現於全套實測）
- **boot 競態（測試）**：`openProject()` 結尾 `switchTab("chat")`（director3.js:128）會蓋掉 boot 中點選的分頁 → v3 截圖測試改 `waitUntil: "networkidle"` 再操作（fresh DB 必現，非本輪引入）。
- **drawL2 崩潰（產品，composer.js）**：wb 的 `setL2Right` 搬入模型 chip 時清掉 manage 鈕 → R10 起 `setPickChip`/`setL2Right` 重繪 L2 時對已移除的 `data-l2="manage"` 設 hidden → TypeError → wb boot 中斷（7 個 workbench 測試失敗）。修：add/manage 鈕容錯（不存在即跳過）。**此為 R10 引入的回歸，已修**。
- **turn-state 佔位（app.css）**：空內容時 `display:none`——否則 composer 不貼工作區底（違反 R2 §八⑧，1280×800 版面驗收 778≠800）。修後 §八 18 項全過。

### 4. 全套實測（隔離 server：35396/35397/35398，獨立 data 目錄＋獨立 PostgreSQL reach_iam_e2e_ccomp_a/b/c＋REACH_MOCK_CHAT 分派表；每組乾淨 DB）

| project | 結果 | 備註 |
|---|---|---|
| setup | ✅ passed | 登入＋storageState |
| directorv3 | ✅ **6/6** | 截圖 8 張全比對通過（基線未變）＋M3-05 |
| directorv3vis | ✅ passed | |
| director-r2 | ✅ passed | §八 18 項版面＋Phase C/D/E（E.1/E.2 改用 CCP 選擇器） |
| directorrender | ✅ passed | XSS 三向量被攔（恢復有效） |
| workbench | ✅ **23/23** | 含送入 Canvas 15-18（drawL2 修復後） |
| loginwall-auth | ✅ passed | |
| fixture-probe | ✅ passed | |
| loginwall | ❌ 1 failed | **既有失敗**（684d72f 稽核：待乾淨重現；非本輪引入） |
| route-fix | ❌ 5 failed | **既有失敗**（684d72f 稽核 ROOT_CAUSE_FOUND：spec 寫死 workspace_id `w_52a5c55416`） |
| skills／canvas e2e 套件 | —（不存在） | repo 無 skills/canvas playwright project；改跑 pytest＋四頁 smoke |

- pytest（canvas＋skill）：`test_canvas.py test_canvas_projects.py test_canvas_run.py test_skill.py test_skill_detail.py test_skl01_skill_entry.py test_skl02_skill_access.py` = **55 passed**。
- 四頁 smoke（35394）：skills ccp ✓（L2/add 照舊）、workbench ccp ✓ 0 toast、canvas N24 → 12 列/520px ✓、director 138.2px/L2 隱/工具隱 ✓；**0 pageerror**。

### MERGE_GATE
READY_FOR_REVIEW（基線確認無需變更；測試選擇器已清零；既有失敗照列）
