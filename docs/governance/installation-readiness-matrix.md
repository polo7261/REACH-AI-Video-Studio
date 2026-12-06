# Installation / Upgrade Readiness Matrix — REACH AI Video Studio

> 依據：任務規格 §八安裝架構唯讀檢查清單（逐項對照）＋盤點報告 agent 5（install-deploy）。
> **總判定向未實際 Clean Install 前：任何項目不得宣告安裝驗證 PASS**（規格 §八硬性要求）。
> 判定詞：**READY**（靜態證據支持，待實機）／**GAP**（有明確缺陷，見 Gap 編號）／**UNVERIFIED**（無證據）／**N/A**（不適用）；「READY-with-conditions」＝靜態 READY 但需先清列明的 Gap。未實機執行一律視同 NOT_RUN，不得列 PASS。

## 1. 檢查對象清單（規格 §八第一段）

| 對象 | 現況 | 判定 |
| --- | --- | --- |
| deploy/ | deploy/server_wan.py(:35331)/server_ltx.py(:35332)/chain_run.py/reach_gpu.py（跨程序 flock GPU 鎖，card timeout 3600）——GPU server 腳本，非主服務部署 | READY（腳本在） |
| Installer | install.command(73 行,macOS)、scripts/install_server.sh(160 行,systemd/launchd 服務化，自述支援 macOS／Linux)；**無 Dockerfile/compose** | GAP（G-01/G-18，見 §2、§3-3） |
| Dependency Manifest | requirements.txt 23 行；混合釘版（flask/waitress/requests/psycopg/argon2-cffi 用 `>=`；mcp==2.3.0/a2wsgi/anyio/httpx2/uvicorn/starlette/PyJWT/PyYAML/opencc/cryptography 用 `==`） | GAP（G-02 缺 pytest） |
| Lockfile | **無** pip lock/requirements 雜湊鎖定——`>=` 項目（flask/waitress/requests/psycopg/argon2-cffi）升級漂移風險 | GAP |
| .env.example | 69 行；程式有讀未列 18 項（DIRECTOR_V3/MCP_REMOTE/PAT_ENABLED/OAUTH_ENABLED/REACH_HOST/REACH_TOKEN 等）；SECRET_KEY 死變數；GOOGLE_CLIENT_ID/SECRET 僅註解但 oauth_http.py 直讀 | GAP（P3 收斂） |
| DB Migration | 12 個 SQL（001–012）；手動 `python -m reach_video.iam migrate`；**啟動不自動 migrate**；無 down | GAP（G-12） |
| systemd / Docker 設定 | systemd 單元模板（INSTALL.md:52-72、install_server.sh:127-141）＋launchd plist（:143-158）；無 Docker（僅 healthcheck 重啟 DB 容器用） | READY（systemd）/N/A（Docker） |
| Service Startup | `python app.py`（waitress，REACH_PORT/THREADS env，app.py:4650-4670）；serve_asgi.py 選用；launchd/systemd 仍走 python app.py（INSTALL.md:108-110 自承） | READY |
| Model Provider Configuration | 金鑰全 .env（install.command chmod 600）；Provider 預設 192.168.0.x 硬編碼（config.py:95,107,119,131,142，.env.example:34-44 同源）需部署覆寫（07-dgx-deploy.md:18-19 自承） | GAP（文件已知，P3） |
| GPU Runtime Requirements | 地端 GPU server 需手動 export REACH_*_KEY（server_ltx.py:24 未設拒啟）；ComfyUI 外部程序需人工啟動；無 supervisor | UNVERIFIED（未實機） |
| Health Check | **無 /api/health**；reach_healthcheck.sh cron 每分鐘：DB 埠(/dev/tcp)→docker restart、HTTP 打首頁 2xx/3xx/401、kickstart/systemctl restart 自癒（STAB-01） | GAP（G-10） |
| Backup / Restore | **無任何腳本或文件** | GAP（G-11） |
| Upgrade / Rollback | Upgrade 路徑文件化（pip install+migrate，INSTALL.md:74-113）；**Rollback 無文件**（migration 單向無 down） | GAP |

## 2. Linux Server 獨立安裝性（規格 §八：不依賴開發主機隱藏設定）

**判定：條件性可安裝（GAP ×4）**——install_server.sh 提供 --port/--service/--uninstall、systemd 單元、.env 冪等管理（:89-95）；start.command 的 LAN IP 偵測有 Linux 分支（hostname -I，:33-36）。但有四個缺口阻礙「不依賴開發機」：

1. **PostgreSQL 佈建無文件**：全 repo 無 createdb/docker run 說明；唯一線索是 healthcheck 預設容器名 reach-iam-postgres（暗示 DB 在 Docker 但無建置腳本）——新機管理員無從建 DB。
2. **build_installer.sh 白名單缺口**（G-01）：用安裝包（非 git clone）部署時 schemas/reach_mcp/reach_cli/skill/workflows 全缺——runtime 必壞。git clone 路徑不受影響。
3. **Python 版本矛盾**（G-03）：3.10 機器放行後 httpx2 安裝失敗。
4. **測試硬編碼開發機路徑**：test_skl04e_r7_closure.py:27、test_skl04e_env_guard.py:21 寫死 `/Users/sky/...`（僅影響跑測試，不影響安裝本身）。

依賴開發機隱藏設定之處（清點）：tests 硬編碼 .venv python；Provider 192.168.0.x 預設；GPU server 手動 export 金鑰；repo 假設 clone 在家目錄可寫路徑。**主程式（reach_video/reach_mcp/reach_cli/app.py）內無 /Users/sky 硬編碼**（config.py:12 以 repo ROOT 相對解析）——已驗證。

