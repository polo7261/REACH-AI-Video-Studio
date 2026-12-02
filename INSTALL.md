# REACH AI Video Studio — 安裝說明（macOS／Ubuntu）

本安裝包**不含任何 API Key**，也不含 `.env`、`.venv`、`data/`、`exports/`。
同一份程式碼支援 macOS 與 Ubuntu／Debian；安裝包提供兩種格式，內容相同：

| 平台 | 安裝包 | 解壓縮 |
|---|---|---|
| macOS | `REACH-AI-Video-Studio-<版本>-<日期>.zip` | Finder 雙擊 |
| Ubuntu／Debian | `REACH-AI-Video-Studio-<版本>-<日期>.tar.gz` | `tar xzf <檔名>.tar.gz`（Ubuntu Server 預設沒有 `unzip`） |

## 需求

- Python 3.11 以上（Ubuntu 24.04＝3.12、Debian 12＝3.11 皆可；Ubuntu 22.04 預設 3.10，
  需另裝 `python3.11` 以上——`httpx2` 不支援 3.10）
- ffmpeg / ffprobe（影片合成與剪輯用；沒裝其他功能照常）

## macOS

```bash
brew install python ffmpeg          # 若尚未安裝
```

1. 解壓縮到任意資料夾，例如 `~/REACH-AI-Video-Studio`
2. 雙擊 `install.command`（或終端機執行 `./install.command`）
3. 編輯 `.env` 填入金鑰（見下方「金鑰」）
4. 雙擊 `start.command`（或 `./start.command`），瀏覽器自動開啟 <http://127.0.0.1:35350/>

> 若 macOS 提示「無法打開，因為來自未識別的開發者」：在 Finder 對檔案按右鍵 → 打開，
> 或在終端機執行 `xattr -dr com.apple.quarantine .`。

## Ubuntu／Debian

```bash
sudo apt update
sudo apt install -y python3 python3-venv ffmpeg
tar xzf REACH-AI-Video-Studio-<版本>-<日期>.tar.gz
cd REACH-AI-Video-Studio
./install.command                   # 或 bash install.command
nano .env                           # 填入金鑰
NO_BROWSER=1 ./start.command        # 無桌面／SSH 連線；有桌面可省略 NO_BROWSER=1
```

- 缺 `python3-venv` 時 `install.command` 會提示並中止；補裝後重跑即可（會自動清掉不完整的 `.venv`）。
- 從其他機器連：`http://<主機 IP>:35350/`（啟動時會印出區網網址）。
  有開 ufw 防火牆請放行：`sudo ufw allow 35350/tcp`。
- 前景執行在 SSH 斷線時會一起結束；要常駐請用下方 systemd，或在 `tmux` 裡執行。

### 常駐服務（systemd，選用）

把 `<使用者>`、`<安裝路徑>` 換成實際值，存成 `/etc/systemd/system/reach-video.service`：

```ini
[Unit]
Description=REACH AI Video Studio
After=network-online.target
Wants=network-online.target

[Service]
User=<使用者>
WorkingDirectory=<安裝路徑>
ExecStart=<安裝路徑>/.venv/bin/python app.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now reach-video
journalctl -u reach-video -f        # 看 log
```

## M2 升級（遠端 MCP／PAT）

自 M2 之前版本升級時，合併後、啟動前**必須**先更新依賴（M2 新增 `mcp`、`a2wsgi` 等套件）。

**既有 venv 若是 Python 3.10 建的，需先重建**（3.11+ 的 venv 直接跑下方 `pip install` 即可）：

