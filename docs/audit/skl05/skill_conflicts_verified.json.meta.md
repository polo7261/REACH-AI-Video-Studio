# HISTORICAL — `skill_conflicts_verified.json`

> **狀態：HISTORICAL（R01 期衝突裁定）**
> **SUPERSEDED BY：`source/review_decisions.json` → 頂層 `conflicts`**
> **不得作為現行 Router、Runtime、執行資格判斷的輸入**

## 為什麼標記為歷史

本檔記錄 R01 時期對 X1–X3 的裁定（`conditional`／`not_conflict`）。
R02 起衝突裁定改由 `source/review_decisions.json` 的 `conflicts` 欄位承接，
並由 builder 匯入 `generated/registry_stats.json` 的 `conflicts` 區塊。

## 現行替代資料來源

| 需求 | 應讀 |
|---|---|
| 衝突清單與處置 | `source/review_decisions.json` → `conflicts` |
| 統計 | `generated/registry_stats.json` → `conflicts` |
| 關係層衝突邊 | `skill_relationships.json`（`type: conflicting`） |

## 使用規則

1. **不得**由 Router／Runtime／Gate 讀取本檔。
2. 原始內容**保留不動**，僅供 R01 歷史追溯。
3. 驗證器將其列於 `PROTECTED_OLD`，任何修改都會被判為越權。
