# SKL-04 架構與相容性 Findings

> 裁決 2026-12-05 第 1、6 點。本檔記錄本輪發現但不修復的架構與相容性議題。
> **本輪只記錄，不實作**；不得標記為 PASS。

---

## ARCH-SKL-001：目前 Skill 系統尚無自動能力路由機制

- **分類**：`ARCHITECTURE_ENHANCEMENT` / `NON_BLOCKING`
- **狀態**：`RECORDED_NOT_IMPLEMENTED`
- **發現日期**：2026-12-05（SKL-04B2 驗證期間）

### 現況實作

| 機制 | 位置 | 行為 |
|---|---|---|
| Skill 選擇 | `app.py:2956` | 使用者明確指定 `st["skill"]`；需符合 `[a-z0-9\-]+` 且存在於 `_skill_dirs()`，否則清空 |
| 目錄掃描 | `app.py:419` `_skill_dirs()` | 掃 `skill/<分類>/<slug>/`，以 `meta.json` 存在為條件 |
| Prompt 注入 | `app.py:2962` `_skill_prompt()` | 讀 `SKILL.md`，去 frontmatter 後將**全文**（上限 24000 字元）注入系統提示 |
| description 消費者 | `app.py:468-472` | 僅 `/api/skills` 列表回傳，且 `tc` 優先取 `meta.json` 的 `desc_tc` |
| MCP 契約 | `reach_mcp/tools.py:397` | `skill_list` 回 `slug`/`category`/`name`/`summary`/`restricted`；`summary` 取 `meta.json`，**不讀 frontmatter description** |

### 查證結論

- **無**自動 Skill Router、無 description 語意比對、無 embedding 或相似度選取邏輯。
- `description` 僅用於 UI 顯示，不參與任何執行期選擇決策。
- SKILL.md 全文會注入 LLM，因此**新增 description 仍可能影響模型理解**——
  不得宣稱「完全沒有執行期語意影響」。

### 影響

1. 使用者需自行判斷該選哪個 Skill，無法由系統依需求推薦。
2. description 的準確性不影響觸發，但影響使用者選擇時的判斷依據。
3. 4 筆 `semantic_change` 修正了 frontmatter，但列表頁仍顯示 `meta.json` 舊值（見 UI-SKL-001）。

### 未來需求（不在本輪範圍）

- Capability Bundle 與 Skill Router 的導入需求。
- 需定義：能力標籤、觸發條件、輸入輸出契約、近鄰 Skill 區分方式。
- 評測規格見 `docs/audit/SKL05_TRIGGER_EVAL_SPEC.md`（標記 `DEFERRED_TO_SKL05`）。

---

## UI-SKL-001：列表頁與詳情頁的 description 不一致

- **分類**：`UI_INCONSISTENCY` / `NON_BLOCKING`
- **狀態**：`RECORDED_NOT_MODIFIED`（依裁決「不得擅自修改 UI 架構」）
- **發現日期**：2026-12-05

### 現象

`/api/skills` 列表的 `description.tc` 優先取 `meta.json` 的 `desc_tc`（`app.py:469`），
詳情頁的 `frontmatter.description` 為 SKILL.md 的新值。兩者不同時，UI 會顯示兩種描述。

### 受影響的 4 筆（`semantic_change=true`）

| slug | 列表頁顯示（meta.json desc_tc） | 詳情頁（frontmatter，新值） |
|---|---|---|
| `surrealist-spatial-cinema` | 一鍵生成充滿達利式的超現實主義空間藝術風格短片 | 產出…腳本、空間分鏡表、意象資產錨點文件…的完整文字方案；只負責內容創作輸出，不執行實際影片生成 |
| `script-character-portrait-builder` | 短劇劇本解析，所有對話角色全身立繪提示詞批次生成 | 解析短劇劇本，為劇本中所有對話角色與無臺詞群演…逐一產出獨立的全身立繪提示詞 |
| `ecommerce-product-graphic-suite` | 電商產品圖文整套（主圖套組或詳情頁） | 規範電商…商品主圖套組與詳情頁的設計交付標準…不執行實際圖片生成 |
| `anime-battle-action-generator` | 一句話輸出完整10秒-60秒高燃流暢打鬥無廢片 | 以國漫戰鬥爆剪剪輯邏輯…時長為 15 秒、30 秒、60 秒三種連續戰鬥段落 |

