# 背景任務與工作流生命週期獨立性 — As-Is Audit

- 基準：`feat/members-auth-company` @ `79555b6`（工作樹 tracked 檔與 HEAD 一致）
- 性質：唯讀稽核，未改程式、未改資料契約、未裝框架
- 範圍：Image / I2V / 地端 H3 / 地端 ComfyUI / MiniMax H3 / TTS / 成片合成 / Canvas 執行 / 既有任務系統
- 核心原則：Browser Lifecycle ≠ Job Lifecycle ≠ Workflow Lifecycle

---

## 1. 現行架構與資料流

```
瀏覽器 ──POST──▶ Flask(waitress, threads=16, 單一行程)
                  │
   同步型（請求內跑完）：image / tts / characters / script / film / canvas 文字·圖·音
                  │   → 呼叫 Provider，等結果，寫 media + project JSON，才回 HTTP
                  │
   非同步型（只有影片）：
     ├─ 地端 local-wan/ltx/h3：建 job JSON → threading.Thread(daemon) → _LOCAL_GPU_SLOTS 排隊
     │     → 同步 HTTP 呼叫地端服務（timeout 1800s）→ 寫回 job + shot
     └─ 雲端 minimax/volcano/comfy：video_create 拿 task_id → 建 job JSON(queued) → 立即回
           → **之後完全靠瀏覽器 GET /api/jobs/<jid> 才會去 Provider 輪詢、下載、寫回**
                  │
   持久化：data/projects/<pid>.json、data/jobs/<jid>.json（檔案 + flock），非 DB
   工作流：Studio「一鍵生成」、Canvas「全部執行」= 前端 JS 迴圈依序呼叫節點
```

## 2. 原始碼證據（檔案:行號 @79555b6）

| # | 事實 | 證據 |
|---|---|---|
| E1 | job 以 JSON 檔持久化，id 為 12 碼 hex | `reach_video/store.py:583` save_job、`:609` load_job、`app.py:1881` job dict |
| E2 | job 記錄 created_by／workspace_id | `app.py:55-70` save_job 包裝 |
| E3 | 地端影片：背景執行緒 + 程序內號誌 | `app.py:1744` `_LOCAL_GPU_SLOTS`、`:1795` with 號誌、`:1908` `threading.Thread` |
| E4 | 地端同步 HTTP，逾時 1800s | `reach_video/providers.py:692-715` local_wan_generate `timeout=1800` |
| E5 | 雲端影片：建立後即回，推進靠 GET 輪詢 | `app.py:1950-1963` job queued；`app.py:1980` `api_job_status` 內 `providers.video_poll` + 下載 + 寫回 |
| E6 | 重啟處置：地端 queued/running 一律標 error；雲端不動 | `app.py:1748-1770` recover_orphan_local_jobs；呼叫點 `app.py:4917`、`serve_asgi.py:83` |
| E7 | 取消：只改 job 檔狀態（cancelled/cancelling），不呼叫 Provider | `app.py:1078-1104` |
| E8 | 排隊中取消不佔 GPU | `app.py:1795-1797` `_job_still_active` |
| E9 | 成功寫回不檢查 shot.video_job 是否仍為此 job | `app.py:2058-2062`（雲端，_job_finish_download）、`app.py:1820-1825`（地端 worker）、`app.py:2939`（canvas 綁定） |
| E10 | job 記錄來源影格版本 | `app.py:1891`、`:1963` source_asset_version_ids；`app.py:2664` |
| E11 | Studio 產圖不寫 image_versions → 上項多為空 | `app.py:1607-1700`（無 image_versions）；只有 workbench `app.py:3872` 有 |
| E12 | 任務清單 API：附在專案列表，limit 30，依工作區過濾 | `app.py:1033`、`:1040`；`store.py:618` list_jobs |
| E13 | 同步端點：image／film／tts／canvas run | `app.py:1607`、`:2079`、`:2115`、`:2740-2782` |
| E14 | Canvas 全部執行由前端迴圈驅動 | `static/canvas.js:933-952` runAll（topo 排序後逐一 `await runNode`）、`:912` pollJob |
| E15 | Studio 一鍵生成由前端排隊驅動 | `static/studio.js` genAllVideos（lanes + waitJob） |
| E16 | 防重複：同鏡進行中 409；產圖 image_busy | `app.py:1852-1861`；`app.py:1718`、`:1725` |
| E17 | 狀態值：queued/running/succeeded/error/failed/cancelling/cancelled | `app.py:1098`、`:1142`、`providers.py:541-545` |
| E18 | 素材庫自動彙整 media 目錄 | `app.py:2217` api_assets |
| E19 | ComfyUI 有佇列查詢，無取消 | `reach_video/comfyui.py:212`、`:294`（GET /queue；無 /interrupt、無 queue delete） |

