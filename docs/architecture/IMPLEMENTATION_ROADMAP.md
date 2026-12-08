# Implementation Roadmap 與驗收清單（M0 草案）

- 狀態：M0 草案，待審查
- 治理：Haiku 唯讀探索 → Sonnet 規格與任務分解 → OMP 實作 → Codex 第二意見與安全審查 → Opus Advisor（架構鎖定前、同一問題重複兩次、宣告完成前）
- 每個 Phase：獨立分支、獨立測試、獨立審查、獨立提交；**真實 GPU／NLE 未測者標示「未驗證」，不得記為 PASS**
- 測試一律隔離：`REACH_DATA_DIR` 暫存目錄、獨立 port、Mock Provider；不得指向 35350、正式 store 或未授權 GPU

---

## M0：現況唯讀調查與架構契約（本次）

| 交付 | 文件 |
|---|---|
| 1 現況架構圖、2 耦合分析、3 新 Pipeline | `AI_VIDEO_PRODUCTION_PLATFORM.md` |
| 4 Package Schema | `PRODUCTION_PACKAGE.md` |
| 5 MCP + IAM | `MCP_SERVER.md`、`MCP_TOOL_CONTRACT.md` |
| 6 資料模型 | `DIRECTOR_PROJECT_ISOLATION.md`、`CHARACTER_VISUAL_BIBLE.md` |
| 7 Wireframe | `AI_DIRECTOR_V3.md` |
| 8 Director→Canvas | `DIRECTOR_TO_CANVAS.md` |
| 9 Timeline | `CANONICAL_TIMELINE.md` |
| 10 NLE 矩陣 | `NLE_EXPORT_BRIDGE.md` |
| 11 Migration/Rollback | `MIGRATION_PLAN.md`、`ADR-0001` |
| 12 分階段計畫 | 本文件 |

**出關條件**：Codex 獨立審查 + Opus Advisor 鎖定架構；§「待決策」全部拍板。

### 待決策（審查時拍板）

