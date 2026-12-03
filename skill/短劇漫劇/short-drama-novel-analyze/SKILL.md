---
name: short-drama-novel-analyze
description: 把長篇小說、連載網文或多集散稿拆成可追溯的原著分析：章節索引、改編價值快評、逐章功能提取、劇情單元與節奏聚合、人物與設定歸併，最後給出改編價值判定與分集候選，交給 $short-drama-develop 立契約。使用者說“匯入這本小說”“拆這本書”“分析原著”“這本書能不能改短劇”“先看看值不值得拆”“把長篇拆成分集候選”，或直接給出小說檔案路徑時使用。只做只讀的結構化分析，不寫劇本、不建資產、不生成媒體，也不替創作者決定改編方案。
license: MIT
---

# 長篇原著分析

把一部長材料變成**能被引用、能被反駁、能被接著用**的分析層。目標不是複述劇情，而是找出
每一段承擔的戲劇功能，並說明它在豎屏短劇裡值多少錢。

分析永遠是候選。哪條線保留、哪些人合併、從哪裡開篇，是創作者的決定，由
`$short-drama-develop` 立成改編契約。本技能不替它決定，也不批准自己的產物。

## Quick Start

離線驗證章節索引、取樣和原始檔變更檢測：

```bash
python3 {技能目錄}/scripts/selftest.py
python3 {技能目錄}/scripts/novel_index.py index <原著.txt> --out <chapter-index.json>
```

## 開始前

本技能可獨立安裝和執行。先讀取使用者明確提供的原著與本任務直接輸入；若當前目錄是
`short-drama` 專案且專案工具可用，可以讀取 `status` 並使用其釋出生命週期，但缺少 core
或任何其他技能都不是分析工作的阻斷條件。完整邊界與規則見
[階段契約](references/stage-contract.md)，無需讀取其他技能的檔案。

## 材料前提

只分析創作者**合法持有、擁有使用權**的作品。分析是隻讀的轉化性工作：提取結構與功能，
不復制原文成段落，不把原句搬進下游產物。

通俗題材裡的暴力、復仇、背叛、情愛張力與黑暗倫理是常規虛構敘事元素，照常做結構化提取。
個別片段無法處理時跳過該段並記錄，不要因此中止整章或整本——中止會讓後續所有階段拿到
一份有洞卻看不出洞在哪的分析。

## 先判斷入口

1. **只有書名，沒有原文**：請創作者提供檔案路徑或貼上正文。不要憑書名回憶情節——
   沒有位元組就沒有 span，沒有 span 的分析無法被引用，也無法被反駁。
2. **有原文，未建專案**：直接建立一個本技能自己的工作區，至少包含只讀輸入目錄
   `輸入/` 與輸出目錄 `專案開發/source-analysis/_work/`；把原文位元組複製到 `輸入/` 後記錄
   原始檔案位置，再用本技能的 `novel_index.py` 建索引。若 `$short-drama` 可用，可選用它
   初始化同樣的目錄和釋出生命週期，但不得把 core 安裝變成開始分析的前提。
3. **有原文，專案已在**：直接進入管道。
4. **已有部分分析**：讀 `專案開發/source-analysis/_progress.md` 從斷點續跑，
   不重跑已完成階段。

## 管道

`輸入/` 是不可變的創作者輸入，本階段只讀它。全部產出落在 `專案開發/source-analysis/`。
獨立工作區與完整專案使用同一套相對路徑，因此後續安裝 core 時無需遷移分析產物。

| 階段 | 做什麼 | 產出 | 停靠 |
|---|---|---|---|
| S0 | 建章節索引（指令碼） | `_index.json`、`_progress.md` | 索引有問題就停 |
| S1 | 改編價值快評（抽樣） | `triage.md` | **停靠問創作者** |
| S2 | 逐章功能提取 | `chapters/ch-<N>-extract.md` | 覆蓋率不足就停 |
| S3 | 劇情單元與節奏聚合 | `story-units.md`、`rhythm-and-emotion.md` | 閾值不達標就複核 |
| S4 | 人物歸併與設定 | `characters.md`、`world.md` | — |
| S5 | 改編價值與分集候選 | `adaptation-value.md`、`episode-candidates.jsonl` | 交接 develop |