## 3. 能力矩陣（14 項 + 工作流）

| # | 能力 | 現況 | 判定 |
|---|---|---|---|
| 1 | 唯一持久 job_id | 影片有（E1）；image/tts/film/script 無 job | 部分 |
| 2 | 存 DB 非記憶體 | JSON 檔（可重啟後讀）；GPU 號誌在記憶體（E3） | 部分（檔案非 DB） |
| 3 | 提交立即回傳 | 影片是；image/film/tts/canvas 文字圖音同步（E13） | **缺** |
| 4 | 瀏覽器只顯示狀態 | 雲端影片靠瀏覽器輪詢才推進（E5）；工作流靠前端迴圈（E14/E15） | **缺（BLOCKER）** |
| 5 | 重啟恢復／核對 | 地端一律判死不核對遠端（E6）；雲端待人輪詢 | **缺** |
| 6 | Timeout 不等於停止 | ReadTimeout → job error，遠端仍在跑（實例：今日 S01 H3 30 分鐘 timeout） | **缺** |
| 7 | Provider 真取消／查詢／恢復 | 取消只改本地狀態（E7）；地端無查詢端點；Comfy 可查不可取消（E19） | 缺 |
| 8 | Idempotency／防重複 | 只有同鏡 409、image_busy（E16）；無 idempotency key | 部分 |
| 9 | 多使用者／專案併發 | 檔案鎖 OK；同步長請求佔 waitress 執行緒（16） | 部分 |
| 10 | 地端 GPU 併發上限 | 有，但單一程序號誌、所有地端 provider 共用一把（.219 與 .220 互卡） | 部分 |
| 11 | 重生影格保存版本關聯 | 欄位有（E10），Studio 不寫版本（E11）→ 實際為空 | 缺 |
| 12 | 舊任務不覆蓋新素材 | 寫回不比對 video_job（E9） | **缺（BLOCKER）** |
| 13 | 全域任務中心 API | 附在 /api/projects，limit 30，無分頁／篩選（E12） | 部分 |
| 14 | 所有權與權限 | created_by、cancel 限發起者、讀取走 project:read（E2、E7、E5） | 具備 |
| W1 | Server 端工作流引擎（Auto 推進） | 無；僅前端迴圈 | **缺** |
| W2 | Manual/Assist 暫停與恢復 | 無工作流狀態實體；角色確認關卡為 UI 規則 | 缺 |
| W3 | 結果自動入專案／素材庫 | 影片入 shot + media、素材庫自動彙整（E18） | 具備 |

### 狀態契約對照

| 要求 | 現有 | 差距 |
|---|---|---|
| queued / running / succeeded | 有 | — |
| failed | `error` 與 `failed` 並存 | 需統一（對外 failed，error 保留相容） |
| cancel_requested | `cancelling` | 語意相同，需在契約文件定名 |
| cancelled | 有 | — |
| unknown | 無 | Timeout／重啟後應進 unknown，不得直接 error |
| 進度 | 無百分比（未虛構） | 符合 |

## 4. 問題分級

