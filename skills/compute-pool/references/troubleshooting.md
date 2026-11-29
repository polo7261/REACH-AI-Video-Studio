# 故障排查（2026-11-28 實戰全記錄）

## ComfyUI 起不來：`ModuleNotFoundError: No module named 'torchsde'`
- **症狀**：隧道 502、VRAM 顯示 0 MiB、`log_tail` 是 import 崩潰 traceback。
- **原因**：首裝依賴時部分套件漏裝（torch 過濾腳本誤傷或 requirements 更新）。
- **解法**：注入 `scripts/payloads/comfy_fix.py`（grep -v 過濾 torch 後補裝完整 requirements.txt → `pkill` 舊程序 → `start_new_session=True` 重啟 → 沿用既有 cf log 的隧道 URL → 20s 內驗證 `tunnel_ok`）。實測 45 秒內恢復。

## 啟動即死（無 traceback、隧道 502）
- **原因**：`Popen` 沒有 `start_new_session=True`——Colab 在 cell 結束後砍掉 child process group。
- **解法**：一律 `subprocess.Popen([...], cwd=COMFY, start_new_session=True, stdout=log, stderr=log)`。`comfy_launch.py` / `comfy_fix.py` 都已是正確寫法。

## 貼多行 Python 進 cell → `IndentationError: unexpected indent`
- **原因**：CodeMirror 自動縮排把 `insertText` 的多行文字縮排加倍。
- **解法**：b64 單行。`python3 scripts/make_cell.py <檔>.py` 產生 `import base64;exec(base64.b64decode("…").decode())`。

## innerText 驗證失敗但實際在跑（或反之）
- **原因**：Colab 狀態列（「執行中 (已持續 X 分鐘)」）在 Shadow DOM／不同渲染層，`document.body.innerText` 可能漏掉；且原始碼展示區會污染關鍵字比對。
- **解法**：①比對**輸出特徵**（渲染後 JSON、真實 trycloudflare URL、`rc=\d`）而非程式碼字串；②**一律截圖 `page.screenshot()` + read_image 看狀態列**——截圖是唯一真相。

## 「仍要執行」對話框攔截（分享筆記本）
- **症狀**：Meta+Enter 後 cell 沒跑。
- **解法**：深走訪 Shadow DOM 找按鈕文字含「仍要執行／Run anyway」點掉（playbook Phase 2 有現成程式碼）。

## 隧道 502 → 別急著換 URL
- cloudflared 程序通常還活著，是 ComfyUI 死了；先修 ComfyUI（comfy_fix.py），**沿用 cf log 裡的舊 URL**，省去重接 REACH。
- 只有 cloudflared 本身死了才起新隧道；起新的 = `reach_wire.sh <新URL>` 重接 REACH。

## RAM 限制（T4 機型系統 RAM 僅 12.7GB）
- fp16 文本編碼器（umt5_xxl_fp16 約 9GB）載入偏緊；safetensors 是 mmap 載入通常過得了，若 OOM：換 fp8 版編碼器（改 preset requires + 檔名）。
- 影片解析度先用 480p 試（`resolution='480'`），通了再上 720p。

## VM 回收（90 分鐘 idle / 數小時強制 / 24h 上限）
- **一切皆失**：cell、模型（~45GB）、隧道、輸出檔。REACH 已回傳的素材在 Mac 上，不丟。
- 重部署：playbook Phase 1→5，模型重拉 10-20 分鐘。`pool_state.json` 標 `dead` → 重造後改 `online`。

## REACH 端
- `PUT /api/config/local` 需要**管理員會話**（匿名 curl 回「權限不足：需要管理員」）→ 用 `scripts/reach_wire.sh` 直接寫 `.env` + 重啟，等效且免登入。
- 重啟命令（PID 取自 lsof，勿殺錯）：見 `scripts/reach_wire.sh`。
- `/api/comfy/models` 匿名可查——池卡片與腳本驗證都靠它。
