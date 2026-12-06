# Architecture Gap Register — REACH AI Video Studio

> 依據：main `4d003af`（2026-12-06）唯讀盤點。每項缺陷含：問題描述／證據／受影響模組／影響程度／最小改善方案／驗收條件／是否阻擋。
> 評級依任務規格 §十二：P0 重大資料破壞/安全失效/安裝無法完成；P1 核心模組無法運作/契約失效/必要依賴缺失；P2 非核心改善/低風險邊界；P3 最佳實務/文件品質。
> 本輪唯讀（r2 修訂同樣零程式碼變更），全部不阻擋開發；G-18（P0）僅阻擋未來 G3 Release——見 W-00；是否阻擋 G2 依 Engineering Gate Policy 認定。

## P0（安裝無法完成／誤裝——僅限安裝包路徑）

### G-18 安裝包路徑：install_server.sh 包根執行 `cd ..` 缺陷——依父目錄條件「中止」或「於錯誤目錄繼續」【Codex 審查 r1 發現，shell 邏輯重現證實；r3 依 Codex r2 指正條件化改寫】
- **描述**：`install_server.sh:12` 為 `[[ -f app.py ]] || [[ -f ../app.py ]] && cd ..`——bash and-or 左結合＝`([[ -f app.py ]] || [[ -f ../app.py ]]) && cd ..`（r3 依 Codex r2 指正：**包根有 app.py 時 `cd ..` 仍會執行**，不得以無條件「必中止／必 die」描述；實際結果依原執行目錄與父目錄條件而異）：
  - **包根執行且父目錄無 app.py**（安裝包解包後的常見情況）：`||` 左側短路為真 → `cd ..` **仍執行**，cwd 切到包外層 → `:61` 找不到 app.py 即 die——**安裝中止**（錯誤訊息「請在包根執行」與使用者實際所在位置不符，屬誤導）。
  - **包根執行且父目錄恰有 app.py**：`cd ..` 後新 cwd 恰有 app.py → `:61` 通過 → **安裝在錯誤目錄（父目錄）繼續進行**——不中止，屬次生風險（venv/.env/服務建在錯誤位置）。
  - **scripts/ 子目錄執行**（git clone 路徑）：`app.py` 不存在 → `../app.py` 存在 → `cd ..` 回包根——行為正確。
  - **無 app.py 的任意目錄執行**（兩側皆無）：`(A || B)` 為假 → 不執行 `cd ..` → `:61` 正確 die。
  `build_installer.sh:28`（r2 校正；r1 誤引 :26-27）把 `install_server.sh` 複製到包根——**安裝包交付路徑（macOS／Linux 皆屬之，腳本 :2 自述支援 macOS／Linux）按包根執行時均受此缺陷影響**：結果視父目錄條件為「中止」或「誤裝」。macOS install.command（:7 僅 `cd "$(dirname "$0")"`）與 git clone＋scripts/ 路徑不受影響。
- **證據**：scripts/install_server.sh:2（自述支援 macOS／Linux）、:12,61；scripts/build_installer.sh:28；shell 邏輯隔離重現（mktemp 目錄＋app.py fixture）：包根執行後 cwd 變上層（exit 0、無訊息），scripts/ 子目錄執行正確回包根，無 app.py 目錄正確 die。**Runtime 修復狀態：NOT_FIXED**（本輪僅治理文件，未動程式）。
- **受影響模組**：install-deploy。
- **影響程度**：高——安裝包交付路徑（macOS／Linux）於包根執行時：父目錄無 app.py 則安裝中止（安裝無法完成＝P0）；父目錄恰有 app.py 則於錯誤目錄繼續（誤裝）。僅限該路徑，主程式 runtime 不受影響。
- **最小改善**：`:12` 改為明確雙分支（如 `if [[ ! -f app.py && -f ../app.py ]]; then cd ..; fi`）；重打包後在解包根目錄實測安裝。
- **驗收**：以 build_installer.sh 產物解包，於包根 `bash install_server.sh --port <測試埠>` 走完前置檢查（隔離 REACH_DATA_DIR 環境）。
- **阻擋**：**阻擋 G3**（未來 Release 前必補）；因屬「安裝無法完成」，依規格 §十二列 P0；**G3 排程已明確列入 W-00**（prioritized-improvement-plan.md §1 W-00）。

