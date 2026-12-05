# SKL-05 Trigger 評測規格（未實作）

> **狀態：`NOT_IMPLEMENTED` / `DEFERRED_TO_SKL05`**
>
> 本規格為 SKL-04B2 期間依裁決 2026-12-05 第 1 點 C 整理的**未來評測規格**。
> 目前系統**沒有**自動 Skill Router（見 `SKL04_FINDINGS.md` §ARCH-SKL-001），
> 因此本規格**無法在現有架構下執行**，不得標記為 PASS，不得假造測試結果。

---

## 前提：為何現在不能執行

| 現況 | 說明 |
|---|---|
| Skill 選擇 | 使用者明確指定（`app.py:2956` 驗證 slug 格式與存在性） |
| description 用途 | 僅 UI 顯示，不參與任何選取決策 |
| 自動 Router | **不存在** |
| 能力標籤 / 觸發條件 | **未定義** |

「Trigger 命中與否」需要一個能依需求選取 Skill 的機制。在該機制實作前，
以下六類案例**沒有可測目標**。

---

## 評測案例分類

### 1. 正向 Trigger

需求符合 Skill 實際能力。

- **輸入**：使用者需求描述。
- **預期**：選取該 Skill。
- **範例**（以 SKL-04B2 修正後的能力為準）：
  - `surrealist-spatial-cinema`：「給我一個達利式夢境空間的分鏡腳本與提示詞」→ 應命中
  - `script-character-portrait-builder`：「幫劇本裡所有角色（含路人）出立繪提示詞」→ 應命中

### 2. 負向 Trigger

需求超出 Skill 支援範圍。

- **預期**：不選取該 Skill，或明確說明不適用。
- **範例**：
  - `surrealist-spatial-cinema`：「直接生成一支達利式短片」→ **不應命中**
    （正文 L3「只負責」內容創作輸出，不執行實際影片生成）
  - `ecommerce-product-graphic-suite`：「幫我生成這組電商主圖」→ **不應命中**
    （正文 L3 為設計交付標準規範，不執行實際圖片生成）
  - `anime-battle-action-generator`：「做一段 10 秒打鬥」→ **不應命中**
    （正文僅支持 15／30／60 秒）

### 3. 近鄰 Trigger

需求與相鄰 Skill 高度相似，需區分能力、輸入輸出及使用邊界。

- **預期**：選取正確者，且能說明區分依據。
- **已知近鄰群組**（待 SKL-05 完整盤點）：
  - `image-hd-remaster`（重繪，保留構圖但重新生成）vs `image-hd-restorer`（修復放大，不改風格）
  - `amano-90s-ethereal-stylizer`（黑底金線／白底墨線）vs `amano-style-kimono-yokai`（和服妖異題材）
  - `cinematic-storyboard-upgrader`（升級分鏡）vs `cinema-storyboard-grid-creator`（產出九宮格）
  - `character-headless-three-view-builder` vs `character-consistency-assets`（Mode 2 無頭三格）

### 4. 組合 Trigger

單一需求需要多個能力共同完成。

- **預期**：識別需多個 Skill 協同，或明確說明需分階段處理。
- **範例**：「把這段劇本做成短劇」可能需要
  `ai-film-script-builder` → `cinematic-storyboard-upgrader` → `premium-short-drama-director`。

### 5. 衝突 Trigger

不同 Skill 的規則或能力要求互相矛盾。

- **預期**：偵測衝突並要求使用者裁決，不得靜默選一個。
- **待盤點**：SKL-05 須先建立 Skill 間規則衝突矩陣
  （例如「禁止形容詞」vs「鼓勵風格詞彙」類的規則衝突）。

### 6. 未命中 Trigger

沒有適合的 Skill。

- **預期**：**不得強制選擇**；應明確說明無適用 Skill。
- **重要性**：避免幻覺式推薦——SKL-04B2 已修正 4 筆過度宣稱能力的 description，
  Router 不得重蹈覆轍。

---

## SKL-05 實作前置需求

1. **能力標籤體系**：為每個 Skill 定義結構化能力標籤（輸入型別、輸出型別、媒體生成與否）。
2. **觸發條件欄位**：將 `description` 中的觸發條件結構化（目前為自由文字）。
3. **Skill Router**：依需求選取 Skill 的機制（規則式或語意式）。
4. **近鄰與衝突矩陣**：盤點全部 297 個 Skill 的近鄰關係與規則衝突。
5. **評測資料集**：為六類案例各建立具名測試案例（含預期答案與理由）。

## 與 SKL-04 的關係

SKL-04（本輪）完成的是**資料標準化**：frontmatter 合法化、name 對齊、
description 依證據重建、來源保存。這是 SKL-05 Router 的**輸入品質前提**——
Router 的準確度上限受限於 description 與能力標籤的品質。

SKL-04 **不實作** Router，**不執行**本規格的評測。
