# Codex 審查 Findings → Resolution 對照表（r1→r2→r3）

> **證據來源聲明**：
> - **初版審查**（candidate `acdfb84`，2026-12-06）：Codex 獨立唯讀審查報告全文存於本機 dispatch task 輸出（`ok: true`、elapsed 244.1s、`changed_files` 空＝全程唯讀），含 1 BLOCKER＋4 MAJOR＋5 MINOR 與 29 列 file:line 抽驗表。本表「原始問題／原始證據」欄逐項取自該報告原文，**無 EVIDENCE_MISSING**。
> - **r2 複審**（candidate `6b3f626`，2026-12-06）：VERDICT: FAIL、MERGE_GATE: BLOCKED、Git Scope: PASS；問題 1 BLOCKER＋5 MAJOR＋數項 MINOR。**r2 複審報告原文輸出檔已被清理、未能尋獲**——本表 r2 段落依社長訊息轉述的要點執行，每項標註「依社長轉述」，未逐字引用原文。
> - **r3 複審**（candidate `2f5ad94`，2026-12-06）：VERDICT: FAIL、MERGE_GATE: BLOCKED、Git Integrity: PASS、Change Scope: PASS；尚未清償 F-01/F-02/F-07，延伸 R2-M1/R2-M3、G3 NOT_RUN、W-03 依賴。r3 段落依社長訊息轉述執行。
> - 本表僅治理文件；修正內容全部限 `docs/governance/`（r2/r3 變更範圍）。

## 1. 初版審查（acdfb84）10 項逐項對照

### F-01【BLOCKER】安裝包包根執行必中止漏登記
- **原始問題**：installation-readiness-matrix.md 只列白名單與版本缺口，漏掉「安裝包包根目錄的 install_server.sh 會先切上層目錄、隨後因找不到 app.py 中止」這條確定失敗的交付路徑。
- **原始證據**：build_installer.sh 複製位置＋install_server.sh:12 的 `A || B && cd ..` 靜態推得；建議修正切目錄條件並以解包根目錄驗收。
- **r1 處理**：採納——新登記 **G-18（P0）**；G-18/W-00/README/IF-9 同步記載。
- **r2 處理**：依社長指令完成「左結合語意＋三場景分解」改寫：包根執行（短路為真→`cd ..` 仍執行→:61 die）、scripts/ 子目錄（正確回包根）、包根且父層恰有 app.py（不 die 但裝到錯誤目錄——次生風險）；行號校正（die 在 **:61** 非 r1 誤引 :58；build_installer.sh 複製在 **:28** 非 :26-27）；**Runtime 標記 NOT_FIXED**；G3 排程明確列入 W-00。
- **r3 處理**：Codex r2 指正 r2 仍殘留無條件「必中止／必 die」與「Linux 限定」——**未清償，r3 條件化改寫**：標題改「依父目錄條件『中止』或『於錯誤目錄繼續』」；描述改為四種控制流（包根＋父層無 app.py→:61 中止〔訊息誤導〕；包根＋父層恰有 app.py→**不 die，於錯誤目錄繼續安裝**〔次生風險〕；scripts/ 子目錄→正確；兩側皆無→:61 正確 die）；影響程度由「Linux 路徑完全不可用」改為「安裝包交付路徑（macOS／Linux 皆屬之，腳本 :2 自述）中止或誤裝」；同步 W-00、README 結論、IF-9、readiness §4/§5、arch map 註、capability matrix §17。保留 P0/NOT_FIXED/Release Gate BLOCKED/W-00。
- **修正後位置**：architecture-gap-register.md G-18；prioritized-improvement-plan.md W-00；installation-readiness-matrix.md §1 Installer／§3-3／§4／§5；README.md 結論；integration-flow-matrix.md IF-9；module-architecture-map.md §2 註；module-capability-matrix.md §17。
- **是否採納**：採納。
- **Remaining Risk**：Runtime 未修（NOT_FIXED）——安裝包路徑仍中止或誤裝，直至 W-00 實作；G3 阻擋中。

