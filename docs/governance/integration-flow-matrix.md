# Integration Flow Matrix — REACH AI Video Studio

> 依據：main `4d003af`（2026-12-06）唯讀靜態追蹤（5 份並行盤點報告交叉）。
> 判定：**OK**＝路徑全程有實碼且有測試；**PARTIAL**＝主幹有碼但有缺口/無直接測試；**BROKEN**＝存在但違反契約；**DESIGN_ONLY**＝無實碼。

## 1. 九條 Flow

### IF-1 Web → Service → Database — OK
Web（app.py Flask 路由）→ services/*（director/package/authz/skill_access）→ store.py JSON 或 iam/db.py PostgreSQL。
證據：gate 接線 app.py:79→http.py:570-577；_ws_enforce app.py:82-152；services 呼叫 store（director.py NS:23）；PG 端 service.py/tokens.py/oauth.py 自持 SQL 經 db.tx()（db.py:63-68）。測試：test_iam(60)、test_authz_matrix（url_map×角色全矩陣）、test_m3_services(30)。
備註：PG 無 connection pool（db.py:63-68 短連線）；workspace 角色每請求查庫無快取（workspace.py:53-65）。

### IF-2 MCP / CLI → Shared Service — OK
reach_mcp/tools.py 17 支→services/*；reach_cli→REST（REST 再進同一批 services/store）。
證據：tools.py:13-15（import svc_director/package/idempotency）、:389,412,414（skill_access）、:80-84（authz）；AST 守門 test_mcp_tools.py:33-56 禁 import store/providers。CLI 17+9+24 測試。
例外（已登記 gap）：skill_read/model_* 直接讀檔/registry（tools.py:366,429-460）；舊 stdio reach_mcp.py:18-21 直呼 store/providers 繞 IAM（過渡，MCP_STDIO_DIRECT=1 才可在多用戶啟動）。

### IF-3 AI Director → Workbench → Canvas — PARTIAL
現況：Director（V3）與 Workbench **平行**（ADR-0001 決策 2）；Director 只能經 legacy `to-workbench`（app.py:3218，寫入受 DIRECTOR_LEGACY_WRITE gate :3043-3049）間接抵達 Canvas；Workbench→Canvas 直達（_wb_canvas_nodes :3803→adopt :2708）。Director→Canvas 直連（CanvasBinding）＝M5 DESIGN_ONLY：全域 grep 零程式碼命中；MCP payload `affected_canvas_nodes` 恆空（tools.py:293）。
測試：test_workbench/test_wb_resync/test_adopt 涵蓋 Workbench→Canvas 段；Director→Canvas 段不存在（符合現階段設計）。

### IF-4 Skill Router → Model Provider — DESIGN_ONLY（Router 段）
自動 Router 不存在（ARCH-SKL-001）。現行路徑：使用者指定 slug→app.py:2973-2974 白名單驗證→_skill_prompt（:2979-2993）注入 chat 系統提示→providers.chat（model-provider）。skill 側測試：test_skl02_skill_access(8)。Router→Provider 段＝N/A。

### IF-5 Canvas → Generation Job → GPU Worker — PARTIAL
Canvas run（app.py:2510）：text/image/audio 同步呼叫 providers；video 依 provider 分流——
- **Canvas video 提交面**：拒絕 **local-wan/ltx**（app.py:2617-2618 回 400「地端影片目前請在專案工作室使用」），但 **ComfyUI（is_comfy）允許**：i2v 明確支援（app.py:2629-2630「目前只有 MiniMax-H3 與地端 ComfyUI 支援首幀生成影片」）；提交後走 `providers.video_create`（providers.py:383，ComfyUI 分流 :389）→Job（store.py:567 job_lock、終態協定 :580-606）；job dict 的 `shot_id`＝node ID（app.py:2651），**永不命中真 shot**。
- **專案工作室 shots video（app.py:1660）**：local-wan/ltx 走**地端 worker**（_local_wan_worker app.py:1601，受 REACH_LOCAL_GPU_CONCURRENCY semaphore app.py:1565-1566）；雲端 provider 走 `providers.video_create`（app.py:1749）。
- **四條完成流程不可混為同一流程**（r3 依 Codex r2 指正由三條細分為四條；r4 依 Codex r3 指正加註【A】–【E】情境標籤——「不呼叫 `_shot_version`」僅適用於經原始碼逐點確認無該呼叫的具體路徑；每條箭頭皆有 file:line 證據）：
  1. **【A】Local Worker Video Completion**（shots video 地端）：_local_wan_worker（def app.py:1601）背景執行緒自管——download timeout 900（app.py:1627）、鎖內自寫 job＋**shot.video**（app.py:1630-1646，`:1644` `shot["video"] = name`）；**不經**輪詢路由 /api/jobs/<jid>（:1808-1810 對 local-wan/ltx 短路）、**不經** `_job_finish_download`、**不呼叫** `_shot_version`。
  2. **【B】Cloud Video Completion**（shots video 雲端）：輪詢路由 /api/jobs/<jid>（app.py:1786-1788）→`video_poll`（providers.py:461）→download timeout 300（app.py:1827）→`_job_finish_download`（def app.py:1847）：media 落檔＋job.video/video_url（app.py:1862）＋**shot.video**/video_meta（app.py:1864-1880，僅當 job.shot_id 命中真 shot）；**不呼叫 `_shot_version`**（經原始碼確認：`_shot_version` 呼叫點僅 :2771/:3632，此路徑無該呼叫；AssetVersion 延後至 adopt，見流程③）。
  3. **【D＋E】Canvas Adopt／Workbench Image Version Flow**：`_shot_version`（def app.py:2343）**全部呼叫點僅兩處**——app.py:2771（adopt route，def :2708：節點 output→AssetVersion＋_activate_version）與 app.py:3632（workbench image route，def :3574；:3638 `image_versions` 寫回、:3639-3641 `image`/`active_image_version_id`/status 同請求內寫回）；即 **AssetVersion 只在【D】採用與【E】工作台出圖時建立**；【A】【B】【C】三條生成完成流程本身不呼叫 `_shot_version`。
  4. **【C】Canvas ComfyUI/雲端 Video Job Flow**：Canvas video job（shot_id=node ID :2651）→同一輪詢路由→`_job_finish_download` 不命中真 shot（不寫 shot.video）→`_canvas_job_finish`（def app.py:2662-2694，F06 stale-job guard）寫回**節點 output**；**函式內不呼叫 `_shot_version`**（經原始碼確認：grep 全檔呼叫點僅 :2771/:3632，`_canvas_job_finish` :2662-2694 內無該呼叫）——AssetVersion 延後至使用者 adopt（app.py:2771，【D】）時建立。
