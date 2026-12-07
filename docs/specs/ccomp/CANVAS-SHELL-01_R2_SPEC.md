# CANVAS-SHELL-01 R2｜既有無限畫布 Layout 與 Composer 定位改造

## 1. 專案

REACH AI Video Studio

`/Users/sky/REACH-AI-Video-Studio`

## 2. 本次修正重點

根據現有 REACH 無限畫布截圖，系統已經具備節點選取、提示詞編輯器、模型選擇、風格、鏡頭及生成控制功能。

因此，本次不得重新開發第二套 Composer。

應直接重用現有 Canvas Editor / Creative Composer，調整其 Layout、定位、顯示狀態與使用者操作行為。

目標為沉浸式全螢幕無限畫布。

## 3. 移除全域 App Shell

進入 Canvas Route 後：

- 完全撤除左側全域 Sidebar。
- 移除全域 Sidebar 預留寬度。
- 移除一般後台頁面的 Header 高度占用。
- 移除外圍 Margin、Padding、Max-width。
- 畫布使用完整 viewport。
- 不得留下空白側欄或空白頂部區域。
- 畫布點陣背景延伸至全部可用空間。

建議使用 100dvh 與完整 viewport 定位。

瀏覽器本身的工具列不在改造範圍內。

其他 REACH 頁面維持原有 Layout。

## 4. 左上角 Project Toolbar

建立浮動於畫布上的精簡工具列。

排列順序：

首頁 SVG 按鈕 → 專案名稱／下拉選單 → 分享 → 更多選單 → 儲存狀態。

保留現有畫布切換功能。

首頁按鈕必須能返回 REACH 首頁。

專案下拉選單及更多選單依既有功能提供：

- 專案列表。
- 畫布切換。
- 專案資源。
- 畫布設定。
- 重新命名。
- 移動至資料夾。
- 刪除專案。

尚未實作的功能不得製作無效按鈕，也不得假造 API。

刪除專案必須沿用既有權限及確認機制。

## 5. 右上角功能

保留並重新配置既有操作：

- 執行整條流程。
- 合成分鏡。
- 語言切換。
- 主題切換。
- 使用者帳號。

必要時使用浮動工具列或 More Menu。

不建立占據畫布高度的全寬 Header。

## 6. 左下角 Creative Composer Dock

將現有中央下方的節點提示詞編輯器，重新定位至畫布左下角。

不重新建立 Editor。

不得複製現有 Prompt Editor、Model Selector、Generation Settings 或其他已完成元件。

建議配置：

- Left：16px。
- Bottom：16px。
- Width：依 viewport 自適應，桌面預設可評估 480–560px。
- Max-height：不得超出可用 viewport。
- 支援收合、展開。
- 收合後僅顯示 Agent 入口。
- 不受 Canvas Zoom Transform 影響。

上述尺寸為建議值，依實際畫面驗證調整。

Composer 不應隨畫布節點一起縮放或移動。

## 7. Composer 共用模式

同一個 Composer 應依目前畫布選取狀態切換上下文。

### A. 未選取節點

顯示專案級 Agent 創作入口。

可輸入自然語言創作需求，並依既有 Agent 契約使用 Skill、風格及專案素材。

若 Agent 尚未具備建立節點的安全契約，本輪僅提供既有能力，不得自行繞過權限或自動建立工作流程。

### B. 選取文字節點

沿用目前文字節點編輯器：

- 提示詞。
- LLM 模型選擇。
- 文字生成。
- 劇本、分鏡或提示詞等既有功能。

### C. 選取圖片節點

沿用圖片節點現有功能：

- 圖片 Prompt。
- 參考素材。
- 模型。
- 風格。
- 鏡頭。
- 生成參數。

### D. 選取影片節點

沿用影片節點現有功能：

- 影片 Prompt。
- 首幀。
- 尾幀。
- 參考素材。
- 影片模型。
- 運鏡。
- 時長及生成設定。

### E. 選取音訊節點

沿用音訊節點現有功能與模型設定。

### F. 多節點選取

若現有 Canvas 已支援多選，評估將選取節點作為 Agent 上下文。

不得將多選操作直接等同於授權批次修改或生成。

## 8. Prompt / Agent Tabs

Composer 頂部提供：

- 提示詞。
- Agent 對話。

重用 CANVAS-COMPOSER-01 已完成或正在開發的元件。

不得另建互相衝突的 Composer。

切換節點時：

- 正確載入該節點的 Prompt、Model、References 與 Generation Parameters。
- 保護未提交的編輯內容。
- 不得將 A 節點的設定錯誤寫入 B 節點。
- 不得因收合 Composer 而遺失草稿。
- 不得因 Canvas Zoom、Pan 或重新渲染而重置輸入欄。

切換模式不得擅自提交生成任務。

## 9. 底部中央工具列

將目前底部中央的大型操作提示區改為精簡浮動工具列。

優先保留及整合既有功能：

- 新增節點。
- 搜尋節點（若已有）。
- 選取工具。
- 框選。
- 平移。
- 自動排列（若已有）。
- 快捷鍵說明。

使用 SVG Icon 及 Tooltip。