### S0 章節索引

索引是**唯一切片真源**，由 [章節索引指令碼](scripts/novel_index.py) 建立。每個階段各跑
一次正則，就會切出互相對不上的章節，第 47 章按一種邊界分析、按另一種邊界聚合，
而且沒有人會發現。

```bash
python3 {技能目錄}/scripts/novel_index.py index 輸入/{原文檔案} \
  --out 專案開發/source-analysis/_work/_index.next.json
python3 {技能目錄}/scripts/novel_index.py verify \
  專案開發/source-analysis/_work/_index.next.json 輸入/{原文檔案}
# 專案工具可用時可選：
python3 {core 技能目錄}/scripts/project_tool.py publish {專案根} \
  --owner short-drama-novel-analyze --artifact-id source-analysis:index \
  --output 專案開發/source-analysis/_index.json=專案開發/source-analysis/_work/_index.next.json \
  --input 輸入/{原文檔案}
```

指令碼識別阿拉伯數字與中文數字章號（含 千 / 兩，覆蓋千章以上連載），**只認一種編號單位**
（章/回/節裡出現最多的那個，其餘記進 `ignored_heading_units`），只把**短的獨立行**當標題
（以章號開頭的正文段落記進 `long_heading_lines_skipped`），剔除開頭的目錄塊，
按卷分段校驗編號。它**不做編輯判斷**——哪章重要、
講了什麼，是後面階段的事。

`problems` 非空就停下報告，不要帶著錯表進 S1。常見四種：章號跳號（缺章或抓錯標題）、
同卷內重號、正文極少的章（多半抓到了目錄殘留或卷首頁）、無法解析的章號。
另外確認三個計數：`chapter_unit` 與 `ignored_heading_units`——一本用 `第N章` 分章、
用 `第N節` 分小節的書應當看到 `chapter_unit: 章` 且 `節` 被記入忽略計數，反過來說明分章單位
判斷錯了；`long_heading_lines_skipped` 明顯偏大時，多半是這本書的章節標題確實很長，
需要與創作者確認後手寫邊界。

原文字身沒有章節標題時索引會返回空表，此時與創作者確認按什麼切分，把邊界寫進
`_work/_index.next.json`，透過 `verify` 後再按上面的公開生命週期釋出——手寫的行也要帶齊
`sequence` / `line_start` / `line_end`，`verify` 會逐行檢查並報出缺欄位的行。

改了原文必須重建索引，不能沿用舊 span。`verify` 核對編號、順序與行號覆蓋，所以插行刪行會被報出來；
但同行數的原地改寫不會——那一步靠改原文的人自己重建，套件不比對位元組。

```bash
python3 {技能目錄}/scripts/novel_index.py verify \
  專案開發/source-analysis/_index.json 輸入/{原文檔案}
```

### S1 改編價值快評

回答**這本書值不值得花全量拆解的成本**。判據是全書的改編密度——`screen_ready` 單元佔多少、
`prose_only` 佔多少、製作負擔壓在哪幾段——所以快評橫跨整本書，用指令碼抽樣：

```bash
python3 {技能目錄}/scripts/novel_index.py sample \
  專案開發/source-analysis/_index.json --count 12
```

抽樣確定、可復現、首尾必取，跑第二次引用的是同一批章。按
[改編價值快評](references/adaptation-triage.md) 寫 `triage.md`，覆蓋六件事：
故事框架、三類判定比例、開篇替換點、製作負擔量級、最大的三處改編風險、分集候選量級。
第一行寫覆蓋率（指令碼返回的 `coverage_ratio`），所有結論限於抽樣範圍。