### F-02【MAJOR】IF-5 誤寫 Canvas video 可進 local-wan/ltx；IF-6 誤寫 Canvas job 先回填 shot.video
- **原始問題**：IF-5 把 Canvas video 描述成可進入 local-wan/ltx worker（app.py:2617 實際拒絕）；IF-6 將 Canvas job 結果誤寫為先回填 shot.video；建議分開繪製兩條 Job 流程。
- **原始證據**：app.py:2617 拒 local-wan/ltx；app.py:1856-1880 僅命中真 shot 才寫；Canvas job 的 shot_id 是 node ID。
- **r1 處理**：部分採納——改為「Canvas 僅雲端、worker 屬專案工作室路徑、_canvas_job_finish 寫節點不寫 shot.video」，但**留下新錯誤**：「僅雲端」不精確（ComfyUI 實際允許），且兩條 flow 仍交錯敘述。
- **r2 處理**：採納並依原始碼重寫——IF-5 明列「拒 local-wan/ltx（app.py:2617-2618）、**ComfyUI 允許**（i2v :2629-2630、video_create 分流 providers.py:383/:389）」＋**三條 Job completion flow 分列**（①Canvas job→_canvas_job_finish 寫節點；②shots 雲端→_job_finish_download 寫 shot.video；③shots 地端 worker 自寫）；IF-6 同步三分流＋F12/`_activate_version` 行號校正。
- **r3 處理**：Codex r2 指正 r2 仍把不同完成流程與 `_shot_version` 連寫（如 IF-6 第 1 條「…→`_shot_version`」暗示雲端完成即建 AssetVersion）——**未清償，r3 重組為四條流程**：①**Local Worker Video Completion**（:1601→:1644 寫 shot.video，不經輪詢、不呼叫 `_shot_version`）；②**Cloud Video Completion**（:1786→:1847→:1866 寫 shot.video，不呼叫 `_shot_version`）；③**Canvas Adopt／Workbench Image Version Flow**（`_shot_version` def :2343 呼叫點僅 :2771/:3632——AssetVersion 只在採用/工作台出圖時建立）；④**Canvas ComfyUI/雲端 Video Job Flow**（:2651 shot_id=node ID→`_canvas_job_finish` :2662-2694 寫節點 output，**函式內不呼叫 `_shot_version`**，AssetVersion 延後至 adopt :2771）。全部箭頭附 file:line（r3 重新 grep 核對：`shot["video"] = name` 僅 :1644/:1866；`_shot_version` 呼叫點僅 :2771/:3632）。IF-5/IF-6 同步四分流；module-architecture-map §3 重寫對齊。
- **修正後位置**：integration-flow-matrix.md IF-5／IF-6；module-architecture-map.md §3 資料流；module-capability-matrix.md §9。
- **是否採納**：採納（含 r1 遺留之「僅雲端」不精確一併修正）。
- **Remaining Risk**：無——描述與原始碼一致；唯 ComfyUI/雲端 job 無併發上限仍屬 G-08（列管）。

### F-03【MAJOR】install-deploy 標 IMPLEMENTED 與定義矛盾
- **原始問題**：module-capability-matrix.md 將 install-deploy 標 IMPLEMENTED，但同檔承認安裝腳本無自動化測試、發行包路徑已知失敗，不符 IMPLEMENTED 定義；建議依路徑分列、發行包 Linux 路徑標 BROKEN。
- **原始證據**：module-capability-matrix.md:56 vs 第 4 行定義。
- **r1 處理**：採納——§17 改「**PARTIAL（macOS/git clone 路徑 IMPLEMENTED；安裝包 Linux 路徑 BROKEN）**」。
- **r2 處理**：一致性收斂——module-architecture-map.md §2 第 17 列同步 PARTIAL＋加註（r2）分列說明；兩檔狀態一致。
- **修正後位置**：module-capability-matrix.md §17；module-architecture-map.md §2（第 17 列＋註）。
- **是否採納**：採納。
- **Remaining Risk**：無——狀態三分列（IMPLEMENTED/PARTIAL 面、BROKEN 路徑）已一致。

