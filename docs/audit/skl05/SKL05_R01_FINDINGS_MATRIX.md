# SKL-05-R01 缺陷追蹤矩陣

> **適用版本註記（SKL-05-R03）**：本文件記錄 **R01（c493489）** 的狀態，其中的
> 「29 項檢查／20 個負向測試」屬該版本事實。**現行版本已為 R02**（42 項檢查、
> 24 個負向測試、24/24 PASS）。本文件保留供追溯，不得作為現行驗收依據；
> 現行索引見 `README.md`，現行數據見 `generated/registry_stats.json`。

> 缺陷 ID 對應 Codex 獨立稽核（`codex-audits/skl05-pr01-independent-audit-2026-12-06.md`）
> 與四路補充稽核。每一列都有：檔案／原文位置／根因／影響／修復／測試／結果。

| ID | 來源 | 檔案／位置 | 根因 | 影響 | 修復 | 測試 | 結果 |
|---|---|---|---|---|---|---|---|
| F1-A | Codex §4-F1 | `skill_relationships.json:411–419` 等 31 筆；`SKL05_NEIGHBOR_MATRIX.md:1` | 31 筆 Jaccard 候選被直接當 `alternative`，證據使用合成「A vs B」字串 | 31/63 條邊不可用 | 全部移除；改 2 對 `alternative` + 36 對 `triples_not_alternative`（含理由） | `validate [evidence]`、`negative #09` | PASS |
| F1-B | Codex §4-F1 | `SKL05_NEIGHBOR_MATRIX.md` 第 N13、N14、17 對 | 「同管線不同階段」被當替代 | Router 會把主鏈階段誤判為二選一 | `short-drama` 主鏈改為 `sequential`；`female-drama-short-0` 等改 `triples_not_alternative` | `validate [relations]` | PASS |
| F2 | Codex §4-F2 | `SKL05_PRECONDITION_12_REPORT.md:90–100` | 手動統計，口徑三處不同 | 誤導流程圖與依賴判定 | 統計改為 `registry_stats.json` 單一來源；報告由 builder 生成 | `validate [stats]` | PASS |
| F3-A | Codex §4-F3 | `skill_capabilities.json` 154 筆 `generates_media=unknown` | media 與 side_effects 未分離 | 無法判斷付費與寫入風險 | 拆 `media_capability` / `io_capability` / `side_effects` | `validate [schema]` | PASS |
| F3-B | Codex §4-F3 | `short-drama` capabilities | 標 `media=no` 且副作用空 | 會啟動 Dashboard、寫檔案卻被視為安全 | `io.write=present`、`io.external_api` 有 `scripts/` 引用時 `side_effects.unknown=present` | `validate [gate]` | PASS |
| F4-A | Codex §4-F4 | `idol-mv` 第 109 行；`ugc-video-sales-script` 第 117 行 | 分類只靠「路由」字樣 | router 12 筆、4 筆 verified | `execution_type` 只看「本技能負責…路由」；router 3 筆（`short-drama`、`script-writing-studio`、`cinematic-travel-vlog-maker`） | `validate [state]` | PASS |
| F4-B | Codex §4-F4 | `fashion-visual-mv-creator` 第 488–489 行 | 把「需要追問」情況當正向觸發 | 誤導選取 | 正向只取 description「」觸發詞與「適用於」句；488–489 不列 | `validate [evidence]` | PASS |
| F4-C | Codex §4-F4 | `ai-song-composer` 第 68、141 行 | 唱法示例當觸發；prompt 禁用詞當不適用 | 觸發邊界錯位 | 正向取「適用於」句；負向只取「不適用/不支援」等明文邊界 | `validate [evidence]` | PASS |
| F5-A | Codex §4-F5 | `short-drama-develop/SKILL.md:34` | 「轉交」被當 `prerequisite` | 硬性依賴錯判 | 改 `delegates_to`；note 標「不是硬性前提」 | `validate [relations]` | PASS |
| F5-B | Codex §4-F5 | 六個子階段回入口句 | 「機械核對」被當依賴 | 循環風險 | 改 `delegates_to`（note 標「不改變階段順序」） | `validate [relations]` | PASS |
| F5-C | Codex §4-F5 | `short-drama` 10 dependencies 只有 1 outbound delegates | 依賴建模不全 | 委派圖不完整 | 主入口對 `develop` / `novel-analyze` 補 `delegates_to` | `validate [relations]` | PASS |
| F6-A | Codex §4-F6 | `tools/skl05_validate_data.py:check_scope` | 只看 `git status` | 已 commit 越權看不到 | 讀 `base→candidate` Git diff，比對 `change_manifest.json` | `negative #01`、`#02` | PASS |
| F6-B | Codex §4-F6 | `check_integrity` | 只 diff `skill/` 到 `a1fb154` | 不驗 candidate | 逐檔 hash 與 `skl04e_approved_skill_hashes.csv` 比對；`extract.skill_tree == HEAD:skill` | `validate [integrity]` | PASS |
| F6-C | Codex §4-F6 | `check_evidence` | 只驗前 40 字 | 引文錯位看不到 | `quote` 必須完整出現在該行；全部 evidence 逐筆檢查（含 triggers、edges、conflicts） | `negative #08`、`#09` | PASS |
| F6-D | Codex §4-F6 | `check_unknowns` | 只要求總數 > 0 | 未列管也能過 | `verified` 不得有 `needs_review_fields`；`unknown` 必須 media/exec 都是 unknown | `negative #14`、`#15`、`#16` | PASS |
| X1 | Codex §4-F5 | `toy-figure-animator:32,34`；`y2k-jelly-aesthetic-director:112` | 兩條規則作用域不同，但被當真衝突 | Router 可能錯誤拒絕組合 | 判 `conditional`，附 `a_exception` 與 `a_scope` / `b_scope` | `validate [evidence]` | PASS |
| X2 | Codex §4-F5 | `surrealist-visual-intro:219`；`y2k-jelly-aesthetic-director:244`（§8.1 人物資產） | 作用於不同輸出物 | 誤報衝突 | 判 `retracted_scoped`，附雙方 scope | `validate [evidence]` | PASS |
| X3 | Codex §4-F5 | `surrealist-visual-intro:219`；`realistic-beauty-product-review:252` | 同 X2 | 誤報衝突 | 判 `retracted_scoped` | `validate [evidence]` | PASS |
| NEW-1 | 四路稽核 | `docs/audit/skl05/README.md` 與報告 | 舊版報告引用 14/14 PASS，但只查工作樹與部分欄位 | 假綠燈 | README 改指向新 validator 與 R01 報告；舊 14/14 標記為 superseded | `validate [stats]` | PASS |
| NEW-2 | 四路稽核 | `SKL05_PRECONDITION_12_REPORT.md` §1.4 | 把「router 12 個含流程內分派者」列為「需覆核」但仍留 router | 誤導 | 3 個 router 全部有「本技能負責…路由」原文；其餘降為 workflow / unknown | `validate [state]` | PASS |
| NEW-3 | 本輪 | `docs/audit/skl05/data/` 被 `.gitignore` 排除 | 資料目錄名為 `data/`，被全域忽略 | 資料未入版控，驗證器無法證明 | 目錄改名為 `source/`；`change_manifest.json` 明列 | `validate [scope]` | PASS |
| NEW-4 | 本輪 | `SKL05_ROUTER_ARCHITECTURE_PROPOSAL.md` §3 | 以 `generates_media != "no"` 作唯一的確認閘門 | 漏非媒體副作用 | 提案更新為依 `execution_gate`（media/io/side_effects 三者） | 文件審查 | PASS |
| NEW-5 | 本輪 | `skills/`（開發輔助）與 `skill/` 混用風險 | — | — | 未修改 `skills/`；R01 工具全部放 `tools/` | `validate [scope]` | PASS |

