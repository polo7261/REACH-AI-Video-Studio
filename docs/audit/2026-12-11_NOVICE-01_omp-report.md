# NOVICE-01 執行回報（feat/novice-proposal worktree）

- 日期：2026-12-11
- 執行：omp agent（GLM-5.3-Flash-Uncensored）；分支 `feat/novice-proposal`（基準 `feat/cast-progress@0bfbd54`）
- 主體 commit：`7d901de`（R1 前）；R1 返修：見本檔末

## R1-F4：隔離 server 誤載正式 DATABASE_URL 事件

### 經過

為截圖證據在 worktree 啟動隔離測試 server（port 35377、`REACH_DATA_DIR`=mktemp 暫存）時，
worktree 根目錄的 `.env`（自正式 repo 複製，供真實 LLM 金鑰）被 `reach_video/config.load_env()`
以 `os.environ.setdefault` 載入，其中包含：

- `DATABASE_URL=postgresql://…@127.0.0.1:55440/reach_iam`（**正式 IAM PostgreSQL**）
- `APP_ENV=development`

啟動命令只覆寫了 `REACH_DATA_DIR`／`REACH_PORT`，未覆寫 `DATABASE_URL`。

### 時間範圍

- **誤載視窗**：2026-12-11 約 **08:10–08:12**（boot #1 起至手動 kill），約 1–2 分鐘。
- 依據：乾淨重開的 server 程序（boot #2）start time 為 08:12:23（`ps -p <pid> -o lstart`，
  R1 期間仍留存時記錄）；boot #1 在其之前、僅經歷 3 張首頁截圖與 1 次專業區切換點擊即被終止。
- 此視窗內的行為證據：`/director`／`/studio` 匿名造訪被 302 至 `/login?next=…`
  （`reach_video/iam/http.py` gate：`db.configured()` 為 True 時不會走 dev-anonymous 分支），
  與「載入正式 DATABASE_URL」的預期行為一致。

### 零寫入證據

1. **視窗內沒有任何變動類 HTTP 請求**：僅頁面 GET（`/`、`/director`、`/studio`）與公開的
   `GET /api/config`；建立專案／提案／採用／PATCH 全部發生在 boot #2（乾淨環境）之後。
2. **就算有請求也不落寫**：`brew services list` 全程顯示 `postgresql@16` 為 `none`（未啟動，
   會議中段約 08:19 再次確認）——127.0.0.1:55440 無人監聽，連線必然失敗；gate 內
   `session_user()` 包 try/except，失敗僅視為匿名（SELECT 語意，無寫入路徑）。
3. **正式 JSON 資料未觸及**：boot #1 的 `REACH_DATA_DIR` 指向 mktemp 暫存目錄（非正式 `data/`）；
   暫存目錄與 log 已於收尾刪除。

### 矯正措施

- 測試／截圖 server 一律以 `DATABASE_URL="" APP_ENV=development` 明確覆寫啟動
  （`""` 視為未設定 → `db.configured()` False → dev-anonymous）。
- R1 驗收重新以乾淨環境執行（670 passed，見下）。

## R1-F2：智慧風格 prompt 回退（effective_style）

- `reach_video/pipeline.py` 新增 `effective_style(plan)`：`style_auto` 時用 `proposal.style`，
  無提案回退「電影感寫實」；非智慧回 `plan["style"]` 原值。放在 pipeline（純函式模組），
  讓 `compile_prompt` 內部統一呼叫，避免 app↔pipeline 循環 import。
- `app.py` 換用點：角色設定圖生成（`api_character_add`）、角色重生（`api_character_regenerate`）、
  劇本展開（`_run_script_expand`，原 inline 分支改呼叫 helper）、六鏡重寫（`api_project_script`）。
- Studio 標籤（`static/studio.js`）：`style_auto` 時細節頁 d-meta 與專案卡列表顯示
  「智慧（待提案）」。
- 測試：`EffectiveStyleTest`（優先序、compile_prompt、角色 prompt 整合——mock providers.image
  捕捉 prompt，斷言含提案風格且不出現「智慧」）。

## 測試

- R1 後全套（排除 `test_skl04e_*`，需專用 worktree）：**673 passed，0 failed**
  （239 skipped 全為既有 IAM-PG／e2e／GPU skip）；其中 `test_novice_proposal.py` 26 tests。
- 真實 LLM 實測：1 次（`aliyun/qwen3.7-plus` 提案，全流程 UI 實走），額度 ≤3 內。

## 截圖證據

`docs/audit/evidence/novice-01/`：首頁新手區（空／已填）、專業區導向 /director、
提案生成中、提案完成、採用後（角色草稿）、行內編輯、PATCH 後片長同步、
專業區 /director。米色主題。
