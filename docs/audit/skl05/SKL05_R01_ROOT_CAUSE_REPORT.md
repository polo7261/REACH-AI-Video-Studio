# SKL-05-R01 根因分析報告

> **適用版本註記（SKL-05-R03）**：本文件記錄 **R01（c493489）** 的狀態，其中的
> 「29 項檢查／20 個負向測試」屬該版本事實。**現行版本已為 R02**（42 項檢查、
> 24 個負向測試、24/24 PASS）。本文件保留供追溯，不得作為現行驗收依據；
> 現行索引見 `README.md`，現行數據見 `generated/registry_stats.json`。

- 任務：SKL-05 前置 1／2 退修（資料完整、語意、驗證器與工程生成流程修復）
- Base：`a1fb1545fb7edfd83fd6f91b02710aa0d56529ad`
- Rejected Candidate：`4d003af163dec4da9d864f5449edb8cd445d8c99`
- 稽核證據：`codex-audits/skl05-pr01-independent-audit-2026-12-06.md`（本輪自 `/private/tmp` 歸檔）
- 任務性質：**修資料與驗證器**，不是 Router 開發。

## 0. 結論摘要

| 面向 | Rejected Candidate (`4d003af`) | R01 修復後 |
|---|---|---|
| 關係邊 | 63 條；31 條 `alternative` 全錯 | **32 條唯一邊**，全部有逐字原文證據；31 對候選逐對重判 |
| 關係分類統計 | 報告 76 vs JSON 63 | **由 builder 自動生成**，報告與 JSON 同源 |
| `execution_type` | router 12（4 筆整筆 verified） | **router 3**（全部有「本技能負責…路由」原文）；atomic 65 / workflow 174 / unknown 55 |
| `verification_status` | verified 35 / needs_review 145 / unknown 117 | **verified 0 / needs_review 296 / unknown 1**：沒有任何人工審查簽核，不宣稱 verified |
| 媒體能力 | `unknown` 154，`side_effects` 全空 | **media 分離建模**：`no` 220 / `partial` 27 / `unknown` 48 / `yes` 2；`side_effects.unknown` 60 筆 |
| 危險副作用 | 可自動執行 | 未知副作用一律 `blocked_unverified`；**沒有任何人工審查簽核，因此 297 筆全部不可自動執行** |
| 觸發誤判 | ai-song-composer / fashion-mv 等 | 只採 description 的「」觸發詞與適用句；`fashion-visual-mv-creator` 第 488–489 行的「需要追問」情形已不再當成正向觸發 |
| 驗證器 | 14/14 假綠燈（只查工作樹） | **29 項檢查**：Git tree 差異、逐檔 hash、Schema、逐字證據、狀態轉換、循環、統計一致、執行資格；20 個隔離負向測試全部被拒絕 |
| 可重現性 | 一次性腳本、直接改 JSON | **Extractor → review_decisions → Builder → Validator** 四段分離，`--check` 可驗證零 drift |

---

## 1. 缺陷根因（依 Codex 的 F1–F6）

### F1：31 筆 `alternative` 全部引用 `SKL05_NEIGHBOR_MATRIX.md:1`

**根因**：前置 4 產出的 31 對 Jaccard ≥ 0.30「鄰近候選」被直接搬成 registry 的 `alternative` 邊，
且合成「A vs B」字串沒有任何 Skill 原文；只有 `source_path:line` 欄位，沒有 `quote` 驗證。
`SKL05_NEIGHBOR_MATRIX.md:1` 是標題，所以 31 條邊的證據全部失效。

**修復**：
- 移除全部 31 條 `alternative`；改以「同任務目標、同輸出契約、適用條件重疊」三個條件逐對重判。
- 大量對子降級：同一 short-drama 主鏈的階段（`short-drama-storyboard` ↔ `short-drama-write` 等）不再列 `alternative`；
  `dongtai-man-*` 系列屬互補寫作階段；`feature-film-writer` / `short-film-writer` 片長規模不同。
- 只有兩對成立並保留 `alternative`：
  - `image-prompt-builder` ↔ `seedream-image-prompt-builder`（都是只輸出提示詞；差別是通用 vs Seedream 專用）
  - `nanpin-duanju-bianju` ↔ `nvpin-duanju-bianju`（同型任務，受眾分群）
