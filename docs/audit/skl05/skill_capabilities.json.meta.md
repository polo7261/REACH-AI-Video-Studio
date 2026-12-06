# HISTORICAL — `skill_capabilities.json`

> **狀態：HISTORICAL（R01 期產物）**
> **SUPERSEDED BY：`source/review_decisions.json` ＋ `generated/registry_stats.json`**
> **產出來源 commit：`a1fb1545fb7edfd83fd6f91b02710aa0d56529ad`**
> **不得作為現行 Router、Runtime、執行資格判斷的輸入**

## 為什麼標記為歷史

本檔是 **R01（`a1fb154`）** 時期由一次性腳本產生的能力快照，**不是**現行 Builder 的輸出。
R02 起改為四段分離（extract → review_decisions → builder → validator），本檔未被重建。

## 與現行資料的實質差異（實測）

| 指標 | 本檔（R01） | 現行 canonical |
|---|---|---|
| `media_capability` | no 53／partial 50／yes 40／unknown 154 | no 139／partial 49／yes 12／unknown 97 |
| `verification_status` | verified 35／needs_review 145／unknown 117 | verified 0／needs_review 284／unknown 13 |
| `scope_limits` | 無此欄位 | 62 個 Skill 有 |
| `io_capability` | 無此欄位 | `read/write/external_api/project_state` |
| `side_effects` | 多數為空 | `paid` 23／`gpu` 3／`unknown` 60 |

即：本檔的 `media=yes 40` 與 `verified 35` 皆為舊判定，**不可用於任何執行資格判斷**。

## 現行替代資料來源

| 需求 | 應讀 |
|---|---|
| 逐 Skill 能力／觸發／狀態 | `source/review_decisions.json`（唯一可編輯來源） |
| 統計與分佈 | `generated/registry_stats.json`（唯一統計來源） |
| 正式關係 | `skill_relationships.json`（由 builder 產出） |
| 生成報告 | `generated/SKL05_PRECONDITION_12_REPORT.md` |

現行 canonical `review_decisions.json` 每個 Skill 已含：
`media_capability`、`io_capability`、`side_effects`、`verification_status`、
`execution_type`（含 `_reason`／`_manual_verified`）、`positive_triggers`、
`negative_triggers`、`scope_limits`、`needs_review_fields` 及五類原文證據。

## 使用規則

1. **不得**由 Router／Runtime／Gate 讀取本檔。
2. **不得**以本檔覆蓋或重新生成（本輪明確禁止重建）。
3. 原始內容**保留不動**，僅供 R01 歷史追溯。
4. 驗證器將其列於 `PROTECTED_OLD`，任何修改都會被判為越權。
