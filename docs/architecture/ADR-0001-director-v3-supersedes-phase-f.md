# ADR-0001：AI Director V3 取代 Phase F 的 Workbench 交棒流程

- 狀態：**Proposed**（M0 審查通過後改為 Accepted）
- 日期：2026-12-01
- 取代：`docs/audit/director_workflow_review.md`（Phase F，2026-11-29）中「Director 只產草稿、正式文件經 Workbench」的分工

## 背景

Phase F 為了解決「Director 與 Workbench 重複管理正式劇本」，把 Director 收斂成只產 `draft`、再以 `to-workbench` 交棒。實際運作出現：

1. Director 借用 Workbench 解析器（`_wb_blocks`），與 Director 自己的模式提示詞格式不一致，三種模式的草稿都解析不到內容，交棒失敗。
2. 外部 Agent（Claude Code 等）已能產出完整前期資料，卻沒有正式入口，只能變成聊天訊息。
3. 新需求（Production Package、MCP、角色一致性、Canvas Graph、Timeline、NLE 交付）需要一個擁有正式創作物件的前期製作中心。

## 決策

1. AI Director 成為**獨立的前期製作中心**，擁有自己的 DirectorProject 與正式物件；**不再強制經過 Workbench**。
2. Skill Workbench 維持現狀，是另一種結構化創作模式，與 Director 平行。
3. Director 與 Canvas 之間以 **CanvasBinding** 顯式關聯，重用既有冪等與分歧偵測機制。
4. 外部 Agent 只能透過 **Remote MCP／CLI → Application Services** 存取，沿用 IAM 與 S2 工作區授權。
5. Phase F 資料、路由、測試、文件非破壞性保留，依 `MIGRATION_PLAN.md` 逐步退役。

## 後果

- 正面：外部 Agent 成果可直接編輯；Director 可獨立授權與版本化；不再有 regex 解析導致的空草稿。
- 負面：多一個專案命名空間（`data/director/`）；首頁與路由需新增導演專案分區；需要抽出 Application Service 層（M1 工作量大）。
- 風險：Phase F 使用者需理解兩種 Director 資料並存的過渡期 → 以 Legacy 檢視與一鍵升級緩解。

## 替代方案（已否決）

| 方案 | 否決原因 |
|---|---|
| 維持 Phase F，只修解析 bug | 解決不了外部 Agent 匯入、角色一致性、Canvas Graph 需求 |
| Director 直接寫進既有 plan（同一 pid） | 違反「不得混入其他模組專案清單」「Director 專案隔離」 |
| Director 併入 Workbench | 兩者使用情境不同（Skill 導向 vs 前期製作中心）；Workbench 已穩定，不宜擴張 |