| # | 議題 | 建議 |
|---|---|---|
| D1 | MCP 部署拓撲：A 單一 ASGI 程序 vs B 獨立 Gateway | **A** |
| D2 | Director 創作物件存 JSON vs PostgreSQL | **JSON**（M1），稽核類存 PG |
| D3 | FCPXML 預設版本 | **1.10**（DTD 公開可驗證），1.13/1.14 實測後開放 |
| D4 | Premiere 是否加 OTIO | 第一階段**不加**，只做 XMEML |
| D5 | `reach_mcp.py` 去留 | M1 限 dev、M2 改代理、之後移除直連 |
| D6 | Phase F 解析 bug 是否先 hotfix | ✅ 已 hotfix（`_director_parse` 接受 ```json 分鏡；original/adapt 的 Markdown 即劇本） |

---

## M1：Director Project Isolation 與 Production Package

| 任務 | 內容 |
|---|---|
| M1-1 | store：`fcntl.flock` 檔案鎖 ✅ 已完成；抽出通用 `save_document/load_document(namespace, id)`（待做） |
| M1-2 | 抽出 `reach_video/services/`（director、assets、jobs、models、skills）；Web 路由改呼叫 service（先只搬 Director 需要的部分） |
| M1-3 | `data/director/` 命名空間、`dp_` id、實體 CRUD service、revision/409 |
| M1-4 | PG `005_director.sql`：import_records、agent_runs、tool_calls、export_records |
| M1-5 | Production Package JSON Schema、驗證器、ZIP 安全解壓、Preview、冪等 |
| M1-6 | REST：`/api/director/projects*`、`/api/director/<dp>/import`（Cookie 授權；MCP 於 M2 接上） |
| M1-7 | `/media/director/<dp>/<name>` 與授權 |
| M1-8 | `reach_mcp.py` 在多使用者模式預設拒絕啟動（`MCP_STDIO_DIRECT=1` 過渡 opt-in）✅ 已完成 |

驗收：
- [ ] 重複匯入（同 Idempotency-Key）不產生重複專案；同鍵不同內容 409
- [ ] Zip Slip／zip bomb／符號連結／絕對路徑／跨專案素材引用測試全數被拒
- [ ] `GET /api/projects` 不出現 Director 專案；`GET /api/director/projects` 不出現其他專案
- [ ] 非成員 404、viewer 寫入 403
- [ ] 兩執行緒＋兩程序併發寫同一 dp：無遺失更新（rev 正確遞增）
- [ ] IAM／Workbench／Canvas 既有測試全綠

## M2：Remote MCP、IAM、CLI

| 任務 | 內容 |
|---|---|
| M2-1 | PG `004_tokens.sql`；PAT 發放/撤銷（UI + CLI `reach token`） |
| M2-2 | gate Bearer 路徑；D16a 加 `token_scopes` 宣告 |
| M2-3 | OAuth 2.1 AS（PKCE、resource indicator、iss）、Protected Resource Metadata；Google OIDC 作為登入方式（若 IAM 尚未實作則本 Phase 先做 PAT，OAuth 列 M2b） |
| M2-4 | 官方 MCP Python SDK（鎖版本）＋ uvicorn/Starlette 掛載（方案 A） |
| M2-5 | P0 工具 17 支，全部經 services；ToolCall/audit |
| M2-6 | `reach mcp stdio` 代理；`reach_mcp.py` 直連模式停用 |

驗收：`MCP_SERVER.md` §8 全部；加上 Claude Code 實機匯入一次（紀錄版本與截圖；未做 = 未驗證）。

## M3：AI Director Workspace

| 任務 | 內容 |
|---|---|
| M3-1 | V3 UI（左/中/右欄、Mobile 抽屜、Light/Dark、i18n） |
| M3-2 | 劇本、分鏡、角色、場景、Visual Bible、Skill 編輯器；自動儲存＋衝突處理 |
| M3-3 | 對話改結構化輸出 + response_type；非同步 turn（重新整理不遺失） |
| M3-4 | 匯入摘要、事實色標與「確認為事實」 |
| M3-5 | 版本差異檢視 |
| M3-6 | Legacy 檢視與升級；feature flags |

驗收：
- [ ] 匯入後劇本/分鏡/角色可繼續修改並產生 revision
- [ ] 角色與 Visual Bible 可存成 workspace 範本並在新專案重用
- [ ] SkillReference 記錄 version + sha256；Skill 檔變更後提示
- [ ] 不再出現空 Draft 卡；無強制存入 Workbench
- [ ] Playwright：Desktop/Mobile × Light/Dark 截圖比對

## M4：圖片生成與素材版本

- Model Registry 新增 `capabilities`；UI 改讀 Registry（移除寫死）— **IMPLEMENTED**（PR #21）
- 角色參考圖、分鏡圖 Job；AssetVersion 選定/比較
- **雲端額度不足偵測與提醒**（[M4_QUOTA_ALERT_SPEC.md](M4_QUOTA_ALERT_SPEC.md)）— **IMPLEMENTED**：
  統一辨識 `QUOTA_EXHAUSTED`、重用 `_quota_like`／`mark_model`／`model_status.json`（不新增 PG 表）、
  UI「〇〇模型額度不足，請儲值」、不建殘缺 job、Model Center 顯示狀態與時間、手動解除／定時試探
- ~~額度與預授權（token allowance、plan budget）；`approval_required` 流程~~
  → **延後至多使用者／Agent 全自動階段**（社長 2026-12-07 裁決），不實作；
  規格留檔 [M4_PREAUTH_SPEC.md](M4_PREAUTH_SPEC.md)（標 DEFERRED）

驗收：
- [ ] 額度不足時：Provider 錯誤被歸為 `QUOTA_EXHAUSTED`（與一般錯誤分開，有單元測試）
- [ ] 額度不足時：UI 顯示「〇〇模型額度不足，請儲值」，不顯示一般錯誤
- [ ] 額度不足時：**不建立 job**（`app.py:1757`、`app.py:2650` 之前短路；測試斷言無 job 檔）
- [ ] Model Center 顯示各模型額度狀態與發生時間；可手動清除；可重新試探
- [ ] 既有 `_quota_like`／`mark_model`／`model_status.json` 相容（舊資料可讀）
- [ ] ~~未授權生成不呼叫任何 Provider（以 Mock 計數器驗證為 0）~~ → 延後（預授權階段）
- [ ] 每張圖可追溯 shot_id / character_id → job_id → prompt_hash
- [ ] ComfyUI 實機（192.168.0.240）flux2-dev 產圖一次：**需社長同意後才執行**；未執行則標示未驗證

## M5：Director-to-Canvas Graph Builder

- 新節點種類、`_director` 身份欄位、CanvasBinding、Build/Diff Preview/衝突處理

驗收：
- [ ] 同一 plan revision 重複 build：0 新增節點
- [ ] 修改分鏡後 build：只更新未分歧欄位；分歧欄位列入 conflicts；output 標 stale 不刪除
- [ ] 刪除鏡頭：節點標 orphaned、不刪除
- [ ] 從已選圖片續生影片：source_asset_version_ids 正確

## M6：影片、音訊、字幕、Job Scheduler

- 影片/TTS/音樂/音效/字幕 Job；取消、重試、結果追溯；GPU 併發上限（per endpoint）；預算扣抵

驗收：
- [ ] 取消後結果不寫回（沿用終態協定）
- [ ] 重試產生新 job_id 並關聯原 job
- [ ] wan22-i2v 實機一次（需同意；否則未驗證）

## M7：Canonical Timeline 與 NLE Export

- Timeline 模型、`timeline_build`（ffprobe 整數時間）；XMEML、FCPXML 1.10、OTIO adapter；Media Package、Relink、Compatibility Report；compose 可從 Timeline 渲染

驗收：`CANONICAL_TIMELINE.md` §5、`NLE_EXPORT_BRIDGE.md` §6；三套 NLE 實機匯入各一次（未做 = 未驗證）

## M8：Desktop Bridge 與雙向交換研究

- Resolve Scripting API、FCP Apple Events、Premiere UXP 可行性報告；**只出研究報告與 PoC，不宣稱雙向同步**

---

## 端到端驗收（全計畫）

企業會議 Markdown → MCP Import → Director Project → Script → Storyboard → Characters → Image Generation → Canvas → Video → Timeline → NLE Export。

| 檢查 | Phase |
|---|---|
| MCP 使用者身份正確；未授權呼叫被拒 | M2 |
| 重複 Import 不產生重複專案 | M1/M2 |
| Director 專案與其他專案不混用 | M1 |
| 劇本及分鏡可以繼續修改 | M3 |
| 角色及視覺風格可重用 | M3 |
| Skill 正確引用版本 | M3 |
| Canvas Build 不產生重複節點；分鏡修改不覆蓋使用者畫布 | M5 |
| 未授權生成不消耗 GPU 或雲端額度 | M4/M6 |
| 生成結果能追溯至 shot_id | M4–M6 |
| Timeline 時間與實際影片長度一致 | M7 |
| 媒體檔案不遺失（checksums） | M7 |
| Premiere / Resolve / FCP 可匯入（實機） | M7 |
| IAM、CLI、Workbench、Canvas 全量回歸 | 每個 Phase |