### 影響

列表頁仍顯示**正文未支持的宣稱**（「一鍵生成」、「10秒-60秒」），
與 SKL-04B2 修正後的詳情頁描述矛盾。使用者在列表頁可能誤判 Skill 能力。

### 為何不修復

- 裁決明定「不得擅自修改 UI 架構」。
- 修正需變更 `app.py:469` 的 description 來源優先序（產品契約變更），或修改 `meta.json`
  的 `desc_tc`（裁決明定「meta.json 原有 desc_tc 完整保留」）。
- 兩者皆超出本輪授權範圍。

### 建議（待裁決）

- 選項 A：調整 `app.py:469` 優先序為 `fm.description` 優先於 `meta.desc_tc`（需產品契約變更批准）。
- 選項 B：新增 `meta.json` 欄位記錄校正後描述，另行遷移（需 meta.json 變更批准）。
- 選項 C：UI 明確標示兩者來源與差異（純顯示層變更）。

---

## SKL-COMPAT-001：image-prompt-optimizer-reverse 頂層 category 相容性例外

- **分類**：`KNOWN_COMPATIBILITY_EXCEPTION`
- **處理狀態**：`DEFERRED_TO_SKL05`
- **是否阻擋本輪合併**：**否**（前提：既有行為完整保留）
- **發現日期**：2026-12-05
- **裁決**：社長 2026-12-05 採用選項 1；暫時保留原位，不遷移、不刪除、不改值

### 記錄資訊

| 項目 | 內容 |
|---|---|
| Skill | `image-prompt-optimizer-reverse` |
| 原始欄位 | `category: processor.image`（頂層） |
| 相容性依賴 | `app.py:449` `fm.get("metadata").get("category")` |
| 現行 UI 分類 | `廣告TVC`（目錄分類） |
| 遷移後風險 | `processor.image` 不屬於現有 14 個 UI 分類 |
| 可能影響 | API 分類結果與 UI 分類行為 |
| 處理狀態 | `DEFERRED_TO_SKL05` |

### 現況與風險

`app.py:463` 的分類邏輯為 `"category": meta_cat or info["category"]`——`metadata.category`
優先於目錄分類。頂層 `category` 目前**未被任何程式消費**。

若將頂層 `category: processor.image` 遷移至 `metadata.category`：

- API 的 `category` 會由 `廣告TVC` 變為 `processor.image`。
- `processor.image` 不在 14 個 UI 分類中（MV音樂／動畫動漫／旅拍生活／自媒體口播／
  電商帶貨／分鏡前期／專業影視／短劇漫劇／通用技能／電影美學／劇本喜劇／廣告TVC／
  視覺風格／遊戲運動）。
- UI 分類篩選將對該 Skill 失效。

### 本輪處置

- **不遷移、不刪除、不改值**：`category: processor.image` 保留於頂層。
- 該 Skill 的 `author` 已依裁決遷移至 `metadata.author`（非本 Finding 範圍）。
- 實測 API 分類仍為 `廣告TVC`，UI 分類行為不變。
- 最終非標準頂層欄位允許存在此 1 筆已知相容性例外；**不得為追求歸零而破壞既有行為**。

### SKL-05 候選架構設計（登記，本輪不實作）

**UI Category 與 Capability Category 的職責分離**：

| 層級 | 用途 | 現況 |
|---|---|---|
| UI Category | 使用者瀏覽與篩選（14 個分類） | 目錄名稱；`metadata.category` 可覆蓋 |
| Capability Category | 能力語意標籤（如 `processor.image`） | 無對應欄位；`processor.image` 被誤置於頂層 `category` |

兩者職責不同，不應共用同一個 `category` 欄位。SKL-05 應評估：

- 新增 `metadata.capability_category` 承載能力語意標籤。
- `metadata.category` 與頂層 `category` 專用於 UI 分類。
- 遷移策略與既有 14 個分類的相容性。

