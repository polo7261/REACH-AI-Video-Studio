# CANVAS-COMPOSER-01｜REACH AI Video Studio 智慧創作輸入框重構

## 1. 任務目標

專案路徑：

`/Users/sky/REACH-AI-Video-Studio`

將無限畫布現有輸入區重構為統一 Creative Composer，參考提供的八張 UI 截圖，整合 Prompt、Agent、模型、Skill、風格、鏡頭、參考素材與生成參數。

本次不是複製第三方平台，而是借鑑其資訊架構與操作模式，保留 REACH 品牌及既有業務架構。

## 2. 實作前稽核

先檢查：

- Canvas 現有輸入框與操作工具。
- Canvas Node 與 Edge 資料結構。
- Model Provider Manager。
- Model Capability Registry。
- CLI Provider。
- Skill Registry 與 Skill Router。
- AI Director / Agent Orchestration。
- Prompt Template。
- Asset Store。
- Generation Job Queue。
- Canvas Adopt / Bind。
- IAM 與 Project Isolation。
- 現有 UI Design Tokens。

列出既有可重用元件、缺少功能、資料契約及最小變更範圍。

不得重新開發已有的核心子系統。

## 3. Creative Composer 整體配置

採用四層輸入框。

第一層：模式切換與輔助工具。

第二層：參考素材縮圖。

第三層：多行文字輸入區。

第四層：生成控制工具列。

輸入框應整合至現有 Canvas 操作流程，不得阻擋節點拖曳、連線、框選與縮放。

優先沿用目前輸入框的錨定方式，避免同時存在兩套生成輸入介面。

## 4. Prompt Mode

第一層左側：

- 提示詞。
- Agent 對話。

第一層右側：

- 智慧引用。
- 範本。
- AI 幫寫。
- 翻譯。
- 展開編輯器。

第二層：

- 新增參考素材 SVG 按鈕。
- 圖片、影片及音訊縮圖。
- 素材刪除。
- 素材重新排序。
- 畫布節點引用。
- 專案素材庫引用。

第三層：

- 可自動調整高度的多行 Prompt Editor。
- 支援中文及英文。
- 支援長篇提示詞。
- 支援 @ 素材引用。
- 保留原始 Prompt。
- 支援 Undo / Redo。

第四層由左至右：

1. 模型選擇器。
2. 風格選擇器。
3. 鏡頭工具。
4. 自動伸展的剩餘空間。
5. 生成參數。
6. 資源或費用預估。
7. 生成按鈕。

所有操作圖示使用 SVG Icon，不使用 Emoji 替代操作圖示。

## 5. Agent Mode

切換至 Agent 對話時，保留相同輸入框尺寸、素材列及文字編輯區。

底部工具列切換為：

- 新增素材。
- 創作技能。
- Agent 選擇。
- 風格。
- 專案資產。
- 資源預估。
- 送出。

右上角提供 Agent 二次確認設定。

Prompt Mode 與 Agent Mode 分別保留各自未提交的輸入狀態，切換模式不得遺失內容。

Agent Mode 不是另一套 AI Director。

必須重用已存在的 Agent Orchestration、Skill Router 及草稿採用流程。

若現有架構尚無允許 Canvas Agent 直接生成的契約，本輪不得繞過 AI Director 或現有授權邊界。

## 6. Model Selector

模型選擇器採用浮動 Popover。

包含：

- 模型搜尋。
- 模型名稱。
- 模型 SVG 或品牌圖示。
- 模型簡介。
- 供應商。
- 地端／雲端標示。
- 支援的生成能力。
- 可用狀態。
- 目前選取標示。

模型清單必須從既有 Provider Registry 取得，不得寫死於前端。

保持已確認的 REACH 模型品牌名稱。

未來須能容納：

- Cloud API。
- ComfyUI。
- Tela Native。
- h3-ncnn-vulkan。
- CLI Provider。
- 本地及遠端 GPU Worker。

尚未正式整合的 Provider 不得顯示為可執行模型。

