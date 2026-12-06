# SKL-05 前置 1／2 產出物索引

SKL-05 前置 1（能力結構化）與前置 2（觸發條件結構化）的交付。
**唯讀盤點＋離線結構化＋架構分析**：未實作 Router、未改任何 Skill 正文、未改 `app.py`。

## 交付物

| 檔案 | 內容 |
|---|---|
| `skill_schema.json` | 統一 Schema（draft 2020-12），24 欄位＋證據物件 |
| `skill_capabilities.json` | 297 筆能力資料，2036 條原文證據（path:line:quote） |
| `skill_triggers.json` | 297 筆觸發條件（正向／負向／前置／缺口旗標） |
| `skill_relationships.json` | 關係圖：63 條去重邊、7 種關係、0 循環 |
| `skill_conflicts_verified.json` | X1–X3 重新判定（1 conditional、2 非衝突） |
| `SKL05_PRECONDITION_12_REPORT.md` | 前置 1／2 完整報告（含 SPEC 核對、限制、風險） |
| `SKL05_METADATA_GAP_REPORT.md` | 缺口清單（109／87／120／110／207）＋高風險 unknown 78 個 |
| `SKL05_ROUTER_ARCHITECTURE_PROPOSAL.md` | Router 三架構×三部署比較（**不實作**） |
| `SKL05_VALIDATION_EVIDENCE.md` | 驗證執行證據（14/14 PASS＋既有測試 50 passed） |
| `skl05_skills.json`、`skl05_neighbors.json`、`skl05_conflicts_raw.json` | 前置 4 原始資料（沿用） |
| `../SKL05_NEIGHBOR_MATRIX.md`、`../SKL05_CONFLICT_MATRIX.md` | 前置 4 矩陣（本階段已重審，見報告 §3） |

驗證指令：

```bash
python3 tools/skl05_validate_data.py
```

## 核心數字

- 297 Skill 全覆蓋、ID 唯一、hash 一致
- `execution_type`：atomic 99／workflow 84／router 12／unknown 102
- `generates_media`：yes 40／no 53／partial 50／unknown 154
- 證據 2036 條，**0 缺檔、0 行不符**
- 依賴圖 **0 循環**
- 真衝突 **0 筆**（X1 conditional；X2/X3 判定作用域不同）