目前長篇操作說明改放至 Help Tooltip 或快捷鍵說明面板，不長期占據畫布。

## 10. 右下角 View Controls

將現有左下角縮放控制移至右下角：

- Fit View。
- Zoom Out。
- Zoom Percentage。
- Zoom In。
- Minimap（若已有）。

確保 View Controls 不與左下 Composer 或底部工具列重疊。

## 11. Canvas Overlay Architecture

檢查既有 Canvas DOM 與 Transform 架構。

建議區分兩個層級：

```text
Canvas Immersive Shell
├── Canvas Stage
│   ├── Grid Background
│   ├── Node Layer
│   ├── Edge Layer
│   └── Selection Layer
└── Screen-space UI Overlay
    ├── Project Toolbar — Top Left
    ├── Action Toolbar — Top Right
    ├── Existing Creative Composer — Bottom Left
    ├── Canvas Tool Dock — Bottom Center
    └── View Controls — Bottom Right
```

Canvas Stage 負責世界座標及 Zoom / Pan。

Screen-space UI Overlay 負責固定於螢幕座標的操作元件。

Overlay 空白區域不得攔截 Canvas Mouse Events。

Composer、Toolbar、Popover 及 Dialog 等互動區域應正確接收 Pointer Events。

保留現有節點位置、連線及畫布 viewport 資料契約。

## 12. Agent 展開面板

左下 Composer 可收合為 Agent 按鈕，也可展開為較大的創作／對話面板。

若已有 Skill Selector、Agent Selector 或對話元件，優先重用。

展開時可包含：

- Skill 分類。
- Agent 對話紀錄。
- 專案素材。
- Prompt Editor。
- 模型選擇。
- 生成參數。

此面板應浮於畫布之上，不重新建立永久左側 Sidebar，不壓縮畫布容器。

本輪優先完成既有元件定位與收合狀態，完整 Agent 新功能另行評估。

## 13. 視覺規範

- 保留 REACH 品牌、色彩及 Design Tokens。
- 同時支援 Light Mode 與 Dark Mode。
- 不使用參考平台的品牌名稱、Logo 或專有素材。
- 所有固定工具列保持精簡。
- 畫布為畫面主體。
- 不新增大量卡片或重複外框。
- 所有浮動選單正確處理 Z-index、Viewport 邊界及鍵盤操作。
- 不得遮擋生成結果或重要節點操作。

## 14. 嚴格範圍限制

本輪以 UI Layout、既有元件重用及必要的上下文狀態管理為主。

禁止：

- 重建 Creative Composer。
- 重建 Model Provider。
- 重建 Skill Registry。
- 修改已結案 SKL-05。
- 擅自改動 Skill Router 契約。
- 修改資料庫 Schema。
- 修改 MCP 契約。
- 修改 AI Director 草稿採用規則。
- 破壞 Canvas Adopt / Bind。
- 破壞 Node / Edge 資料格式。
- 破壞 IAM 與 Project Isolation。
- 覆蓋其他 Agent 正在開發的成果。

若發現必要功能尚未具備，列為 GAP，不得假造已完成能力。

## 15. 實作與測試

先進行唯讀 As-Is 稽核，確認現有 Canvas Editor、Composer、App Shell、Toolbar、Zoom Controls 的實際檔案位置。

以最小變更方式完成本輪 UI 改造。

使用 Playwright 驗證：

1. Canvas 進入沉浸式模式。
2. 全域 Sidebar 完全撤除。
3. 畫布填滿整個 viewport。
4. 左上首頁按鈕及專案選單正常。
5. 左下既有 Composer 正常停靠。
6. Composer 不隨 Zoom / Pan 移動。
7. Prompt / Agent 切換正常。
8. 不同節點載入各自設定。
9. 節點切換不造成資料覆寫。
10. Composer 收合及展開正常。
11. 新增、刪除、拖曳、連線、框選正常。
12. 執行整條流程及合成分鏡正常。
13. 右下縮放控制正常。
14. 重新整理後畫布狀態正常。
15. 返回首頁後全域 Layout 恢復。
16. Light / Dark Mode 正常。
17. 不出現水平溢出與 Console Error。
18. 其他頁面無 Regression。

驗證解析度至少包含 1280×800、1440×900、1920×1080、2560×1440。

## 16. 交付

建議分支：

`feat/canvas-immersive-shell`

若同一任務分支已存在，先確認其狀態再決定是否沿用，不得盲目建立重複分支。

報告：

`docs/audit/canvas_immersive_shell_report.md`

提供：

- Base Commit。
- 原始碼稽核結果。
- 既有元件重用清單。
- 修改檔案及範圍。
- 改造前後實際截圖。
- Playwright 測試證據。
- Regression 結果。
- 尚未完成的 GAP。
- 回滾方案。
- MERGE_GATE：READY_FOR_REVIEW / BLOCKED。

本輪允許範圍內實作與測試。

未經核准不得 merge main、push 或部署正式環境。

最終要求：

畫布是一整片，左上角為專案導航，左下角為既有 Agent / Prompt 編輯器，底部中央為節點工具，右下角為畫布視圖控制。

禁止為了調整版面而重複開發已存在的功能。