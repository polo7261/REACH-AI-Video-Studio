# Architecture — Phase M0 交付索引

狀態：**M0 草案，待獨立審查（Codex）＋ Opus Advisor 鎖定**。審查通過前不開始 M1。
範圍：唯讀調查；未修改業務程式碼、正式資料、ComfyUI 主機或 Provider 設定。

| # | M0 交付 | 文件 |
|---|---|---|
| 1 | 完整現況架構圖 | [AI_VIDEO_PRODUCTION_PLATFORM.md](AI_VIDEO_PRODUCTION_PLATFORM.md) §1 |
| 2 | Director / Workbench / Canvas 耦合分析 | 同上 §2 |
| 3 | 新版 Production Pipeline | 同上 §3 |
| 4 | Production Package Schema 草案 | [PRODUCTION_PACKAGE.md](PRODUCTION_PACKAGE.md) |
| 5 | MCP Server 與 IAM 整合方案 | [MCP_SERVER.md](MCP_SERVER.md)、[MCP_TOOL_CONTRACT.md](MCP_TOOL_CONTRACT.md) |
| 6 | Director Project 資料模型 | [DIRECTOR_PROJECT_ISOLATION.md](DIRECTOR_PROJECT_ISOLATION.md)、[CHARACTER_VISUAL_BIBLE.md](CHARACTER_VISUAL_BIBLE.md) |
| 7 | AI Director UI Wireframe | [AI_DIRECTOR_V3.md](AI_DIRECTOR_V3.md) |
| 8 | Director-to-Canvas Contract | [DIRECTOR_TO_CANVAS.md](DIRECTOR_TO_CANVAS.md) |
| 9 | Canonical Timeline 設計 | [CANONICAL_TIMELINE.md](CANONICAL_TIMELINE.md) |
| 10 | NLE Export 相容性矩陣 | [NLE_EXPORT_BRIDGE.md](NLE_EXPORT_BRIDGE.md) |
| 11 | Migration 與 Rollback | [MIGRATION_PLAN.md](MIGRATION_PLAN.md)、[ADR-0001](ADR-0001-director-v3-supersedes-phase-f.md) |
| 12 | 分階段任務及驗收清單 | [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) |

既有文件：[IAM_ARCHITECTURE.md](IAM_ARCHITECTURE.md)（未修改）。

## 審查重點（給 Codex）

1. `MCP_SERVER.md` §2 部署拓撲（單程序 ASGI vs Gateway）與檔案鎖前置條件
2. `MCP_SERVER.md` §4 Token 驗證與 gate 的 Bearer/Cookie 優先順序、CSRF/Origin 規則
3. `PRODUCTION_PACKAGE.md` §7 匯入安全清單是否完整
4. `DIRECTOR_TO_CANVAS.md` §4 Build 演算法的冪等性與「不覆蓋使用者畫布」
5. `CANONICAL_TIMELINE.md` §1 整數幀表示能否無損轉 XMEML / FCPXML / OTIO
6. `IMPLEMENTATION_ROADMAP.md` 待決策 D1–D6