證據：test_canvas_run(4)、test_store_flock(4 程序×40 增量)、孤兒回收 app.py:1570。
缺口：ComfyUI 提交與雲端 job 不在 semaphore 內（gap register G-08）；per-endpoint 併發上限未實作（M6）。

### IF-6 Job Result → Asset → Adopt / Bind — OK
四條完成回寫路徑（與 IF-5 分流一致，不可混寫；r3 對齊四流程，r4 加註【A】–【E】情境標籤，詳 IF-5）：
【A】＝Local Worker Video Completion；【B】＝Cloud Video Completion；【C】＝Canvas Video Job Completion（ComfyUI/雲端，寫節點 output）；【D】＝Canvas Adopt AssetVersion；【E】＝Workbench Image Version Writeback。
1. **【A】Local Worker Video Completion**：worker 執行緒鎖內自寫 job＋shot.video（app.py:1630-1646，`:1644`）；download timeout 900（:1627）；不經輪詢路由、不經 `_job_finish_download`、不呼叫 `_shot_version`。
2. **【B】Cloud Video Completion**：succeeded→`providers.download`（app.py:1827 timeout 300）→`_job_finish_download`（def app.py:1847，鎖內重讀守衛）：media 落檔＋job.video/video_url（:1862）＋**shot.video/video_meta（:1864-1880，僅當 job.shot_id 命中真 shot）**；不呼叫 `_shot_version`（經原始碼確認：呼叫點僅 :2771/:3632，此路徑無該呼叫）。
3. **【D＋E】Canvas Adopt／Workbench Image Version Flow**：`_shot_version`（def app.py:2343，av_/g_ 版本紀錄）呼叫點僅 app.py:2771（adopt，【D】）與 app.py:3632（workbench image，【E】：同請求內 :3638 `image_versions` 寫回＋:3639-3641 `image`/`active_image_version_id`/status）；adopt 冪等 by generation_id、OCC 409（:2727-2728）、F12 以 asset_version_id 還原（:2736-2749，`_activate_version` def :2696）→bind（:2785）。
4. **【C】Canvas ComfyUI/雲端 Video Job Flow**：job.shot_id＝node ID 永不命中真 shot（app.py:2651）→`_job_finish_download` 不寫 shot.video→`_canvas_job_finish`（app.py:2662-2694）寫回**節點 output**（含 generation_id、source_asset_version_ids）→adopt 時以 output 建 AssetVersion（app.py:2771 呼叫 `_shot_version`，【D】）。
證據：test_adopt(30+)、test_shot_identity（sh_/av_legacy_ 穩定性）。