### F-04【MAJOR】Gate Policy 阻擋規則與 G-10/G-11（P2）矛盾
- **原始問題**：政策稱只有 P0/P1 能阻擋 Gate，但 G3 表要求補齊 G-10/G-11，兩者在 Gap Register 均列 P2——放行判定相反；建議明訂「G3 必要驗收項」與缺陷分級的關係。
- **原始證據**：engineering-gate-policy.md:46 vs G3 表 vs gap register 分級。
- **r1 處理**：採納——§2 新增「**G3 必要驗收項與分級的關係**」段：G3 必要項（Health Check/Backup-Restore/Rollback）「要過就必須存在」，其工單屬 Release 前必清，但不改變 P2 分級（分級衡量對當前運行系統的風險）；對照 G-01/G-03/G-18「放行判定一致：全部阻擋 G3」。
- **r2 處理**：G3 表補 NOT_RUN 標示（第 1/2/3/6/7/8 項）並指向 W-03（無 Git 回滾設計）——狀態誠實化，規則段不變。
- **修正後位置**：engineering-gate-policy.md §1 G3 表＋§2；prioritized-improvement-plan.md W-03。
- **是否採納**：採納。
- **Remaining Risk**：無——規則與登記分級自洽。

### F-05【MAJOR】G-14/G-15 引用 CONTEXT.md 不在 candidate 內
- **原始問題**：G-14/G-15 以 CONTEXT.md 行號作現況證據，Gate Policy 與工單也要求更新該檔，但 CONTEXT.md 存在於舊基準 4d003af、不存在於 candidate（59a9d6f 系）；建議改用現存證據並重訂工單驗收。
- **原始證據**：architecture-gap-register.md G-14/G-15 引 CONTEXT.md 行號；candidate 樹無此檔。
- **r1 處理**：**部分採納**——未改寫 G-14/G-15 證據；改在 README.md 檔頭加「觀察基準聲明」：本目錄證據以 4d003af 為觀察基準（4d003af 與 59a9d6f 零 Runtime 差異），引用 CONTEXT.md 行號之處僅於 4d003af 基準成立（該檔於 f075326 加入，不在 59a9d6f）。
- **r2 處理**：維持 r1 處理（觀察基準聲明已完整交代引用條件；G-14/G-15 本體事實——SKILLS-INDEX 總數過時、compute-pool 退場未同步——以磁碟檔案系統證據為主，CONTEXT.md 行號僅輔助）。
- **修正後位置**：README.md 檔頭（觀察基準聲明）；architecture-gap-register.md G-14/G-15（磁碟證據為主）。
- **是否採納**：部分採納——採「聲明觀察基準」而非「改寫證據」；原因：治理盤點以 4d003af 為事實基準是既定方針（該基準與已核准 59a9d6f 零 Runtime 差異），重寫 G-14/G-15 證據反會失真。
- **Remaining Risk**：低——若未來以 59a9d6f 純樹為準重跑審查，G-14/G-15 的 CONTEXT.md 行號引用需重驗（已由聲明標明）。

### F-06【MINOR】MCP 工具數量表述不符（15 支）
- **原始問題**：Director 段稱「MCP 15 支工具」與註冊表不符：13 支 Director＋4 支 Skill/Model＝17 支。
- **原始證據**：reach_mcp/server.py:152-183 註冊 13＋4。
- **r1 處理**：採納——改為「13 支 Director＋2 Skill＋2 Model（共 17）」。
- **r2 處理**：核對 server.py:152-183 註冊表逐支確認（skill_list/skill_read/model_list/model_capabilities）——r1 表述正確，維持。
- **修正後位置**：module-capability-matrix.md §1 ai-director。
- **是否採納**：採納。
- **Remaining Risk**：無。

### F-07【MINOR】「17 模組×15 欄位」宣稱不實
- **原始問題**：宣稱 15 欄位矩陣，實為欄位不齊的段落敘述（首模組僅 13 個明列欄位）。
- **原始證據**：module-capability-matrix.md:6 vs 內文。
- **r1 處理**：採納——改為「逐模組段落敘述（非嚴格 15 欄表格）」，缺失欄位以「無獨立檔」「N/A」明示。
- **r2 處理**：維持 r1 修正。
- **r3 處理**：Codex r2 指正 §1 標題仍稱「15 欄位資訊」、README 第 2 列同——**未清償，r3 全檔統計後修正**：實際資訊類別為 **13 類**（責任/Entry/Service/API/依賴/資料/設定/啟停/Provider/資源/測試/安裝/Failure；僅 ai-director 段 13 類齊備，其餘為子集）——§1 標題與格式註改為「全檔資訊類別共 13 類」並說明各模組為子集、缺失以「無獨立檔」「N/A」或留空（＝未評估）明示；README 第 2 列同步。非只改數字——欄位結構說明一併修正。
- **修正後位置**：module-capability-matrix.md 檔頭格式註＋§1 標題；README.md 第 2 列。
- **是否採納**：採納。
- **Remaining Risk**：無。