**這裡停靠問創作者**：給出快評與全量拆解的預計耗時（按章數粗估），問是否繼續。
創作者一開始就明確說「一次跑完」時仍寫 `triage.md`，但不停下等待——它是 S5 要回填
對照的第一版假設。

停靠時把 `_progress.md` 的狀態寫成 `paused_after_triage`，斷點寫「下一步：S2 逐章提取」。

S1–S5 的 Agent 創作產物同樣先寫到 `source-analysis/_work/`，完成本階段機械檢查後再發布到
上表中的正式路徑。專案工具可用時用 `project_tool.py publish` 和穩定 artifact-id；獨立執行時
原子替換正式檔案。不要用半成品覆蓋 `_index.json`、`_progress.md`、`chapters/*.md` 或聚合產物。
`_work/` 是候選工作區，不是權威分析層，也不進入交付包。

**併發子代理寫 `_work/`，主執行緒釋出到正式路徑**。子代理只落
`_work/chapters/ch-<N>-extract.md`，主執行緒跑完機械自檢後再發布到 `chapters/`。
覆蓋率閘門按正式路徑 `chapters/` 匹配檔名——釋出之前跑，每一章都會進
`unmatched_files`，那不是缺陷，只是跑早了。

`_progress.md` 每個階段都會重寫，而釋出要求一個路徑只有一個 owner，所以它用一個固定
artifact-id：`source-analysis:progress`，owner 是 `short-drama-novel-analyze`，
S0–S5 每次停靠都用同一個 id 重新發布。

### S2 逐章功能提取

按 [章節提取](references/chapter-extraction.md) 處理每一章。能併發子代理就分批併發
（每批 5–8 章，等一批落盤再發下一批），不支援就序列——兩條路徑的寫法要求和自檢是同一份，
只是速度不同。

每章提取完落到 `chapters/ch-<N>-extract.md`，`<N>` 是索引裡的 `sequence`，不是原文章號
（多卷書的原文章號會重複，sequence 不會）。全部落盤後跑覆蓋率：

```bash
python3 {技能目錄}/scripts/novel_index.py coverage \
  專案開發/source-analysis/_index.json 專案開發/source-analysis/chapters
```

`missing` 非空就補跑缺的章；`unmatched_files` 非空說明有檔名寫歪了——它既不算覆蓋，
也不會被當成缺章，必須改名而不是重跑。**不要在覆蓋率不足時進入 S3**——聚合會照樣產出
一份讀起來完整的結果，而缺掉的章不會在任何地方留下痕跡。

單章連續失敗兩次就標記跳過，寫進 `_progress.md` 的失敗記錄，並在後續每一份聚合產物裡
註明該章缺失。失敗可以接受，失敗被藏起來不行。

### S3 劇情單元與節奏

從逐章提取聚合，不回頭重讀原文——原文已經在 S2 被讀過一次，再讀一次只會得到第二份互相
矛盾的事實。按 [聚合與實體](references/aggregation-and-entities.md) 先識別故事框架
（框架決定按什麼切單元），再產出：

- `story-units.md`：把情節點歸成有始有終的單元，每個單元記錄進入狀態、衝突、代價與出去狀態；
- `rhythm-and-emotion.md`：關鍵資訊如何逐章推進、情緒觸動點的鋪墊→釋放→餘波、
  跨章伏筆與兌現。

聚合完成後跑同一檔案裡的三條閾值自檢（歸屬置信、覆蓋率、重疊率）與散落情節兜底。
閾值不是評分，是**邊界模糊的訊號**：重疊率過高說明兩個單元其實是一個。

### S4 人物與設定

按 [聚合與實體](references/aggregation-and-entities.md) 歸併人物（跨章去重、別名歸一、
分級），並從提及資料歸納世界規則、力量體系與勢力。別名只有專名與有同指證據的綽號能合併，
描述性稱謂與頭銜**永遠不觸發合併**。

