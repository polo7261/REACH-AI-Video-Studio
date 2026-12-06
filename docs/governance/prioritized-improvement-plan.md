# Prioritized Improvement Plan — REACH AI Video Studio

> 依據：[architecture-gap-register.md](architecture-gap-register.md)（G-01～G-18，含 P0 G-18）＋規格 §十一（本輪唯讀，Phase C 只提計畫不重構）＋ §十二（P0–P3 定義、只有影響當前交付契約的 P0/P1 才阻擋 Gate）。
> 每張工單先鎖驗收範圍（規格 §十一）；執行時走 G0（影響分析）→ G1（commit）→ G2（merge）紀律。
> **工單狀態聲明（r2）**：W-00～W-15 全部仍為**待實作工單**（未開工、無對應 runtime commit）；本文檔僅治理計畫，不構成任何工單已清償的證據。

## 0. 階段總覽

| 階段 | 工單 | 目標 | 阻擋何者 |
| --- | --- | --- | --- |
| C-0（最優先） | W-00 | 清償唯一 P0（G-18 安裝包路徑包根執行缺陷） | 未來 Release（G3）；不阻擋開發。**G3 排程：W-00 清償後該路徑才可排 Clean Install 演練** |
| C-1（本輪後第一批） | W-01、W-02、W-03 | 清償 G3 阻擋項 | 未來 Release（G3） |
| C-2 | W-04、W-05 | 安全面收斂＋測試環境可重建 | 不阻擋；G2 建議 |
| C-3 | W-06～W-10 | 品質/效能/運維 | 列管 |
| C-4 | W-11～W-15 | 文件與品質 | 列管 |

## 1. 工單（每張含：描述／證據／受影響模組／影響程度／最小改善方案／驗收條件／是否阻擋）

### W-00（P0→G3）install_server.sh 包根執行缺陷修復【G-18，Codex 審查 r1 發現】
- **描述**：install_server.sh:12 的 `[[ -f app.py ]] || [[ -f ../app.py ]] && cd ..`（and-or 左結合）在包根執行時仍會 `cd ..` 切出包外——**結果依父目錄條件而異（r3 依 Codex r2 指正條件化）**：父目錄無 app.py → :61 前置檢查 die（安裝中止，錯誤訊息誤導）；父目錄恰有 app.py → 於錯誤目錄繼續安裝（誤裝）。改為明確條件（僅當 app.py 不存在且 ../app.py 存在才 cd）。
- **證據**：scripts/install_server.sh:2（自述支援 macOS／Linux）、:12,61；scripts/build_installer.sh:28（腳本入包根）；shell 邏輯隔離重現證實（mktemp fixture：包根執行 cwd 變上層）。**Runtime 修復狀態：NOT_FIXED**（r1/r2 皆僅治理文件，未動程式）。
- **受影響模組**：install-deploy。
- **影響程度**：高（該路徑安裝中止或誤裝＝P0）；macOS install.command 與 git clone 路徑不受影響。
- **最小改善方案**：一行邏輯修正＋重打包＋解包根目錄實測（≤5 行變更）。
- **驗收條件**：build_installer.sh 產物解包後，於包根 `bash install_server.sh --port <隔離埠>` 走完前置檢查（REACH_DATA_DIR 隔離）。**G3 排程：W-00 清償＋重打包驗收後，該交付路徑才可排 G3 Clean Install 演練**；在此之前安裝包路徑（macOS／Linux）維持 BROKEN/NOT_RUN，不得記 PASS。
- **是否阻擋**：**阻擋 G3**（P0）；不阻擋開發。

### W-01（P1→G3）安裝包白名單補齊＋安裝三缺口（G-01/G-03 不分 OS；DB 佈建缺口屬 Linux Server 獨立安裝語境，見 readiness §2）
- **描述**：build_installer.sh 白名單補 schemas/reach_mcp/reach_cli/skill/workflows（G-01）；**Python 版本守衛兩處腳本皆須同時修正「MIN_PY 顯示字串」與「實際版本比較邏輯」**（install_server.sh:42 顯示＋:66-67 比較 `>= (3, 10)`；install.command:10 顯示＋:27 比較——只改字串會讓錯誤訊息說 3.11 但仍放行 3.10）；補 PostgreSQL 佈建文件（createdb 或 docker run 最小程序）。
- **證據**：scripts/build_installer.sh:17-20；install.command:10,27；scripts/install_server.sh:42,66-67；INSTALL.md（無 DB 佈建節）。
- **受影響模組**：install-deploy、prod-bridge。
- **影響程度**：高（安裝包部署的機器 runtime 必壞；3.10 機器安裝必敗）。
- **最小改善方案**：白名單 5 行＋版號／比較 4 處＋INSTALL.md 一節（≤35 行變更）。
- **驗收條件**：乾淨機以安裝包完成安裝→`python -c "import reach_mcp, reach_cli"` 成功→/api/schemas/production-package 200→**Python 3.10 環境被拒（兩腳本皆測）＋3.11+ 環境被允許**（拒絕與允許兩側都要有實測或隔離模擬證據）。
- **是否阻擋**：阻擋 G3（Release 前）；不阻擋開發。