## P1（必要依賴缺失 / 契約風險）

### G-01 安裝包白名單漏目錄，安裝後 runtime 必壞
- **描述**：`build_installer.sh` FILES/DIRS 未收錄 `schemas/`、`reach_mcp/`、`reach_cli/`、`skill/`、`workflows/`；其中 `schemas/production-package/1.json` 為 runtime 必需。
- **證據**：scripts/build_installer.sh:17-20；reach_video/services/schema.py:14（SCHEMA_PATH 指向 repo schemas/）；app.py:4287（GET /api/schemas/production-package）。
- **受影響模組**：install-deploy、prod-bridge。
- **影響程度**：高——用安裝包部署的機器上 package 匯入與 schema 端點直接壞；MCP/CLI 完全缺席。
- **最小改善**：白名單補 5 目錄（schemas/reach_mcp/reach_cli/skill/workflows），重跑打包驗證。
- **驗收**：安裝包內含 5 目錄；解包後 `python -c "import reach_mcp, reach_cli"` 成功；schema 端點回 200。
- **阻擋**：阻擋 G3（未來 Release 前必補）；本輪僅列管。

### G-02 requirements.txt 缺 pytest
- **描述**：測試電池以 pytest 為執行器（審查證據慣例 `pytest tests/ -q`，docs/audit/skl04e_test_evidence_r3.md 等；部分測試依賴 pytest 機制如 unraisable 偵測註記），但 requirements 未宣告——新機/CI 裝完 requirements 跑測試必失敗。多數測試檔本身為 unittest.TestCase 風格（unittest 可跑），pytest 執行器與 pytest-aware 檔案仍是測試契約的一部分。
- **證據**：requirements.txt（23 行無 pytest）；tests/test_authz_matrix.py:786、tests/test_pub01_public_browse.py:101、tests/test_skl04e_r7_closure.py:74（pytest 行為相依，共 3 檔）；docs/audit/ 電池證據皆以 pytest 記錄。範圍註記（Codex r1「部分吻合」之 r2 收斂）：多數測試檔為 unittest.TestCase 風格，**未逐檔驗證全目錄 import 面**——本 Gap 證據範圍僅及上列 3 檔＋電池執行器慣例。
- **受影響模組**：install-deploy、db-migration（測試 gate）、全模組回歸。
- **影響程度**：中——只影響開發/CI 機，不影響 runtime；但違反「必要依賴缺失」P1 定義。
- **最小改善**：requirements.txt 增 `pytest>=8`（或建 requirements-dev.txt）。
- **驗收**：新 venv `pip install -r requirements.txt && python -m pytest --collect-only` 成功。
- **阻擋**：否（G2 測試環境已存在於開發機）。

### G-03 Python 版本三方矛盾，3.10 機器安裝必失敗
- **描述**：INSTALL.md 要求 3.11+（httpx2 不支援 3.10），但 install.command:10 與 install_server.sh:42 的 MIN_PY="3.10"——3.10 機器會放行，接著 pip 安裝 httpx2==2.17.0 失敗。
- **證據**：INSTALL.md:13；install.command:10；scripts/install_server.sh:42；requirements.txt httpx2==2.17.0。
- **受影響模組**：install-deploy。
- **影響程度**：高（對安裝路徑）——腳本版檢查形同虛設。
- **最小改善**：兩腳本 MIN_PY 改 "3.11"，與 INSTALL.md 一致。
- **驗收**：3.10 環境執行 install 腳本即時拒絕並提示版本需求。
- **阻擋**：阻擋 G3（Linux Server 安裝路徑）。

