# SKL-04 測試環境隔離規範

> 裁決 SKL-04B1 第 4 點。適用於 `~/REACH-AI-Video-Studio-SKL04`（`feat/skl-04-normalization`）。

## 1. 禁止事項

| 禁止 | 原因 |
|---|---|
| 複製正式 `.env` 至開發 worktree | 正式 `.env` 含 `APP_ENV=production`，會改變測試行為（見 §4 Finding） |
| 連線正式 IAM / DB（`reach_iam`） | 不得修改正式 DB |
| 使用正式 API Key | 不得消耗雲端額度 |
| 修改共用 `.venv` | 需經批准；本輪未修改 |
| 使用正式 port `35350` | 避免與執行中服務衝突 |

## 2. 環境變數規範

```bash
APP_ENV=test                      # 非 production、非 development
REACH_DATA_DIR=<獨立暫存目錄>      # 獨立 Store 與媒體儲存
REACH_PORT=<獨立測試 port>         # 非 35350
DATABASE_URL=<隔離測試 DB>         # 或留空＝無 DB 模式
TEST_DATABASE_URL=<隔離測試 DB>
```

**API Key**：一律不設。測試以 Mock Provider 進行，不得呼叫任何雲端模型。

## 3. 執行方式

使用 `tools/skl04_test_env.sh`：

```bash
# 無 DB 模式（純檔案層測試，如 SKL-04A/B1）
bash tools/skl04_test_env.sh -- pytest tests/test_skl04a_name_alignment.py -q

# 隔離 DB 模式（需 IAM / 授權矩陣測試）
bash tools/skl04_test_env.sh --with-db -- pytest tests/ -q
```

腳本會：
1. 確認當前 worktree 為 SKL-04 專用（`REACH-AI-Video-Studio-SKL04`）
2. 確認**沒有** `.env`（有的話直接失敗，不覆寫）
3. 確認 `APP_ENV` 未被外部設為 `production`
4. 建立獨立 `REACH_DATA_DIR` 暫存目錄（測試後清理）
5. 設定 `APP_ENV=test`、獨立 port、清空所有 API key 環境變數
6. `--with-db` 時才注入 `TEST_DATABASE_URL`（隔離庫 `reach_iam_test`，非正式 `reach_iam`）

## 4. 既有環境相關失敗（Finding）

### ENV-01：`test_iam.py::test_production_cookie_is_secure_by_default`

- **現象**：期望 `Set-Cookie` 含 `Secure`，實得無
- **根因**：`reach_video/iam/http.py:181` 讀 `APP_ENV`；工作樹含 `.env` 的
  `APP_ENV=production` 時行為改變
- **狀態**：**只記錄，不修改**（裁決：本輪不得擅自修改無關程式）

### ENV-02：`test_iam.py::test_register_disabled_by_default`

- **現象**：期望 403，實得 202
- **根因**：`reach_video/iam/tokens.py:28` 以 `APP_ENV` 決定註冊開關預設值；
  同 ENV-01
- **狀態**：**只記錄，不修改**

### 共同說明

兩者皆源於「測試是否受工作樹 `.env` 影響」，與 SKL-04（僅改 `skill/**/SKILL.md`）
**無因果關係**。已驗證：將正式 `.env` 複製進隔離 worktree 後失敗重現，移除後恢復。

本輪處置：記錄 Finding ID，測試環境一律不含 `.env`。**不修改 `test_iam.py` 或
`iam/*.py`**——屬無關程式，需另案處理。

## 5. 本輪實際環境

| 項目 | 值 |
|---|---|
| worktree | `/Users/sky/REACH-AI-Video-Studio-SKL04` |
| `.env` | **不存在**（gitignored，未複製） |
| `APP_ENV` | 未設 → 測試時由腳本設為 `test` |
| API Key 環境變數 | **無**（已確認 `env` 中無 `ARK_*` / `MINIMAX_*` 等） |
| `.venv` | 共用 `/Users/sky/REACH-AI-Video-Studio/.venv`（**未修改**，唯讀使用） |
| 隔離 DB | `reach_iam_test` @ `127.0.0.1:55440`（非正式 `reach_iam`） |
