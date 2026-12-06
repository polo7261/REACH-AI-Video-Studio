# SKL-05 前置 1／2 報告

> **本檔由 `tools/skl05_build_registry.py` 由 `docs/audit/skl05/generated/registry_stats.json` 自動生成，請勿手改。**任何數字若與 JSON 不符，離線驗證器必敗。

- skill tree：`ba297a9aad88a1175cb1b9290d06c351974e5b91`
- 抽取來源 commit：`4d003af163dec4da9d864f5449edb8cd445d8c99`
- builder 版本：`1.0.0`
- 性質：唯讀盤點＋離線結構化。**未實作 Router**、未改 Skill 正文、未改 `app.py`。

## 1. 統計（唯一來源：registry_stats.json）

### 1.1 Skill 分佈

| 指標 | 值 |
| --- | --- |
| Skill 總數 | 297 |
| execution_type = `atomic` | 65 |
| execution_type = `router` | 3 |
| execution_type = `unknown` | 55 |
| execution_type = `workflow` | 174 |
| media_capability = `no` | 139 |
| media_capability = `partial` | 49 |
| media_capability = `unknown` | 97 |
| media_capability = `yes` | 12 |
| verification_status = `needs_review` | 284 |
| verification_status = `unknown` | 13 |
| 可自動執行（execution_gate=auto_executable） | 0 |
| 需使用者確認後執行 | 0 |
| 不可執行（未達 verified） | 297 |
| 含 `{技能目錄}` 指令碼引用的 Skill | 29 |

### 1.2 能力通道（媒體、IO、副作用分開）

| 通道 | Skill 數 |
| --- | --- |
| side_effects.gpu | 3 |
| side_effects.paid | 23 |
| side_effects.unknown | 60 |
| io.external_api | 12 |
| io.project_state | 1 |
| io.read | 67 |
| io.write | 76 |

> 注意：`media_capability=unknown` 共 97 筆，其中 16 筆帶 `side_effects.unknown=present`、81 筆沒有。**不論哪一類都不得被視為「安全」或「不需確認」**：前者風險未知，後者只是「未見明文副作用」，不是「已證明無副作用」。

### 1.3 關係邊

| 型別 | 數量 |
| --- | --- |
| `alternative` | 2 |
| `delegates_to` | 10 |
| `prerequisite` | 6 |
| `sequential` | 14 |
| **唯一邊合計** | 32 |

子型別：

| 型別/子型別 | 數量 |
| --- | --- |
| `sequential/rework` | 5 |

雙向（同端點、同型別出現 ≥2 條）：

- `sequential`：`short-drama-edit` ↔ `short-drama-produce`（2 條）

### 1.4 缺口旗標

| 旗標 | Skill 數 |
| --- | --- |
| `execution_type_unknown` | 55 |
| `media_unknown` | 97 |
| `no_negative_trigger` | 285 |
| `no_positive_trigger` | 252 |
| `side_effects_unknown` | 60 |

## 2. 資料契約（能力與副作用分開建模）

| 欄位 | 型別 | 說明 |
|---|---|---|
| `media_capability` | `yes` / `partial` / `no` / `unknown` | 是否直接呼叫生成工具（`generate_image_v3` 等）；僅在正文出現可直接呼叫的呼叫時為 `yes`，只產出提示詞者為 `no`，兩者皆出現者為 `partial`，未見相關引用為 `unknown` |
| `io_capability` | `{read, write, external_api, project_state}` | 檔案讀寫、外部 API、專案狀態修改；逐項 `present` / `absent` / `unknown` |
| `side_effects` | `{gpu, paid, unknown}` | 資源需求與副作用風險；`unknown` 為兜底旗標（不得視為安全） |
| `execution_type` | `atomic` / `workflow` / `router` / `unknown` | 見 §3 |

### 2.1 執行型別定義（本階段）

- `atomic`：單一能力或明確原子操作（輸出一個產物，無內部編排）。
- `workflow`：具備多階段流程，但**不具備全域路由權限**（輸出多份階段性產物）。
- `router`：具備明確任務分派或子能力委派職責（正文有 top-level 路由宣告，且不自行生成媒體）。
- `unknown`：正文證據不足（僅列管，不得用於自動執行）。

**判定規則**（builder 只用結構性事實 + 人工裁定）：

- 只有 `execution_type_rule` 明示「正文有 top-level 路由宣告」且 `execution_type_manual_verified=true` 的 Skill 才會是 `router`。
- 呈現「含有流程步驟 / 分類標題 / 條件分支」不構成 router。
- 任何被判 `router` 的 Skill 若 `media_capability` 不為 `no`，`execution_gate` 必為 `requires_confirmation` 或 `blocked_unverified`。

## 3. 關係語意規則

- `alternative`：必須具備**可互相替代的任務目標、適用條件與輸出契約**。「同一管線不同階段」不得列為 alternative。
- `sequential`：必須有**階段順序證據**（前後階段的對外提供者—接收者連結）。
- `prerequisite`：必須有**前置依賴證據**（下游需要上游的具體控制/輸入）。
- `delegates_to`：控制流（點名進入口 Skill 的委派）。
- `conflicting`：**同一份輸出物**被兩條 Skill 下相反規則才會成立；不同作用域不得判定為衝突。
- `unknown`：保留待人工確認，不得用於執行。

**證據規則**：每一條邊必須提供 `source_path:line` + 逐字 `quote`，且 `quote` 必須完整出現在該行（或跨該行的多行區段）。引文含「A vs B」合成標籤者一律不予認可。

## 4. 未解風險

| # | 風險 | 影響 |
|---|---|---|
| R1 | 中文描述詞袋比對召回有限 | 跨分類近鄰仍為下界 |
| R2 | `short-drama` / `dongtai-man-*` 的階段順序存在多條互補入口 | Router 不得強制單一路徑 |
| R3 | 媒體能力通道對部分 Skill 的判斷僅以反引號工具名為依據 | 必須以 `needs_review_fields` 標註 |
| R4 | 部分 relation 邊的證據是「下游接受上游時尚、非強制」 | `prerequisite` 不得當硬阻擋，Router 必須允許從任意階段進入 |

## 5. 未實作項（誠實標記）

- 前置 3：Skill Router — **未實作**
- 前置 5：評測資料集 — **未開始**（依賴前置 3）

