# SKL-05 前置 1／2 產出物索引（R02 為現行版本）

> **現行版本：SKL-05-R02**（Candidate `cd12afb`，Codex 第三輪複審 42/42、24/24 通過）。
> R01 及更早的文件已標示 SUPERSEDED，保留供追溯，**不得作為驗收依據**。
> 統計唯一來源：`generated/registry_stats.json`（由 `tools/skl05_build_registry.py` 生成）。

## 事實來源（Data of record）

| 檔案 | 角色 |
|---|---|
| `source/extract.json` | 297 個 Skill 的原文抽取與逐行證據（由 `tools/skl05_extract_sources.py` 產生） |
| `source/review_decisions.json` | 人工覆核裁定（唯一可編輯來源） |
| `source/relation_dispositions.json` | **現行** 63 條關係處置（canonical，唯一有效版本） |
| `generated/registry_stats.json` | 唯一統計來源 |
| `generated/SKL05_PRECONDITION_12_REPORT.md` | 由 builder 自動生成的正式報告 |
| `generated/SKL05_RELATION_MATRIX.md` | 由 builder 自動生成的關係矩陣 |
| `generated/negative_test_results.json` | 24 個隔離負向測試的結構化結果 |

> repo 內的 `negative_test_results.json` 只有加 `--write-artifact` 時才會更新。
| `skill_relationships.json` | **由 builder 產出的正式衍生資料**（`render_relationships()`） |
| `skill_schema.json` | Schema 定義（人工維護，非 builder 產出） |

### Builder 實際輸出（3＋1 檔，實測）

`python3 tools/skl05_build_registry.py` 只產生下列 4 個檔案：

| # | 檔案 | 位置 |
|---|---|---|
| 3 | `registry_stats.json`、`SKL05_PRECONDITION_12_REPORT.md`、`SKL05_RELATION_MATRIX.md` | `generated/` |
| +1 | `skill_relationships.json` | `docs/audit/skl05/` |

**不在 builder 輸出內**（不產生、不重建）：
- `skill_capabilities.json` — **HISTORICAL**（R01 快照，見 `.meta.md`）
- `skill_triggers.json` — **HISTORICAL**（R01 快照，見 `.meta.md`）
- `skill_conflicts_verified.json` — R01 期衝突裁定，現行衝突以 `source/review_decisions.json` 的 `conflicts` 為準
- `skill_schema.json` — 人工維護的 Schema

前述 4 檔皆**不得**作為 Router／Runtime／執行資格判斷的輸入。

## R02 權威文件

| 檔案 | 內容 |
|---|---|
| `SKL05_R02_REPAIR_REPORT.md` | R02 修復報告（F1–F6 處置與資料狀態） |
| `SKL05_R01_ROOT_CAUSE_REPORT.md` | 根因分析：F1–F6、X1–X3、建模與流程（背景） |
| `SKL05_R01_FINDINGS_MATRIX.md` | 缺陷追蹤矩陣＋語意審查範圍＋OPEN 清單 |
| `SKL05_R01_RELATION_SEMANTICS.md` | 關係語意判準（**R01 命名，內容已含 R02 修正**；適用版本見檔首註記） |
| `SKL05_R02_VALIDATION_EVIDENCE.md` | R02 實際執行指令、exit code、42 項與 24 案結果 |

## 驗證現況（R02，`cd12afb`）

| 項目 | 結果 |
|---|---|
| 主驗證器 | **42/42 PASS**（`tools/skl05_validate_data.py --base 4d003af --candidate cd12afb`） |
| 負向測試 | **24/24 PASS**（`tools/skl05_negative_tests.py`，每案附無污染控制組） |
| 獨立污染複測 | 3/3 命中預期檢查 |
| Registry drift | `--check` 零 drift（3＋1 檔） |
| Skill 完整性 | 297 檔 hash 與 SKL-04E 核准清單一致 |
| 回歸測試 | 50 passed, 4 skipped（4 個 skip：`TEST_DATABASE_URL` 未設定） |

