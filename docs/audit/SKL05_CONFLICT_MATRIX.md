# SKL-05 前置 4 — Skill 規則衝突矩陣（CONFLICT_MATRIX）

- 產出日：2026-12-06
- 依據：`docs/audit/SKL05_TRIGGER_EVAL_SPEC.md` 六類案例第 5 類「衝突 Trigger」——「不同 Skill 的規則或能力要求互相矛盾，應偵測衝突並要求使用者裁決，不得靜默選一個」
- 性質：**唯讀盤點**。未修改任何 Skill、未改 `app.py`、未實作 Router

## 方法

1. 從 297 個 SKILL.md 正文抽取規則句（含 必須／一律／禁止／不得／只能／務必／嚴禁）→ 219 個 Skill 有規則句
2. 跨 Skill 配對：A 的「禁止 X」vs B 的「必須 X」
3. 取「對象詞」，僅在**共享 ≥3 字前綴**時列為候選（避免泛詞誤配）
4. 粗篩 269 筆 → 精篩 **9 筆** → 逐筆讀原文語境人工判定

## 精篩 9 筆的判定結果

| # | A（禁止方） | B（要求方） | 判定 | 理由（原文語境） |
|---|---|---|---|---|
| C1 | `cel-shaded-pv-director`「不得先問序號…」 | `boarding-pass-travel-transition`「必須要求上傳角色卡」 | **假陽性** | 對象不同：一談「問序號」、一談「上傳角色卡」 |
| C2 | `toy-figure-animator`「收到圖片後第一件事，一次性問完前置資訊，**不得先分析手辦**」 | `y2k-jelly-aesthetic-director`「**必須先分析**，再原創轉化」 | **潛在真衝突（不同情境才不衝突）** | A 是手辦實物照片，B 是參考圖風格轉化。若 Router 讓兩者同時生效（同一張參考圖走兩條路），規則直接互斥 |
| C3 | `viral-script-architect`「禁止輸出：創作分析／爆款邏輯／人物弧光說明…」 | `female-drama-character-visual-developer`「每個主要角色必須輸出：…」 | **假陽性** | 禁止清單是「分析類文字」；要求的是「角色視覺資產」，不同對象 |
| C4 | `viral-script-architect`「禁止輸出分析」 | `ai-model-talkshow-producer`「必須輸出…」 | **假陽性** | 同上，對象不同 |
| C5 | `viral-script-architect`「禁止輸出分析」 | `dark-doll-horror-director`「必須輸出…」 | **假陽性** | 同上 |
| C6 | `viral-script-architect`「禁止輸出分析」 | `y2k-jelly-aesthetic-director`「必須包含…」 | **假陽性** | 同上 |
| C7 | `boarding-pass-travel-transition`「**不得單獨生成 BGM**…」 | `glass-crystal-dream-video`「產品資產**必須單獨生成**」 | **假陽性** | 單獨生成的是「資產」vs「BGM」，對象不同 |
| C8 | `surrealist-visual-intro`「提示詞**嚴禁包含**任何動態、運鏡、時間性描述；任何字型設計、文字排版、標題設計」 | `y2k-jelly-aesthetic-director`「提示詞**必須包含**：身份／髮型／妝容…」 | **潛在真衝突（同為提示詞）** | 兩者都在約束「提示詞內容」。A 禁文字排版元素（因為是**片頭字幕／字效**場面），B 要求妝髮細節（**人物造型**場面）。同題不同用途→**只有被 Router 同時混用時才炸** |
| C9 | `surrealist-visual-intro` 同上 | `realistic-beauty-product-review`「必須包含…」 | **潛在真衝突（同為提示詞）** | 同上模式 |

## 真衝突候選（需 Router 裁決）— 3 筆

| ID | Skill A | Skill B | 衝突軸 | 處置建議 |
|---|---|---|---|---|
| **X1** | `toy-figure-animator` | `y2k-jelly-aesthetic-director` | **前置流程順序**：先問資訊 vs 先分析再問 | Router 不得同時啟用；若需求跨兩者（手辦×Y2K 風格），須明確走一條並在輸出中聲明採用的流程 |
| **X2** | `surrealist-visual-intro` | `y2k-jelly-aesthetic-director` | **提示詞禁用項 vs 必填項** | 兩者產物型別不同（片頭字效 vs 人物造型）；Router 須先判定「本次產物是字效還是造型」再選 |
| **X3** | `surrealist-visual-intro` | `realistic-beauty-product-review` | **提示詞禁用項 vs 必填項** | 同上；產品測評屬實拍質感，與片頭抽象設計不相容 |

**共同模式**：真衝突全部來自**兩個 Skill 對「同一份輸出物」（提示詞／前置問答）下了相反規則**，而不是世界觀或題材差異。這是 Router 最容易踩的雷——它天然會想把「夢核片頭」＋「Y2K 人物」這類**風格標籤**疊加。

## Router 需要的衝突防護（規格建議，未實作）

1. **每 Skill 標記「輸出契約」**：本 Skill 產出什麼（提示詞／腳本／資產／影片），以及對該產物的**禁用項**與**必填項**。
2. **多 Skill 疊加前做契約交集檢查**：同產物出現「禁 A」與「必 A」→ 直接拒絕組合並要求使用者裁決（spec 第 5 類預期行為）。
3. **風格類 Skill 不等於可疊加**：`surrealist-visual-intro`／`y2k-jelly-aesthetic-director` 這類「視覺風格」Skill 最容易被當成濾鏡疊加，需明確限制「一次只用一條風格線」。
4. **前置流程類衝突（X1）比分詞衝突更隱蔽**：它是「先分析」vs「先問」的**執行順序**差異，字面不同詞卻互斥，規則式比對抓不到全貌。

## 限制

- 只比對「禁 A / 必 A」同一對象詞的模式；**同向規則的語意衝突**（例如兩者都要求「先確認」但確認清單不同）未偵測。
- 未處理「範圍衝突」（A 禁絕對、B 允許例外）。
- 未做跨分類的題材級衝突盤點（例：多個「禁止寫實風格」的動畫 Skill 與「實拍質感」類 Skill 互相衝突）——此類靠能力標籤（前置 1/2）列出「風格屬性」後才能系統化檢查。
