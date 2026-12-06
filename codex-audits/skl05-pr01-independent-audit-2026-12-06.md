# SKL-05 前置 1／2 獨立工程稽核

日期：2026-12-06（Asia/Taipei）  
結論：**不予驗收（FAIL）**。Candidate 可唯一確認，Skill 正文完整性通過；衍生關係資料、語意標註與驗證器有實質缺陷。此結論不代表產品 Router 已實作或可驗收。

## 1. 基準與範圍

| 項目 | 獨立確認 |
|---|---|
| Base | `a1fb1545fb7edfd83fd6f91b02710aa0d56529ad`（前置 4） |
| Candidate | `4d003af163dec4da9d864f5449edb8cd445d8c99`；Git log 中唯一位於 Base 後的前置 1／2 交付 commit |
| Candidate tree | `9d9740001fcbc7f31ea6500b1a7446c362740ce2` |
| Branch | `main`，相對 `origin/main` ahead 3 |
| 工作樹 | `git status --short --branch` 無未提交變更 |
| Diff | `git diff --stat a1fb154...4d003af`：11 files，51,848 insertions、18 deletions；`git diff --name-status`：README 1 個 M、報告／JSON／驗證器 10 個 A |
| 範圍 | 11 檔均為 `docs/audit/skl05/` 的文件／資料，或 `tools/skl05_validate_data.py`；沒有 app.py、Router、MCP、AI Director、Workbench、Canvas、正式 DB／Store／設定變更 |

原始 `docs/audit/SKL05_TRIGGER_EVAL_SPEC.md` 仍標示 `NOT_IMPLEMENTED`。前置 1、2 交付結構化資料初稿；前置 3 Router 未實作；前置 4 先於 Base 交付，但本次重新分類有缺陷；前置 5 評測資料集尚未建立。

## 2. Skill Integrity：PASS

- `skill/` Git tree 在 SKL-04E 核准 merge `e23b795`、結案 `59a9d6f`、Base 及 Candidate 相同；SKL-04E 核准的 74 檔、433 個 replacement span 可由原基準逐位元組重播，且換行數不變。
- 297 個 `SKILL.md` 的檔案數、ID 唯一性、分類／路徑配對與 SHA-256 逐檔吻合。沒有覆寫、刪除或重新命名，既有正文引用行號沒有因本 Candidate 漂移。
- 逐檔 Hash 清單另存 `/private/tmp/SKL05_PRECONDITION_12_SKILL_HASH_MANIFEST_20261206.csv`。此查核獨立於新交付驗證器。既有 SKL-04E freeze 守衛的來源與批准基準相符；本次未執行會建立服務或改寫狀態的完整電池。

## 3. 獨立資料重算

| 指標 | 實際 |
|---|---:|
| capabilities / triggers / relationship nodes | 各 297，ID 集合一致 |
| 四類規則證據 | 2,036（required 942、prohibited 774、preconditions 126、postconditions 194） |
| 正負觸發條目 | 1,072 |
| 關係邊 | 63 |
| 關係型別 | **6 種**：alternative 31、sequential 13（其中 rework 5）、prerequisite 10、delegates_to 6、conflicting 1、unknown 2；若把 rework 當獨立子類，為 7 個分類桶 |
| execution_type | atomic 99、workflow 84、router 12、unknown 102 |
| generates_media | yes 40、no 53、partial 50、unknown 154 |
| capability verification_status | verified 35、needs_review 145、unknown 117 |
| trigger verification_status | verified 56、needs_review 241 |
| 非 atomic 且 media unknown | 78 |

欄位形狀不等於完成標註：297 筆 `capability_tags`、`intent_tags` 均空；所有 input/output types 均為 `unknown` 或空；`resource_requirements`、`optional_inputs`、`compatible_skills`、`pipeline_stage` 亦全空。297 筆 trigger 的 `workflow_stage`、`exclusion_criteria`、`delegation_conditions`、`ambiguity_handling` 全空。

## 4. 阻擋驗收的發現

### F1 高：31 筆關係引文失效，且 alternative 語意錯誤

`skill_relationships.json` 的 31 條 `alternative` 都引用 `docs/audit/SKL05_NEIGHBOR_MATRIX.md:1`，引文為合成的「A vs B」，但第 1 行實為文件標題。例：`skill_relationships.json:411–419`。獨立逐字回指 5,055 筆證據物件：capabilities 3,121／3,121、triggers 1,864／1,864、conflicts 7／7、其餘 relationships 32／32；這 31 筆失效。且近鄰矩陣只確認 14 對真近鄰，另 17 對明訂為同管線階段，不應全列為替代。例如 `short-drama-storyboard` 與 `short-drama-write` 被標為 alternative。驗證器未檢查任何關係引文。

### F2 高：報告的關係分類與 JSON 不一致