- 其餘 36 對轉為 `triples_not_alternative`，附**理由**，不冒充關係邊。

### F2：報告加總 76，實際 63

**根因**：統計由手動編輯 Markdown；`rework` / `prerequisite` / `delegates_to` 的計數口徑在不同文件被改了三次，
但 JSON 從未重算；另把「双分类」誤當成「雙向邊」計數。

**修復**：統計升格為**單一來源** `generated/registry_stats.json`，由 `tools/skl05_build_registry.py` 從
`review_decisions.json` 計算；同一份 stats 生成 Markdown。另外在 stats 內明列：

- `unique_edges`：`(from, to, type, subtype)` 去重後的計數
- `by_type`：唯一邊依型別的計數
- `by_subtype`：子型別（`rework`）
- `bidirectional_pairs`：同端點、同型別、對向都存在的對子
- `raw_edge_entries`：未去重前的條目數

`validate_data.py` 會重跑 builder `--check`；若 Markdown 與 JSON 不一致必敗。

### F3：154 筆 `generates_media=unknown` 的 `side_effects` 全空

**根因**：`generates_media` 與「副作用」被當成同一個欄位；無媒體生成 = 無副作用。
但 `short-drama` 會建立配置、目錄、啟動 Dashboard，`short-drama-*` 會執行 Python 腳本、
`canghe-seedance-video` 需要 API key。

**修復**：新增三個獨立通道：

| 欄位 | 說明 |
|---|---|
| `media_capability` | `yes` / `partial` / `no` / `unknown`；只在「可執行生成工具」時為 yes/partial |
| `io_capability` | `read` / `write` / `external_api` / `project_state` 四種，各自 present / absent / unknown |
| `side_effects` | `gpu` / `paid` / `unknown` 三種旗標 |

`side_effects.unknown` 為 `present` 的 Skill 在 `execution_gate` 一律 `blocked_unverified`。
`short-drama` 這類有腳本或外部 API 的 Skill 會被標出 unknown，即使它 `media_capability=no`。

### F4：router 誤判、verified 失守

**根因**：「正文有流程步驟或分類標題」被當成 router。`short-drama-*`、`ugc-video-sales-script`、
`absurd-urban-director`、`japanese-blues-aesthetic-director` 等都被誤判。
另外 4 筆 `router` 被整筆標 `verified`，但 `needs_review_fields` 根本沒列 `execution_type`。

**修復**：
- `execution_type` 只看「本技能負責 / 本檔案只負責 / 只負責 … 路由」的宣告；只有 3 筆成立：
  `short-drama`（本技能負責專案初始化、跨階段路由）、`script-writing-studio`（本檔案只負責路由、導航）、
  `cinematic-travel-vlog-maker`（只負責路由、分配、門禁）。
- router 一律不得 `verified`（`needs_review_fields` 必含 `execution_type` 等未證實項）。
- 有媒體能力的 Skill 不再列為 router（即使有路由宣告，也會降級為 workflow）。

### F5：`short-drama` 的方向與作用域

**根因**：`prerequisite` 邊混入「轉交入口」與「選用校驗」；`short-drama-develop` 第 34 行明說
「已有單集劇本：寫/改劇本交給 `$short-drama-write`」，這是**轉交入口**（`delegates_to`），不是硬性前提。

**修復**（證據行逐筆回指）：

| 邊 | 型別 | 證據 |
|---|---|---|
| `short-drama-develop` → `short-drama-write` | `delegates_to` | `short-drama-develop/SKILL.md:34` |
| `short-drama-novel-analyze` → `short-drama-develop` / `write` / `assets` | `prerequisite` | `novel-analyze/SKILL.md:185–186` |
| `short-drama-image-prompts` → `short-drama-produce` | `delegates_to` | `image-prompts/SKILL.md:68` |
| `short-drama-produce` → `short-drama-edit` / `review` | `prerequisite` | `produce/SKILL.md:104`、`:173` |
| `short-drama-storyboard` → `short-drama-produce` | `delegates_to` | `storyboard/SKILL.md:128` |
| `short-drama-video-prompts` → `short-drama-produce` | `prerequisite` | `video-prompts/SKILL.md:32` |
| 回入口機械核對 | `delegates_to` | 各子階段 `:95`、`:69`、`:171`、`:72`、`:38` |
| rework 回退 | `sequential/rework` | `edit/SKILL.md:86–89`、`storyboard/SKILL.md:119` |

