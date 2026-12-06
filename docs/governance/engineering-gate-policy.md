# Engineering Gate Policy — REACH AI Video Studio

> 依據：任務規格 §七（G0–G3 定義）＋ §九（Hooks 治理）＋ Phase A 結論（ECC/Trail 分工）。
> 定位：工程驗收 Gate 政策（何時跑什麼測試）；不改變既有治理契約（CONTEXT.md §9：每 Phase 獨立分支/測試/審查/提交、審查證據歸檔 docs/audit/）。

## 1. 四層 Gate

### G0 — Architecture Impact Gate（功能開發前）
功能開發前，分析受影響模組、API、資料模型、依賴與安裝風險。
- 工具：本 repo 索引（trail ask/callers/map）＋ [module-architecture-map.md](module-architecture-map.md) 與 [integration-flow-matrix.md](integration-flow-matrix.md) 對照受影響 Flow。
- 產出：影響範圍清單（模組/Flow/Gap 編號），寫入工單開頭（每工單先鎖驗收範圍——規格 §十一）。
- 不通過不寫碼：涉及 SKL-04E 禁區（Skill/Provider/業務邏輯）需所有者批准（CONTEXT.md §9）。

### G1 — Commit Gate（每次提交）
| 檢查 | 方式 |
| --- | --- |
| 變更內容完整 | diff 逐行對應工單驗收範圍 |
| 必要依賴及 Lockfile 同步 | requirements.txt 隨 import 變更同步 |
| 相關測試通過 | 範圍內 pytest（見 §3 測試選擇） |
| 無憑證洩漏 | 金鑰只在 .env；diff 掃描 |
| 無臨時測試資源殘留 | REACH_DATA_DIR 暫存清乾淨；不得殘留如 relative-data-dir/（盤點發現的測試殘渣先例） |
| 必要文件與設定同步 | CONTEXT.md 狀態表、相關契約文件 |
| 不混入其他工作線變更 | 單一 worktree 單一工作線 |

### G2 — Integration Gate（功能分支合併前）
執行受影響的：模組協同測試（pytest 相關檔）、API 契約（REST/MCP 工具契約測試）、權限（test_authz_matrix 如觸及路由）、DB Migration（如觸及 iam/：TEST_DATABASE_URL 跑 migrate+測試）、E2E（如觸及 UI 流程）、必要回歸（SKL-04E 守衛電池僅在核准變更實際影響其契約時跑——所有者裁決）。

### G3 — Installation / Release Gate（正式 Release）
| # | 檢查 | 現況（2026-12-06） |
| --- | --- | --- |
| 1 | Clean Install | **NOT_RUN**——未執行過，不得宣告 PASS（規格 §八） |
| 2 | Upgrade from previous version | 路徑存在（INSTALL.md:74-113）；**NOT_RUN**（未演練） |
| 3 | Service Startup | 腳本/服務化存在；未在乾淨機驗證（NOT_RUN） |
| 4 | Health Check | 缺 /api/health（G-10）；現行代理檢查可用；**NOT_RUN（未實機驗證——代理檢查靜態存在不等於 Health Check 驗收 PASS）** |
| 5 | Functional Smoke Test | 未定義 smoke 清單——G3 前需定；**NOT_RUN（未定義亦未執行）** |
| 6 | Restart Persistence | 孤兒回收機制在；未實機驗證（NOT_RUN） |
| 7 | Backup / Restore | 缺（G-11）；**NOT_RUN** |
| 8 | Rollback | 缺文件與流程（改善計畫 W-03：無 Git 安裝包回退設計＋隔離環境實測）；**NOT_RUN** |
| 9 | Dependency Integrity | G-01/G-02/G-03 補齊後才能過；**NOT_RUN（僅靜態盤點，未在安裝環境實測依賴完整性）** |
| 10 | Release Artifact Integrity | build_installer.sh 白名單修正後重驗；**NOT_RUN（未產生發行包並驗證產物完整性）** |

> **狀態釐清（r3）**：本表任何「語法檢查／腳本存在／靜態盤點」證據**不得視為**實際安裝或服務驗收 PASS；G3 十項中僅列 1/2/3/6/7/8 於 r2 標 NOT_RUN，r3 補齊 4/5/9/10——**十項現況全部 NOT_RUN**，與 readiness matrix §4 執行狀態聲明一致。

**不要求每次 Commit 執行完整 Release 電池；Gate 依變更範圍及風險選擇必要測試。**

## 2. 阻擋規則（依規格 §十二）

