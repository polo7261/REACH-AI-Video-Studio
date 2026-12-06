# SKL-05 前置 1／2 報告

> **SUPERSEDED（SKL-05-R01）**：本檔已 SUPERSEDED。舊版 14/14 PASS 只檢查工作樹與部分欄位，不構成資料正確性證據。新驗收請見 `SKL05_R01_ROOT_CAUSE_REPORT.md`、`SKL05_R01_FINDINGS_MATRIX.md`、`SKL05_R01_VALIDATION_EVIDENCE.md` 與 `generated/registry_stats.json`。


- Candidate 基線：`a1fb154`（前置 4 交付）
- 性質：**唯讀盤點＋離線結構化＋架構分析**。未實作 Router、未改 Skill 正文、未改 `app.py`
- 驗證：`python3 tools/skl05_validate_data.py` → **14/14 PASS**（輸出見 `SKL05_VALIDATION_EVIDENCE.md`）

## 0. 原始 SPEC 核對（ATT#7 §1）

`docs/audit/SKL05_TRIGGER_EVAL_SPEC.md` 狀態仍為 `NOT_IMPLEMENTED / DEFERRED_TO_SKL05`，其「實作前置需求」共 5 項：

| # | 前置需求 | 本階段狀態 |
|---|---|---|
| 1 | 能力標籤體系（輸入／輸出型別、媒體生成與否） | **已建立**（`skill_schema.json`＋`skill_capabilities.json`） |
| 2 | 觸發條件欄位結構化 | **已建立**（`skill_triggers.json`；unknown 一律列管） |
| 3 | Skill Router | **未實作**（本階段僅交付架構提案） |
| 4 | 近鄰與衝突矩陣 | 前置 4 已交付；**本階段重新審查並修正**（X2/X3 判為非衝突） |
| 5 | 評測資料集 | 未開始（依賴前置 3） |

> 未建立重複文件：沿用原 SPEC 的六類案例定義與目錄 `docs/audit/skl05/`。

## 1. 前置 1：能力結構化

### 1.1 Schema 與欄位

24 欄位全數建立（`skill_schema.json`，draft 2020-12）。每筆 skill 另含 `needs_review_fields`，逐欄標示未證實項。

### 1.2 證據規則

- 證據格式：`source_path:line — 原文逐字片段`，驗證器會回指原檔確認該行含該片段（**2036 條，0 缺檔、0 行不符**）
- 無原文證據 → `unknown`；不得以 LLM 結論冒充規則

### 1.3 分佈

| 欄位 | 值分布 |
|---|---|
| `execution_type` | atomic 99／workflow 84／router 12／unknown 102 |
| `generates_media` | yes 40／no 53／partial 50／unknown 154 |
| `verification_status` | verified 35／needs_review 145／unknown 117 |
| 有正文顯式 `$ref` 依賴 | 16 個 skill |

**execution_type 判定規則（可覆核）**：標題含「路由／選擇器／入口」或正文明示「路由入口／負責…路由／跨階段路由」→ router；正文含 ≥6 個步驟/階段標記 → workflow；正文 <3000 字 → atomic；其餘 unknown。每筆附 `execution_type_reason` 原文行號。

### 1.4 已知限制

- `router` 12 個中，`idol-mv`、`script-writing-studio`、`absurd-urban-director` 等屬「流程內部有分派」而非頂層路由——**需人工覆核**（已列 `needs_review_fields`）。
- `generates_media` 的 154 個 unknown 未以推測補值。

## 2. 前置 2：觸發條件結構化

| 指標 | 數量 |
|---|---|
| 有正向觸發 | 187 |
| 無正向觸發（缺口） | **110** |
| 有負向觸發 | 177 |
| 無負向觸發（缺口） | **120** |
| 有前置條件 | 90 |
| 無前置條件（缺口） | **207** |
| 觸發條目總數 | 1072 |

> 與 ATT#7 提及的「91 個無邊界句／78 個無規則句」對照：本階段以更嚴格的**分項**統計得到 109 無禁止句／87 無必須句／120 無負向觸發／110 無正向觸發／207 無前置條件。差異來自統計口徑（ATT 用「邊界句／規則句」二分，本階段再細分為正向/負向觸發與前置條件），**不是矛盾**，兩組數字皆列於缺口報告。

### 缺口報告（未解項目完整列管）

`SKL05_METADATA_GAP_REPORT.md` 收錄完整清單；`skill_triggers.json` 每筆 `gap_flags` 可直接機讀。

**重要**：缺口≠「無限制」。109 個無禁止句的 Skill **不得**在 Router 中被當成「什麼都能做」；正確處理是 `unknown` → 需要委派前人工確認。