`SKL05_PRECONDITION_12_REPORT.md:90–100` 寫總計 63，分項卻相加為 76：rework 13／prerequisite 14／delegates_to 7；JSON 實際為 5／10／6。這不是顯示口徑差異，會誤導流程圖與依賴判定。

### F3 高：媒體與副作用防護資料不足

154 個 `generates_media=unknown` 的 `side_effects` 全為空，與報告第 115 行「已在 side_effects 保留 unknown」相反；53 個 `generates_media=no` 亦全空。`short-drama` 原文要求建立配置／目錄、寫文件、啟動 Dashboard，卻標為 media=no 且沒有副作用。架構提案第 67 行只以 `generates_media != no` 作確認閘門，無法涵蓋非媒體寫入或啟動服務。78 個非 atomic 且 media unknown 的項目尤其不能自動委派。

### F4 高：router 與觸發語意誤判

12 個 router 全未在 `needs_review_fields` 列入 `execution_type`，其中 4 筆整體標為 verified。`idol-mv` 原文第 109 行指定 `music-video-flow` 才是路由入口，第 17–19 行自行生成圖／片／音，卻標 router、media unknown；`ugc-video-sales-script` 的依據只是「Platform 路由」段落，但後續自行執行生成流程。102 個 execution_type unknown 中有 11 筆未作欄位級覆核標記。`ai-song-composer` 把唱法適用例子當 Skill 正向觸發、把 prompt 不可寫藝人名稱當 Skill 不適用情境；`fashion-visual-mv-creator` 的追問例外也被當成正向觸發。241 個 needs_review 只是列管，不能視為語意已驗證。

### F5 中：關係條件與架構提案不相容

`short-drama-develop` 到 `short-drama-write` 的 prerequisite 來源允許帶既有劇本略過；部分回入口邊只是選用的跨文件校驗，不能作硬依賴。`short-drama` 的 capabilities 有 10 個 dependencies，但只有 1 條 outbound delegates edge。提案用 tag 產生候選（第 47 行），但所有 tag 為空；提案又禁止 router 生成媒體（第 55 行），與多個被標 router 的正文執行能力相衝突。

### F6 中：驗證器通過範圍過窄

在專案 `.venv` 執行 `tools/skl05_validate_data.py` 為 14/14 PASS；系統 Python 因缺 `jsonschema` 為 13/14。驗證器僅對 capability JSON 做 schema 驗證，沒有 trigger／relationship／conflict schema；只驗四類規則證據的前 40 字，不驗完整 quote、來源 ID 綁定或其他證據；觸發條件只要求總數 > 0；unknown 只要求有任意未解項。`check_scope` 只看未提交的 `git status`，不能證明 Candidate commit 的授權範圍。現有 14/14 因此不構成資料正確性的充分證據。

## 5. 隔離負向測試

方法：在記憶體深拷貝 JSON，monkeypatch 驗證器的 `load()`；越權變更案例用 mock 模擬 Git 輸出；未寫入工作樹或正式資料。`.venv` 提供 jsonschema 4.26.0。

| 注入條件 | 結果 |
|---|---|
| 重複 ID | 偵測 |
| 失效引用目標 | 偵測 |
| 錯誤 source_hash | 偵測 |
| 錯誤四類規則原文行號 | 偵測 |
| 缺漏 Skill | 偵測 |
| prerequisite 循環 | 偵測 |
| 已提交越權檔案變更但工作樹乾淨 | **漏判** |
| unknown 誤標 verified、無欄位覆核 | **漏判** |
| 非法關係型別 | **漏判** |
| capability 缺必要欄位 | 偵測（jsonschema 可用時） |
| 錯誤 trigger 引文 | **漏判** |
| 錯誤 media evidence 引文 | **漏判** |
| ID 指向另一 Skill 路徑且 Hash 一起替換 | **漏判** |

## 6. 工具與安全邊界

確認 `ecc` 執行檔已安裝，套件 `ecc-universal` 版本 2.1.0；此入口顯示為安裝器，`--version` 不受支援，因此未把它當稽核器執行。未找到 `graft` CLI。沒有對 Hooks 或 Harness Audit 假稱執行。未執行媒體生成、付費 API、正式服務、commit、merge、push。稽核輸出僅在 `/private/tmp/`；工作樹最終仍乾淨。

## 7. 驗收建議

先修正 31 筆關係引文與 alternative 分類、報告數量、router/media/side effects 標註及欄位級待覆核，再擴充驗證器使其驗證所有資料集的 schema、完整原文引文、ID↔路徑綁定、關係型別與 Candidate Git diff。完成後重跑隔離負向測試及獨立語意抽查，才適合評估前置 1／2 驗收。前置 3 Router 與前置 5 評測資料集目前均不得標記完成。