## 語意審查範圍（程式無法證明的部分）

以下項目**只能人工判定**，程式只驗證「有引用、引文存在、型別合法」：

| # | 主題 | 人工裁定 | 證據位置 |
|---|---|---|---|
| S1 | 31 對 Jaccard 候選 | 只有 2 對成立 `alternative`；其餘 36 對轉 `triples_not_alternative` | `review_decisions.json` → `triples_not_alternative` |
| S2 | `short-drama` 主鏈 | `novel-analyze → develop → write → assets → image-prompts → storyboard → video-prompts → produce → edit → review` | `short-drama/SKILL.md:21–31` |
| S3 | `dongtai-man-*` 四支 | 互補寫作階段，**不串接** | 各自 description（無相互引用） |
| S4 | X1/X2/X3 | 1 conditional、2 retracted_scoped；`verdict_reason` 寫出 scope | `review_decisions.json` → `conflicts` |
| S5 | `execution_type=router` 3 筆 | 只收「本技能負責 / 本檔案只負責 / 只負責 … 路由」者 | 見 `review_decisions.json` 的 `execution_type_reason` |

## 尚未解決（OPEN）

| # | 項目 | 理由 |
|---|---|---|
| O1 | `composable` 邊 0 筆 | 缺單行可回指的輸入/輸出契約；全部列為 `triples_not_alternative` 或未建模 |
| O2 | `conflicting` 邊 0 筆 | X1 為 conditional、X2/X3 已撤銷；無同輸出物相反規則 |
| O3 | `execution_type=unknown` 55 筆 | 正文無「本技能負責…路由」或 ≥6 個二級段落；不推測 |
| O4 | `media_capability=unknown` 48 筆 | 正文無反引號工具、也無提示詞詞彙；不推測 |
| O5 | `trigger` 進階欄位（preconditions / workflow_stage / ambiguity_handling） | 屬前置 2 的延伸；需人工審核資料 |
| O6 | 跨分類近鄰 | 本輪不重算詞袋；只依原文裁決 |
| O7 | `frontmatter` 非標準 YAML（部分 skill 使用 `metadata:` 多行） | `extract.py` 只取 `name` 與首行 `description`；多行 description 未完整解析 |
