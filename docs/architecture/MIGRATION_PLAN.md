# Migration 與 Rollback 計畫（M0 草案）

- 狀態：M0 草案，待審查
- 原則：**非破壞性**。不刪、不改寫既有 `data/projects/*.json` 中的 Director／Workbench／Canvas 資料；保留 Phase F 審查文件與測試。

---

## 1. 現有資產盤點

| 資產 | 位置 | 處置 |
|---|---|---|
| Phase F 對話 | `data/projects/<pid>.json` → `director.conversations`、`active_conversation_id`、`settings` | **原地保留**；V3 提供唯讀 Legacy 檢視與「升級為導演專案」 |
| Phase F 草稿 | 對話內 assistant message 的 `draft` | 保留；升級時以 V3 結構化解析器重新解析（不改原檔） |
| Director→Workbench 產生的 session | `workbench.sessions[*]`（`conv.work_id` 指向） | 不動；仍屬 Workbench |
| Phase F 路由 | `/api/projects/<pid>/director/*`（7 條） | M3 起 feature flag 控制；退役前保持可用 |
| Phase F 前端 | `static/director.js`、`templates/director.html` | M3 改名 `director_legacy.*` 保留 |
| Phase F 測試 | `tests/test_director.py`、`tests/e2e_director.spec.js` | 保留到退役；退役時移至 `tests/legacy/` 並註明 |
| Phase F 文件 | `docs/audit/director_workflow_review.md`、`director_workflow_test.md` | **永久保留**；加註「已由 ADR-0001 取代」 |
| stdio MCP | `reach_mcp.py` | M1 限 dev；M2 改為 Remote 代理；M3 後移除直連模式 |

## 2. 依賴分析（退役前必做）

| 依賴 | 呼叫者 | 檢查方式 |
|---|---|---|
| `/api/projects/<pid>/director*` | `static/director.js`；`project_route.js`（深連結 `/director?pid&conv`）；`canvas_projects.js`（「前往 AI 導演」）；`store._routing`（restore_conv） | grep ＋ E2E；存取日誌統計 30 天 |
| `creation_source="director"` | `store.project_creation_source`、`home.js` 分區 | 單元測試 |
| `_director_*` 函式 | `app.py` 內部、`_director_settings` 被 Workbench 共用（`_wb_new_session`、`api_wb_put` 的設定驗證） | **注意**：`_director_settings` 不能隨 Director 退役刪除，需先搬到共用 service |
| `reach_mcp.py` | `~/.omp/agent/mcp.json` 等使用者本機設定 | 文件公告；啟動時輸出 deprecation 警告 |

## 3. 升級流程（Legacy 對話 → DirectorProject）

```
POST /api/director/projects/from-legacy  {pid, conv_id, workspace_id}
  1. authorize(read, legacy plan) 與 authorize(write, 目標 workspace)
  2. 讀 legacy 對話（唯讀）
  3. 建立 dp：conversation 複製（response_type=text）、最後一份 draft 以 V3 解析器轉成
     ScriptDraft / Shot（provenance.kind=creative, origin=ai_chat）
  4. dp.migrated_from = {pid, conv_id, legacy_rev}
  5. 不寫回 legacy plan（對映關係只存在新 dp 與 audit_logs）
  6. 冪等：同 (pid, conv_id, legacy_rev) 重複呼叫回傳同一 dp
```

## 4. Feature Flags

| Flag | 預設 | 作用 |
|---|---|---|
| `DIRECTOR_V3` | M3 前 off；M3 驗收後 on | `/director` 指向 V3；off 時維持 Phase F |
| `DIRECTOR_LEGACY_WRITE` | on → M3 驗收後 off | 關閉後 Legacy 對話唯讀（仍可升級） |
| `MCP_REMOTE` | off → M2 驗收後 on | 啟用 `/mcp` |
| `MCP_STDIO_DIRECT` | 未設 | 多使用者模式下允許 `reach_mcp.py` 直連（過渡期 opt-in，M2 後移除）；單機無 DB 與 development 不受影響 |
| `PAT_ENABLED` | dev on／prod off | 個人存取權杖 |

## 5. Rollback

| 情境 | 回復動作 | 資料影響 |
|---|---|---|
| V3 UI 問題 | `DIRECTOR_V3=off` | 無；`data/director/` 保留不讀 |
| MCP 安全疑慮 | `MCP_REMOTE=off` ＋ 撤銷全部 MCP token（一條 SQL） | 無 |
| M1 store 檔案鎖問題 | 回退該 commit；鎖為加法變更，不改資料格式 | 無 |
| PG migration 004/005 | 只新增表；回復＝停用功能，不 DROP（保留稽核） | 無 |
| 升級產生錯誤 dp | 封存該 dp（`status=archived`）；legacy 原檔未被修改 | 無 |

每個 Phase 開始前：
```bash
cd ~/REACH-AI-Video-Studio && tar czf ~/Backups/reach-data-$(date +%Y%m%d-%H%M%S).tgz data
pg_dump "$DATABASE_URL" > ~/Backups/reach-iam-$(date +%Y%m%d-%H%M%S).sql
```

## 6. 退役條件（Phase F 正式下線）

- [ ] 30 天內 Legacy 寫入路由零呼叫（日誌）
- [ ] 所有使用者的 Legacy 對話可唯讀檢視並可升級
- [ ] `_director_settings` 已搬到共用 service，Workbench 回歸測試通過
- [ ] IAM、CLI、Workbench、Canvas 全量回歸通過
- [ ] 獨立審查（Codex）通過退役 PR