**BLOCKER**
- B1 雲端影片（MiniMax/Volcano/ComfyUI）完成與下載依賴瀏覽器輪詢（E5）。關閉瀏覽器 → 遠端已完成、已計費，但永遠不會寫回。
- B2 工作流由前端驅動（E14/E15）。換頁／關瀏覽器即中斷後續節點，違反核心原則。
- B3 舊任務完成會覆蓋較新的素材（E9）。重送／換來源後，先送的慢任務回來會蓋掉新結果。

**MAJOR**
- M1 Timeout／重啟把遠端仍在跑的任務判為失敗（E4、E6），造成孤兒任務、GPU「engine busy」、使用者重送 → 重複計費。
- M2 image／film／tts／script 為同步請求（E13）。關閉分頁中斷連線時結果仍可能寫入，但無 job 可追蹤；長請求佔用 waitress 執行緒。
- M3 取消不通知 Provider（E7、E19）；ComfyUI 有能力但未接。
- M4 Studio 產圖未寫版本（E11），無法追溯影片用的是哪一版影格。
- M5 GPU 號誌為程序內、跨主機共用一把（E3），ASGI 多 worker 時失效。

**MINOR**
- m1 `error`/`failed` 並存、`cancelling` 未定名。
- m2 任務清單無分頁、無「我的任務」篩選、limit 30。
- m3 job 未存完整輸入參數（prompt、first_frame 參照）→ 無法重試／重現。
- m4 `created_at` 為伺服器當地時間字串，無時區。

## 5. 是否沿用既有任務系統

**可以沿用，且應沿用。** 既有 job 檔 + flock + created_by + 終態守衛（`_job_terminal_guard`、`_job_still_active`）+ 取消契約，已是可用骨架。缺的是「伺服器端推進者」與「工作流實體」，不需要另起 Job Manager，也不必先上 Celery/Redis。

## 6. 最小修正方案（不改既有 job 欄位語意，只增欄位）

1. **伺服器端 Job Reconciler（單一背景執行緒）**：每 N 秒掃 `data/jobs` 中 queued/running/unknown，對雲端 job 呼叫既有 `video_poll` → 下載 → 寫回（重用 `api_job_status` 內邏輯抽成函式）。`GET /api/jobs/<jid>` 改為只讀。→ 解 B1。
2. **寫回守衛**：成功寫回時僅當 `shot.video_job == job.id` 才更新 shot；否則只存成 video_versions 一筆、不改 active。→ 解 B3。
3. **unknown 狀態 + 遠端核對**：ReadTimeout／重啟 → `unknown`，Reconciler 對地端以 health／結果端點核對、對 Comfy 以 `/history` 核對，逾 TTL 才判 failed。→ 解 M1。
4. **Workflow Run 實體（沿用 job 檔格式，kind=workflow）**：記錄 steps、mode(auto/manual)、目前步驟、暫停點；由 Reconciler 在前一步 succeeded 後提交下一步。Studio「一鍵生成＋合成」先做為第一個 workflow。→ 解 B2、W1、W2。
5. **同步端點轉 job**（第二階段）：image／film／tts 改為「建立 job 立即回 202」，由同一 worker 執行。→ 解 M2。
6. **Provider 取消**：ComfyUI 接 `/queue delete` 與 `/interrupt`（僅在該 prompt 正在跑時）。→ 解 M3。
7. **GPU 號誌依主機分組**（base_url host 為 key）。→ 解 M5（單程序內）。

## 7. 分階段計畫與驗收標準