## 3. 規格 §八「特別檢查」逐項

| # | 檢查項 | 結果 | 證據 |
| --- | --- | --- | --- |
| 1 | 絕對路徑硬編碼 | 主程式無 /Users/sky；tests 與 tools 有（可用 env 覆寫）；README/INSTALL 範例用 ~ | reach_mcp.py:7-8、tools/skl04_test_env.sh:483 |
| 2 | 本機專屬設定 | Provider 192.168.0.x 預設＋DGX 文件自承必覆寫 | config.py:95-142、07-dgx-deploy.md:18-19 |
| 3 | 遺漏依賴 | pytest 缺；installer 白名單缺口；install_server.sh 包根執行缺陷 | G-01、G-02、G-18 |
| 4 | Python / Node 版本 | 三方矛盾（G-03）；Node 僅 Playwright e2e（devDependencies，無 test script） | INSTALL.md:13 vs install.command:10 |
| 5 | DB 初始化順序 | 安裝→手動 migrate→啟動；忘跑→IAM 壞（文件已警告）；啟動無自檢（G-12） | INSTALL.md:95-104 |
| 6 | Port 衝突 | 35350 主服務（app/serve_asgi/healthcheck/chain_run 四處引用）；35331/35332/35333 GPU；**35351 全 repo 無使用**（.env.example 若有提及屬殘留）；獨立於 REACH-AI-Image:35320 | app.py:3,4654、scripts/reach_healthcheck.sh:12 |
| 7 | 資料目錄權限 | 僅 .env chmod 600；data/ 跟隨 process umask；store 鎖檔 0o600（store.py:112）一般 JSON 無特殊處理 | install.command:59、install_server.sh:85 |
| 8 | FFmpeg / GPU / CUDA | ffmpeg 系統依賴——macOS `brew install ffmpeg`（INSTALL.md:20）、Linux `sudo apt install ... ffmpeg`（INSTALL.md:35）皆有指引；app.py:2107-2109 回提示、_ffbin Homebrew fallback :2058-2065；GPU/CUDA 未驗證 | UNVERIFIED（GPU 部分；ffmpeg 指引已備） |
| 9 | ComfyUI/Provider 不可用處理 | ComfyError 拋出、無重試、job 落 error 原樣；queue/併發無上限（G-08） | comfyui.py、G-08 |
| 10 | API Key 注入及安全儲存 | .env（600）＋set_provider_config 寫回 .env（config.py:472-509）＋API 遮蔽（public_config:516-546）＋CLI redact（client.py:63,76-77） | READY |
| 11 | 重複安裝 Idempotency | install.command/install_server.sh 冪等（保留 .env、壞 venv 重建、pip 重跑安全）——**應用層安裝冪等靜態判定 READY，未實機** | install.command:41-63 |
| 12 | Migration 與程式版本相容 | 單向檔名排序（db.py:113-125）；wtemplates docstring 錯引 007 實為 012；schema_migrations 記錄機制在 | GAP（G-12、G-17） |

## 4. 升級／重啟／回滾路徑

> **執行狀態聲明（r2）**：以下四類演練——Clean Install／Upgrade／Backup-Restore／Rollback——**全部 NOT_RUN**（本輪唯讀盤點，未執行任何安裝/升級/備份/回滾實機操作）；表中判定僅為靜態證據評估，不得視為 PASS。

| 情境 | 路徑 | 判定 |
| --- | --- | --- |
| 全新安裝（macOS） | install.command→start.command（+手動 migrate） | 靜態 READY；**NOT_RUN（未實機，不記 PASS）** |
| 全新安裝（Linux） | install_server.sh→systemd（+DB 佈建無文件、+手動 migrate） | GAP ×2＋**G-18（包根執行 `cd ..` 缺陷——父目錄無 app.py 則中止、恰有 app.py 則誤裝，P0；安裝包路徑 macOS／Linux 皆受影響）**——安裝包路徑 BROKEN；git clone＋scripts/ 路徑不受 G-18 影響；**NOT_RUN** |
| 升級 | pip install -r requirements.txt＋python -m reach_video.iam migrate（INSTALL.md:74-113） | 靜態 READY；**NOT_RUN（未演練）** |
| 重啟 | 孤兒 job 回收（app.py:1570,4663）＋recover_stale_turns（:4666） | 機制在；**NOT_RUN（未實機驗證）** |
| Backup / Restore | **無腳本無文件（G-11）** | GAP（G-11）；**NOT_RUN（未演練）** |
| 回滾 | **無**：migration 無 down、無版本化 release、無回滾文件（改善計畫見 W-03：無 Git 安裝包回退設計） | GAP（G3 必查項）；**NOT_RUN** |

## 5. 總判定

- **本機（macOS）開發/單機路徑**：靜態證據支持可安裝（腳本冪等、.env 保護、recover 掛鉤齊）——**READY-with-conditions**（G-02/G-03/G-12 補齊後）。
- **Linux Server 交付路徑**：GAP——G-01（若走安裝包）、G-18（安裝包包根執行 `cd ..` 缺陷：父目錄無 app.py 則中止、恰有 app.py 則誤裝，P0）、DB 佈建文件、G-03、G-10/G-11/rollback 補齊前，**不得進入 G3**。git clone＋`bash scripts/install_server.sh` 路徑不受 G-18 影響，但仍有 G-03 與 DB 佈建缺口。
- **下一步（需所有者批准後執行）**：乾淨機/容器實際 Clean Install 演練一次，證據（指令＋輸出）歸檔 docs/audit/，屆時本表 UNVERIFIED/靜態 READY 項才可翻 PASS。