### G-04 舊 stdio 直連繞 IAM 的殘留風險
- **描述**：reach_mcp.py 無認證、直接 import store/providers；守衛僅檢查 DATABASE_URL＋APP_ENV——`MCP_STDIO_DIRECT=1` 一旦寫進 .env 忘記移除即永久繞過 IAM。替代品（reach mcp stdio 代理）已 IMPLEMENTED，直連模式自述「M2 後移除」仍留。
- **證據**：reach_mcp.py:18-21,206-229（:210 自述）；reach_cli/commands/mcp.py:33-62（代理）。**證據範圍**：隔離重現覆蓋四場景（production+DB 無 flag→exit 2；無 DB→允許；MCP_STDIO_DIRECT=1 殘留→exit 0 繞 IAM；單機 dev→允許），驗證對象為守衛邏輯（subprocess stdio 層），未涵蓋 Remote MCP 代理 e2e 面。
- **受影響模組**：mcp-remote、authn-authz。
- **影響程度**：中——單機 dev 開放是設計使然；風險在設定殘留。
- **最小改善**：排定移除工單（M3 r2 遺留清償後一併），移除前在 .env.example 對 MCP_STDIO_DIRECT 加警示註解。
- **驗收**：多用戶模式 stdio 直連拒啟；代理路徑 e2e 通過；reach_mcp.py 移除後 AST 守門測試更新。
- **阻擋**：否（有守衛＋測試；屬排定退役項）。

### G-05 director 側媒體防護無 symlink containment【隔離重現已證實】
- **描述**：projects 側 _media_file_ok 有 regex＋resolve＋relative_to 包含檢查；director 側 media_director_file 僅擋 `"/"` 與 `".."`——兩標準。
- **證據**：app.py:2385-2399（projects）vs app.py:4579-4592（director）。
- **隔離重現（2026-12-06，REACH_DATA_DIR 暫存）**：於 director 媒體根植入 symlink 指向另一專案檔案 → director 側防護邏輯放行且實際讀得內容（`{"secret": "cross-project"}`）；同場景 projects 側 `_media_file_ok` 正確拒絕。**證據範圍**：重現覆蓋防護函式層（media_director_file 檔名檢查 vs `_media_file_ok` containment），**未驗證完整 HTTP route 面**（e2e 例外處理、workspace 授權下的完整請求）。可達性前置：需本機可寫 `data/media/director/` 者植入 symlink——director 媒體正常寫入端（_publish_media/_content_address 內容定址＋safe_extract 拒 ZIP symlink entry，tests/test_m1_package.py:133 有測試）不會產生 symlink，故攻擊面為「本機檔案系統寫入權」而非遠端匯入。
- **受影響模組**：ai-director、project-isolation。
- **影響程度**：中——多用戶主機上防護不一致（單機風險低）；非遠端可觸發。
- **最小改善**：director 側重用同一 containment 檢查（抽共用 helper，不重寫邏輯）。
- **驗收**：新增 symlink escape 測試（對照 projects 側 F07）在 director 側同樣拒絕。
- **阻擋**：否（G2 前建議補；因重現證實，W-04 提升優先序）。

## P2（非核心改善）

### G-06 app.py monkey-patch store.save_job
- **描述**：app.py:52-71 覆寫 store.save_job 補蓋 created_by/workspace_id——web 層與 store 契約啟動時隱式生效。
- **證據**：app.py:52-71；store.py:580-606。
- **受影響模組**：project-isolation、job-mgmt。
- **最小改善**：改為 save_job 顯式選用參數或 wrapper 函式進 store 模組；保持行為不變＋既有測試不動。
- **驗收**：grep 無 monkey-patch；test_store_flock/test_adopt 全綠。
- **阻擋**：否。

### G-07 workspace 角色判定每請求查 PG 無快取
- **描述**：_ws_enforce 每請求查 workspace_members；無 pool、短連線。
- **證據**：workspace.py:53-65；db.py:63-68。
- **受影響模組**：authn-authz。
- **最小改善**：短 TTL 進程內快取（角色異動時失效）或至少連線層評估 pool——先量測再動，避免過早優化。
- **驗收**：基準壓測對照；role 變更後 TTL 內失效語意有測試。
- **阻擋**：否。

