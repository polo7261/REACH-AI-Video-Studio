# SKL-05-R01 驗證證據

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
…（27 項全 PASS）
總計：27/27 通過
exit=0
```

`validate_data.py` 的 27 項檢查（類別）：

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
| coverage | 297 覆蓋、ID 唯一、decisions 集合一致 |
| stats | registry 與 generated/ 一致（重跑 builder） |

---

## 3. 20 個隔離負向測試

執行方式：`python3 tools/skl05_negative_tests.py`

每個案例都在 `tempfile.mkdtemp()` 建立的獨立副本中執行；skill/ 以 hardlink 複製，
不寫原檔。案例 1 另建暫存 Git repo（先 commit 一次作為 base，再提交 `app.py`），
用來驗證「已 commit 的越權變更」會被抓到。

| # | 案例 | 注入 | 期望 | 實際 exit | 命中的錯誤訊息 |
|---|---|---|---|---|---|
| 01 | 已 commit 的越權修改 | base 後提交 `app.py` | 拒絕 | 1 | `已 commit 的變更不含禁區: A:app.py`、`未授權=['app.py']` |
| 02 | 未 commit 的越權修改 | `app.py` dirty | 拒絕 | 1 | `工作樹乾淨` |
| 03 | Skill 正文遭修改 | `idol-mv/SKILL.md` 改動 | 拒絕 | 1 | `逐檔 hash` |
| 04 | Skill 刪除 | `idol-mv/SKILL.md` 刪除 | 拒絕 | 1 | `297 個 Skill 路徑集合` |
| 05 | 重複 Skill ID | extract 加入重複 entry | 拒絕 | 1 | `Skill ID 唯一` / `decisions 集合` |
| 06 | 缺漏 Skill | extract 移除一筆 | 拒絕 | 1 | `297` / `decisions 集合` |
| 07 | 偽造來源 Hash | `idol-mv.source_hash` 改為 0 | 拒絕 | 1 | `逐檔 hash` |
| 08 | 錯誤原文行號 | `media_evidence[0].line = 99999` | 拒絕 | 1 | `行號` |
| 09 | 引文不符 | `media_evidence[0].quote` 改字 | 拒絕 | 1 | `引文不在` |
| 10 | 不存在的關係目標 | `edges[0].to = does-not-exist` | 拒絕 | 1 | `關係目標` |
| 11 | 非法關係型別 | `edges[0].type = supersedes` | 拒絕 | 1 | `type 合法` |
| 12 | 缺必要欄位 | 移除 `media_capability` | 拒絕 | 1 | `schema` |
| 13 | 欄位型別錯誤 | `media_capability = 42` | 拒絕 | 1 | `schema` |
| 14 | unknown 被標 verified | 任一 unknown → verified | 拒絕 | 1 | `狀態轉換` |
| 15 | needs_review 誤放行 | 保留 nrf 卻 verified | 拒絕 | 1 | `狀態轉換` / `needs_review_fields` |
| 16 | 無審查證據標 verified | `idol-mv` 清空 nrf 後 verified | 拒絕 | 1 | `審查證據` / `verified` |
| 17 | 依賴循環 | 加入反向 prerequisite | 拒絕 | 1 | `無循環` |
| 18 | 統計與 JSON 不一致 | `total_skills = 999` | 拒絕 | 1 | `registry 與 generated` |
| 19 | 重複關係邊 | 複製 `edges[0]` | 拒絕 | 1 | `無重複邊` |
| 20 | 未知副作用可自動執行 | unknown side effect → verified/atomic/no | 拒絕 | 1 | `狀態轉換` / `未知副作用` |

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
