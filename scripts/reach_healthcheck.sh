#!/usr/bin/env bash
# STAB-01：REACH 健康檢查與自動修復（Linux systemd／macOS launchd 共用）
#   1. 資料庫埠連不上 → docker restart 資料庫容器（修復 Docker 重啟後埠轉發失效）
#   2. 網站沒回應     → 重啟 REACH 服務
# 用法：scripts/reach_healthcheck.sh            （檢查＋修復）
#       scripts/reach_healthcheck.sh --check    （只檢查，不修復；異常時 exit 1）
# 排程（每分鐘）：crontab -e 加入
#   * * * * * /path/to/REACH-AI-Video-Studio/scripts/reach_healthcheck.sh >> /tmp/reach_health.log 2>&1
set -uo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${REACH_PORT:-35350}"
DB_CONTAINER="${REACH_DB_CONTAINER:-reach-iam-postgres}"
SVC="${REACH_SERVICE:-}"
CHECK_ONLY=0; [ "${1:-}" = "--check" ] && CHECK_ONLY=1

# 從 .env 讀 DATABASE_URL 的 host:port
DB_URL="${DATABASE_URL:-$(grep -E '^DATABASE_URL=' "$APP_DIR/.env" 2>/dev/null | tail -1 | cut -d= -f2-)}"
DB_HOSTPORT="$(printf '%s' "$DB_URL" | sed -nE 's#^[a-z+]+://[^@]*@([^/?]+).*#\1#p')"
DB_HOST="${DB_HOSTPORT%:*}"; DB_PORT="${DB_HOSTPORT##*:}"
[ "$DB_PORT" = "$DB_HOSTPORT" ] && DB_PORT=5432

ts() { date '+%F %T'; }
port_open() { (exec 3<>"/dev/tcp/$1/$2") 2>/dev/null; }

restart_app() {
  case "$(uname -s)" in
    Darwin) launchctl kickstart -k "gui/$(id -u)/${SVC:-com.sky.reach-ai-video}" ;;
    *)      sudo -n systemctl restart "${SVC:-reach-ai-video}" ;;
  esac
}

bad=0
if [ -n "$DB_HOSTPORT" ]; then
  if ! port_open "$DB_HOST" "$DB_PORT"; then
    echo "$(ts) ✗ 資料庫 $DB_HOST:$DB_PORT 連不上"; bad=1
    if [ $CHECK_ONLY = 0 ]; then
      docker start "$DB_CONTAINER" >/dev/null 2>&1
      docker restart "$DB_CONTAINER" >/dev/null && sleep 5
      if port_open "$DB_HOST" "$DB_PORT"; then echo "$(ts) ✓ 已重啟 $DB_CONTAINER"; restart_app; sleep 3
      else echo "$(ts) ✗ 重啟 $DB_CONTAINER 後仍連不上，需人工處理"; fi
    fi
  fi
fi

code="$(curl -s -o /dev/null -m 10 -w '%{http_code}' "http://127.0.0.1:$PORT/" 2>/dev/null)"; code="${code:-000}"
case "$code" in
  2??|3??|401) ;;
  *) echo "$(ts) ✗ 網站回應 HTTP $code"; bad=1
     [ $CHECK_ONLY = 0 ] && restart_app && echo "$(ts) ↻ 已重啟 REACH 服務" ;;
esac

[ $bad = 0 ] && [ -t 1 ] && echo "$(ts) ✓ 正常（DB $DB_HOST:$DB_PORT、HTTP $code）"
exit $bad
