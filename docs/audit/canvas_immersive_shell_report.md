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