```bash
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Python 3.11+ 的 venv：

```bash
~/REACH-AI-Video-Studio/.venv/bin/pip install -r requirements.txt
```

- 未安裝新依賴時：Web 服務（`python app.py`）不受影響，但 `reach` CLI 的 `mcp` 子命令
  會回明確錯誤（提示 `pip install -r requirements.txt`）——其餘子命令照常可用。
- `serve_asgi.py`（`/mcp` 遠端 MCP 端點）為**選用**啟動方式；launchd／systemd 仍用
  `python app.py`，直到社長決定切換。

### 資料庫 migration（M1／M2／M2c 升級都必須）

每次合併含資料庫 schema 變更的版本（M1、M2、M2c 皆然），啟動前**必須**執行
migration（套用 `reach_video/iam/migrations/` 下未執行的 `*.sql`）：

```bash
~/REACH-AI-Video-Studio/.venv/bin/python -m reach_video.iam migrate
```

未執行時新增的欄位／表格不存在，IAM（登入／PAT／OAuth）查詢會失敗。

## M2c 升級（OAuth 2.1 AS／Google 登入）

自 M2c 之前版本升級：先更新依賴（新增 `PyJWT`、`cryptography`）再跑 migration：

```bash
~/REACH-AI-Video-Studio/.venv/bin/pip install -r requirements.txt
~/REACH-AI-Video-Studio/.venv/bin/python -m reach_video.iam migrate
```

OAuth 相關設定（`.env`；預設皆關閉，社長上線時再開）：

| 變數 | 預設 | 說明 |
|---|---|---|
| `OAUTH_ENABLED` | `false` | OAuth 2.1 AS 開關；開啟後 `/oauth/*` 與 discovery 端點才生效（與 `PAT_ENABLED` 分開） |
| `OAUTH_CIMD_ENABLED` | `false` | Client ID Metadata Document 抓取；預設關閉（僅接受管理員預先註冊的 client） |
| `REACH_BASE_URL` | （空） | AS issuer／resource 根；外部 client 連得到本服務時須設為公開 https 網址 |

Google 登入（選用；未設定時 OAuth 授權仍走帳號密碼登入）：

| 變數 | 說明 |
|---|---|
| `GOOGLE_CLIENT_ID` | Google OAuth client id |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret |
| `REACH_GOOGLE_ISSUER` | 預設 `https://accounts.google.com`（測試可指 stub IdP） |

- Google 只當「登入方式」，不儲存 Google token；只接受 `email_verified=true`，並以
  `(iss, sub)` 綁定既有 active 帳號（邀請制不變，不自動建號）。

## 金鑰

`install.command` 會由 `.env.example` 產生 `.env`（權限 600，金鑰欄位為空白）。
在要用的供應商欄位填入你自己的金鑰：阿里雲 `ALIYUN_API_KEY`、火山方舟 `VOLC_API_KEY`、
MiniMax `MINIMAX_API_KEY`；其餘選填，留空白即可。

服務綁 `0.0.0.0:35350`，同網段其他裝置也能連；不想開放請在防火牆擋掉。

## Server 版（公司行號集中部署）

個人單機用 `install.command`；公司要讓員工共用一台伺服器時，改用 Server 版安裝程式：

```bash
bash install_server.sh --port 35350 --service
```

- 安裝內容同單機（venv＋依賴＋.env），另註冊開機自啟服務
  （Linux: systemd `reach-ai-video.service`；macOS: launchd）
- 安裝完會印出員工連線網址（內網 IP）與防火牆開放指令（`sudo ufw allow 35350/tcp`）
- 埠可用 `--port` 改，之後也能直接改 `.env` 的 `REACH_PORT`
- data 目錄可用環境變數 `REACH_DATA_DIR` 指定（預設 `<repo>/data`；隔離測試 server 以此指向
  獨立資料目錄，相對路徑會轉為絕對路徑；僅認處理程序環境變數）
- 移除服務：`bash install_server.sh --uninstall`
- 個人單機版（App 跑在自己電腦）與 Server 版（公司行號）安裝時的畫面會標明版別

## 地端影片伺服器（選填）

`deploy/server_ltx.py` 讀環境變數 `REACH_LTX_KEY`（未設定會拒絕啟動），
部署到 GPU 主機時請在該主機設定此變數，並在本機 `.env` 填相同值。

## 寄信設定（選填，M3-r1）

邀請、重設密碼與註冊申請通知可經 SMTP 寄信；不設定就維持純 API 回覆（不影響原有流程）。

在 `.env` 加上：

```
MAIL_ENABLED=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=<應用程式密碼>   # Gmail：Google 帳號 → 安全性 → 應用程式密碼（不可用登入密碼）
MAIL_FROM=you@gmail.com       # 省略時用 SMTP_USER
PUBLIC_BASE_URL=https://reach.example.com   # 設了才會在信中附兌換端點資訊
```

- `MAIL_ENABLED` 未設或非 true，或 SMTP_HOST／SMTP_USER／SMTP_PASSWORD 缺一 → 信件功能回 `disabled`（不連線），API 照常運作。
- 邀請／重設信中的 token 各有期限（邀請見 `INVITE_DAYS`；重設 1 小時）；`PUBLIC_BASE_URL` 未設定時信內不附連結，收件人需向管理員索取操作方式。
- 寄信結果會記在 `audit_logs`（`mail.sent`／`mail.failed`，內容只含收件人與用途，不含密碼或 token）。

手動冒煙測試（只輸出 sent/failed/disabled，不印憑證）：

```
python -m reach_video.mailer --test you@example.com
```