### W-02（P1→G3）requirements 補 pytest＋backup/restore 最小文件
- **描述**：requirements.txt 增 pytest（或 requirements-dev.txt）（G-02）；INSTALL.md 增「備份與還原」一節：pg_dump＋data/ tar 最小程序＋restore 演練步驟（G-11）。
- **證據**：requirements.txt 無 pytest；INSTALL.md 無備份節。
- **受影響模組**：install-deploy、db-migration。
- **影響程度**：中。
- **最小改善方案**：1 行依賴＋1 節文件（含可執行指令）。
- **驗收條件**：新 venv 可跑 pytest --collect-only；在測試環境完成一次 restore 演練（證據歸檔 docs/audit/）。
- **是否阻擋**：G3 的 Backup/Restore 與 Dependency Integrity 項。

### W-03（P1→G3）/api/health＋migration 啟動自檢＋rollback 文件【r3 依 Codex r2 指正補依賴】
- **描述**：新增 GET /api/health（DB ping＋版本，不洩內部細節），healthcheck.sh 改接（G-10）；啟動時檢查 schema_migrations 缺表→明確錯誤（不自動 migrate）（G-12）；INSTALL.md 增 rollback 節（規格 G3-8）——**安裝包不含 `.git`，不得以 `git checkout` 當正式回滾方案**：設計適合無 Git 安裝包的版本回退方法（保留上一版安裝包檔案＋解包覆蓋前先備份 data/ 與 .env；如曾手動 migrate，回退前先確認資料相容性、必要時 pg_dump 快照），並要求在隔離環境實測一次回退演練。
- **依賴（r3 新增，依 Codex r2 指正）**：**W-03 依賴 W-02 的 Backup/Restore**——回滾須先有可信備份（pg_dump＋data/ tar，見 W-02）；回滾產物須包含**程式版本（上一版安裝包）與相容的 DB Snapshot** 兩者；演練須在隔離環境（REACH_DATA_DIR 暫存＋獨立 port＋測試 DB）完成**實際還原**（restore 走到底、非僅備份）；未實測前本工單驗收維持 **NOT_RUN**。
- **證據**：app.py/serve_asgi.py 無 health route；reach_healthcheck.sh:46-48 只打首頁；iam/__main__.py:24。
- **受影響模組**：install-deploy、db-migration、authn-authz。
- **影響程度**：中。
- **最小改善方案**：一個路由（~20 行）＋啟動檢查（~10 行）＋一節文件。
- **驗收條件**：DB 停→/api/health 503、恢復→200；未 migrate DB 啟動得明確錯誤；rollback 文件含資料相容性注意事項＋**無 Git 回退演練在隔離環境完成一次——含以 W-02 備份實際還原（程式版本＋相容 DB Snapshot），未實測維持 NOT_RUN**。
- **是否阻擋**：G3 的 Health Check／Rollback 項。

### W-04（P1，已證實→優先）director 媒體防護對齊＋MCP_STDIO_DIRECT 警示
- **描述**：director 側 media_director_file 重用 projects 側 containment 檢查（抽共用 helper）（G-05）；.env.example 的 MCP_STDIO_DIRECT 加顯著警示註解（G-04 前置）。
- **證據**：app.py:4579-4592 vs :2385-2399；reach_mcp.py:206-229；**G-05 已隔離重現證實**（2026-12-06：symlink 植入→跨專案讀取成功；遠端匯入不可觸發，safe_extract 拒 ZIP symlink）。
- **受影響模組**：ai-director、project-isolation、mcp-remote。
- **影響程度**：中（多用戶主機防護不一致；單機低；非遠端可觸發）。
- **最小改善方案**：抽 helper＋改一個呼叫點＋2 行註解；不動 SKL-04E 禁區。
- **驗收條件**：新增 symlink escape 測試（director 側）通過；既有 e2e_director_v3 不變。
- **是否阻擋**：否（G2 前建議完成；因重現證實列 C-2 首位）。

