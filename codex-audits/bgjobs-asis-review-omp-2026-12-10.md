# 背景任務與工作流生命週期 As-Is Audit — 獨立複審（唯讀）

- 複審者：omp（獨立稽核，與原報告作者不同）
- 日期：2026-12-10
- 受審報告：`docs/audit/2026-12-10_background-jobs-asis.md`（未 commit）
- 基準：`feat/members-auth-company` @ `79555b6`（於隔離 worktree `../REACH-AUDIT-BGJOBS` 以 detached HEAD 檢出核對；以下行號皆為該 commit 實際行號）
- 方法：全程唯讀、純靜態核對；未執行測試、未連線任何服務、未送出任何生成請求

---

## 1. 總結論：CONDITIONAL

受審報告的三個 BLOCKER（B1 雲端任務依賴瀏覽器輪詢推進、B2 工作流由前端迴圈驅動、B3 舊任務寫回覆蓋新素材）與主體 MAJOR／MINOR 分級，經逐條對照原始碼後**全部成立**，核心原則（Browser Lifecycle ≠ Job Lifecycle ≠ Workflow Lifecycle）的套用正確。但複審發現：一處證據引用錯誤（E9 的 canvas 行號——canvas 影片寫回實際上**已有** stale-job 守衛）、一處對防重複能力的過度描述（E16 的 409／image_busy 檢查皆為鎖外 TOCTOU）、多處行號偏移，以及六項報告完全遺漏的實質問題——其中最重大者是 **video 生成額度「只授不結」**（`video_create`／`local_wan_generate` 未掛 `_mark_gen`，grant 永不結算、allowance 永不扣抵，且 enforce 模式下地端影片會被全數拒絕）與 **job↔shot 跨檔寫入無原子性**（crash window 造成 succeeded job 配未回寫 shot 的永久不一致）。報告第 6/7 節修正方向可用，但「對地端以 health／結果端點核對」在現行地端同步 API（無 task 查詢、無結果端點）下**不可實作**，Workflow Run 的「前一步 succeeded 後提交下一步」序列模型也與 Studio 實際的「並行 lanes＋compose 匯合」不符。建議將本報告的新發現（R-01～R-03）納入後再鎖定分階段計畫。

**BLOCKER 數量變化：3 → 3**（同意原報告三項；複審未新增 BLOCKER，新增 MAJOR 3 項、MINOR 5 項、INFO 2 項）。

---

## 2. 證據核對表（E1–E19）

結果標記：✅ 正確／⚠️ 行號偏移／❌ 敘述錯誤。

