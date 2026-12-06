# Module Architecture Map — REACH AI Video Studio

> 依據：main `4d003af`（2026-12-06）唯讀盤點（5 份並行勘察報告彙整）。
> 模組詳細欄位見 [module-capability-matrix.md](module-capability-matrix.md)；既有架構契約見 [../architecture/README.md](../architecture/README.md)，本檔不重複其內容。

## 1. 分層拓撲

```
入口層
  app.py (Flask, 127.0.0.1:35350, waitress)          ← 使用者 Web UI
  serve_asgi.py (uvicorn 1 worker: Starlette /mcp + a2wsgi 包 Flask)  ← Remote MCP + Web 同程序
  reach_mcp/ (17 支 P0 MCP 工具) ＋ reach_mcp.py (舊 stdio 直連, 過渡)
  reach_cli/ (reach CLI, REST+Bearer)

服務層（Web 與 MCP 共用）
  reach_video/services/ — director / package / idempotency / authz /
                          skill_access / storyboard_import / wtemplates / flags / schema

核心層
  store.py (JSON 原子寫入+兩層鎖)   providers.py (雲端+地端同步呼叫)
  config.py (.env/註冊表/遮罩)      pipeline.py (純函式模板)
  comfyui.py (ComfyUI provider)     iam/ (http/service/tokens/oauth/workspace/db)

資料層
  data/projects|director|jobs|media|idempotency|locks (JSON+檔案鎖)
  PostgreSQL (users/workspaces/tokens/audit_logs/tool_calls/oauth_*; migrations 001–012)
```

## 2. 17 模組與依賴方向（→ 為「依賴於」）

| # | 模組 | 狀態 | 依賴 |
| --- | --- | --- | --- |
| 1 | ai-director (V3) | IMPLEMENTED | services/director, store, authz, flags, providers.chat, schemas/director-turn |
| 2 | workbench | IMPLEMENTED | store, providers.chat/image, canvas (adopt) |
| 3 | canvas | IMPLEMENTED | store, providers.image/tts/video, comfyui, ffmpeg, job |
| 4 | mcp-remote | IMPLEMENTED | iam (tokens/oauth/db), services/*（例外見 §4） |
| 5 | cli | IMPLEMENTED | REST API (app.py)；mcp stdio 需 mcp/anyio/httpx2 |
| 6 | skill-library | IMPLEMENTED | skill/ (DATA), iam gate, PyYAML |
| 7 | skill-router | DEFERRED | 不存在（ARCH-SKL-001；使用者指定 slug） |
| 8 | model-provider | IMPLEMENTED | requests；.env 金鑰；data/model_status.json |
| 9 | compute-gpu | PARTIAL | comfyui.py, deploy/server_wan|ltx.py, reach_gpu.py flock |
| 10 | authn-authz | IMPLEMENTED | iam/db (PG), Argon2id, PyJWT, Google OAuth |
| 11 | project-isolation | IMPLEMENTED | store.py, services/*, config DATA 樹 |
| 12 | asset-mgmt | PARTIAL | store, ffmpeg/ffprobe, data/media/ |
| 13 | db-migration | IMPLEMENTED | psycopg3, migrations/001–012 |
| 14 | job-mgmt | PARTIAL | providers (video), threading, data/jobs/ |
| 15 | prod-bridge | IMPLEMENTED（僅匯入） | services/package+schema+idempotency, director, store |
| 16 | nle-bridge | DESIGN_ONLY | （設計上位於 Canonical Timeline 下游，兩者皆未實作） |
| 17 | install-deploy | PARTIAL | requirements.txt, .env, PostgreSQL, ffmpeg, systemd/launchd |

> 註（r2，r3 依 Codex r2 指正條件化）：install-deploy 狀態依路徑分列——macOS install.command 與 git clone＋scripts/ 路徑 IMPLEMENTED（腳本冪等、systemd/launchd 模板在）；**安裝包路徑（macOS／Linux）BROKEN**（G-18 包根執行 `cd ..` 缺陷——父目錄無 app.py 則 :61 中止、父目錄恰有 app.py 則於錯誤目錄繼續，P0，見 W-00）。與 [module-capability-matrix.md](module-capability-matrix.md) §17 一致。

## 3. 模組間資料流（單向為主）

- **Workbench→Canvas**：`_wb_canvas_nodes`（app.py:3803）→ canvas PUT → adopt（app.py:2708），冪等 by `_ingested`＋content_hash。
- **Canvas→Job→Asset**：video 節點→job（app.py:2510；**拒 local-wan/ltx** :2617-2618，**ComfyUI 與雲端允許**）→完成回寫分流（Canvas job shot_id=node ID :2651 → `_canvas_job_finish`（app.py:2662-2694）寫回節點 output、**不呼叫 `_shot_version`**；AssetVersion 延後至 adopt app.py:2771 時建）。專案工作室 shots video（app.py:1660）完成分流：**地端 worker**（_local_wan_worker :1601，自行寫 job＋shot.video :1640-1646，不經 `_job_finish_download`）／**雲端**（輪詢 :1786→`_job_finish_download` :1847 寫 shot.video :1866，不呼叫 `_shot_version`）。`_shot_version`（def :2343）呼叫點僅 adopt（:2771）與 workbench image（:3632）——即 AssetVersion 只在採用/工作台出圖時建立；F12 還原走 `_activate_version`（:2696）。
- **Director（V3）**：隔離於 `data/director/`，不寫 Canvas；→Canvas 直連為 M5 DESIGN_ONLY（CanvasBinding 全域 grep 零程式碼命中；`affected_canvas_nodes` 恆空陣列 reach_mcp/tools.py:293）。
- **外部 Agent**：一律 CLI/MCP→services；AST 守門禁止 reach_mcp import store/providers（tests/test_mcp_tools.py:33-56）。

## 4. 已知耦合與例外（詳見 gap register）

- 入口層四個入口共享 `data/projects/<pid>.json` 的 `plan["canvas"|"canvas_sources"|"workbench"]`，靠 project_lock 串行（store.py:126-131）；Director V3 為唯一隔離命名空間。
- MCP 例外直接讀取：`skill_list/skill_read`→skill/ 檔案（tools.py:366-426）、`model_*`→config.PROVIDERS（tools.py:429-460）。
- app.py:52-71 monkey-patch `store.save_job` 補蓋 created_by/workspace_id（契約隱式）。
- iam↔app 以回呼注入解循環（`PUBLIC_PROJECT_CHECK` app.py:4648），刻意設計。