### W-05（P1）舊 stdio 直連退役排程
- **描述**：M3 r2 遺留清償後移除 reach_mcp.py（:210 自述「M2 後移除」）與 MCP_STDIO_DIRECT 過渡；依賴路徑改走 `reach mcp stdio` 代理（已 IMPLEMENTED）。**退役時必須同步：①`build_installer.sh:18` 的 FILES 白名單移除 `reach_mcp.py`（打包必需檔案清單）；②`app.py:370-375` /plugin 頁（mcp_script 指向 reach_mcp.py）與 `templates/plugin.html:98`、`static/shell.js:43,181,320` 的 i18n 字串——Import／Entrypoint 契約一併更新；③`tests/test_reach_mcp_guard.py` 改測代理路徑。**
- **證據**：reach_mcp.py:18-21,206-229；reach_cli/commands/mcp.py:33-62；build_installer.sh:18（FILES 含 reach_mcp.py）；app.py:370-375；templates/plugin.html:98；static/shell.js:43,181,320。
- **受影響模組**：mcp-remote、cli、install-deploy。
- **影響程度**：中（繞 IAM 的永久殘留風險）。
- **最小改善方案**：單獨工單（移除檔案＋AST 測試更新＋CONTEXT.md §3/§6 同步）；需所有者批准時機（屬 M3 r2 遺留範疇）。
- **驗收條件**：grep 無 reach_mcp.py 引用；test_reach_mcp_guard/test_mcp_stdio 更新後全綠；文件同步；**打包驗收（build_installer.sh 產物無 reach_mcp.py 且 /plugin 頁不破）＋啟動驗收（安裝包解包後 `python app.py` 與 `reach mcp stdio` 代理啟動正常）**。
- **是否阻擋**：否。

### W-06（P2）monkey-patch save_job 顯式化
- **證據**：app.py:52-71。**受影響**：project-isolation、job-mgmt。**最小改善**：store.save_job 增選用 metadata 參數或 web wrapper 進 store 模組。**驗收**：無 monkey-patch；test_store_flock/test_adopt 全綠。**阻擋**：否。

### W-07（P2）GPU 併發限制下沉
- **證據**：app.py:1564-1566,2510,2617。**受影響**：compute-gpu、job-mgmt。**最小改善**：per-endpoint semaphore 進 providers/comfyui 呼叫層（M6 一併設計 per-endpoint 上限）。**驗收**：壓測不超限；mock 測試全綠。**阻擋**：否。

### W-08（P2）磁碟 retention 掃描（唯讀報告先行）
- **證據**：app.py:992-1014；data/media 496MB 實測。**受影響**：asset-mgmt、job-mgmt。**最小改善**：孤兒媒體/jobs 掃描腳本（dry-run 預設，對照 tools/ 治理腳本慣例）；清理需人工確認。**驗收**：掃描可列出無引用媒體。**阻擋**：否。

### W-09（P2）workspace 角色查詢量測與快取評估
- **證據**：workspace.py:53-65；db.py:63-68。**受影響**：authn-authz。**最小改善**：先量測（單機無感則不動）；有瓶頸再上短 TTL 快取＋失效語意測試。**驗收**：量測數據歸檔；如實作，role 變更 TTL 內失效有測試。**阻擋**：否。

### W-10（P2）.env.example 與實際讀取差集收斂
- **證據**：18 項未列、SECRET_KEY 死變數、GOOGLE_* 僅註解（見 readiness matrix §1）。**受影響**：install-deploy。**最小改善**：補列＋移除死變數＋GOOGLE_* 移入正式段落。**驗收**：差集清零（腳本比對 os.environ 讀取點）。**阻擋**：否。

### W-11（P3）README 安裝段改指向 INSTALL.md
- **證據**：README.md（G-13）。**驗收**：無矛盾。**阻擋**：否。

### W-12（P3）SKILLS-INDEX 總數更新＋CONTEXT.md §7 同步
- **證據**：SKILLS-INDEX.md:3（G-14）。**驗收**：與檔案系統一致。**阻擋**：否。

### W-13（P3）skills/compute-pool 退場裁決與文件同步
- **證據**：磁碟僅剩 data/pool_state.json（G-15）。**需所有者裁決**資料殘留處置。**驗收**：CONTEXT.md 與磁碟一致。**阻擋**：否。

### W-14（P3）重複實作收斂（按觸及時機）
- **證據**：G-16 五處。**最小改善**：canvas 後端補 revision 後移除 CLI 客戶端比對；_skill_dirs 抽共用（注意 reach_mcp AST 守門契約）。**驗收**：相關測試全綠。**阻擋**：否。

### W-15（P3）雜項：wtemplates docstring、SECRET_KEY、asgi-lifespan、MCP protocol version 常數共用
- **證據**：G-17。**驗收**：pip 無 unused；.env.example 無死變數。**阻擋**：否。

## 2. 分階段執行原則

1. **本輪（A–C）不改任何程式**——以上全部為計畫；進入實作需所有者對工單的批准。
2. 每工單：獨立 worktree＋獨立分支；G0 影響分析先行（Trail callers --depth all 對觸及符號）；驗收範圍鎖定後才動工。
3. SKL-04E 禁區（Skill/Provider/業務邏輯）工單（如 W-14 的 skill 相關收斂）需所有者批准＋守衛測試。
4. W-01～W-03 完成後才可排 G3 演練（Clean Install＋Upgrade＋Restart＋Backup/Restore＋Rollback 電池）；**W-00 須先行**（P0 清償＋重打包驗收是安裝包路徑〔macOS／Linux，腳本 :2 自述支援兩者〕排 G3 的前提；r4 修正殘留的「安裝包 Linux 路徑」表述）。
5. P2/P3 列管不無限修復——按規格 §十二，追求長期治理能力而非 Harness 滿分。