### G-08 GPU 併發防護單點
- **描述**：REACH_LOCAL_GPU_CONCURRENCY 只包 local-wan/ltx worker；ComfyUI 提交（app.py:2617 前）、canvas video job（:2510）、雲端 job 無併發上限。
- **證據**：app.py:1564-1566,1598,2510,2617。
- **受影響模組**：compute-gpu、job-mgmt。
- **最小改善**：併發限制下沉到 provider/comfyui 呼叫層（per-endpoint semaphore），M6 一併設計。
- **驗收**：並發壓測下 GPU 端點不超限；既有 mock 測試全綠。
- **阻擋**：否。

### G-09 磁碟無 retention/GC
- **描述**：data/media/（實測 496MB）僅專案 hard delete 清理（app.py:992-1014 專案刪除時連帶刪 job 檔與 media 目錄——唯一刪除路徑）；jobs/*.json 除專案刪除外無任何刪除端（store.py 無 unlink/os.remove；app.py 無 delete_job）；AssetVersion 無上限。
- **證據**：app.py:992-1014（hard delete 是唯一 GC）；store.py（list_jobs :617 僅列檔；全檔無 job unlink）；grep unlink/os.remove 於 store.py 零命中。
- **受影響模組**：asset-mgmt、job-mgmt。
- **最小改善**：孤兒媒體掃描腳本（唯讀報告先行）＋jobs 封存策略；M6 預算/追溯一併設計。
- **驗收**：掃描腳本能列出無引用媒體；清理動作需人工確認。
- **阻擋**：否。

### G-10 無 /api/health 端點
- **描述**：healthcheck 只能打首頁狀態碼＋DB 埠代理；無真健康檢查（DB 查詢/核心服務狀態）。
- **證據**：app.py、serve_asgi.py 無 health route；scripts/reach_healthcheck.sh:46-48。
- **受影響模組**：install-deploy。
- **最小改善**：新增 /api/health（DB ping＋版本號；不洩內部細節），healthcheck 改打之。
- **驗收**：DB 停止時 /api/health 回 503、恢復後 200；healthcheck 腳本改接並驗證自癒路徑。
- **阻擋**：否（現行代理檢查可用）。

### G-11 無 backup/restore 腳本與文件
- **描述**：INSTALL.md 無備份章節；scripts/ 無 backup 字樣檔；PG＋data/ JSON 均無備份路徑。
- **證據**：INSTALL.md（通讀無此節）；docs/07-dgx-deploy.md §8 僅 rsync 資料遷移。
- **受影響模組**：install-deploy、db-migration、project-isolation。
- **最小改善**：先補文件（pg_dump＋data/ tar 的最小程序），腳本後續。
- **驗收**：文件含可執行指令且在測試環境演練一次（restore 演練證據歸檔）。
- **阻擋**：G3 要求 Backup/Restore——未來 Release 前必補。

### G-12 migration 非啟動步驟＋四表 schema-only
- **描述**：忘跑 `python -m reach_video.iam migrate` 則 IAM 查詢失敗（已文件化警告，但無啟動自檢）；migration 005 的 idempotency_keys/import_records/agent_runs/export_records 無寫入端。
- **證據**：iam/__main__.py:24；app.py:4651-4670（無 migrate 掛鉤）；migrations/005_director.sql；idempotency.py:3-6（docstring 自述 file 為權威）。
- **受影響模組**：db-migration、authn-authz、prod-bridge。
- **最小改善**：啟動時加 schema_migrations 檢查（缺表→明確錯誤提示，不自動 migrate）；四表保留並在 docstring 標「保留給 M6/匯出」。
- **驗收**：未 migrate 的 DB 上啟動得明確錯誤訊息（非 503 泛化）。
- **阻擋**：否。

## P3（文件/品質）

### G-13 README 安裝段過時
- **描述**：僅 `pip install flask waitress requests`，缺 psycopg/argon2-cffi/mcp 等 10+ 套件與 migration 步驟——照做 IAM 直接壞。
- **證據**：README.md 安裝段落；INSTALL.md:74-113。
- **受影響模組**：install-deploy。
- **最小改善**：README 安裝段改為指向 INSTALL.md＋一行摘要。
- **驗收**：README 無獨立安裝指令，與 INSTALL.md 無矛盾。
- **阻擋**：否。

### G-14 SKILLS-INDEX.md 總數過時
- **描述**：索引稱 257 個 Skill、CONTEXT.md §7 同；實際 skill/ 下 297 個 meta.json。
- **證據**：SKILLS-INDEX.md:3；CONTEXT.md:64；檔案系統統計。
- **受影響模組**：skill-library。
- **最小改善**：索引更新總數（可由 tools/ 治理腳本生成）；CONTEXT.md 同步。
- **驗收**：索引總數與檔案系統一致。
- **阻擋**：否。

### G-15 skills/compute-pool 已退場，文件未同步
- **描述**：SKILL.md/meta.json/references 已不在磁碟（僅剩 data/pool_state.json，node offline）；CONTEXT.md:65 仍列之。
- **證據**：磁碟檢查＋git ls-files 無追蹤；docs/audit/2026-11-29_canvas_adopt_B1_C1a_review.md:348-413（曾以 untracked 存在）。
- **受影響模組**：skill-library（開發輔助側）。
- **最小改善**：確認退場裁決後更新 CONTEXT.md §7（資料殘留是否一併清理由所有者決定）。
- **驗收**：CONTEXT.md 與磁碟一致。
- **阻擋**：否。

### G-16 重複實作漂移風險（彙總）
- **描述**：_skill_dirs 兩份（app.py:419-435、reach_mcp/tools.py:370-385，讀取面不同：frontmatter vs meta.json）；_SKILL_LANG_FILES 兩份（app.py:487、tools.py:367）；_dev_anonymous 兩份（iam/http.py:105-106、services/director.py:65）；四套對話解析器；CLI canvas 客戶端樂觀鎖非原子（reach_cli/canvas.py:11-13,47-48，後端無 revision）。
- **受影響模組**：skill-library、mcp-remote、authn-authz、cli、workbench。
- **最小改善**：後端補 canvas revision 後移除 CLI 客戶端比對；_skill_dirs 抽共用（注意 reach_mcp AST 守門契約）；其餘按觸及時機順手收斂，不為收斂而重構。
- **驗收**：每項收斂後相關測試全綠。
- **阻擋**：否。

### G-17 過時註解/硬編碼預設（彙總）
- **描述**：wtemplates.py docstring 宣稱 migration 007 實為 012；Provider 預設 192.168.0.x（.env.example 同源，07-dgx-deploy.md:18-19 自承必須覆寫）；35350 散落五處；MCP protocol version 兩處；`SECRET_KEY` 為死變數（.env.example:1 無讀取點）；`asgi-lifespan` 疑似殘留依賴（零 import）；`cryptography` 無直接 import（PyJWT 傳遞依賴，宜註明）。
- **證據**：services/wtemplates.py docstring；config.py:52-202；.env.example:1,34-44；serve_asgi.py:26、reach_cli/commands/mcp.py:17；requirements.txt。
- **受影響模組**：install-deploy、model-provider、mcp-remote。
- **最小改善**：隨觸及時機修正；SECRET_KEY 自 .env.example 移除；asgi-lifespan 確認後移除或補使用點。
- **驗收**：pip install 後無 unused 警告；.env.example 無死變數。
- **阻擋**：否。

## 彙總

| 級別 | 數量 | 阻擋 Gate 與否 |
| --- | --- | --- |
| P0 | 1（G-18，僅安裝包路徑） | 阻擋 G3；**G3 排程明確列入 W-00**（修復＋重打包＋包根實測） |
| P1 | 5（G-01~05） | G-01/G-03 阻擋未來 G3；G-02 建議補；G-04/G-05 列管有守衛（G-05 已隔離重現證實，W-04 升為優先） |
| P2 | 7（G-06~12） | 不阻擋，G3 前需清 G-10/G-11/G-12 |
| P3 | 5（G-13~17） | 列管 |

> 註（r3 更新）：G-18 為 Codex 獨立審查（2026-12-06，r1）新增；r2 完成左結合語意與行號校正；r3 依 Codex r2 指正將「必中止」條件化（父目錄有 app.py 時為誤裝非中止）並放寬風險範圍為 macOS／Linux（腳本 :2 自述）。P0 定義「安裝無法完成」限縮於該交付路徑，不影響既有運行系統。
