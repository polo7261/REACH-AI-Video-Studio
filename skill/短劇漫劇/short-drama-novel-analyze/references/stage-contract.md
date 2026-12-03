# 原著分析階段契約

## 目錄

- [獨立執行與專案整合](#獨立執行與專案整合)
- [所有權邊界](#所有權邊界)
- [材料授權與只讀轉化](#材料授權與只讀轉化)
- [本階段規則](#本階段規則)

本檔案是本技能的自包含契約：預檢、所有權、材料邊界與規則表都在這裡，
不需要讀取其他技能的檔案。

## 獨立執行與專案整合

本技能可以單獨安裝並執行；下面幾條說明專案工具存在時怎樣整合。

1. **讀取直接輸入**：只讀取使用者明確提供或當前任務實際需要的檔案，不批次載入整個專案。
2. **可選專案整合**：若存在 `short-drama.json` 且 core 專案工具可用，可以執行
   `python3 <core>/scripts/project_tool.py status <project>`，使用返回的目錄佈局和語言設定；
   core 不可用時，直接基於已提供輸入產出本階段檔案。
3. **可選釋出生命週期**：專案工具可用時，用 `publish` 原子釋出並用 `--input <path>`
   宣告直接輸入；`accept`、`review` 與 `package` 繼續承擔確認、複核與交付。
4. **保持職責分離**：創作者確認、內容修訂和複核是不同動作；reviewer 提修改要求，負責人改檔案。

## 所有權邊界

- **本階段擁有**：`專案開發/source-analysis/` 下的章節索引、改編價值快評、逐章提取、
  劇情單元、節奏情緒、人物與設定候選、改編價值評估與分集候選。
- **本階段繼承**：創作者提供的原始材料與授權說明、專案語言、已接受的形式約束與製作形態。
- **本階段不越權**：不改寫 `輸入/`；不寫改編契約、創作簡報、故事引擎或
  `adaptation-map.jsonl`（`$short-drama-develop` 擁有）；不建資產身份；不寫場景、臺詞、
  分鏡與提示詞；不生成媒體；不批准自己的產物。

分析層與決策層分開的理由很直接：**分析可以被推翻，契約不能**。把兩者寫進同一份檔案，
創作者就再也無法只推翻分析而保留已確認的改編承諾。

## 材料授權與只讀轉化

- 只處理創作者宣告**合法持有、擁有使用權**的作品；授權不清時保留問題，不替創作者定案。
- 分析是轉化性的：提取結構與功能，不復制原文成段落，不模仿原作文風生成新文字。
- 引用採用最短必要片段，並繫結 span。功能摘要必須是**去引用**的重述。
- 通俗題材的暴力、復仇、背叛、情愛張力與黑暗倫理照常提取；個別片段無法處理時跳過並記錄，
  不中止整章或整本。
- `輸入/` 與其中的原始材料不進入交付包。

## 本階段規則

### `NVA`

| ID | Class | Knowledge |
|---|---|---|
| NVA-01 | structural_invariant | All stages slice the source through one chapter index built from that source; `verify` blocks on a chapter set whose numbering, ordering or line spans do not cover that source. An edited source still invalidates the index and everything derived from it, but only a changed line count or numbering is reported — a same-line-count rewrite in place is not, so whoever edits the source re-indexes it. |
| NVA-02 | structural_invariant | Every extracted claim carries a source locator and span; a claim with no span cannot be cited downstream. |
| NVA-03 | structural_invariant | Aggregation may not start while chapter coverage is incomplete; missing chapters are named in every aggregate that inherits the gap. |
| NVA-04 | structural_invariant | Analysis records de-quoted function summaries, never copied source paragraphs. |
| NVA-05 | structural_invariant | A sampled stage states its own coverage and confines every claim to the chapters it read. |
| NVA-06 | reviewed_invariant | A function summary states what a passage does to character choice, information, power or relationship, not what happens in it. |
| NVA-07 | reviewed_invariant | Hard facts — levels, counts, distances, who said what, which chapters a character appears in — trace back to a description line or the source; an unsupported one is written as unstated, never filled in by plausibility. |
| NVA-08 | reviewed_invariant | Character merges preserve dramatic role, knowledge scope, relational position and causal bridge; only proper names and evidenced nicknames may merge, never descriptors or titles. |
| NVA-09 | reviewed_invariant | Adaptation value distinguishes what the screen can show from what only prose can deliver, and names the new carrier for each function it keeps. |
| NVA-10 | reviewed_invariant | Episode candidates are cut on local dramatic result and precise handoff, not on chapter count or word budget. |
| NVA-11 | craft_default | Triage a deterministic spread of chapters across the whole book and stop for the creator before committing to a full pass. |
| NVA-12 | taste_option | Where to open, which line to keep and which ending to promise remain creator choices; analysis may argue but never blocks. |

規則分級由高到低：`structural_invariant`（結構缺陷，阻斷）、
`reviewed_invariant`（需證據判斷）、`craft_default`（常用做法，可覆蓋）、
`taste_option`（創作者選擇，不作缺陷）。創作者已接受的事實優先於本表。