主鏈的 `sequential` 全部以主入口 `short-drama/SKILL.md:21–31` 的階段表為證據，並在 note 標明
「入口 Skill 證據」；驗證器僅允許「入口 Skill → 其管線內部的階段」使用入口 Skill 證據。

### F6：驗證器假綠燈

**根因**：
- `check_scope` 只看 `git status`（工作樹），看不到已 commit 的越權變更。
- `check_integrity` 只 diff `skill/` 到 `a1fb154`，不驗 candidate tree。
- 沒有 relationship / trigger / conflict schema。
- `check_evidence` 只對四類規則的前 40 字做包含判斷。
- `check_unknowns` 只要求「有任意未解項」，不是「每個未解項真的被列管」。
- 沒有狀態轉換檢查、沒有 `unknown` 不得 verified 的檢查、沒有關係型別與重複邊檢查。

**修復**：`tools/skl05_validate_data.py` 重寫，見 `SKL05_R01_FINDINGS_MATRIX.md` 與 `SKL05_R01_VALIDATION_EVIDENCE.md`。
20 個隔離負向測試全部被拒絕（見 `negative_test_results.json`）。

---

## 2. 資料與驗證的重建方式

```
原始 Skill（skill/，tree ba297a9…）
  │  tools/skl05_extract_sources.py
  ▼
extract.json（逐字原文 + 每檔 sha256，決定性）
  │  tools/skl05_rebuild_decisions.py（結構抽 + 人工裁定）
  ▼
 review_decisions.json（唯一可編輯檔；含 evidence 行號與引文）
  │  tools/skl05_build_registry.py
  ▼
 generated/registry_stats.json、SKL05_PRECONDITION_12_REPORT.md、SKL05_RELATION_MATRIX.md
  │  tools/skl05_validate_data.py
  ▼
 27 項檢查（結構 + 語意範圍）
```

- `tools/skl05_bootstrap_decisions.py` 僅用於**首次建立**骨架，不再重跑；
  之後只編輯 `review_decisions.json`。
- `tools/skl05_rebuild_decisions.py` 可重跑（`--dry-run` 只統計）；
  重跑結果 **`review_decisions.json` 不變**（同輸入 → 同輸出）；若變更，代表規則或原文有一方改了。
- 所有工具都支援 `--check` 或 `--dry-run`，供驗證器與 CI 使用。

**可重現性驗證**（見 evidence）：

```
python3 tools/skl05_extract_sources.py --check        # extract.json drift = 0
python3 tools/skl05_build_registry.py --check         # generated/ drift = 0
python3 tools/skl05_rebuild_decisions.py --dry-run    # 不寫檔；與現行 decisions 一致
```

---

## 3. 未完成的項目（誠實標記）

| 項目 | 狀態 | 原因 |
|---|---|---|
| `composable` 邊 | **0 筆** | 需要「輸出 → 輸入契約同型」的證據；本輪未找到可單行回指的完整契約，全部列 `triples_not_alternative` |
| `conflicting` 邊 | **0 筆** | X1 為 conditional；X2/X3 為 retracted_scoped。無同輸出物的相反規則 |
| 跨分類近鄰 | 未重新計算 | 本輪不改詞袋相似度；只用原文裁決 |
| `execution_type=unknown` 55 筆 | 保留 | 沒有「本技能負責…路由」或 ≥6 個二級段落者，一律 unknown |
| `media_capability=unknown` 48 筆 | 保留 | 正文沒反引號工具、也沒提示詞詞彙；不推測 |
| trigger 條件（`required_preconditions` 等） | 未填入 | 候選資料需人工審核；本輪不擴張 |

---

## 4. gateway 與後續

本輪完成後狀態：

| Gate | 值 |
|---|---|
| PRECONDITION_MERGE_GATE | **開發端完成；待 Codex 獨立審查** |
| ROUTER_IMPLEMENTATION_GATE | **CLOSED**（前置 3 未實作；本輪不開發 Router） |