根據節點類型及模型 Capability，自動過濾不相容模型。

切換模型時重新驗證比例、解析度、參考素材、生成數量等控制參數，不得靜默修改使用者設定。

## 7. Style Library

參考截圖中的圖片卡片式風格選擇器。

提供：

- 全部風格。
- 我的收藏。
- 最近使用。
- 搜尋。
- 分類。
- 模型相容性。
- 風格預覽圖。
- 套用及取消套用。

建議分類：

真人劇、3D、2D、國風、動漫、Q版、遊戲、電影寫實、建築、商業攝影、復古膠片。

每項風格應包含可追蹤的 style_id、版本、描述、提示詞片段與模型相容資訊。

不得直接抓取或搬運第三方平台的風格圖片及專有資料。

優先使用 REACH 自有或已取得授權的素材。

## 8. Camera & Filter Library

鏡頭工具採用浮動圖片選擇器。

建議分類：

- 景別。
- 鏡頭焦段。
- 攝影機角度。
- 運鏡方式。
- 景深。
- 光線。
- 色彩。
- 電影濾鏡。

範例：

- 24mm 廣角。
- 35mm 電影鏡頭。
- 50mm 自然視角。
- 85mm 人像鏡頭。
- 高角度。
- 低角度。
- Dolly In。
- Tracking Shot。
- Orbit。
- 復古橄欖青灰。
- 暖金自然紀實。
- 陰鬱灰藍。
- 奶油白柔光。

需區分 Prompt-based Style、Camera Motion 與真正的影像後製 Filter。

不得將單純追加提示詞描述為已執行實際 LUT 或影片調色。

## 9. Generation Settings

生成參數以浮動面板呈現，不長期占用主輸入區。

圖片模型依能力提供：

- Aspect Ratio。
- Resolution。
- Width / Height。
- Batch Count。
- Seed。
- Steps。
- CFG。
- Negative Prompt。

影片模型依能力提供：

- Aspect Ratio。
- Resolution。
- Duration。
- FPS。
- First Frame。
- Last Frame。
- Reference Media。
- Audio。
- Camera Motion。

共用控制：

- 生成時新增節點。
- 保留參數。
- 恢復預設。
- 資源預估。

所有參數由 Provider Capability 決定是否顯示。

不可假設所有模型均支援 4K、Auto Ratio、Batch、Seed 或相同影片秒數。

不支援的參數應隱藏或停用，並提供原因。

## 10. Skill Selector

參考截圖中的技能選擇介面。

左側提供分類，中間提供技能列表，右側提供選中技能的詳細資訊。

包含：

- 全部技能。
- 我的技能。
- 收藏。
- 最近使用。
- 搜尋。
- 分類。
- Skill 描述。
- 輸入及輸出能力。
- 相依條件。
- 模型相容性。
- 執行副作用。
- 使用按鈕。

必須使用現有 Canonical Skill Registry 作為資料來源。

不得重複建立第二套 Skill Registry。

不得修改既有 skill/ 原始內容。

不得繞過 Skill Router 的 prerequisite、trigger、能力及副作用限制。

已完成的 SKL-05 必須維持完整性。

若 Skill Router 尚未提供必要的執行契約，僅完成 UI 與安全選擇機制，執行部分另行列案。

## 11. Agent 二次確認

依目前專案的授權設定管理：

- 託管模式。
- 圖片生成免二次確認。
- 音訊生成免二次確認。
- 影片生成免二次確認。
- 自動提交前等待 10 秒。
- 高資源消耗強制確認門檻。

與既有 Manual / Assist / Auto 模式進行契約對照，不新增互相矛盾的模式。

預設不得自行啟用免確認或託管。

確認規則必須由後端執行，不得只依賴前端 UI。

即使啟用託管模式，以下條件仍不得跳過：

- 缺少必要參數。
- 模型不支援。
- 使用者權限不足。
- 超出專案生成額度。
- 超出 API 費用限制。
- 超出 GPU 任務資源限制。
- 涉及未授權副作用。

