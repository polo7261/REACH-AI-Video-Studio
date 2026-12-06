# SKL-05-R02 驗證證據

> **現行版本**：R02（Candidate `cd12afbf7385a0c67198a0d6387b457722af62ac`，tree `b7b3c79073f56a95520a4b595dacf6686581da8f`）
> 本檔取代 `SKL05_VALIDATION_EVIDENCE.md`（R01 版，已 SUPERSEDED）。

## 1. 執行環境

- Worktree：`~/REACH-AI-Video-Studio-SKL05R01`（分支 `fix/skl05-r01-root-cause`）
- Python：`/Users/sky/REACH-AI-Video-Studio/.venv/bin/python`
- 未觸碰正式 `data/`、DB、服務、Provider、付費 API

## 2. 主驗證器（42 項）

```
python3 tools/skl05_validate_data.py --base 4d003af --candidate cd12afb
→ 總計：42/42 通過（exit 0）
```

42 項涵蓋類別：`git`、`scope.forbidden/committed/manifest_accuracy/worktree`、
`integrity.path_set/hashes/skill_tree`、`schema.*`、`evidence.*`（含完整引文回指與
跨 Skill 所有權）、`relations.*`（型別／端點／重複／循環／disposition 四項／prerequisite 條件）、
`state.*`（轉換／人工簽核／verification）、`gate.unknown_side_effects`、`coverage.*`、`stats.consistency`。

## 3. 負向測試（24 案）

```
python3 tools/skl05_negative_tests.py
→ 24/24 案例通過（exit 0）
```

每案流程：乾淨 fixture 控制組（必須 42/42、無 FAIL 行）→ 注入單一缺陷 →
重建（適用時）→ 驗證 → 比對**指定 check id 與錯誤碼**。

24 案對應 ATT#8 要求：已提交越權、未提交越權、非法關係型別、unknown 誤標 verified、
needs_review 誤放行、來源 hash 不符、Skill ID 與路徑不符、合成引文、行號不符、
完整引文不符、必要欄位缺失、關係目標不存在、統計不一致、循環依賴、
Skill 正文修改／刪除／改名、跨 Skill 證據錯綁、邊證據越界、disposition 覆蓋缺口、
未知副作用可執行、重複 ID／邊、錯誤欄位型別、人工簽核缺失。

結構化結果：`generated/negative_test_results.json`（24 筆）。

## 4. 獨立污染複測（Codex 第三輪）

| 注入 | 結果 |
|---|---|
| 已提交 `app.py` 越權 | 40/42，命中 `scope.forbidden=E_SCOPE_FORBIDDEN`、`scope.committed=E_UNMANIFESTED_CHANGE` |
| `blogger-outfit-video` unknown→verified | 39/42，命中 `state.transition=E_UNKNOWN_TO_VERIFIED` 及人工簽核／未知副作用 gate |
| 關係型別→`supersedes` | 40/42，命中 `schema.relations=E_SCHEMA_TYPE`、`relations.types=E_EDGE_TYPE_INVALID` |

## 5. Registry 與抽取

```
python3 tools/skl05_extract_sources.py --check
→ PASS，297 Skills，skill_tree=ba297a9aad88a1175cb1b9290d06c351974e5b91，drift=False

python3 tools/skl05_build_registry.py --check
→ PASS，Registry 與 generated/／正式資料一致（3＋1 檔）
```

## 6. 回歸測試

```
python3 -m pytest -p no:cacheprovider tests/test_skl04a_name_alignment.py \
  tests/test_skl04b2_regression.py tests/test_skl04e_verify07_usage.py \
  tests/test_skl04e_freeze_check.py -q
→ 50 passed, 4 skipped
```

4 個 skip 全為 `SkillReferenceLifecycleTest`，原因：`TEST_DATABASE_URL` 未設定
（`tests/test_skl04e_verify07_usage.py:208`）。

## 7. 資料現值（唯一來源 `generated/registry_stats.json`）

| 指標 | 值 |
|---|---|
| Skill 總數 | 297 |
| `media_capability` | no 139／partial 49／yes 12／unknown 97 |
| media unknown 中 side unknown | present 16／absent 81 |
| `verification_status` | needs_review 284／unknown 13／verified 0 |
| 關係邊（唯一） | 32（sequential 14／prerequisite 6／delegates_to 10／alternative 2） |
| `scope_limits` | 83 |
| `auto_executable` | 0（blocked_unverified 297） |

## 8. 邊界

- 42/42 與 24/24 證明的是**結構與契約**，不代表 297 個 Skill 的語意分類已被人工覆核。
- 全部 Skill 維持 `needs_review`／`unknown`，`verified 0`，`auto_executable 0`。
- Router 未實作。
