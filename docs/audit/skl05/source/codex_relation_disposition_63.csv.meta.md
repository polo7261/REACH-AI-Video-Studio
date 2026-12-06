# HISTORICAL — `codex_relation_disposition_63.csv`

> **狀態：HISTORICAL（第二輪稽核原始證據）**
> **SUPERSEDED BY：`source/relation_dispositions.json`**
> **版本：SKL-05-R02（cd12afb）之後**
> **不得作為現行 Registry 或 Router 輸入**

## 這是什麼

Codex 第二輪獨立稽核時，對 **R01 版本**的 63 條關係邊所做的逐條處置表。
它記錄的是「稽核當下看到什麼」，**不是修正後的裁定**。

## 為什麼保留

依「保留歷史證據、不刪除 Git Commit」原則，原始稽核證據必須可追溯。
本檔案內容**刻意維持原樣**，不修正其缺陷行，以便日後比對「當時問題」與「後來如何修」。

## 已知缺陷行（保留，不修）

| CSV 行 | `old_number` | 原值 | 現行 canonical 處置（`relation_dispositions.json`） |
|---|---|---|---|
| 4 | 3 | `inadequate_reason_for_original_type` | `superseded_direction_error`（理由已補：舊邊方向與主入口階段表不符） |
| 6 | 5 | `inadequate_reason_for_original_type` | `superseded_direction_error`（理由已補：缺中間階段） |
| 41 | 40 | `unmapped`、理由空白 | `superseded_direction_error`（理由已補：舊邊方向反了） |
| 44, 46, 47, 54, 55, 57, 58 | — | `reason_or_current_note` 空白 | 已補明理由 |

## 現行 canonical 狀態

`source/relation_dispositions.json`：**63 筆，全部有非空 `reason`、0 筆空理由**
（實測：`空理由 = []`）。

處置分佈：`pair_marked_not_alternative` 26／`same_type_retained` 21／
`same_direction_reclassified` 9／`superseded_direction_error` 4／`conflict_record` 3。

由驗證器檢查：`relations.disposition_coverage`、`relations.disposition_reasoned`、
`relations.disposition_consistency`、`relations.disposition_duplicates` 均 PASS。

## 使用規則

1. **不得**以本 CSV 建立或覆蓋 `skill_relationships.json`。
2. **不得**把本 CSV 的 `disposition` 當成現行關係型別依據。
3. 需要現行處置時，**只能**讀 `source/relation_dispositions.json`。
4. 本 CSV 僅供「第二輪稽核 → R02 修復」的差異追溯。
