# 變更紀錄

## 0.2.2（2026-12-04）

目標：符合官方 Skill 規格，Claude 可直接上傳安裝。

- **frontmatter**：`namespace`、`title`、`version` 移入 `metadata`；頂層只留 `name`、`description`、`metadata`，通過官方 `quick_validate`。
- **腳本路徑**：所有指令改用 `"$SKILL_DIR/scripts/blocking.py"` 絕對路徑，不再依賴工作目錄；補首次安裝相依與自檢指令。
- **流程對齊**：SKILL.md 補 T6（4–6 秒預覽、人工驗收後才可採用至 Canvas），與 `workflows/topdown-blocking.yaml` 一致。
- **移除 README.md**：安裝與自檢說明併入 SKILL.md。
- 計畫檔格式（`plan.schema.json`）不變，0.2.1 計畫檔可直接沿用。

## 0.2.1（2026-12-03）

目標：讓影片模型讀得懂調度內容。

- **影片提示詞改為攝影機視角的時間敘事**：不再輸出歸一化座標、角度數字與色碼；改寫成「畫面左／右側、近景／遠處、面向鏡頭／背對鏡頭、抵達某地標」，依時間分段，停頓與原地轉身也會描述。
- **A／B 兩種模式**：`video-prompt-A.txt`（多參考圖）與 `video-prompt-B.txt`（首幀圖，標註圖不送入影片模型）；新增 `references/model-capabilities.md` 能力表與 4–6 秒測試流程。
- **修正矛盾**：SKILL.md 參考圖優先順序原本把軌跡圖排第一，與 integration.md 的首幀規則衝突；改為依模式決定。
- **出圖**：新增 PNG（多數影片 API 不收 SVG）；疊加 A–H × 1–8 座標格；路點改標編號（同位置連續路點合併為 2-3）；圖上不再標秒數小字；終點加箭頭；攝影機扇形改畫在人物下層；圖例只放色塊與人名。
- **輸出 `clean.png`**（與輸入底圖完全相同）與 `waypoints.md` 路點時間表；新增 `describe` 指令。
- **計畫檔**：新增選填 `landmarks`（有名字的位置）與路點 `action`（抵達時的動作）。
- **配色**：改為綠、藍、紅、黃、紫、洋紅（去掉易混淆的青、橘）。**不相容**：0.2.0 計畫檔需更新色碼，`validate` 會提示正確值。
- **驗證**：改用例外而非 assert，`python -O` 下仍會驗證。
- 測試由 5 個增至 13 個。
