# SKL-05-R01 關係語意規則書

> **適用版本註記（SKL-05-R03）**：檔名沿用 R01，但 §3/§3-1/§4-1/§4-2 已於 R02
> 依正式資料改寫。**現行有效**的關係判準以本檔為準；邊清單以
> `skill_relationships.json` 與 `source/relation_dispositions.json` 為準。

> 本文件固定「關係邊什麼時候可以成立」的判準，供 `docs/audit/skl05/data/review_decisions.json`
> 的每一條邊引用。規則優先於相似度分數；沒有直接原文證據者一律 `unknown` / `needs_review`。

## 0. 證據格式

每一條邊的證據必須是：

```json
{"source_path": "skill/<category>/<skill_id>/SKILL.md", "line": <int>, "quote": "<逐字原文>"}
```

驗證器要求：

1. `source_path` 存在。
2. `line` 是該檔的有效行號。
3. `quote` 完整出現在 `line` 指定的那一行（整段）。
4. `quote` 不得是「A vs B」這類合成標籤（bot 拼接的字串）。
5. 若一條陳述跨多行（例如 Markdown 換行），只採用**能單行完整回指**的那一行。

## 1. 關係型別定義

| 型別 | 成立要件 | 不成立條件 |
|---|---|---|
| `alternative` | 兩者**可互相替代**：同一任務目標、適用條件重疊、輸出契約同型；且選擇哪一個不改變「下一個階段」。 | 同管線不同階段（上游→下游）、產物型別不同、適用條件互斥 |
| `sequential` | 有**階段順序**證據：前者產物被後者當輸入，且後者在同一流程中接續前者。 | 只是兩者都能寫同一種文件（這叫 `alternative`）。 |
| `sequential/rework` | 後者發現問題後退回前者重做；證據需明示「回」「重修」等動作。 | 只是下游「可轉回」入口做核對（那是 `delegates_to`）。 |
| `prerequisite` | 後者**需要**前者產出的具體項目（不是只有「通常可」）。 | 前者說「可選」「可略」者不能當硬性前提。 |
| `composable` | 有清楚的「輸出 → 輸入」相容證據，且限制相容。 | 兩者都在同一階段產生不同產物，但不構成串接（這叫 `alternative`）。 |
| `conflicting` | 同一份輸出物被兩邊下**相反**規則（A 禁 B 必）。 | 作用在不同輸出物（不同 scope）就不是衝突。 |
| `delegates_to` | 主 Skill 明確把使用者的請求導向另一支（子能力委派）。 | 反方向、僅提及名字不算。 |
| `unknown` | 有相似度或鄰近性，但缺嚴格證據。 | — |

## 2. short-drama 主鏈（重要）

**主鏈證據**：`skill/短劇漫劇/short-drama/SKILL.md` 第 22–33 行的表格明確列出
每一階段「做什麼 → 哪一支 Skill → 產出哪一份文件」：

```
| 寫或改單集劇本 | `$short-drama-write` → `劇本.md` |
| 拆人物、造型、地點、道具 | `$short-drama-assets` → `視覺設定.md` |
| 寫資產圖片提示詞 | `$short-drama-image-prompts` → `圖片提示詞.md` |
| 做鏡頭和凍結關鍵幀 | `$short-drama-storyboard` → `分鏡.md` |
| 寫影片/時間線音樂提示詞 | `$short-drama-video-prompts` → `影片提示詞.md` |
| 實際生成媒體 | `$short-drama-produce`，先預覽，再顯式確認，最後執行 |
| 把已生產的素材剪成成片 | `$short-drama-edit` → `剪輯單.md` 與 `製作成果/成片/` |
| 審稿或校驗 | `$short-drama-review`，僅在使用者點名時 |
```

下游 Skill 是否接續上游，需要**同時**滿足「上游產物被下游當輸入」與「下游有明確接收句」。
例如 `short-drama-develop` 的「已有單集劇本：寫/改劇本交給 `$short-drama-write`」
是**轉交入口**（`delegates_to`），不是 `prerequisite` 也不是 `sequential`。

## 3. 四組 Spec 近鄰群組的判準

**與正式資料一致**（R02 修正：原版本把兩組判為 `alternative`、一組判為 `composable`，與正式資料不符）：

