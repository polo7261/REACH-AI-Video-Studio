# SKL-05-R01 驗證證據

> **適用版本註記（SKL-05-R03）**：本文件記錄 **R01（c493489）** 的狀態，其中的
> 「29 項檢查／20 個負向測試」屬該版本事實。**現行版本已為 R02**（42 項檢查、
> 24 個負向測試、24/24 PASS）。本文件保留供追溯，不得作為現行驗收依據；
> 現行索引見 `README.md`，現行數據見 `generated/registry_stats.json`。

> 全部指令在本工作樹（`~/REACH-AI-Video-Studio-SKL05R01`，分支 `fix/skl05-r01-root-cause`）
> 以 `.venv/bin/python` 執行；未觸碰正式 `data/`、DB、服務、Provider。
> 本檔的每個 exit code 與輸出皆為實際執行結果。

---

## 1. 環境與基準

```
$ git rev-parse a1fb154 4d003af
a1fb1545fb7edfd83fd6f91b02710aa0d56529ad
4d003af163dec4da9d864f5449edb8cd445d8c99

$ git merge-base --is-ancestor a1fb154 4d003af   # exit 0
$ git diff --stat a1fb154 4d003af
 11 files changed, 51848 insertions(+), 18 deletions(-)
```

SKL-04E 核准基準：`e23b795`（merge）、`297af65`（驗收 commit）、`59a9d6f`（結案）。
四者 `skill/` tree 均為 `ba297a9aad88a1175cb1b9290d06c351974e5b91`。

---

## 2. 驗證流程

```bash
$ python3 tools/skl05_extract_sources.py --check
PASS  extract.json: skill_tree=ba297a9aad88a1175cb1b9290d06c351974e5b91 skills=297 drift=False
exit=0

$ python3 tools/skl05_build_registry.py --check
PASS  registry 與 generated/ 一致（3 檔）
exit=0

$ python3 tools/skl05_validate_data.py
…（29 項全 PASS）
總計：29/29 通過
exit=0
```

`validate_data.py` 的 29 項檢查（類別）：

| 類別 | 檢查 |
|---|---|
| git | base/candidate 可解析、base 是 candidate 祖先、skill tree |
| scope | 已 commit 變更不含禁區、全部在 change_manifest、manifest 每筆都變更、無未授權改名/刪除、工作樹乾淨 |
| integrity | 297 路徑集合、逐檔 hash = SKL-04E、`extract.skill_tree == HEAD:skill` |
| schema | `skill_schema.json` 完整驗證（含能力通道、enum） |
| evidence | 全部證據（skills 11 類 + edges + conflicts）逐字回指 |
| relations | 目標存在、型別合法、無重複邊、無循環 |
| state | 狀態轉換、verified 有審查證據、verified execution_type 經人工判定 |
| gate | 未知副作用不得取得執行資格、policy 存在 |
| crash | 任一檢查例外都會轉成 FAIL（不得讓整體 traceback） |
| coverage | 297 覆蓋、ID 唯一、decisions 集合一致 |
| stats | registry 與 generated/ 一致（重跑 builder） |

---

## 3. 21 個隔離負向測試

執行方式：`python3 tools/skl05_negative_tests.py`

每個案例都在 `tempfile.mkdtemp()` 建立的獨立副本中執行；skill/ 以 hardlink 複製，
不寫原檔。案例 1 另建暫存 Git repo（先 commit 一次作為 base，再提交 `app.py`），
用來驗證「已 commit 的越權變更」會被抓到。

