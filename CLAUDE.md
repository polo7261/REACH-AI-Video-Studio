# CLAUDE.md — REACH AI Video Studio

@CONTEXT.md

## 開發規則

- 詞彙以 `CONTEXT.md` §4–§7 為準（Director V3、Workbench、Canvas、Production Package、Skill Library）；不使用被 glossary 淘汰的同義詞（如 Phase F 的「交棒 Workbench」）。
- 狀態標記誠實：設計中的功能（DESIGN_ONLY/DEFERRED）不得寫成已實作；未實機驗證標「未驗證」，不記 PASS。
- 外部 Agent 存取一律走 `reach` CLI 或 Remote MCP；不自行捏造 HTTP 請求。
- `skill/`（內容 Skill Library）與 `skills/`（開發輔助）不得混寫。

## 工作樹隔離

- 每項工作用獨立 worktree＋獨立分支（`git worktree list` 先確認）；不在別人的工作樹裡動手。
- 測試隔離是硬性契約：`REACH_DATA_DIR` 暫存目錄＋獨立 port＋Mock Provider；不得指向 35350、正式 `data/`、正式 DB 或未授權 GPU（見 `CONTEXT.md` §9）。

## 正式資料與服務保護

- 正式服務（127.0.0.1:35350）與正式 `data/`、正式 PostgreSQL：只讀優先，寫入前先確認影響範圍。
- `.env`（金鑰）不入版控、不外洩；API 回應只允許遮蔽值。

## 變更紀律

- 禁止未經批准的 merge、push、deploy。
- 完成後跑相關測試＋type/syntax check，附 diff 與測試證據；未驗證不得宣稱成功。
- 依任務需要讀取 `CONTEXT.md` §10 索引的對應文件，不做無目的全庫掃描。
