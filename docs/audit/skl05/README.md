# SKL-05 前置 1／2 產出物索引（R01 修復後）

> **SKL-05-R01 狀態**：前置 1／2 已依 Codex 獨立稽核退修重做。
> 舊版的 14/14 PASS 與舊報告（`SKL05_PRECONDITION_12_REPORT.md`、`SKL05_VALIDATION_EVIDENCE.md`）
> **不再作為驗收依據**，保留供追溯。新驗收以本表與 R01 三份文件為準。

## R01 權威文件

| 檔案 | 內容 |
|---|---|
| `SKL05_R01_ROOT_CAUSE_REPORT.md` | 根因分析：F1–F6、X1–X3、新建模與流程 |
| `SKL05_R01_FINDINGS_MATRIX.md` | 缺陷追蹤矩陣 + 語意審查範圍 + OPEN 清單 |
| `SKL05_R01_VALIDATION_EVIDENCE.md` | 實際執行的指令、exit code、輸出與負向測試 |
| `SKL05_R01_RELATION_SEMANTICS.md` | 關係語意的判準（**人工審核使用**） |

## 資料與生成物（單一來源）

| 檔案 | 性質 | 產生方式 |
|---|---|---|
| `source/extract.json` | 原文逐字抽取（297 個 Skill + 每行原文） | `tools/skl05_extract_sources.py` |
| `source/review_decisions.json` | **唯一可編輯的判定檔**（能力、執行型別、關係邊、衝突） | `tools/skl05_rebuild_decisions.py`（重建；`--dry-run` 只統計） |
| `source/change_manifest.json` | 授權變更清單 | 人工維護；與 Git diff 逐檔比對 |
| `source/skl04e_approved_skill_hashes.csv` | SKL-04E 核准的 297 個 Skill hash | 續用 Codex 稽核產出 |
| `generated/registry_stats.json` | **唯一統計來源** | `tools/skl05_build_registry.py` |
| `generated/SKL05_PRECONDITION_12_REPORT.md` | 前置 1／2 報告（由 stats 生成） | 同上 |
| `generated/SKL05_RELATION_MATRIX.md` | 關係矩陣（由 decisions 生成） | 同上 |
| `generated/negative_test_results.json` | 20 個隔離負向測試的結果 | `tools/skl05_negative_tests.py` |

## 原有資料（前置 1／2 交付，保留供追溯）

| 檔案 | 狀態 |
|---|---|
| `skill_capabilities.json` | **SUPERSEDED**：R01 起以 `source/review_decisions.json` 為準 |
| `skill_triggers.json` | **SUPERSEDED** |
| `skill_relationships.json` | **SUPERSEDED** |
| `skill_conflicts_verified.json` | **SUPERSEDED**（X1/X2/X3 以 `review_decisions.json` 為準） |
| `skill_schema.json` | **持續有效**（R01 擴充了能力通道與 relation_edge） |
| `skl05_skills.json`、`skl05_neighbors.json`、`skl05_conflicts_raw.json` | 前置 4 原始資料（唯讀） |
| `SKL05_PRECONDITION_12_REPORT.md`、`SKL05_VALIDATION_EVIDENCE.md` | **SUPERSEDED**（保留供追溯） |
| `SKL05_METADATA_GAP_REPORT.md` | 部分有效（缺口統計以 `generated/registry_stats.json` 為準） |
| `SKL05_ROUTER_ARCHITECTURE_PROPOSAL.md` | 有效（R01 已更新確認閘門） |
| `../SKL05_CONFLICT_MATRIX.md`、`../SKL05_NEIGHBOR_MATRIX.md` | 有效（前置 4 原始矩陣） |

## 驗證指令

```bash
# 1. 抽取器 drift
python3 tools/skl05_extract_sources.py --check
# 2. 重建判定（不寫檔，只確認規則與現行資料一致）
python3 tools/skl05_rebuild_decisions.py --dry-run
# 3. 生成物 drift
python3 tools/skl05_build_registry.py --check
# 4. 完整驗證（29 項；含已 commit 的越權變更）
python3 tools/skl05_validate_data.py
# 5. 20 個隔離負向測試
python3 tools/skl05_negative_tests.py
```

## 核心數字（R01）

- 297 Skill 全覆蓋、ID 唯一、逐檔 hash = SKL-04E 核准基準
- `execution_type`：atomic 65／workflow 174／router 3／unknown 55
- `media_capability`：yes 2／partial 27／no 220／unknown 48
- `verification_status`：**verified 0**／needs_review 296／unknown 1（無人工審查簽核，不宣稱 verified）
- 關係邊：唯一 32 條（sequential 14、prerequisite 6、delegates_to 10、alternative 2）
- 真衝突 0 筆（X1 conditional；X2/X3 retracted_scoped）
- 依賴圖 0 循環；297 筆全部 `blocked_unverified`（未有人工審查簽核）
