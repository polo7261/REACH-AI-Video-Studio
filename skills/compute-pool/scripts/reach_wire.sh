#!/usr/bin/env bash
# 把 REACH 接到新的 ComfyUI 端點：寫 .env → 重啟 → 驗證模型清單。
# 用法：bash reach_wire.sh https://xxxx.trycloudflare.com
set -euo pipefail

NEW_URL="${1:?用法: reach_wire.sh <base_url>}"
REACH_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
ENV_FILE="$REACH_DIR/.env"
MARK="COMFYUI_BASE_URL"

# 1) 寫 .env（存在則替換該行，否則附加）
if grep -q "^${MARK}=" "$ENV_FILE" 2>/dev/null; then
  sed -i '' "s|^${MARK}=.*|${MARK}=${NEW_URL}|" "$ENV_FILE"
else
  printf '\n# ---- ComfyUI（算力池節點）----\n%s=%s\n' "$MARK" "$NEW_URL" >> "$ENV_FILE"
fi

# 2) 重啟 REACH（只殺監聽 35350 的程序）
PY="${REACH_PY:-/usr/local/Cellar/python@3.15/3.15.1/Frameworks/Python.framework/Versions/3.15/Resources/Python.app/Contents/MacOS/Python}"
PID="$(lsof -ti :35350 -sTCP:LISTEN || true)"
if [ -n "$PID" ]; then kill "$PID"; sleep 2; fi
cd "$REACH_DIR"
nohup "$PY" app.py >> logs/server.log 2>&1 &
sleep 6

# 3) 驗證：服務起來 + 模型清單能從隧道載回
lsof -ti :35350 -sTCP:LISTEN >/dev/null || { echo "REACH 未起來，查 logs/server.log"; exit 1; }
curl -s -m 40 http://127.0.0.1:35350/api/comfy/models | head -c 400
echo
echo "OK：REACH 已接 $NEW_URL — 記得更新 data/pool_state.json（wired 切換）"