## 資料統計（唯一來源 `registry_stats.json`）

| 指標 | 現值 |
|---|---|
| Skill 總數 | 297 |
| `media_capability` | no 139／partial 49／yes 12／unknown 97 |
| `media unknown` 中的副作用 | 16 筆帶 `side_effects.unknown=present`／81 筆沒有 |
| `verification_status` | needs_review 284／unknown 13／**verified 0**（無人工簽核） |
| 關係邊（唯一） | 32（sequential 14／prerequisite 6／delegates_to 10／alternative 2） |
| `scope_limits` | 83 |
| `auto_executable` | 0（`blocked_unverified` 297） |

### media unknown 由 48 增至 97 的原因

R01 的媒體判定只看「正文是否明示生成」，未計入**腳本呼叫**（`scripts/*.py` 內實際呼叫生成 API）與**內建工具**（`$imagegen` 等）。R02 改為三類來源判定（腳本呼叫／內建工具／明確生成指令），使得原本被判 `no` 的部分改判為 `partial`，同時把無法證實的留為 `unknown`：

- `no` 220 → **139**（更嚴格：只有「只產出提示詞」才算 no）
- `partial` 27 → **49**（腳本＋提示詞並存者）
- `yes` 2 → **12**（有可回指的直接呼叫證據）
- `unknown` 48 → **97**（判定變嚴後，無法證實者一律留 unknown）

這是**分類規則變嚴**造成的位移，不是新增 Skill，也不是資料損壞。

## 歷史／SUPERSEDED 產物（保留、不得作為驗收依據）

| 檔案 | 狀態 |
|---|---|
| `SKL05_PRECONDITION_12_REPORT.md` | **SUPERSEDED**（R01 手寫版） |
| `SKL05_VALIDATION_EVIDENCE.md` | **SUPERSEDED**（R01 版） |
| `SKL05_METADATA_GAP_REPORT.md` | **PARTIALLY SUPERSEDED**（缺口清單以 generated stats 為準） |
| `source/codex_relation_disposition_63.csv` | **HISTORICAL**（第二輪稽核原始證據；現行版本為 `source/relation_dispositions.json`） |
| `skill_capabilities.json` | **HISTORICAL**（R01 `a1fb154` 快照；替代來源 `source/review_decisions.json`＋`generated/registry_stats.json`；見 `.meta.md`） |
| `skill_triggers.json` | **HISTORICAL**（R01 快照；觸發條件以 `source/review_decisions.json` 為準；見 `.meta.md`） |
| `skill_conflicts_verified.json` | **HISTORICAL**（R01 期衝突裁定；現行衝突見 `source/review_decisions.json` 的 `conflicts`） |
| `skl05_skills.json`、`skl05_neighbors.json`、`skl05_conflicts_raw.json` | **HISTORICAL**（前置 4 原始盤點） |
| `../SKL05_NEIGHBOR_MATRIX.md`、`../SKL05_CONFLICT_MATRIX.md` | **HISTORICAL**（前置 4 矩陣；X2/X3 已於 R01 撤銷） |

## 重現流程

```bash
python3 tools/skl05_extract_sources.py --check      # 原文抽取與 skill tree
python3 tools/skl05_rebuild_decisions.py --dry-run  # 決策可重建性
python3 tools/skl05_build_registry.py --check       # Registry 零 drift
python3 tools/skl05_validate_data.py --base 4d003af --candidate cd12afb
python3 tools/skl05_negative_tests.py               # 24 案
```

## 邊界

- Router **未實作**（`ROUTER_IMPLEMENTATION_GATE: CLOSED`）
- 所有 Skill 維持 `needs_review`／`unknown`，無人工簽核 → `verified 0`、`auto_executable 0`
- 未修改任何 Skill 正文、`app.py`、`reach_video/`、`templates/`、`static/`