| 群組 | 正式資料判定 | 理由 |
|---|---|---|
| `image-hd-remaster` / `image-hd-restorer` | **不成立 `alternative`** | 任務目標不同：前者重繪（保留構圖但重新生成），後者修復放大（不改風格）；正文各自明示不適用對方場景 |
| `amano-90s-ethereal-stylizer` / `amano-style-kimono-yokai` | **不成立 `alternative`** | 一為畫線風格、一為題材，輸出層不同 |
| `cinematic-storyboard-upgrader` / `cinema-storyboard-grid-creator` | **不成立 `alternative`** | 輸出型別不同：文字分鏡升級 vs 九宮格出圖 |
| `character-headless-three-view-builder` / `character-consistency-assets` | **不建邊（子能力關係）** | 後者包含前者能力；`composable` 需「輸出→輸入契約同型」的單行可回指證據，本輪未找到，故不建邊 |

## 3-1. 31 對 Jaccard 近鄰候選的處置

每一對的處置都記錄在 `source/relation_dispositions.json`（對應 `old_number` 10、11、13、15–30、32–40）。
`alternative` 只保留兩對，且兩對都必須有**雙側**證據：

| 對 | 證據（雙側） |
|---|---|
| `image-prompt-builder` ↔ `seedream-image-prompt-builder` | 兩者的 description 都寫明「只輸出提示詞」；差異為通用 vs Seedream 專用 |
| `nanpin-duanju-bianju` ↔ `nvpin-duanju-bianju` | 兩者的 description 都寫明「短劇編劇」，輸出同型；差異為受眾分群 |

> R02 修正：`nanpin`/`nvpin` 的正式邊原本只引用男頻單側原文；`relation_dispositions.json`
> 與 `review_decisions.json` 均需能說明「同一輸出契約」。若後續無法補足雙側證據，
> 此邊應降為 `not_alternative`，不得以單側原文充當雙側證據。

不成立 `alternative` 的處置：

- 同管線不同階段 → `sequential` 或 `delegates_to`（依主入口階段表）
- 任務目標或輸出型別不同 → `pair_marked_not_alternative`（保留理由，不消失）

## 4. 不允許使用的旁證

- 詞袋 Jaccard ≥ 0.30 **不**足以證明 `alternative`。
- 只在 description 出現相同業務名詞（如「短劇」）不構成 `sequential`。
- 「XX 路由」標題不構成 `router`（至少要有「本技能負責…路由」的職責宣告）。
- 一段原文**只能作為其所屬 Skill 的證據**；跨 Skill 借用會讓驗證器的
  `evidence.ownership` 失敗（R02 新增）。

## 4-1. prerequisite 的條件作用域（R02）

每一條 `prerequisite` 都必須帶 `condition`（非空），說明「在什麼情境下才是真依賴」。例如：

| 邊 | condition |
|---|---|
| `short-drama-novel-analyze → short-drama-develop` | 僅當該專案從小説改編 |
| `short-drama-produce → short-drama-review` | 僅當使用者點名「品質複核」 |
| `short-drama-video-prompts → short-drama-produce` | 僅當鏡頭標記為 `PLAN-...` 且尚無真檔 |

`short-drama/SKILL.md:37–38` 明准依既有成果直接進入後續階段，因此**不得**把任何
prerequisite 當成全域硬阻擋。

## 4-2. trigger 語意切分（R02）

| 欄位 | 只放 | 不放 |
|---|---|---|
| `positive_triggers` | description 的「」觸發詞、`…時使用` 句、段首 `適用於/適用場景` | 風格示例（如 `ai-song-composer:68` 的「耳語→咆哮→耳語」） |
| `negative_triggers` | 段首或標題層級的「不適用/不支援」 | 段落內對單一產物的限制 |
| `scope_limits` | 局部限制（如 `short-drama:115` 的 Dashboard 限制、BGM prompt 限制） | — |

## 5. 衝突（X1 / X2 / X3）判準

| ID | 原判 | 本輪裁定 | 依據 |
|---|---|---|---|
| X1 | 真衝突 | `conditional` | A 有原文例外；B 限「4.4 使用者給參考圖」 |
| X2 | 真衝突 | `retracted_scoped` | A 限「3.3 分鏡圖提示詞」，B 限「8.1 人物資產清單」；輸出物不同 |
| X3 | 真衝突 | `retracted_scoped` | 同上 |

**「作用域不同就不算衝突」的規則**：確認衝突前必須先確認兩條規則都作用在同一份輸出物上；
若兩邊作用在不同段落／不同產物，只能列為 `conditional` 或 `retracted_scoped`，且
`verdict_reason` 必須寫出 scope 的原文位置。