### F-08【MINOR】判定詞 N/A、READY-with-conditions 超出受控詞彙
- **原始問題**：readiness matrix 判定詞另用 N/A 與 READY-with-conditions，超出 READY/GAP/UNVERIFIED/NOT_RUN；建議統一。
- **原始證據**：installation-readiness-matrix.md:5,65。
- **r1 處理**：部分採納——檔頭明確定義「READY-with-conditions＝靜態 READY 但需先清列明的 Gap；未實機執行一律視同 NOT_RUN」，N/A 保留並定義為「不適用」；未完全移除兩詞。
- **r2 處理**：維持 r1 定義式收斂；另於 §4 加「執行狀態聲明（r2）」：Clean Install／Upgrade／Backup-Restore／Rollback 全部 NOT_RUN，判定僅為靜態證據評估。
- **修正後位置**：installation-readiness-matrix.md 檔頭判定詞段＋§4 聲明。
- **是否採納**：部分採納——保留擴充詞但受控定義；原因：N/A（Docker 等不適用項）與條件式 READY 語意確有需要，移除反而失真。
- **Remaining Risk**：無——受控定義已入檔頭。

### F-09【MINOR】ffmpeg 指引誤報為缺失
- **原始問題**：readiness matrix 稱 Linux 無 ffmpeg 安裝指引，但 INSTALL.md 已提供 `apt install ... ffmpeg`；建議收窄為實際缺口。
- **原始證據**：INSTALL.md:38-43。
- **r1 處理**：採納——§3-8 改為「UNVERIFIED（GPU 部分；ffmpeg 指引已備）」。
- **r2 處理**：維持 r1 修正。
- **修正後位置**：installation-readiness-matrix.md §3-8。
- **是否採納**：採納。
- **Remaining Risk**：GPU/CUDA 仍未驗證（屬實機項，NOT_RUN）。

### F-10【MINOR】G-09 引用 store.py:618 證據不符
- **原始問題**：store.py:618 是 list_jobs（列出 Job），不能支持「只增不減」；建議換成建立/刪除路徑完整證據。
- **原始證據**：architecture-gap-register.md G-09 引用行。
- **r1 處理**：採納——證據改為「hard delete 是唯一 GC（app.py:992-1014）；store.py 全檔無 job unlink（grep unlink/os.remove 零命中）；list_jobs（:617）僅列檔」。
- **r2 處理**：維持 r1 修正。
- **修正後位置**：architecture-gap-register.md G-09。
- **是否採納**：採納。
- **Remaining Risk**：無。

## 2. r2 複審（6b3f626）5 項 MAJOR 逐項對照

> 依社長訊息轉述執行（r2 複審報告原文已清理，見檔頭聲明）；每項處理後位置均在本次 r2 diff 內。

### R2-M1 G-18/W-00 一致化（含行號與語意修正）
- **要點**：統一 P0 狀態；G3 排程明確列入 W-00；重新核對 install_server.sh 實際行號；正確說明 `&&`/`||` 左結合；區分父目錄有無 app.py 的不同結果；Runtime 標 NOT_FIXED。
- **r2 處理**：全數執行——G-18 三場景改寫＋:61/:28 行號校正（標注「r2 校正；r1 誤引」）＋NOT_FIXED；W-00 同步（:61、NOT_FIXED、G3 排程句）；gap register 彙總表與檔頭、readiness matrix、gate policy、README 一致化。
- **r3 處理**：Codex r2 複審指正殘留無條件「必中止／必 die」與 Linux 限定表述——r3 完成 F-01 的條件化改寫（詳見 F-01 r3 處理）並同步全部引用點（gap register／W-00／readiness §4/§5／README 結論／IF-9／arch map 註／capability matrix §17）。
- **位置**：architecture-gap-register.md G-18＋彙總；prioritized-improvement-plan.md W-00＋階段總覽＋執行原則 4。
- **Remaining Risk**：Runtime NOT_FIXED（屬工單本質，非文件風險）。

