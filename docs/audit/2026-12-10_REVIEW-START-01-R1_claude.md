# REVIEW-START-01-R1｜claude（Claude App）複審

- 對象：`feat/start-create-bgjob` @ `c26e8aa`（R1 返修，單一 commit）
- 方式：逐段讀 `app.py`、`reach_video/services/idempotency.py`、`reach_video/store.py` 的 diff。審查者未在本機重跑 pytest，測試數字引用 OMP R1 回報（`test_start_create.py` 39 passed；全套 915 passed／41 failed，紅燈集合與返修前一致）。
- 結論：**PASS（F1 已關閉）**，建議合併（待社長核准）。下方 S4 不阻擋合併。

## F1 複核：PASS

- workspace 判定與 `ws.authorize` 已移到 claim 之前。上一輪指出的三個出口（403／404、`workspace_id 無效` 400、`個人工作區尚未建立` 409）不再消耗鍵。
- claim 到 complete 整段包在 `except BaseException` → `fail()`（`app.py:1407-1419`），連 KeyboardInterrupt 也會釋放鍵。
- 崩潰接手：`claim` 新增選擇性參數 `pending_timeout`，建立專案時用 60 秒（可用 `REACH_IDEM_CREATE_PENDING_SECONDS` 設定）。沒給這個參數時仍是原本的 24h TTL，M1 Director 等既有呼叫端行為不變。TAKEOVER 在 flock 內刷新 `updated_at`，所以同時進來的第二個請求只會拿到 IN_PROGRESS，不會雙重接手。
- TAKEOVER 時先查預留的 pid：已經存檔 → 回傳既有專案，不重建；還沒存檔 → 沿用同一個 pid 重做（`app.py:1393-1406`）。不會建出第二個專案。
- 新增測試涵蓋三個出口、存檔失敗時釋放鍵，以及崩潰後的三種接手情境（未存檔／已存檔／時限未到），符合上一輪要求。

## S1、S2 複核：PASS

- S1：同步的 `/script/expand` 遇到進行中的 script job 時回 409 `script_busy`，跟 `/script/jobs` 一致。OMP 已註明檢查與執行之間有很小的 TOCTOU 窗口，可以接受。
- S2：`list_jobs` 新增 `limit=None`（預設仍是 30，既有呼叫端不受影響）；lifecycle 改為全量掃描，超過 30 筆時較舊的 failed 也不會被擠掉。目前正式資料夾有 53 個 job 檔，IO 可以接受；之後量變大再改成索引。

## 新建議（不阻擋）

- **S4**：如果 `auto_script=true`，伺服器在「專案已存檔、script job 還沒排入」之間崩潰，或是排入時拋出例外，同鍵重送會走 TAKEOVER 或 failed 接手，只拿回 `{plan}` 而**沒有 job**。這個專案停在「等待操作」，使用者要自己按「② 生成劇本與分鏡」。建議之後在接手分支補上：專案已存在、`auto_script=true`，而且沒有任何 script job 時，排入一次。發生機率很低，先記錄。

## 合併前請社長確認

1. 分支 `feat/start-create-bgjob` 是基於 `feat/bgjobs-p0`，而 `feat/bgjobs-p0` 本身也還沒合併進 main。合併順序要由社長決定（先 bgjobs-p0 再 start-create，或兩條一起）。
2. 實機確認：在 Mac 上的隔離 port 實際走一次「開始創作」（真實 LLM），確認彈窗、背景劇本與卡片狀態。這部分 OMP 回報標為未驗證。