- 只有影響當前交付契約的 P0/P1 缺陷才能阻擋對應 Gate（P2/P3 列管，見 [architecture-gap-register.md](architecture-gap-register.md) 彙總表）。
- **G3 必要驗收項與分級的關係**：G3 表格中的 Health Check（G-10）、Backup/Restore（G-11）、Rollback 是**G3 的必要驗收項**——意即「G3 要過，這些項目必須存在」；它們的**實作工單**（W-03/W-02）因此屬 Release 前必清，但不因此改變其 P2 分級（分級衡量的是對**當前運行系統**的風險，G-10~G-12 不影響現行運行）。對照：G-01/G-03/G-18 的 P0/P1 分級同樣對應「未來 G3」——兩者的差別僅在登記時的級別來源（契約失效 vs 驗收項缺口），**放行判定一致：全部阻擋 G3**。
- Harness Audit（ECC）可作基準參考，不作 Merge Gate。
- Trail 索引漂移不作 Gate：索引設計上「查詢前自動刷新」，`graft/` 目錄變更併入一般 commit 即可（Phase A 結論 R2）。
- Trail/Graft 不得成為產品 Runtime Dependency（所有者裁決）——產品碼不得 import 或呼叫 trail/graft。

## 3. 依變更範圍的測試選擇（G1/G2 實務）

| 變更觸及 | G1（commit） | G2（merge 前） |
| --- | --- | --- |
| app.py 路由層 | 相關路由測試 | test_authz_matrix（路由宣告驗證）＋該模組測試 |
| services/* | 該 service 測試 | 該 service＋呼叫端（web＋MCP）測試 |
| reach_mcp/ | test_mcp_tools（AST 守門必跑） | ＋test_m2c_* 契約 |
| reach_video/store.py | test_store_flock | ＋test_adopt、test_m1_* |
| reach_video/iam/ 或 migrations/ | 語法/lint | TEST_DATABASE_URL 全 IAM 電池＋migration shape |
| skill/ 內容 | （禁區，需所有者批准） | SKL-04E 守衛電池（僅經批准的變更） |
| UI/templates/static | JS 單元（如有） | 該頁 e2e spec |
| install scripts/docs | shellcheck（如有）/人工複核 | 乾淨機 Clean Install（僅 Release） |

## 4. Hooks 治理評估（本輪僅提案，不修改全域 Hooks）

### 現況（本機實證）
- `~/.claude/settings.json`：graft-hooks.cjs 接 7 事件（session-start/pre-edit/pre-bash/post-edit/tool-savings/post-bash-fail/stop/session-end）＋ gsd 系列（prompt-guard/statusline/context-monitor/check-update）＋ holdmylid 事件轉發＋ context-keeper。
- `~/.claude/hooks/hooks.json`：ECC plugin hook 集（PreToolUse 8/PostToolUse 10/Stop 6/…），無 graft 條目，兩者不衝突。
- 專案層無 hooks 設定。

### 評估
- **保留**：graft-hooks（索引刷新＋blast radius 提示，Phase A 已證實鏈路存活）、gsd-prompt-guard（PreToolUse 危險操作守衛——符合規格 §九 PreToolUse 定位）、context-keeper（SessionStart 專案 Context——符合規格定位）。
- **觀察**：graft UserPromptSubmit probe 對本專案 match 0.00（提示不精準）——非缺陷，屬索引語料範圍問題，不動。
- **風險**：重複檢查面（ECC hooks 與 gsd/graft 同事件多 hook）目前無明顯衝突；**維持現狀，避免無限制 Agent Loop 的關鍵是不得在 hook 內觸發完整測試電池**（規格 §九）。
- **提案（未來輪次）**：Git pre-commit 快速檢查（改碼時段僅 shellcheck/lint，不跑 pytest——pytest 留 G1）；CI 強制整合驗收（G2 自動化）——待所有者批准 CI 環境後另案。

### 治理原則
1. 本地 Hooks 不是唯一安全邊界（測試與 Gate 才是）。
2. 不得將每一次檔案修改都觸發完整測試電池。
3. 修改全域 Hooks 一律先列影響範圍供所有者確認（本輪零修改）。

## 5. Trail（graft）治理

- 索引範圍：僅本工作樹（`graft/` 247 cards＋.cache fingerprint 對應 main）；worktree 場景各樹各管，不跨樹。
- 新鮮度：查詢前自動刷新（官方設計 ~0.6s 增量）；`graft/` 目錄的 diff 併入一般 commit（G1「必要文件同步」的一部分）。
- MCP 接線（trail_find_code 等六工具）：暫不接（Phase A 結論 R3）；接線屬開發輔助，永不入產品依賴。
- 產品碼契約：任何 `reach_video/`、`reach_mcp/`、`reach_cli/`、`app.py` 不得出現 trail/graft 依賴。