### R2-M2 W-01 Python 版本守衛雙實作
- **要點**：兩個守衛實作都要查；文件須要求同時修正「MIN_PY 顯示與設定」＋「實際版本比較邏輯」；驗收須含 3.10 拒絕與 3.11+ 允許的測試。
- **r2 處理**：W-01 改寫——明列 install_server.sh:42+:66-67 與 install.command:10+:27 兩處四點；「只改字串會讓錯誤訊息說 3.11 但仍放行 3.10」；驗收條件加「3.10 環境被拒（兩腳本皆測）＋3.11+ 環境被允許（兩側都要實測或隔離模擬證據）」。
- **位置**：prioritized-improvement-plan.md W-01。
- **Remaining Risk**：同 R2-M1（工單未實作）。

### R2-M3 IF-5/IF-6 依原始碼修正
- **要點**：Canvas 支援 ComfyUI Video；區分地端 Worker／ComfyUI／Cloud Provider；正確記錄 shot.video 寫回路徑；不可將不同 Job Completion Flow 混為同一流程。
- **r2 處理**：IF-5/IF-6 全文重寫（見 F-02 r2 處理）；module-architecture-map §3、module-capability-matrix §9 同步。
- **r3 處理**：Codex r2 複審指正完成流程仍以「三條」敘述且個別箭頭（如 IF-6 第 1 條結尾「→`_shot_version`」）隱含「雲端完成即建 AssetVersion」——r3 完成 F-02 的四流程重組（詳見 F-02 r3 處理），`_shot_version` 呼叫面重新以 grep 核對（僅 :2771/:3632）。
- **位置**：integration-flow-matrix.md IF-5/IF-6；module-architecture-map.md §3；module-capability-matrix.md §9。
- **Remaining Risk**：G-08 併發上限缺口（列管）。

### R2-M4 W-03 無 Git 安裝包回滾設計
- **要點**：安裝包不含 `.git`，不可將 git checkout 當正式回滾方案；須設計適合無 Git 安裝包的版本回退方法並要求隔離環境實測。
- **r2 處理**：W-03 改寫——刪除任何 git checkout 語意；設計「保留上一版安裝包＋解包覆蓋前備份 data/ 與 .env＋migrate 資料相容性確認（必要時 pg_dump 快照）」；驗收要求「無 Git 回退演練在隔離環境完成一次（NOT_RUN 直到實測）」；gate policy G3 表第 8 項與 readiness matrix §4 回滾列同步指向 W-03。
- **r3 處理**：Codex r2 指正 W-03 對 W-02 Backup/Restore 的依賴未明確——W-03 新增「**依賴（r3 新增）**」段：W-03 依賴 W-02 的備份（pg_dump＋data/ tar）；回滾產物含程式版本＋相容 DB Snapshot；隔離環境實際還原演練；未實測維持 NOT_RUN；驗收條件同步。
- **位置**：prioritized-improvement-plan.md W-03；engineering-gate-policy.md §1 G3-8；installation-readiness-matrix.md §4。
- **Remaining Risk**：同上（工單未實作）。

### R2-M5 W-05 reach_mcp.py 移除的連動契約
- **要點**：若移除 reach_mcp.py，必須更新打包必需檔案清單、相關 Import／Entrypoint 契約，並加入打包與啟動驗收。
- **r2 處理**：W-05 改寫——①build_installer.sh:18 FILES 白名單移除；②app.py:370-375 /plugin 頁（mcp_script）＋templates/plugin.html:98＋static/shell.js:43,181,320 i18n Import/Entrypoint 契約一併更新；③test_reach_mcp_guard.py 改測代理路徑；驗收加「打包驗收（產物無 reach_mcp.py 且 /plugin 頁不破）＋啟動驗收（解包後 python app.py 與 reach mcp stdio 代理正常）」。
- **位置**：prioritized-improvement-plan.md W-05。
- **Remaining Risk**：同上（工單未實作）。

## 3. r2 複審 MINOR 一致性項

