# SKL-05 前瞻：資料驗證執行證據

> **SUPERSEDED（SKL-05-R01）**：本檔已 SUPERSEDED。舊版 14/14 PASS 只檢查工作樹與部分欄位，不構成資料正確性證據。新驗收請見 `SKL05_R01_ROOT_CAUSE_REPORT.md`、`SKL05_R01_FINDINGS_MATRIX.md`、`SKL05_R01_VALIDATION_EVIDENCE.md` 與 `generated/registry_stats.json`。


- 執行時間：2026-12-06 08:25:54 +0800
- 基線 commit：`a1fb154`
- 指令：`python3 tools/skl05_validate_data.py`

```
PASS  覆蓋數 297: capabilities=297, disk=297
PASS  Skill ID 唯一: unique=297
PASS  覆蓋集合一致: 缺=[] 多=[]
PASS  Schema 驗證: skill_capabilities.json 通過 jsonschema draft2020-12 驗證
PASS  source_hash 一致: 不符=[]
PASS  依賴目標存在: 無效=[]
PASS  關係引用有效: 無效=[]（edges=63）
PASS  依賴無循環: cycles=[]
PASS  規則具原文證據: 證據條目=2036 缺檔=0 行對不上=0
PASS  觸發條件條目: 條目=1072（skills=297）
PASS  未解項目列管: {'capabilities.unknown': 117, 'capabilities.needs_review': 145, 'triggers.needs_review': 241}
PASS  變更範圍合格: 範圍外=[]
PASS  SKILL_INTEGRITY: skill/ 變更=0 檔
PASS  禁區未修改: 變更=無

總計：14/14 通過
exit_code=0
```

## 既有測試回歸

```
$ python -m pytest tests/test_skl04a_name_alignment.py tests/test_skl04b2_regression.py tests/test_skl04e_verify07_usage.py tests/test_skl04e_freeze_check.py -q
50 passed, 4 skipped in 92.53s (0:01:32)
```