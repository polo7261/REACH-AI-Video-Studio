# START-01 真實 LLM 實測回報（OMP）

- 日期：2026-12-10
- 對象：`feat/start-create-bgjob` @ `c26e8aa`（含 R1 返修）
- 授權：社長核准付費呼叫，上限 3 次 LLM
- 隔離：`REACH_PORT=35381`、`APP_ENV=development`、`REACH_DATA_DIR=/tmp/start01-live`（含 `e2e-isolation.json` 標記）；啟動前確認 `DATABASE_URL` 已清空（啟動日誌「IAM migration 跳過/失敗：DATABASE_URL 未設定」為證，未連任何 PostgreSQL）；綁定 127.0.0.1；未碰 127.0.0.1:35350 與正式 `data/`（僅唯讀確認正式 `.env` 的金鑰名稱存在、routing 預設值）。
- 劇本模型：隔離 server `GET /api/config` 確認 `routing.script = aliyun/qwen3.7-plus`（與正式設定相同；正式端亦無 routing.json 覆寫，用同一內建預設）。
- 本輪全程未用 `git stash`／`git stash pop`／`git reset --hard`。

## 實測結果總覽

| 路徑 | 專案 | 輸入 | 結果 | 建立→劇本完成 |
|---|---|---|---|---|
| 成功 | A `4590e07d2f`「尋跡公園」 | 一隻狗狗跑到公園裡，尋找一個小朋友。 | ✔ 劇本＋4 鏡＋中文旁白＋AI 改名 | **92 秒**（job `49910c38e414`：22:02:32→22:04:04） |
| 背景 | B `eb339e9f2e`「循著落葉的氣味」 | 同上（見偏差 1） | ✔ 分頁關閉後 job 續跑、寫回原專案 | **88 秒**（job `d367091390e1`：22:02:35→22:04:03） |
| 失敗 | C `d465b2f858` | 一隻倉鼠在滾輪上跑步，跑出一場夢。 | ✔ 無效 Key → 401 →「生成失敗」＋中文原因 | 失敗於 22:05:06（隨 Provider 回應即失敗） |
| 重試 | C（同一專案） | — | ✔ 改回正確 Key 重試→完成，`script_error` 已清 | **89 秒**（job `27ee36bd86ce`：22:05:22→22:06:51） |

- 計費 LLM 生成：**3 次**（A、B、C 重試）＋ 1 次無效 Key 的 401 嘗試（Provider 拒絕、無 token 計費）＝符合上限。
- A、B 兩個 script job 曾**同時在跑**（22:02:32–22:04:04 重疊）——並發背景生成皆正常完成寫回，無互相覆寫。
- AI 命名：同一句狗狗輸入的兩次生成得到不同片名（尋跡公園／循著落葉的氣味），且都只取代暫定標題（`title_source` 維持 `cut`、`title_auto=True`）——符合「AI 命名維持在劇本展開時」。

## 各路徑證據（`docs/audit/evidence/2026-12-10_START-01-live/`）

| 檔案 | 驗收點 | 目視結果 |
|---|---|---|
| `01-modal-open.png` | 彈窗立即出現 | ✔（點擊後即拍） |
| `02-created-scripting.png` | 建立完成＋背景劇本中 | ✔ 「建立創作專案」綠勾＋「生成劇本與分鏡」轉圈；前往專案已可用 |
| `03-card-scripting.png` | 「背景執行」後首頁卡片狀態 | ✔ 卡片 chip「劇本與分鏡生成中」 |
| `04-card-awaiting.png` | job 完成後卡片變「等待操作」 | ✔ A/B 兩卡均轉為「等待操作」（首頁 5 秒自動更新） |
| `05-studio-shots.png` | 工作台的分鏡 | ✔ 模型列顯示 qwen3.7-plus；分鏡為 LLM 生成內容（真實英文提示詞；專案檔 4 鏡＋6 元素＋中文旁白，見上方檢查） |
| `06-card-b-after-reopen.png` | （見偏差 1——由 04 涵蓋） | B 卡「等待操作」 |
| `07-studio-b-script-written.png` | 劇本已寫回原專案 | ✔ B 專案分鏡已寫回 |
| `08-modal-failure-live.png` | 失敗彈窗 | ✔ 原因：「LLM 產生劇本失敗：[aliyun] Invalid API-key provided…（2026-12-10 22:05:06 · aliyun）」＋重試鍵 |
| `09-card-failed-live.png` | 卡片顯示「生成失敗」 | ✔ 紅色 chip；另兩卡維持「等待操作」 |
| `10-studio-failure-live.png` | 工作台顯示中文原因 | ✔ 狀態列同上（中文前綴＋原始 401 訊息保留） |
| `11-studio-retry-success.png` | 改回正確 Key 按重試→同一專案完成 | ✔ AI 改名「滾輪上的星海」、狀態列隱藏、toast「劇本與分鏡已完成」 |
| `12-card-c-awaiting.png` | 重試後卡片「等待操作」 | ✔ |

## 偏差與事件

1. **專案 A 被建立了兩次（多花 1 次計費生成）**：實測腳本 mode A 的 `waitForFunction` 引用了 Node 端變數（頁面上下文取不到）而報錯；重跑腳本又建了一個專案。兩次生成分別作為「成功路徑」與「背景路徑」的證據使用（第二次的分頁隨腳本結束立即關閉，即背景路徑的流程），因此**計費生成仍為 3 次**，未超上限；但背景路徑的輸入與成功路徑相同（皆為狗狗句），非不同句子。語意驗收（建立→關分頁→job 續跑→重開首頁看到寫回）不受影響。
2. **前端碼表未取得**：同一腳本錯誤使「從建立到劇本完成」的前端計時中斷；改用**伺服器端 job 檔的 `created_at`→`updated_at`**（更精確，見總覽表）。彈窗「立即出現」以 01 截圖當下即時性佐證（建立請求本就無 LLM 呼叫）。
3. 無效 Key 的實作方式：以**隔離 server 行程的環境變數** `ALIYUN_API_KEY=invalid-live-test-key` 覆寫（未改任何 `.env` 檔），之後以正確值重啟——僅影響隔離環境。

## 流程合規

- 未 merge、未 push；僅在本 worktree；正式服務/正式 `data/`/正式 PostgreSQL 未被寫入。
- 實測完畢後隔離 server 已停止（`/tmp/start01-live` 為暫存目錄）。