### IF-7 Authentication → Project Ownership — OK
login/session/PAT→gate（http.py before_request）→_ws_enforce（app.py:82-152 工作區角色）→project CRUD（create 驗 workspace_id 嚴格 w_[0-9a-f]{10}＋authorize("write") :1080-1152）→visibility（audit-first :1152-1171）→PUB-01 匿名唯讀 fail-closed（_pid_is_public :177-199）。
證據：test_authz_matrix、test_s2_personal_ws(4)、test_pub01_public_browse、e2e_loginwall。
缺口：ownership 移轉（POST /move）未實作；S2b 團隊工作區/邀請 API 未實作。

### IF-8 Project → Package Import / Export — PARTIAL
Import：OK——REST :4338-4373＋MCP tools.py:193-209→package.py（validate:130→_apply_merge:405-502→_publish_media:602-623→import_package:650-792 JSON-last commit）→data/director/；52 測試（zip slip/炸彈/冪等 TAKEOVER/孤兒媒體）。
Export：**未實作**——無 export route/函式/CLI 子命令（grep 零命中；僅測試端 roundtrip test_m1_package.py:331-342）。PRODUCTION_PACKAGE.md 設計提及匯出方向。

### IF-9 Installer → Configuration → Service Startup — PARTIAL
install.command/install_server.sh→venv＋.env（chmod 600）→（手動 migrate）→start.command/systemd/launchd→app.py __main__（recover_orphan_local_jobs :4663→waitress :4670）。
證據：腳本冪等（保留 .env、壞 venv 重建）；test_config_data_dir 驗 REACH_DATA_DIR。
缺口（詳 readiness matrix）：**G-18（P0：安裝包路徑包根執行 `cd ..` 缺陷——依父目錄條件中止或誤裝，見 gap register G-18）**、Python 版本三方矛盾、build_installer.sh 白名單漏 schemas/ 等、無 /api/health、migration 非啟動步驟、PostgreSQL 佈建無文件。**未實際 Clean Install，不得宣告 PASS**（規格 §八）。
**狀態定義釐清**：IF-9 的 PARTIAL 與 G-01/G-03 的「預期安裝失敗」不矛盾——PARTIAL 指「主幹有碼＋腳本冪等，但存在已知缺口且未實機驗證」；G-01/G-03 是其中兩個**決定性缺陷**（安裝包部署機器 runtime 必壞／Python 3.10 機器安裝必敗），即 PARTIAL 判定的成因之一。git clone＋Python 3.11+ 路徑靜態完整（故非 BROKEN）；缺口未清＋未實機（故非 OK）。

## 2. Anti-pattern 總表

| # | 類別 | 發現 | 證據 | 評級 |
| --- | --- | --- | --- | --- |
| 1 | Circular Dependency | app↔iam 回呼注入（刻意設計，非缺陷） | app.py:4648 | 記錄 |
| 2 | 跨模組不當耦合 | monkey-patch store.save_job 補蓋 created_by/workspace_id | app.py:52-71 | P2 |
| 3 | 重複業務邏輯 | 四套對話解析器；_skill_dirs/_SKILL_LANG_FILES/_dev_anonymous 各兩份；CLI canvas 客戶端樂觀鎖非原子 | app.py:419-435/487/3387、tools.py:367-385、http.py:105-106、director.py:65、reach_cli/canvas.py:11-13 | P2/P3 |
| 4 | 權限繞道 | 舊 stdio 直連無 IAM；director 媒體防護無 symlink containment | reach_mcp.py:18-21,212-229；app.py:4579-4592 vs :2385-2399 | P1（stdio 移除計畫已有）/P1 |
| 5 | 啟停順序 | recover 掛鉤齊備；migration 需手動（已文件化警告） | app.py:4651-4670、INSTALL.md:103-104 | P2 |
| 6 | 缺少依賴 | pytest 未宣告；installer 白名單漏 schemas/reach_mcp/reach_cli/skill/workflows | requirements.txt、scripts/build_installer.sh:17-20 | P1 |
| 7 | 錯誤傳遞 | 良好；MCP 稽核寫入失敗吞掉（設計取捨，參數已 hash 不落原文） | audit.py:43-44 | 記錄 |
| 8 | 版本相容性 | Python 版本三方矛盾；httpx2 不支援 3.10 | INSTALL.md:13 vs install.command:10 vs install_server.sh:42 | P1 |
| 9 | 資源競爭 | GPU semaphore 單點；media/jobs 磁碟無 GC | app.py:1564-1566,2510,2617 | P2 |
| 10 | Recovery | 孤兒回收/冪等 TAKEOVER/staging 必清齊備；無 backup/restore | app.py:1570,4663、package.py:698-710 | P2 |