冷靜期的取消必須由後端任務狀態保證，不得僅使用前端倒數計時。

若 REACH 沒有點數制度，不得為模仿參考圖而新增虛假的點數系統。

## 12. Prompt Composition

Prompt 內容應區分：

- 使用者原始提示詞。
- 參考素材。
- Style Preset。
- Camera Preset。
- Skill 指令。
- Model-specific Parameters。
- 最終 Effective Prompt。

套用風格或鏡頭時，不得永久污染使用者原始 Prompt。

使用者移除某個風格後，應能解除該風格所增加的內容。

生成前提供有效提示詞預覽。

重複套用不得造成 Prompt 不斷累積相同片段。

模型專屬參數不得錯誤傳送至不相容的 Provider。

## 13. UI / UX 規範

沿用 REACH Design System。

參考提供圖片的資訊排列，不直接複製第三方品牌與配色。

所有模型、風格、鏡頭及參數選單採用浮動 Popover 或 Drawer。

選單須：

- 自動避免超出 Viewport。
- 支援 ESC 關閉。
- 支援點擊外部關閉。
- 支援鍵盤操作。
- 支援搜尋及獨立捲動。
- 正確處理 Z-index。
- 不受 Canvas Zoom Transform 裁切。
- 不攔截無關的 Canvas 操作。

長文字、模型名稱及參數不得造成水平溢出。

輸入框在窄螢幕應自動將次要功能收納至 More Menu。

支援 Light / Dark Mode。

## 14. 架構與安全邊界

Creative Composer 僅作為統一創作入口。

不得繞過：

- Model Provider Adapter。
- IAM。
- Project Isolation。
- Job Queue。
- GPU Scheduler（若已存在）。
- Canvas Adopt / Bind。
- 版本管理。
- Asset Scope。
- Skill Execution Policy。

不得將 API Key 暴露給前端。

參考素材必須驗證專案歸屬及存取權限。

生成請求必須具有去重及重複送出防護。

生成結果使用既有節點與素材版本契約，不得直接覆蓋正式成果。

## 15. 分階段實作

P0：輸入框排列、Prompt / Agent Tabs、浮動選單、既有模型選擇及生成參數重構。

P1：參考素材、風格庫、鏡頭工具、Prompt Composition。

P2：Skill Selector 與既有 Agent 能力串接。

P3：二次確認、託管模式、資源預估及多人任務整合。

本輪先完成 As-Is 稽核及 P0 實作計畫。

若 P0 可完全透過既有 UI 元件與資料契約完成，允許範圍內實作及測試。

P1–P3 若涉及 Schema、Skill Router、IAM、GPU Scheduler 或新增後端契約，須另行提交開發計畫與授權需求，不得擅自擴大範圍。

## 16. 驗收要求

使用 Playwright 實際驗證：

- Prompt / Agent 模式切換。
- 輸入內容保存。
- 模型選擇。
- 生成參數相容性。
- 浮動選單位置。
- 長提示詞。
- 素材引用。
- Canvas 拖曳與縮放。
- 生成請求。
- 新增節點。
- 歷史成果保存。
- Dark / Light Mode。
- 桌面及行動版。
- Console Error。
- Network Error。
- 既有 Provider Regression。
- Skill Integrity。

提供改造前後截圖及測試證據。

建議分支：

`feat/canvas-creative-composer`

交付報告：

`docs/audit/canvas_creative_composer_report.md`

報告須包含 Base Commit、變更範圍、元件重用清單、未完成項目、實際測試結果與回滾方案。

禁止覆蓋其他 Agent 的未提交修改。

禁止任意變更 SKL-05、AI Director、MCP 契約與其他無關模組。

未經核准不得 merge、push 或部署。

最終目標：將 REACH 無限畫布的輸入框升級為具備統一模型選擇、素材引用、提示詞編輯與 Agent 協作能力的專業 Creative Composer。