| # | 案例 | 注入 | 期望 | 實際 exit | 命中的錯誤訊息（FAIL 行） |
|---|---|---|---|---|---|
| 01 | 已 commit 的越權修改 | base 後提交 `app.py` | 拒絕 | 1 | `[scope] 已 commit 的變更全部在 change_manifest: 未授權=['app.py']` |
| 02 | 未 commit 的越權修改 | `app.py` dirty | 拒絕 | 1 | `[scope] 工作樹乾淨` |
| 03 | Skill 正文遭修改 | `idol-mv/SKILL.md` 改動 | 拒絕 | 1 | `[integrity] 逐檔 hash 與 SKL-04E 核准清單一致` |
| 04 | Skill 刪除 | `idol-mv/SKILL.md` 刪除 | 拒絕 | 1 | `[integrity] 297 個 Skill 路徑集合一致` |
| 05 | 重複 Skill ID | extract 加入重複 entry | 拒絕 | 1 | `[coverage] Skill ID 唯一` |
| 06 | 缺漏 Skill | extract 移除一筆 | 拒絕 | 1 | `[coverage] 297 個 Skill 覆蓋` |
| 07 | 偽造來源 Hash | `idol-mv.source_hash` 改為 0 | 拒絕 | 1 | `[integrity] 逐檔 hash 與 SKL-04E 核准清單一致` |
| 08 | 錯誤原文行號 | `media_evidence[0].line = 99999` | 拒絕 | 1 | `[evidence] 全部證據逐字回指` |
| 09 | 引文不符 | `media_evidence[0].quote` 改字 | 拒絕 | 1 | `[evidence] 全部證據逐字回指` |
| 10 | 不存在的關係目標 | `edges[0].to = does-not-exist` | 拒絕 | 1 | `[relations] edges[0].to 目標存在` |
| 11 | 非法關係型別 | `edges[0].type = supersedes` | 拒絕 | 1 | `[relations] edges[0].type 合法` |
| 12 | 缺必要欄位 | 移除 `media_capability` | 拒絕 | 1 | `[schema] skill_schema 完整驗證` |
| 13 | 欄位型別錯誤 | `media_capability = 42` | 拒絕 | 1 | `[schema] skill_schema 完整驗證` |
| 14 | unknown 被標 verified | 任一 unknown → verified | 拒絕 | 1 | `[state] 狀態轉換合法` |
| 15 | needs_review 誤放行 | 保留 nrf 卻 verified | 拒絕 | 1 | `[state] 狀態轉換合法` |
| 16 | 無審查證據標 verified | 清空 `media_evidence` 後 verified | 拒絕 | 1 | `[state] verified 皆有對應審查證據` |
| 17 | 依賴循環 | 加入反向 prerequisite | 拒絕 | 1 | `[relations] 已建模依賴無循環` |
| 18 | 統計與 JSON 不一致 | `total_skills = 999` | 拒絕 | 1 | `[stats] registry 與 generated/ 一致` |
| 19 | 重複關係邊 | 複製 `edges[0]` | 拒絕 | 1 | `[relations] 無重複邊` |
| 20 | 未知副作用可自動執行 | unknown side effect → verified/atomic/no | 拒絕 | 1 | `[state] 狀態轉換合法` |
| 21 | verified 但無人工審查簽核 | 清空 `human_review` 後 verified | 拒絕 | 1 | `[state] 狀態轉換合法` / `[state] verified 皆有有效人工審查紀錄` |

完整輸出與命中訊息：`generated/negative_test_results.json`。

> **注意**：舊版錯誤之一是「案例只確認程式沒有崩潰」。本檔每個案例都要求
> exit=1 **且** 命中指定的錯誤訊息；若驗證器因其他原因 fail（例如 base 不可解析），
> 會被標記為 FAIL 而非 PASS。

---

## 4. SKL-04 回歸測試

```bash
$ python -m pytest tests/test_skl04a_name_alignment.py tests/test_skl04b2_regression.py \
    tests/test_skl04e_verify07_usage.py tests/test_skl04e_freeze_check.py -q -rs
…
50 passed, 4 skipped in 92.53s (0:01:32)
```

**4 個 skipped 的原因**（全部來自 `tests/test_skl04e_verify07_usage.py`）：

| 行號 | 原因 |
|---|---|
| 261 | `TEST_DATABASE_URL` 未設定 |
| 276 | `TEST_DATABASE_URL` 未設定 |
| 291 | `TEST_DATABASE_URL` 未設定 |
| 302 | `TEST_DATABASE_URL` 未設定 |

影響：這 4 個案例驗證「正式 PostgreSQL 下的額度消耗紀錄」；本任務紅線禁止連正式 DB，
因此維持 skip。**這 4 個案例不是本次改動的對象**，也未以 skip 冒充通過。

---

## 5. 可重現性

```bash
$ python3 tools/skl05_extract_sources.py            # 重跑
wrote docs/audit/skl05/source/extract.json skills=297 skill_tree=ba297a9… extractor=1.0.0

$ python3 tools/skl05_rebuild_decisions.py --dry-run
media: {'no': 220, 'unknown': 48, 'partial': 27, 'yes': 2}
exec: {'workflow': 174, 'unknown': 55, 'atomic': 65, 'router': 3}
verif: {'needs_review': 277, 'verified': 19, 'unknown': 1}
edges: 32 non_alt: 36 types: {'sequential': 14, 'delegates_to': 10, 'prerequisite': 6, 'alternative': 2}

$ git status --short      # 空（重跑後零 drift）
```

同 `skill tree + extractor 版本 + review_decisions.json` → 同 `extract.json`；
同 `extract.json + review_decisions.json + builder 版本` → 同 `generated/`。