**本輪不實作**，不得提前執行 SKL-05。

---

## SKL04C-F01：image-prompt-optimizer-reverse 頂層 category 遷移會造成分類失效

> 本 Finding 已被 `SKL-COMPAT-001` 取代（社長 2026-12-05 裁決採用正式 ID 並定為
> `DEFERRED_TO_SKL05`）。以下為原始分析記錄，保留供追溯。

- **分類**：`COMPATIBILITY_DEPENDENCY` / `NON_BLOCKING`
- **狀態**：`SUPERSEDED_BY_SKL-COMPAT-001`
- **發現日期**：2026-12-05

### 現象

`skill/廣告TVC/image-prompt-optimizer-reverse/SKILL.md` 頂層有 `category: processor.image`。

`app.py:449` 只讀 `fm["metadata"]["category"]`（巢狀），頂層 `category` 目前**未被任何程式消費**。

### 為何不遷移

若將頂層 `category` 搬入 `metadata.category`：

- `app.py:463` 的 `"category": meta_cat or info["category"]` 會改為 `processor.image`。
- `processor.image` 不在 14 個既有分類中（MV音樂／動畫動漫／旅拍生活／自媒體口播／電商帶貨／分鏡前期／專業影視／短劇漫劇／通用技能／電影美學／劇本喜劇／廣告TVC／視覺風格／遊戲運動）。
- 該 Skill 的分類會由「廣告TVC」變為無效值，UI 分類篩選失效。

屬**行為變更**（產品契約變更），依裁決「如有相容性依賴，先建立 Finding ID，提出相容性方案，不得直接搬移」。

### 相容性方案（待裁決）

- 選項 A：遷移並將值改為合法分類（`廣告TVC`）——但會丟失原始值 `processor.image`。
- 選項 B：遷移並保留原值，另增 `metadata.category_legacy: processor.image`。
- 選項 C：不遷移，維持現狀（目前無程式消費，不影響功能）。
- 選項 D：待 Cangjie 重新蒸餾時以新的分類體系處理。

### 目前處置

保留頂層 `category: processor.image` 不動。已驗證：遷移後 API 的 `category` 仍為「廣告TVC」，
26 筆遷移對 API 行為零變更。

---

## SKL04B2-F01：manga-male-lead-profiler 原始正文含 HTML 實體殘骸

- **分類**：`DATA_QUALITY` / `NON_BLOCKING`
- **狀態**：`RECORDED_NOT_FIXED`

### 現象

L5 `skill_description: &gt;` 的 `&gt;` 是 HTML 實體殘骸（應為 `>`），
造成 `yaml.safe_load` 回 `ScannerError`（while scanning an anchor）。

### 影響

- 原始正文**不是合法 YAML**，無法獨立解析。
- 裁決驗收項「原始 YAML 正文仍可獨立解析」因此不成立。
- 正文 SHA256 不變、鍵值不變等其餘驗收項仍成立。

### 為何不修復

依裁決「不得修改無關正文」，修復 L5 會改變正文（違反 SHA256 不變要求）。

### 建議

若未來需讓正文可獨立 YAML 解析，須另行批准修改 L5（屬正文變更）。

---

## SKL04B2-F02：manga-male-lead-profiler 原檔鍵值結構扁平且含重複鍵

- **分類**：`DATA_QUALITY` / `NON_BLOCKING`
- **狀態**：`RECORDED_NOT_FIXED`

### 現象

`params_sdxl` / `params_flux` 的子項縮排為 0（與父鍵同級）：

```
params_sdxl:
sampler: "DPM++ 2M Karras"
steps: 40          ← 應為 params_sdxl 的子項
...
params_flux:
steps: 28          ← steps 重複出現
```

### 影響

若未來以 YAML 解析正文：
- `steps` 會被後者（28）覆寫，前者（40）遺失。
- `params_sdxl` / `params_flux` 成為空值。

### 為何不修復

依裁決「不得修改無關正文」。

### 建議

需另行批准結構化修正（屬正文變更），或由 Cangjie 重新蒸餾時一併處理。