| # | 報告引用 | 結果 | 實際行號 @79555b6 | 備註 |
|---|---|---|---|---|
| E1 | `store.py:583` save_job、`:609` load_job、`app.py:1881` job dict | ✅ | store.py:583/609；app.py:1878-1892 | id 白名單 `[a-f0-9]{12}` 於 save_job:588、load_job:610 皆驗。另 `JOB_TERMINAL_STATES`（store.py:580）與終態 re-check（save_job 鎖內重讀丟棄）是報告第 5 節「骨架可用」論點的最強證據，報告未明引 |
| E2 | `app.py:55-70` save_job 包裝 | ✅ | app.py:53-72 | 邊界略縮但內容正確：`created_by` 取 `g.user`、`workspace_id` 衍生自專案現值，docstring 明言「不作授權依據」 |
| E3 | `app.py:1744`、`:1795`、`:1908` | ✅ | 1744／1795／1908-1913 | `LOCAL_GPU_CONCURRENCY` 預設 1（`REACH_LOCAL_GPU_CONCURRENCY`）；Thread 為 daemon |
| E4 | `providers.py:692-715` timeout=1800 | ✅ | 692-715 | 三種地端 provider（local-wan/ltx/h3）全走 `local_wan_generate`；`_gate("video",…)` 在 worker thread 內呼叫（見 R-01） |
| E5 | `app.py:1950-1963`、`:1980` | ✅ | 1950-1962／1979-1982 | 雲端 job 建立即回 queued；`api_job_status` 內含 `video_poll`＋download＋`_job_finish_download` 寫回。**補充**：api_job_status 前段有 write 權預檢（1993-2000），viewer 輪詢不推進——報告未提此權限路徑（見 R-04） |
| E6 | `app.py:1748-1770`、呼叫點 `:4917`、`serve_asgi.py:83` | ✅ | 1748-1769；4916-4917；serve_asgi.py:83 | 只動 `task_id` 以 `local-` 開頭者；注意 queued/running/**cancelling** 一律標 error（見 R-06）；雲端不動，正確 |
| E7 | `app.py:1078-1104` | ✅ | 1078-1106 | 取消只改本地 job 檔（且以 `_atomic_write` 直接寫，未走 `save_job` 終態 re-check）；不呼叫任何 Provider，正確 |
| E8 | `app.py:1795-1797` | ✅ | 1796-1797（def 於 1770-1774） | 排隊期取消→不佔 GPU、不出 HTTP，正確 |
| E9 | `app.py:2058-2062`（雲端）、`:1820-1825`（地端）、`:2939`（canvas） | ⚠️ | 2058-2059 ✓；1820-1824 ✓；**canvas 引用錯誤** | canvas 影片寫回 `_canvas_job_finish` **有**守衛：`node.get("job_id") != job.get("id")` → 不寫回（app.py:2910-2912，F06 stale-job guard），另有 generation_id 比對（2912-2913）。2939 行是 `_activate_version`／adopt 端點附近，與敘述無關。B3 成立範圍＝shot.video_job 路徑（雲端＋地端），canvas 不在此列 |
| E10 | `app.py:1891`、`:1963`、`:2664` | ⚠️ | 1891 ✓；雲端為 **1961**；2664 ✓ | 偏移 2 行，內容正確 |
| E11 | `app.py:1607-1700`（無 image_versions）、workbench `:3872` | ✅ | 1607-1700（寫入點 1689-1695 無版本）；3872 ✓ | Studio 產圖僅寫 `shot["image"]`；Canvas 圖片有 generation＋source ids（2878-2883）；workbench 才有 image_versions |
| E12 | `app.py:1033`、`:1040`、`store.py:618` | ✅ | 1033/1040/618 | 另有 PAT scope `job:read` 閘（1021-1022，r2 AUTH-05），報告未提；limit 30、先過濾後排序截斷皆實 |
| E13 | `app.py:1607`、`:2079`、`:2115`、`:2740-2782` | ✅ | decorator 1607/2079/2115；canvas run 2742-2900 | 2740-2782 僅涵蓋 run 端點前半（compose＋commit helper），text/image/audio/video 分支在 2790-2900，範圍略窄不影響結論 |
| E14 | `canvas.js:933-952` runAll、`:912` pollJob | ✅ | 933-952／912-932 | 補充：pollJob 上限 180×5s＝**15 分鐘**即丟「影片生成逾時」→ runAll 中止後續節點；`sameContext` 換頁即停——B2 的具體機制比報告描述更脆弱 |
| E15 | `studio.js` genAllVideos（lanes＋waitJob） | ✅ | 495-553（waitJob 484-492） | 補充：雲端 lanes 對所有缺片分鏡**同時**送出、無併發上限（見 R-10）；waitJob 上限 360×5s＝30 分鐘 |
| E16 | `app.py:1852-1861`；`:1718`、`:1725` | ⚠️ | video_busy 409：1852-1861 ✓；image_busy 409：**1673-1675** | 1718 是 `IMAGE_BUSY_TTL = 600` 常數、1725 是 `_image_busy_active` 定義，非檢查點。且兩項檢查皆在鎖外讀取→與 `_image_busy_set`／`video_create` 之間無原子性，併發下可雙送（見 R-03）——「防重複」被高估 |
| E17 | `app.py:1098`、`:1142`、`providers.py:541-545` | ✅ | 1096-1098／1142-1145／536-545 | 七個狀態值皆存在；provider 層另產 `failed`（video_poll 回傳）經 `_job_apply` 落檔 |
| E18 | `app.py:2217` | ✅ | 2217-2218 | 素材庫掃 media 目錄 |
| E19 | `comfyui.py:212`、`:294` | ✅ | 212／294 | 全檔確認：有 `/queue`、`/history`、`/prompt`，**無** `/interrupt`、無 queue delete、無取消函式 |

彙總：17 項正確、2 項行號偏移（E9 部分錯誤、E10 偏移、E16 偏移——共 3 項帶偏移）、1 項敘述實質錯誤（E9 的 canvas 引用）。

---

## 3. 矩陣差異表（14 項＋W1–W3＋狀態契約）

僅列複審判定與報告不同或需補充者；其餘 11 項判定同意（含 B1/B2/B3 對應的 #4/#12、W1/W2）。

| 項目 | 報告判定 | 複審判定 | 證據 |
|---|---|---|---|
| #5 重啟恢復／核對 | 缺 | 缺（同意）＋補充 | `recover_orphan_local_jobs`（app.py:1748-1769）把地端 queued/running/**cancelling** 一律標 error；Director 側已有對應機制 `recover_stale_turns`（services/director.py:489-523）——報告未提此先例（見 R-07） |
| #7 Provider 真取消／查詢 | 缺 | 缺（同意）＋補充 | 「地端無查詢端點」正確——但 `local_wan_health`（providers.py:717-723）存在，僅探服務存活（GET /health），**無法**查任務或取回逾時結果；這直接影響報告修正方案 #3 的可行性（見第 6 節） |
| #8 Idempotency／防重複 | 部分 | 部分（同意）＋降注 | MCP 工具層已有 24h 冪等 `_with_idem`（reach_mcp/tools.py:87-109）＋`svc_idem` 搶佔/衝突契約，報告「無 idempotency key」僅對 HTTP 生成端點成立；且 HTTP 端點的 409/image_busy 檢查為鎖外 TOCTOU（R-03），實際防重複比報告描述弱 |
| #14 所有權與權限 | 具備 | **部分** | `GET /api/jobs/<jid>` 對無工作區關聯的使用者仍回 job 內容：`_project_ws` AuthzError → wid=None → `return jsonify(job=job)`（app.py:1993-2000），任何登入者可讀任一 12-hex job 的中繼資料；且「推進」只要求 project:write（不限發起者）、「取消」限發起者（1080-1106）——權限三軸不對稱，報告未提（R-04） |
| W1/W2/W3、#1-#4、#6、#9-#13 | — | 同意 | 無差異。#11 補充：Canvas 圖片節點其實有 generation 紀錄（app.py:2878-2883），缺的是 Studio 主流程 |
| 狀態契約：unknown 無 | 無 | 無（同意）＋補充 | 前端已有 client 端 unknown 語意：`jobState` catch → `"unknown"`（studio.js:483-486），waitJob 把 unknown 續等（488）——伺服器端落 unknown 時前端**已相容**，這是報告方案 #3 的有利條件。但新增 unknown 必須同步改以下 `queued/running` 二值假設點：`_job_apply`（1132-1146：非 queued/running 即丟棄）、`_job_still_active`（1770-1774）、cancel 的 409 清單（1096-1098）、`recover_orphan_local_jobs`（1757）、canvas pollJob 的 done 清單（canvas.js:919） |

---

## 4. 新發現問題

### R-01【MAJOR】video 生成額度「只授不結」，enforce 模式下地端（與全部）生成被拒
- 檔案:行號：`reach_video/providers.py:444-447`（`video_create` 無 `@_mark_gen`）、`:692-695`（`local_wan_generate` 無 `@_mark_gen`）；`finish_grant` 全庫僅 `_mark_gen` 呼叫（providers.py:58/61）；入口授權 `authorize_generation` 在 `app.py`／`reach_mcp/` **零接線**（僅 tests/test_m4_preauth.py 呼叫）。
- 重現：grep `finish_grant` → 只在 `_mark_gen`；grep `authorize_generation` → 只有 preauth.py 與測試。
- 影響：(a) 影片是唯一非同步任務類型，其 grant 由 `_gate` 建立（contextvar）後無人 `finish_grant` → `generation_requests` 永留 `approved`、`generation_allowances.used_jobs/gpu_seconds` 永不扣抵——額度帳本對 video 全鏈失真，這正是 M4 收尾目標（未授權生成 0 Provider 呼叫、額度正確扣抵）的直接破口。(b) enforce 模式下：雲端 video 在請求執行緒有票但無人結算（少扣）；地端 video 的 `_gate` 跑在 worker thread（`threading.Thread` 不繼承 contextvars，app.py:1908-1913），grant 恆為 None → `preauth_gate` 直接 `PreauthDenied` → **所有地端影片生成被拒**。預設 shadow 模式掩蓋了此問題。逾時/重試的「重複扣額」反而**不存在**：`finish_grant` 僅在 `status="succeeded"` 扣抵，ProviderError 路徑記 failed 不扣（providers.py:56-59）——失敗重試不會雙扣，真正的洞是「不扣」而非「重扣」。
- 附帶：即使日後補 `finish_grant`，影片扣抵時點在提交（video_create 成功）而非 job 完成；取消/輪詢階段失敗不回沖，搭配 B1（瀏覽器關閉）＝扣了額度拿不到結果。

### R-02【MAJOR】job↔shot 跨檔寫入無原子性：succeeded job 配未回寫 shot 的永久不一致
- 檔案:行號：`app.py:2049-2066`（`_job_finish_download`：寫 media → `save_job(succeeded)` → `save_project(shot)` 三段之間無交易）；`app.py:1811-1825`（`_local_wan_worker` 成功路徑同序）。
- 重現：在 `save_job(fresh)` 之後、`save_project(plan)` 之前殺掉程序（或程序 crash）。
- 影響：job 檔已終態 succeeded（重啟 `recover_orphan_local_jobs` 只處理 queued/running，不會再動它）、shot 仍 `video_queued` 且無 `video` 欄位 → 前端 toast「影片完成」但成片按鈕永遠停用（studio.js:463-465 以 `s.video` 計數）、無任何核對路徑可修。報告方案 #2（寫回守衛）只擋「舊覆蓋新」，不涵蓋「成功但沒寫進 shot」。
- 關聯：媒體檔與 JSON 之間的順序設計（先檔後 JSON）保證不會出現「被引用的半檔」（crash 在 write_bytes 中的檔案必未被 save 引用），但會留孤兒檔（見 R-08）。

### R-03【MAJOR】防重複檢查皆為鎖外 TOCTOU：併發雙擊＝雙任務雙計費
- 檔案:行號：`app.py:1673-1675`（image_busy 檢查讀的是**鎖外**載入的 plan 快照，`_image_busy_set` 在 1676 才搶鎖）；`app.py:1846-1861`＋`1965-1977`（video_busy 409 檢查讀鎖外 plan，`video_create` 在鎖外呼叫，`project_lock` 內只做寫回）。
- 重現：對同一 shot 兩個併發 `POST …/video`（或產圖）——兩者皆在對方寫入前通過檢查 → 兩次 Provider 呼叫、兩個 job；後者寫回時覆蓋 `shot["video_job"]` 指標，前者成為孤兒遠端任務（已計費、結果後到又觸發 B3）。
- 影響：報告矩陣 #8 與 E16 將 409／image_busy 描述為可用防線；實際只在單發序列下有效。studio.js 的 genAllVideos（多 lanes）與 Canvas runAll 會放大併發。建議：受理時先在 `project_lock` 內佔位（先落 `video_job`/busy 標記再出鎖呼叫 Provider），或沿 `svc_idem`（`_with_idem` 既有 24h 冪等）引入 Idempotency-Key。

### R-04【MINOR】`/api/jobs/<jid>` 讀取未依工作區隔離；推進權與取消權不對稱
- 檔案:行號：`app.py:1979-2000`（requires `project:read`；`_project_ws` AuthzError → wid=None → 仍 `jsonify(job=job)`）；`app.py:1993-1996`（推進需 `_user_can_write`，不限發起者）；`app.py:1094-1095`（取消限 `created_by`）。
- 重現：以任一其他工作區的登入使用者 `GET /api/jobs/<12hex>` → 得到 provider/model/task_id/shot_id/video_url 等中繼資料（job 不存 prompt，故洩漏面有限）。
- 影響：跨工作區資訊洩漏（輕度）＋權限模型不一致（同事 A 可推進/寫回發起者 B 的 job 並覆寫 shot 欄位）。任務清單 API（/api/projects include_jobs）有工作區過濾，單筆端點沒有——不一致。

### R-05【MINOR】專案 hard delete 不處理進行中任務：遠端孤兒＋已計費不可取回
- 檔案:行號：`app.py:1053-1076`（delete：audit → unlink 全部該專案 job 檔 → rmtree media → unlink 專案檔）；無任何 Provider 取消呼叫。
- 重現：提交雲端影片後立刻刪專案 → job 檔消失（`task_id` 隨之消失）→ 遠端任務續跑、計費完成，但全系統已無人知道 task_id，結果永遠取不回。
- 影響：金錢損失＋供應商端垃圾任務；地端 worker 的 HTTP 續跑到完（`_job_still_active` 之後才丟棄，但 GPU 時間已花）。與報告 M1 的 timeout/restart 孤兒不同類，報告未涵蓋。建議：delete 前對 queued/running job 先行取消語意（至少保留 task_id 一段時間或記入 audit payload）。

### R-06【MINOR】cancelling 的落定依賴瀏覽器輪詢；failed 可被「取消」；重啟把 cancelling 標 error
- 檔案:行號：(a) `cancelling→cancelled` 唯一落點在 `_job_terminal_guard`（app.py:1142-1145），僅 `api_job_status`（輪詢）會呼叫——關閉瀏覽器後 cancelling job 永遠停住（與 B1 同根因，Reconciler 需一併收斂）。(b) cancel 的完成判斷 `state in ("succeeded","error","cancelled")`（app.py:1096-1098）**漏了 `failed`**（與 `done`）→ 對 failed job 取消會 failed→cancelling→cancelled，狀態語意被覆寫。(c) `recover_orphan_local_jobs` 的條件 `state not in ("queued","running","cancelling")`（app.py:1757）把 cancelling 也標成 error 而非 cancelled。
- 影響：取消語意（設計 §4 的 cancelling 僅能推進到 cancelled）在無人輪詢時失效；狀態機有非法轉移。支持 m1 的統一訴求，但比 m1 描述的「命名問題」更實質。

### R-07【INFO】報告範圍漏了 Director 與 Workbench 的生成路徑；Director turn 是現成的「伺服器端推進」先例
- 檔案:行號：`services/director.py:525-578`（`start_turn`：turn 落盤 running → daemon thread）、`:580-641`（`_run_turn`：鎖外呼叫 `providers.chat(timeout=300)` → 鎖內寫回 done/failed）、`:489-523`（`recover_stale_turns`：重啟收尾）；Workbench 產圖 `app.py:3806-3880`（同步，有 image_versions）、Workbench **無**影片端點（影片回 Studio 路徑）；MCP 工具無任何生成呼叫（reach_mcp/tools.py 僅 director CRUD/skill/model）。
- 影響：(a) 報告第 5 節論證「Reconciler 程序內背景執行緒可行」時，未引用 repo 內已上線的同構先例（Director turn），證據力少一截；(b) Director turn 的 `timeout=300` 一樣 timeout≠stop（文字任務、無媒體計費，影響小但同類）；(c) 報告第 1 節架構圖沒有 Director/Workbench 圖層，完整性不足。

### R-08【MINOR】媒體檔寫入非原子；image_busy／磁碟滿的殘留面
- 檔案:行號：`app.py:2049`、`1811`、`1697`（`(media_dir(pid)/name).write_bytes(data)` 直接寫，未走 store.py:66-71 `_atomic_write` 的 tmp+rename）；`app.py:1673-1676`＋`IMAGE_BUSY_TTL=600`（1718）。
- 影響：crash/磁碟滿可留半檔或孤兒檔（依寫入順序不會被引用，僅佔空間）；api_shot_image 在 Provider 成功後、鎖內 `_ws_reverify` 失敗（403）或專案併發刪除（404）時，media 檔已落盤成孤兒且 `image_busy` 殘留至 TTL（600s）自癒。api_shot_image 把 media 寫在**搶鎖之前**（1697 vs 1700），與 `_job_finish_download` 的鎖內寫入不一致。

### R-09【INFO】部署拓撲描述不精確：兩種正式部署皆單程序，M5 的多 worker 情境目前未觸發
- 檔案:行號：`app.py:4922`（waitress threads=16，單程序）；`serve_asgi.py:85`（uvicorn **硬編 workers=1**）；a2wsgi 的每請求執行緒池（anyio to_thread，預設上限 40）≠ waitress 16。
- 影響：M5 所述「ASGI 多 worker 時失效」屬未來約束而非現症；但 M5 的另一半「.219 與 .220 互卡」在**現行**單程序即已發生（單一 BoundedSemaphore 跨 local-wan/ltx/h3 三主機共用，app.py:1743-1744）——報告判定正確，唯未區分兩半的成立條件。報告第 1 節架構圖僅畫 waitress 拓撲，未標註 ASGI 拓撲的執行緒模型差異。

### R-10【MINOR】genAllVideos 雲端 lanes 無併發上限；canvas pollJob 15 分鐘即判死
- 檔案:行號：`studio.js:495-553`（`Promise.all` 對每個缺片分鏡同時 `startVideo`，雲端 lane 一次 N 個 `video_create`）；`canvas.js:912-932`（180×5s=15min 後丟「影片生成逾時」，runAll 中止）。
- 影響：併發爆量→供應商限流/帳單尖峰；超過 15 分鐘的雲端影片會讓 Canvas「全部執行」誤報失敗並中斷後續節點（實際 job 仍在遠端跑）——B2 之外的前端額外誤判點。

### R-11【MINOR】job 檔與媒體無保留/GC 政策
- 檔案:行號：`store.py:618-637`（list_jobs 全目錄掃描，無清理）；全庫無 retention/prune 邏輯（grep 無果）。
- 影響：`data/jobs/`、`data/media/` 單調成長；list_jobs 每次請求全掃＋逐檔 JSON parse，目錄一大後 /api/projects 延遲劣化。供裁決事項 1（JSON vs DB）參考。

---

## 5. 分級調整建議

| 項目 | 原分級 | 建議 | 理由 |
|---|---|---|---|
| B1 | BLOCKER | 維持 | 雲端任務（唯一非同步類型）推進完全依賴瀏覽器輪詢；已計費結果不可達，違反核心原則 |
| B2 | BLOCKER | 維持 | 前端迴圈即工作流引擎；且 canvas pollJob 15min 上限會主動誤判中止（R-10），比報告描述更嚴重 |
| B3 | BLOCKER | 維持（附註） | 觸發需 force/API/換來源等較窄路徑（正常 409 會擋），但後果是**靜默覆蓋 shot 成片來源**；canvas 路徑已有守衛（E9 修正），範圍限 shot.video_job |
| M1 | MAJOR | 維持 | timeout/restart→error 造成孤兒與重送重複計費；地端「無查詢端點」屬實（health 僅探存活） |
| M2 | MAJOR | 維持 | 同步長請求占 16 執行緒池＋無 job 可追蹤；film/canvas compose 為 ffmpeg 本地長任務，同類 |
| M3 | MAJOR | 維持 | 取消語意已對外承諾（§4）但遠端續跑；ComfyUI 能而未接 |
| M4 | MAJOR | **降 MINOR** | 影響為追溯性/重現性，不破壞任務正確性或資料；修正亦不阻塞 P0-P2。報告矩陣 #11 自評「缺」而非 BLOCKER 級後果，與 MAJOR 不對稱 |
| M5 | MAJOR | 維持（附註） | 跨主機互卡今日即發生；多 worker 半目前硬編 workers=1 未觸發（R-09）——建議在報告中拆分兩半的成立條件 |
| m1 | MINOR | 維持＋加強 | 除命名外，failed 可被取消覆寫、cancelling 卡死、重啟 cancelling→error（R-06）皆屬 m1 範疇 |
| m2/m3/m4 | MINOR | 維持 | m3（未存輸入參數）另使 Reconciler 的「重試/重現」目標缺前置條件——建議與裁決 3 的 `input` 欄位一併處理 |
| （新增）R-01 | — | MAJOR | 額度帳本對 video 全鏈失真＋enforce 模式地端全拒；M4 收尾的直接破口 |
| （新增）R-02 | — | MAJOR | 無任何核對路徑的永久不一致；Reconciler 必須涵蓋 |
| （新增）R-03 | — | MAJOR | 併發雙送＝重複計費＋孤兒；與 B3 成對出現 |

---

## 6. 修正方案與分階段計畫意見（含補充驗收案例）

### 是否沿用既有 job 系統
**同意沿用。** 骨架比報告所引更完整：`save_job` 鎖內終態 re-check（store.py:583-607，連 cancelling 僅准寫 cancelled 都已實作）、`_job_terminal_guard`／`_job_apply`／`_job_still_active` 三段守衛、canvas F06 stale-job guard（app.py:2896-2935）已示範「舊 job 不覆蓋新成果」的正確寫法。方案 #2 幾乎是把 F06 模式複製到 shot.video_job。**不構成平行 Job Manager** 的判斷正確。

### Reconciler 置於 waitress 程序內：可行，附三項條件
1. **先例存在**：repo 已有同構機制——Director turn daemon thread＋`recover_stale_turns`（R-07），風險可控。
2. **單機/多 worker**：兩種正式部署皆單程序（app.py waitress 單程序、serve_asgi.py 硬編 workers=1），程序內單一 Reconciler thread 當前安全。建議仍加一道 **flock leader 鎖**（沿 store.py 既有 `_FLOCKS` 模式，鎖 `data/locks/reconciler.lock`）——未來任何人多開 worker 時自動退化为單主，不必「選主」重設計；這比報告「多 worker 時需選主」的成本估計更低。
3. **鎖紀律**：Reconciler 不得在持有 `project_lock` 時做 Provider I/O（沿用現有 worker「鎖外呼叫、鎖內重讀寫回」紀律），否則會把全域輪詢延遲串聯進所有該專案的寫入。

### 逐條方案意見
- **#1 Reconciler＋GET 改唯讀**：方向正確。補充：`api_job_status` 現有 write 預檢（1993-2000）改唯讀後應保留「無關聯使用者不得讀」的修正（R-04）；Reconciler 寫回不經 HTTP，`_s2_audit`（稽核）覆蓋範圍要重新定義（現在輪詢寫回本來就無 audit，屬可接受，但應明說）。
- **#2 寫回守衛**：同意，並應擴充為三件事：(a) `shot.video_job == job.id` 才寫 shot（解 B3）；(b) 非現行 job 的成果落 `video_versions`＋job 檔（可追溯、不覆蓋）；(c) **修復掃描**——succeeded/has video 但 shot 未回寫的 job 由 Reconciler 補寫（解 R-02）。
- **#3 unknown＋核對**：**對地端不可行，必須改寫。** 地端 API 是同步端點（POST /v1/videos/generations），無 task_id、無查詢/結果端點；`local_wan_health` 只探服務存活，無法回答「逾時的那次生成是否還在跑/結果在哪」。可行範圍：雲端（video_poll by task_id）✓、ComfyUI（/history/{prompt_id}）✓；地端只能 unknown→TTL→failed＋人工檢查訊息，或另案升級地端服務契約（不在本 repo）。報告第 7 節 P1 驗收「模擬 ReadTimeout 不判 failed」對雲端成立、對地端應改為「unknown→TTL 後 failed，且不對地端送出任何核對請求」。
- **#4 Workflow Run**：同意方向，但「由 Reconciler 在前一步 succeeded 後提交下一步」是**序列模型**；Studio 實際是「雲端並行 lanes＋全鏈完成後 compose 匯合」（studio.js:495-553）。引擎需支援步驟依賴（step group／fan-in：N 個 job 終態後才提交 compose），否則做成 workflow 會比現在的前端行為更慢。Manual/Assist 確認點以 `steps[].gate` 表示可行。
- **#5 同步端點轉 job**：同意。補充：film/canvas compose 是 CPU 密集 ffmpeg，轉 job 後要限制同時 ffmpeg 數（否則 16 執行緒池的問題轉嫁為 CPU 打滿）。
- **#6 Provider 取消**：ComfyUI 接 `/interrupt`＋`/queue delete` 可行（E19 確認現缺）；MiniMax/Volcano 未見取消 API，不應承諾。取消後本地 job 的終態推進路徑要與 R-06(b) 的一併修。
- **#7 GPU 號誌依主機分組**：正確且必要（base_url host 為 key）；單程序內即可解 .219/.220 互卡。

### P0–P4 驗收標準補充（對應任務指定的專項情境）

| 情境 | 原計畫覆蓋 | 補充驗收案例 |
|---|---|---|
| 提交後跳轉外部網站／關閉瀏覽器 | P1（「無任何瀏覽器輪詢下…」） | 已覆蓋；建議明確寫「關閉瀏覽器後 T+N 分鐘內 job 由 queued/running 推進至終態且 shot 已回寫」 |
| 登出再登入 | P2（Manual 重登恢復） | 已覆蓋 Manual；補：登出期間 job 照常推進，登入後任務中心可見本人全部歷史任務 |
| 另一台電腦登入同帳號 | **缺** | 補至 P3：同帳號第二裝置登入 → 任務清單一致、不產生重複提交、單筆 job 讀取結果一致 |
| 中斷前端網路 | 隱含未明寫 | 補至 P1：前端斷網期間 Reconciler 照常推進；恢復後首次輪詢即同步終態（前端 catch→continue 行為已有，canvas.js:921） |
| 同時操作不同專案與工作流 | P2（跨專案不互相跳轉） | 補：兩工作流並行時互不搶佔 GPU 號誌以外的共享狀態；各自 compose 依賴正確匯合 |
| Server 重啟核對 | P1（running→unknown→核對） | 已覆蓋；補：重啟後 `generation_requests` 的孤兒 approved 列有收斂策略（R-01） |
| Auto 工作流無瀏覽器自動完成成片 | P2 | 已覆蓋（4 鏡＋成片）；建議加計時斷言（成片非由任何 HTTP 請求觸發） |
| Manual／Assist 確認點暫停與恢復 | P2 | 已覆蓋；補：確認點 pending 逾時的處置（掛多久？誰可代決？）需定義——原報告未提 |
| 結果不回寫錯誤專案或使用者 | P2 | 已覆蓋；補：job 寫回一律以 job.project_id／created_by 為準、不得以「目前開啟的專案」為準（前端 `onProject` 判斷已在做，伺服器端無此問題） |
| Provider Timeout | P1 | 已覆蓋（不判 failed）；補：地端與雲端分別定義（見上文 #3 不可行項） |
| 遠端孤兒任務 | 部分（只防「重複提交產生第二個遠端」） | 補至 P1/P3：hard delete 專案時孤兒遠端任務的偵測/記錄（R-05）；timeout 後遠端完成但本地 unknown 的對帳（雲端可行） |
| 重複提交 | P1（「重複提交不產生第二個遠端任務」） | 原驗收在序列下成立；補：**併發**雙擊同一 shot → 僅一個遠端任務（需先修 R-03，否則此驗收必掛） |
| 取消競態 | **缺** | 補至 P0/P1：取消 vs 完成（下載中取消、succeeded 前一刻取消）不覆寫終態；cancelling 在無瀏覽器下由 Reconciler 落定為 cancelled；failed job 不可再取消（R-06） |
| 多使用者隔離 | P3（他人任務不可見） | 補：`GET /api/jobs/<jid>` 對非工作區成員 404（R-04）；viewer 輪詢不推進（現有行為，寫成斷言防回歸） |

---

## 7. 待裁決事項風險分析（不代為決定）

### 裁決 1：沿用 job 檔（JSON）而非先遷 DB
- 風險：(a) **無跨檔交易**——job↔shot（R-02）在 JSON 下只能靠「補寫掃描」事後收斂，DB 一個交易即可；(b) **無查詢能力**——list_jobs 全掃＋limit 30，無分頁/篩選/「我的任務」（m2），目錄成長後延遲劣化（R-11）；(c) 單筆讀取未隔離（R-04）與保留政策需自建。
- 有利：flock＋`_atomic_write`＋終態 re-check 已實測於 S2/M2；規模（單機、per-project、limit 30）遠未到 DB 門檻；M5 以後 DB 化時 job 欄位語意可平移。
- 建議：可沿用，但接受條件應寫明「補寫掃描（R-02）與保留/GC（R-11）是 JSON 路線的必要配套，非可選項」。

### 裁決 2：Reconciler 以 waitress 程序內背景執行緒實作
- 風險：(a) 若未來 waitress/uvicorn 改多 worker，程序內單例會重複輪詢/重複下載——以 flock leader 鎖即可防（成本極低，沿既有 `_FLOCKS` 模式）；(b) Reconciler 頻率與 Provider 限流的相互作用（N 個 running job × 每 N 秒 poll）需節流與上限；(c) 程序重啟時 Reconciler 自身掃描與 `recover_orphan_local_jobs` 的交界要先跑恢復再啟動掃描（順序寫進測試）。
- 有利：Director turn 先例（R-07）；`api_job_status` 內邏輯抽函式即可重用，改動面小。
- 建議：單機部署可行；驗收加「兩個 Reconciler 實例（模擬多 worker）不重複下載」。

### 裁決 3：新增 job 欄位（`input`、`state=unknown`、`kind=workflow`）
- 風險：`unknown` **不是**單純加值——`_job_apply`（非 queued/running 即丟棄）、`_job_still_active`、cancel 409 清單、`recover_orphan_local_jobs`、canvas pollJob done 清單都寫死 queued/running 二值；漏改任何一處，unknown job 會被靜默凍結。`kind=workflow` 需確認 /api/projects 的 jobs 清單、前端渲染、`_shot_job_failed`（node_id 短路邏輯）對新 kind 的容忍。
- 有利：`input` 一次解決 m3（重試/重現）與 Reconciler 的重試依據；前端 waitJob 已把 unknown 續等（studio.js:488），前端相容性現成。
- 建議：同意新增，但 P0 的契約文件必須附「queued/running 二值假設點清單」與各點的修改義務；`input` 內含 first_frame 參照應存 media 檔名＋版本 id（而非 base64），避免 job 檔膨脹。

---

## 8. 本次複審範圍限制與未覆蓋項目

- **純靜態核對**：未執行任何 pytest／Playwright、未啟動服務、未對 192.168.0.219/.220/.240 或任何雲端 Provider 送出請求；所有「行為」判斷基於原始碼讀取，非執行觀察。
- 未逐一審閱 `templates/` 全部頁面（僅抽查 studio.html 觸發點）；Director proposal apply/discard、skill_access、OAuth 2.1 AS 內部不在本次範圍。
- 未驗證地端服務（Wan 35331／LTX 35332／H3）與 ComfyUI 實機的 API 面是否還有未接的查詢/取消端點——「地端無結果端點」的判斷僅基於本 repo 呼叫面。
- 受審報告本身未 commit，行號核對以其文字為準；若報告更新，E 表需重跑。
- 執行環境：隔離 worktree `../REACH-AUDIT-BGJOBS`（detached @79555b6，CoW clone），全程唯讀，未動 `data/`、未動 35350、未安裝套件、未 commit/push。
