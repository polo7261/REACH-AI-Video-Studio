# HISTORICAL — `skill_triggers.json`

> **狀態：HISTORICAL（R01 期產物）**
> **SUPERSEDED BY：`source/review_decisions.json`（`positive_triggers`／`negative_triggers`／`scope_limits`）**
> **產出來源 commit：`a1fb1545fb7edfd83fd6f91b02710aa0d56529ad`**
> **不得作為現行 Router、Runtime、執行資格判斷的輸入**

## 為什麼標記為歷史

本檔是 **R01（`a1fb154`）** 時期的一次性觸發條件快照，**不是**現行 Builder 的輸出。
R02 起觸發條件改由 `source/review_decisions.json` 承接，並經 builder 匯入正式 Registry。

## 與現行資料的實質差異

| 項目 | 本檔（R01） | 現行 canonical |
|---|---|---|
| 觸發語意切分 | 只有 positive／negative 兩類 | 增列 `scope_limits`（局部限制不當成啟用條件）— 62 個 Skill |
| 範例誤收 | 已知有（如 `ai-song-composer` 唱法範例） | 已依 R02 修正 |
| 不適用情況 | `not_applicable_cases` 混用 | 與 `scope_limits` 分離 |
| 對應狀態 | 無 verification 綁定 | 與 `verification_status` 同源 |

## 現行替代資料來源

| 需求 | 應讀 |
|---|---|
| 正向觸發 | `source/review_decisions.json` → `skills.<id>.positive_triggers` |
| 負向觸發 | 同上 → `negative_triggers` |
| 局部限制（非啟用條件） | 同上 → `scope_limits` |
| 統計 | `generated/registry_stats.json` |

## 使用規則

1. **不得**由 Router／Runtime／Gate 讀取本檔。
2. **不得**以本檔覆蓋或重新生成（本輪明確禁止重建）。
3. 原始內容**保留不動**，僅供 R01 歷史追溯。
4. 驗證器將其列於 `PROTECTED_OLD`，任何修改都會被判為越權。