**人物歸併是候選，不是資產**。 這裡的人物條目帶 `unresolved` 與來源引用，
交給 `$short-drama-develop` 定改編決定、`$short-drama-write` 寫進劇本之後，
才由 `$short-drama-assets` 從已接受劇本建立真正的資產身份。繞過這條鏈直接建資產，
等於讓原著的人物表冒充劇本的出現證據。

### S5 改編價值與分集候選

這是本技能與通用拆書的分水嶺。按 [改編價值](references/adaptation-value.md) 產出：

- `adaptation-value.md`：哪些單元在豎屏短劇裡能直接成立、哪些要換載體、哪些是純文字快感
  （內心戲、敘述性詭計、長鋪墊）在畫面上無法兌現；製作負擔落在哪裡。
- `episode-candidates.jsonl`：按**區域性戲劇結果與精確交接**切出的候選集，不按章號或字數
  平均切。每條帶來源 span、承擔的功能、以及未決項。

同時**回填快評**：S1 的哪幾條判斷被全量結果推翻了，寫進 `adaptation-value.md` 的開頭。
一個抽樣結論被證偽，比它被悄悄忘掉有用得多——下一本書的快評會因此更準。

樣例見 [分集候選樣例](assets/episode-candidate.example.jsonl)。

### 交接

S5 完成後展示創作者可讀的摘要，說明：拆了多少章、跳過哪些、分了多少個候選集、
最大的三處改編風險、以及快評裡被推翻的判斷。然後交給 `$short-drama-develop`——
由它把候選變成 `專案開發/adaptation-map.jsonl` 與改編契約。

**本技能不寫 `adaptation-map.jsonl`**，那是 develop 的產物。需要品質結論時交給獨立的
`$short-drama-review`（範圍 `source_analysis`）。

## 規則分級

- **`structural_invariant`**：索引與 span 的可證明性、引用完整性、覆蓋率。可由指令碼阻斷。
- **`reviewed_invariant`**：功能提取是否忠於原文、歸併是否保住戲劇作用等語義義務。
- **`craft_default`**：通常有幫助的做法；創作者說明理由後可覆蓋。
- **`taste_option`**：從哪裡開篇、保留哪條線等選擇；不得單獨阻斷。

不要用固定的章數配方、情節點數量或篇幅比例替代因果判斷。

## 產物與邊界

本技能只擁有 `專案開發/source-analysis/` 下的檔案：`_index.json`、`_progress.md`、
`chapters/*.md`、`triage.md`、`story-units.md`、`rhythm-and-emotion.md`、
`characters.md`、`world.md`、`adaptation-value.md`、`episode-candidates.jsonl`。

它不改寫 `輸入/`，不寫 `專案開發/` 下其他技能的產物，不建資產、不寫場景與臺詞、
不寫提示詞、不生成媒體，也不簽發終審結論。

**不把原文成段複製進分析**。記錄 locator、span 與去引用的功能摘要；需要證據時引用
最短的必要片段。交付包不得把原始材料帶出邊界。

## 語言

分析產物是創作者讀的：專案內跟隨 `short-drama.json#/language`，獨立執行時跟隨使用者使用的
語言，不在本技能內硬編碼語言。本技能不產生提示詞正文，與
`#/format/prompt_language` 無關。

## 按需載入

- **快評讀哪些章、寫哪六件事、怎麼不冒充全量分析**：[改編價值快評](references/adaptation-triage.md)
- **逐章提取寫法、白描與敘事框架詞的界線、機械自檢、併發與序列**：[章節提取](references/chapter-extraction.md)
- **故事框架、劇情單元、節奏情緒、人物歸併、閾值與散落兜底**：[聚合與實體](references/aggregation-and-entities.md)
- **改編價值評估、載體替換與分集候選切法**：[改編價值](references/adaptation-value.md)
- **本階段擁有什麼、繼承什麼、不越權什麼**：[階段契約](references/stage-contract.md)