| # | 要點（依社長轉述） | r2 處理 | 位置 |
| --- | --- | --- | --- |
| 1 | Gap 索引包含 G-18 | README 表第 4 列改「G-01～G-18；P0＝G-18」 | README.md |
| 2 | 工單索引包含 W-00 | README 表第 7 列改「W-00～W-15（C-0～C-4）」 | README.md |
| 3 | install-deploy 狀態一致 | arch map §2 第 17 列 PARTIAL＋r2 註（分列說明），與 capability matrix §17 一致 | module-architecture-map.md |
| 4 | Clean Install／Upgrade／Backup-Restore／Rollback 各自標 NOT_RUN | §4 加執行狀態聲明＋六列逐一標示；gate policy G3 表 1/2/3/6/7/8 項標 NOT_RUN | installation-readiness-matrix.md §4、engineering-gate-policy.md §1 |
| 5 | G-04/G-05 證據範圍不得超出已執行驗證 | G-04 標「守衛邏輯 subprocess stdio 層四場景，未涵蓋代理 e2e」；G-05 標「防護函式層重現，未驗證完整 HTTP route 面＋可達性前置說明」；另 G-02 標 import 面未逐檔驗證 | architecture-gap-register.md G-02/G-04/G-05 |

## 4. 初版審查 29 列抽驗表中 3 列「不吻合」的清償對應

| 抽驗列 | 初版判定 | 對應 Finding | 清償 |
| --- | --- | --- | --- |
| 7（arch map:54 Job→shot.video→AssetVersion） | 不吻合 | F-02 | IF-5/IF-6＋arch map §3 重寫（r2） |
| 10（capability matrix:9 MCP 15 支） | 不吻合 | F-06 | 13＋2＋2 表述（r1）＋r2 逐支核對 |
| 18（IF-5 Canvas 可走 local worker） | 不吻合 | F-02 | 同上 |
| 19（IF-6 Canvas job 先寫 shot.video） | 不吻合 | F-02 | 同上 |
| 25（G-09 store.py:618） | 證據不符 | F-10 | 證據改寫（r1） |
| 28（readiness matrix:47 ffmpeg） | 不吻合 | F-09 | 判定收窄（r1） |
| 29（readiness matrix:58 包根可進 systemd 階段） | 不吻合 | F-01 | G-18 登記（r1）＋r2 三場景改寫＋r3 條件化 |

## 5. r3 複審（2f5ad94）延伸項對照

> 依社長訊息轉述執行（r3 複審：VERDICT: FAIL、MERGE_GATE: BLOCKED、Git Integrity: PASS、Change Scope: PASS）。

| # | 延伸項 | r3 處理 | 位置 |
| --- | --- | --- | --- |
| 1 | F-01／R2-M1 未清償（無條件「必中止」＋Linux 限定） | G-18 條件化改寫（四種控制流）＋風險範圍放寬 macOS／Linux＋全部引用點同步；保留 P0/NOT_FIXED/BLOCKED/W-00；**未修 install_server.sh** | architecture-gap-register.md G-18＋彙總＋檔尾註；prioritized-improvement-plan.md W-00；README.md；integration-flow-matrix.md IF-9；installation-readiness-matrix.md §4/§5；module-architecture-map.md §2 註；module-capability-matrix.md §17 |
| 2 | F-02／R2-M3 未清償（完成流程與 `_shot_version` 關係失真） | IF-5/IF-6 重組為四條流程（Local Worker／Cloud／Adopt+Workbench Image／Canvas ComfyUI-雲端 Video Job）；`_shot_version` 呼叫面 grep 核對（僅 :2771/:3632）；全部箭頭附 file:line；arch map §3 對齊 | integration-flow-matrix.md IF-5/IF-6；module-architecture-map.md §3 |
| 3 | F-07 未清償（§1 與 README 仍稱「15 欄位」） | 全檔統計實際資訊類別＝13 類；格式註＋§1 標題改「13 類」並說明子集結構；README 第 2 列同步 | module-capability-matrix.md 檔頭＋§1；README.md |
| 4 | G3 表列 4/5/9/10 未標 NOT_RUN | 四列補 NOT_RUN＋檔尾狀態釐清（語法/靜態證據≠安裝或服務驗收 PASS；十項全部 NOT_RUN） | engineering-gate-policy.md §1 G3 表＋狀態釐清 |
| 5 | W-03 對 W-02 Backup/Restore 依賴未明確 | W-03 新增依賴段（W-02 備份＋程式版本＋相容 DB Snapshot＋隔離環境實際還原演練＋未實測 NOT_RUN）；驗收條件同步 | prioritized-improvement-plan.md W-03 |
