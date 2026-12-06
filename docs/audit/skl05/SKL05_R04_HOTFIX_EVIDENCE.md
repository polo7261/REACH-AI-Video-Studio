# SKL-05-R04 修復與驗證證據

- 任務：修復 Codex R03 最終審查指出的「文件一致性檢查器 false positive」。
- BASE_CANDIDATE：`af2dc6212a4f4397667f67c48d3041620b04b85a`
- BASE_TREE：`72172b49a7f36e02a3e860884f49efbd29d7bdd5`
- BRANCH：`fix/skl05-r01-root-cause`
- 授權範圍：文件一致性檢查器、其隔離負向測試、R04 證據、`change_manifest.json` 登記。

---

## 1. RED：false positive 重現（修復前）

在**完整隔離副本**（`rsync -a` 複製工作樹，含 `.git`）中，以 `af2dc62` 版的
`tools/skl05_check_doc_consistency.py` 執行，並用 `SKL05_DOCFIXTURE_README`
指向不同 README 版本：

| 情境 | 指令 | 退出碼 | 結果 |
|---|---|---|---|
| 控制組（原 README 42/42） | `SEED=orig checker=af2dc62` | 0 | `PASS 主驗證器項數宣稱合理: README 宣稱=42`；**12/12 通過** |
| 汙染（README 改 999/42） | `SEED=999 checker=af2dc62` | **0** | `PASS 主驗證器項數宣稱合理: README 宣稱=42`；**12/12 通過** |

**根因**：舊版只以 `re.search(r"主驗證器.{0,40}?(\d+)", readme)` 抓**第一個整數**
（得到 `42`），再與「實跑的總項數」比較；`999` 從未被讀取，所以 999/42 與 42/42
在檢查器眼中完全相同。這是「只檢查字串是否存在」的典型漏洞。

證據檔：`/tmp/skl05-r04-full.*/polluted_af2dc62.log`（本機暫存，未入版控；
本檔保留指令與輸出摘要）。

---

## 2. 最小根因修復

`tools/skl05_check_doc_consistency.py`：

1. **解析 `passed/total` 兩個數字**：`CLAIM_RE` 同時接受表格列
   `| 主驗證器 | **42/42 PASS**` 與行內 `主驗證器 **42/42`。
2. **從實跑取得真值**：`runtime_validator_count()` 實跑
   `skl05_validate_data.py --base <manifest.base> --json`，以 `items` 統計
   `passed` 與 `total`（取不到即 FAIL，不得默默 PASS）。
3. **逐項比對**：`passed` 與 `total` **各自**必須等於實跑值；任一不符即 FAIL。
4. **不寫死 42/42**：合法答案由實跑決定，換 candidate 或新增檢查時自動跟上。
5. **FAIL 輸出 expected/actual**：`FAIL  主驗證器項數宣稱: … [expected=42/42 actual=999/42]`。
6. **歷史數字排除**：該行或其上方最近的 Markdown 標題含
   `HISTORICAL／歷史／SUPERSEDED／舊版／既往／曾為／非現行` 者不列入現行判定。
   （刻意**不**把 `R01`/`R02`/`R03` 當歷史標記——否則現行段落會被誤判。）
7. **唯一宣稱**：多處現行宣稱互相矛盾 → FAIL。

---

## 3. GREEN：修復後

```
$ python3 tools/skl05_check_doc_consistency.py
PASS  主驗證器項數宣稱: README 宣稱=42/42，實際=42/42
總計：12/12 通過   (exit 0)

# 隔離副本、README 改 999/42：
FAIL  主驗證器項數宣稱: README 宣稱=999/42，實際=42/42；passed 宣稱 999 ≠ 實際 42 [expected=42/42 actual=999/42]
總計：11/12 通過   (exit 1)
```

---

## 4. 文件汙染負向測試（`tools/skl05_doc_consistency_negative_tests.py`）

每個案例先跑**無污染控制組**（原 README 必須 exit 0 且該檢查 PASS），再只注入一個缺陷。

| # | 案例 | 注入 | 期望 | 實測 |
|---|---|---|---|---|
| 01 | `correct_counts` | 無（副本） | PASS | PASS |
| 02 | `wrong_passed_999_42` | `**42/42` → `**999/42` | FAIL + exit 1 | PASS |
| 03 | `wrong_total_42_999` | `**42/42` → `**42/999` | FAIL + exit 1 | PASS |
| 04 | `missing_value` | 移除數字 | FAIL + exit 1 | PASS |
| 05 | `conflicting_current_values` | 追加第二個現行宣稱 `40/42` | FAIL + exit 1 | PASS |
| 06 | `history_marked_not_current` | 追加 `### 歷史記錄（HISTORICAL）` 段含 `27/29` | **PASS**（不得誤判） | PASS |

```
$ python3 tools/skl05_doc_consistency_negative_tests.py
6/6 案例通過
```

---

## 5. 驗收清單

| # | 項目 | 指令 | 結果 |
|---|---|---|---|
| 1 | 文件一致性檢查 | `python3 tools/skl05_check_doc_consistency.py` | **12/12，exit 0** |
| 2 | 文件汙染負向測試 | `python3 tools/skl05_doc_consistency_negative_tests.py` | **6/6** |
| 3 | 42 項主驗證 | `python3 tools/skl05_validate_data.py --base 4d003af` | **42/42** |
| 4 | 原 24 項負向測試 | `python3 tools/skl05_negative_tests.py` | 見下 |
| 5 | Registry `--check` | `python3 tools/skl05_build_registry.py --check` | **PASS（3＋1 檔）** |
| 6 | extract `--check` | `python3 tools/skl05_extract_sources.py --check` | **PASS，drift=False** |
| 7 | 297 Skill Hash | 逐 blob SHA256 比對核准清單 | **297，0 mismatch** |
| 8 | 既有回歸 | `pytest tests/test_skl04*` | 見下 |
| 9 | Git Scope | `git diff --name-only 4d003af HEAD` | 37 檔，**禁區零變更** |

（#4、#8 的實際輸出見本輪交付回報；兩者與 R03 基準一致。）

---

## 6. 未變更項目（紅線）

- `skill/` 297 個正文：**零變更**（tree `ba297a9…` 不變）
- 正式 Registry JSON（`skill_*.json`、`review_decisions.json`、`registry_stats.json`）：**零變更**
- 42 項主驗證器核心規則、24 項負向測試標準：**零變更**
- `app.py`、`reach_video/`、`templates/`、`static/`、MCP、Governance：**零變更**