| 階段 | 內容 | 驗收（自動化測試） |
|---|---|---|
| P0 | 寫回守衛（#2）＋ 狀態契約文件（failed/cancel_requested/unknown 定名） | 舊 job 晚到不覆蓋新 job；契約測試 |
| P1 | Job Reconciler（#1）＋ unknown 核對（#3） | 無任何瀏覽器輪詢下，雲端 job 自動 succeeded 並寫回；模擬重啟後 running→unknown→核對；模擬 ReadTimeout 不判 failed；重複提交不產生第二個遠端任務 |
| P2 | Workflow Run（#4）：Studio 生影片＋成片，Auto／Manual | 無瀏覽器連線完成 4 鏡＋成片；Manual 在確認點暫停、重登後恢復；跨專案操作不互相跳轉；結果不寫到錯誤專案／使用者 |
| P3 | 同步端點轉 job（#5）＋ 全域任務中心 API（分頁、我的任務） | 關閉分頁後產圖／TTS／成片仍完成並出現在任務中心；他人任務不可見 |
| P4 | Provider 取消（#6）＋ GPU 依主機分組（#7） | 取消後 Comfy 佇列無殘留；.219 與 .220 可同時各跑一個 |

各階段：獨立分支、專項測試、PR 審查，不合併 main（須社長授權）。

## 8. 需社長裁決

1. 是否同意沿用 job 檔（JSON）而非先遷 DB（DB 化另列 M5 以後）。
2. Reconciler 以 waitress 程序內背景執行緒實作（單機部署可行；多 worker 時需選主）是否接受。
3. P0～P4 的優先順序與授權範圍（是否允許新增 job 欄位：`input`、`state=unknown`、`kind=workflow`）。

---

# 修訂 v2（納入 OMP 獨立複審，2026-12-10）

複審檔：`codex-audits/bgjobs-asis-review-omp-2026-12-10.md`（結論 CONDITIONAL）。以下為原作者對複審的逐項回應；關鍵項已重新以原始碼核對（R-01、R-04、E9）。

## A. 證據更正（全數接受）

| 項 | 更正 |
|---|---|
| E9 | **撤回 canvas 引用**：`_canvas_job_finish` 已有 stale-job 守衛（`app.py:2910-2913`，node.job_id／generation_id 比對）。B3 範圍限 `shot.video_job` 路徑（`app.py:2058-2062`、`1820-1824`）。 |
| E10 | 雲端 source_asset_version_ids 為 `app.py:1961`。 |
| E16 | image_busy 檢查點為 `app.py:1673-1675`（1718／1725 為常數與函式定義）；且檢查在鎖外（見 R-03），防重複能力下修為「僅序列有效」。 |
| #14 | 由「具備」改「部分」：`GET /api/jobs/<jid>` 對非成員仍回 job（`app.py:1993-1998` wid=None → `jsonify(job=job)`，已核對）。 |

## B. 新發現問題裁定

| 編號 | 複審等級 | 原作者裁定 | 備註 |
|---|---|---|---|
| R-01 video 額度只授不結 | MAJOR | **接受 MAJOR**（已核對：`video_create`／`local_wan_generate` 無 `@_mark_gen`；`authorize_generation` 僅 preauth.py 自身與測試引用） | 屬 M4 預授權範疇，建議另開工單與本案並行，不阻塞 P0 |
| R-02 job↔shot 無原子性 | MAJOR | 接受 | 併入 P0「修復掃描」 |
| R-03 防重複 TOCTOU | MAJOR | 接受 | 併入 P0「鎖內佔位」 |
| R-04 job 單筆讀取未隔離 | MINOR | 接受，**升入 P0**（權限問題修正成本低） |
| R-05 hard delete 遠端孤兒 | MINOR | 接受 | P1：刪除前記錄 task_id 至 audit，雲端可行者先取消 |
| R-06 cancelling 卡死／failed 可取消／重啟語意 | MINOR | 接受 | (b) failed 可取消併入 P0；(a)(c) 隨 P1 Reconciler |
| R-07 Director turn 先例 | INFO | 接受 | Reconciler 沿用 `recover_stale_turns` 模式 |
| R-08 媒體非原子寫 | MINOR | 接受 | P1：改 tmp+rename |
| R-09 部署拓撲 | INFO | 接受 | M5 拆兩半：跨主機互卡＝現症；多 worker＝未來約束 |
| R-10 前端 lanes 無上限／canvas 15 分鐘判死 | MINOR | 接受 | P2 工作流上線後移除前端驅動即消失；過渡期先放寬 canvas 上限 |
| R-11 無保留／GC | MINOR | 接受 | P3 |