## 3. 前置 4 重新審查

| 項目 | 前置 4 結論 | 本次重審 | 變更 |
|---|---|---|---|
| 31 對近鄰候選 | 召回清單 | 詞袋 Jaccard 0.30，逐對覆核成立 | 維持 |
| 14 對真近鄰 | 真近鄰 | 讀 description 全數確認 | 維持 |
| 17 對管線階段 | 階段分工 | 以 `$ref` 與正文動作句確認，實為 **13 條 rework + 14 條 prereq** | **重分類** |
| **X1** | 真衝突 | **conditional**：A 有原文例外（「若使用者初始訊息已含背景設定，跳過背景設定問題」）；B 限定「4.4 使用者給了參考圖」 | **降級** |
| **X2** | 真衝突 | **not_conflict**：A 限「3.3 分鏡圖提示詞」、B 限「8.1 人物資產清單」 | **撤銷** |
| **X3** | 真衝突 | **not_conflict**：同上，輸出物不同 | **撤銷** |
| `short-drama` 委派邊界 | 職責重疊 | 已確認：正文「本技能負責專案初始化、跨階段路由」；子階段「明確的寫作／資產／提示詞…由對應子 skill 直接處理」 | **邊界明確** |

**本次審查結論：真實互斥規則為 0 筆**（1 筆 conditional、2 筆非衝突）。ATT#7 的質疑成立——「禁止文字排版」與「要求妝髮細節」作用於不同輸出物。

### 跨分類比對（新增）

以 description 詞袋跨分類比對（門檻 0.45）僅得 **1 筆**：`fashion-visual-mv-creator`（MV音樂）↔ `cinematic-shot-scheduler`（分鏡前期）。人工判定為**部分重疊**（前者生成 MV、後者規劃鏡頭），非近鄰替代關係 → 記錄為 `composable` 候選，未升級為 alternative。

**漏判風險聲明**：同分類 Jaccard 0.30 對中文描述召回率有限（詞袋重疊天然偏低）；本次只補了跨分類描述比對，**仍未做語意 embedding 比對**，故「14 對真近鄰」是**下界**，不是完整集合。

## 4. 工作流關係模型

`skill_relationships.json`：節點 297、邊 63（去重後）。

| 關係 | 數量 | 判定依據 |
|---|---|---|
| `sequential` | 8 | `short-drama` 主鏈各階段的 description 互指順序 |
| `sequential/rework` | 13 | 正文「交回／回 `$x`／補條目」語句 |
| `prerequisite` | 14 | 正文動作句（轉／交給／建議／點名 `$x`） |
| `delegates_to` | 7 | `short-drama` → 子階段；子階段 → 回入口校驗 |
| `alternative` | 31 | 近鄰矩陣 |
| `conflicting` | 1 | X1（conditional） |
| `unknown` | 2 | X2/X3（已判定非衝突，保留為待人工確認的弱關係） |

### 循環防護

- 循環偵測**只針對依賴型邊**（prerequisite／sequential，排除 rework）
- 結果：**0 循環**
- 設計：`rework` 是合法的回退邊（原型：`short-drama-edit`「需要補拍、重出…回 `$short-drama-produce`」），若納入循環判定會把所有真實工作流判成死循環
- 由中間階段接續、既有成果重用：`prerequisite` 只表示「通常先於」，不是硬性阻擋；Router 需允許從任意階段進入

## 5. 未解風險

| # | 風險 | 影響 | 緩解 |
|---|---|---|---|
| R1 | 中文描述詞袋比對召回有限 | 近鄰集合不完整 | 已聲明為下界；建議前置 2 補結構化 capability_tags 後重算 |
| R2 | `router` 12 個含流程內分派者 | 誤判頂層路由 | 附原文行號供覆核；Router 實作前需人工確認清單 |
| R3 | `generates_media` 154 unknown | 無法可靠判斷付費風險 | 已在 `side_effects` 保留 unknown；Router 對 unknown 一律要求確認 |
| R4 | `prerequisite` 只收 16 個 skill 的顯式 `$ref` | 大量隱含依賴未建模 | 明確標記為不完整，不以名稱推斷補足 |
| R5 | 觸發條件來自描述句擷取，非語意理解 | 可能漏掉以其他句式表達的觸發 | 全數標 `needs_review`（241/297） |

## 6. 下一步（需核准）

1. 人工覆核 `router` 12 個與 `unknown` 102 個的 execution_type
2. Router 架構定案（見 `SKL05_ROUTER_ARCHITECTURE_PROPOSAL.md`）
3. 前置 5 評測資料集（依賴 1、2）