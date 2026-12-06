# Governance — 工程治理文件（2026-12-06 盤點輪）

> 依據：main `4d003af` 唯讀盤點（Phase A–C）。**觀察基準聲明**：`4d003af` 為 SKL-05 候選（**尚未驗收**，SKL-05-R01 修正進行中），不得視為已通過；本目錄所有證據以其為觀察基準。已驗證 `4d003af` 與已核准工程基準 `59a9d6f`（origin/main，SKL-04E CLOSED）之間**零 Runtime 程式碼差異**（差異僅 SKL-05 文件與 CONTEXT.md/CLAUDE.md），故 Runtime 的 file:line 證據對兩者同等有效；引用 CONTEXT.md 行號之處（G-14/G-15 等）僅於 `4d003af` 觀察基準成立（該檔於 f075326 加入，不在 `59a9d6f`）。本輪未修改任何程式碼。
> 架構契約（M0–M8 設計）在 [../architecture/](../architecture/)；審查/結案證據在 [../audit/](../audit/)；本目錄只放治理矩陣與政策。

| # | 文件 | 內容 |
| --- | --- | --- |
| 1 | [module-architecture-map.md](module-architecture-map.md) | 17 模組分層拓撲、依賴方向、資料流、已知耦合 |
| 2 | [module-capability-matrix.md](module-capability-matrix.md) | 17 模組（逐模組段落、全檔資訊類別共 13 類、額外標籤對照見該檔 §0）＋Status 判定＋anti-pattern 掃描 |
| 3 | [integration-flow-matrix.md](integration-flow-matrix.md) | 9 條 Integration Flow 驗證＋anti-pattern 總表 |
| 4 | [architecture-gap-register.md](architecture-gap-register.md) | G-01～G-18 缺陷登記（描述/證據/影響/改善/驗收/阻擋；P0＝G-18） |
| 5 | [engineering-gate-policy.md](engineering-gate-policy.md) | G0–G3 四層 Gate、測試選擇、Hooks 治理評估、Trail 治理 |
| 6 | [installation-readiness-matrix.md](installation-readiness-matrix.md) | §八安裝檢查逐項＋Linux Server 判定（未實機不記 PASS） |
| 7 | [prioritized-improvement-plan.md](prioritized-improvement-plan.md) | P0–P3 工單 W-00～W-15（分階段 C-0～C-4；W-00～W-05 均為待實作） |
| 8 | [codex-review-resolution-matrix.md](codex-review-resolution-matrix.md) | Codex 審查 Findings→Resolution 逐項對照（初版 10 項＋r2 複審 5 MAJOR＋MINOR） |

**一句話結論**：1 項 P0（G-18，僅限「安裝包部署」路徑（macOS／Linux 皆屬之，腳本自述支援兩者）：install_server.sh 於包根執行 `cd ..` 缺陷——父目錄無 app.py 則安裝中止、父目錄恰有 app.py 則於錯誤目錄繼續；macOS install.command 與 git clone 路徑不受影響；Codex 獨立審查 r1 發現、r2 指正條件化）；5 項 P1（G-01/G-03 阻擋未來 G3 Release，不阻擋開發；G-05 已隔離重現證實可達性）；核心模組契約完整（IAM/MCP/CLI/Director/Canvas 測試齊備）；最大風險集中在安裝交付路徑（installer 白名單、包根執行缺陷、Python 版本矛盾、無 backup/rollback）。