分級調整：**M4（Studio 產圖未寫版本）降 MINOR**——接受。BLOCKER 維持 3 項（B1、B2、B3）。

## C. 修正方案修訂

- **#3 unknown 核對（改寫）**：地端（wan／ltx／h3）為同步端點、無 task 查詢，**不可核對**。地端：Timeout／重啟 → `unknown` → TTL 後 `failed`，期間該主機 GPU 號誌視為佔用（避免立即重送撞 engine busy）。雲端（`video_poll` by task_id）與 ComfyUI（`/history/{prompt_id}`）→ 真核對。長期建議：地端服務補 `POST 回 task_id`＋`GET /v1/tasks/<id>`（另案）。
- **#4 Workflow Run**：須支援步驟依賴（fan-out 並行 lanes＋fan-in 匯合至 compose），不得退化為純序列。Manual 確認點需定義逾時與代決者。
- **Reconciler**：程序內單一執行緒＋`data/locks/reconciler.lock` flock leader；Provider I/O 不持 project_lock。
- **unknown 為契約變更**：P0 文件須列出所有 `queued/running` 二值假設點（`_job_apply`、`_job_still_active`、cancel 終態清單、`recover_orphan_local_jobs`、canvas pollJob、studio waitJob）及修改義務。
- `input` 欄位：存 media 檔名＋版本 id，不存 base64。

## D. 修訂後分階段計畫

| 階段 | 內容 | 驗收（新增項以 ★ 標示） |
|---|---|---|
| P0 | 寫回守衛（shot.video_job 比對；非現行結果入 video_versions）／修復掃描（R-02）／鎖內佔位防併發重送（R-03）／`/api/jobs/<jid>` 非成員 404（R-04）／failed 不可取消（R-06b）／狀態契約文件＋二值假設點清單 | 舊 job 晚到不覆蓋；★ 併發雙擊同鏡僅 1 個遠端任務；★ succeeded 未回寫可被補寫；★ 非成員讀 job 404；★ 取消 vs 完成競態不覆寫終態 |
| P1 | Reconciler（flock leader）＋雲端／Comfy 核對＋地端 unknown→TTL＋cancelling 落定＋媒體 tmp+rename＋hard delete 記錄 task_id | 關閉瀏覽器後雲端 job 自動終態並回寫；★ 前端斷網期間照常推進；重啟後 running→unknown→核對；★ 兩個 Reconciler 實例不重複下載；★ cancelling 無瀏覽器下落定 |
| P2 | Workflow Run（fan-out／fan-in、Auto／Manual） | 無瀏覽器完成 4 鏡＋成片（成片非 HTTP 觸發）；Manual 暫停／重登恢復；★ 兩工作流並行互不干擾；結果以 job.project_id／created_by 為準 |
| P3 | 同步端點轉 job（ffmpeg 併發上限）＋任務中心 API（分頁、我的任務）＋保留／GC | ★ 同帳號第二裝置任務清單一致；關閉分頁後產圖／TTS／成片仍完成；他人任務不可見 |
| P4 | ComfyUI 取消（/queue delete、/interrupt）＋GPU 號誌依主機分組 | 取消後 Comfy 無殘留；.219 與 .220 可同時各跑一個 |
| 另案 | R-01 video 額度結算（M4） | 影片 job 終態時 finish_grant；enforce 模式地端可正常提交 |

## E. 待社長裁決（修訂）

1. 沿用 JSON job 檔：建議接受，條件為 R-02 修復掃描與 R-11 保留／GC 列為必要配套。
2. Reconciler 程序內＋flock leader：建議接受。
3. 新增 job 欄位（`input`、`state=unknown`、`kind=workflow`）：建議接受，以 P0 契約文件與二值假設點清單為前提。
4. **新增**：R-01 是否另開 M4 工單並行處理。
5. **新增**：P0 範圍是否如 D 表（含 R-03、R-04 權限修正）。
