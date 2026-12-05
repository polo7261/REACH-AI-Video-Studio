#!/usr/bin/env bash
# SKL-04 測試環境隔離執行器（裁決 SKL-04B1 第 4 點）
#
# 用法：
#   bash tools/skl04_test_env.sh -- pytest tests/test_skl04a_name_alignment.py -q
#   bash tools/skl04_test_env.sh --with-db -- pytest tests/ -q
#
# 強制隔離：
#   - 必須在 SKL-04 專用 worktree 執行
#   - 不得存在 .env（不複製正式 .env）
#   - APP_ENV=test、獨立 REACH_DATA_DIR、獨立 port
#   - 清空所有雲端 API key 環境變數
#   - 僅在 --with-db 時注入隔離測試 DB（非正式 reach_iam）
set -euo pipefail

# SKL-04 系列 worktree（SKL-04 與 SKL-04E 皆可作為隔離執行環境）
EXPECTED_WTS=("REACH-AI-Video-Studio-SKL04" "REACH-AI-Video-Studio-SKL04E")
ISOLATED_DB="postgresql://reach:3009a0139065c1a0d4821b676540bfdc@127.0.0.1:55440/reach_iam_test"
WITH_DB=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-db) WITH_DB=1; shift ;;
    --) shift; break ;;
    *) echo "未知參數：$1" >&2; exit 2 ;;
  esac
done

if [[ $# -eq 0 ]]; then
  echo "用法：bash tools/skl04_test_env.sh [--with-db] -- <指令...>" >&2
  exit 2
fi

# 1. 確認在 SKL-04 系列專用 worktree
WT="$(basename "$(pwd)")"
WT_OK=0
for e in "${EXPECTED_WTS[@]}"; do
  [[ "$WT" == "$e" ]] && WT_OK=1 && break
done
if [[ "$WT_OK" -ne 1 ]]; then
  echo "❌ 必須在 ${EXPECTED_WTS[*]} 其中之一執行（目前：${WT}）" >&2
  exit 1
fi

# 2. 不得存在 .env（不覆寫、不複製正式 .env）
if [[ -e .env ]]; then
  echo "❌ 偵測到 .env——禁止使用正式環境設定。請先移除。" >&2
  exit 1
fi

# 3. APP_ENV 不得被外部設為 production
if [[ "${APP_ENV:-}" == "production" ]]; then
  echo "❌ 外部環境 APP_ENV=production；請 unset 後再執行。" >&2
  exit 1
fi

# 4. 獨立 data 目錄（測試後清理）
DATA_DIR="$(mktemp -d -t skl04-data-XXXXXX)"
cleanup() { rm -rf "$DATA_DIR"; }
trap cleanup EXIT

# 5. 清空所有雲端 API key；設定隔離環境
unset ARK_API_KEY MINIMAX_API_KEY OPENAI_API_KEY DASHSCOPE_API_KEY 2>/dev/null || true
unset DATABASE_URL REGISTRATION_ENABLED COOKIE_SECURE 2>/dev/null || true

export APP_ENV=test
export REACH_DATA_DIR="$DATA_DIR"
export REACH_PORT=35404          # 非正式 35350
export PYTHONDONTWRITEBYTECODE=1

if [[ $WITH_DB -eq 1 ]]; then
  export TEST_DATABASE_URL="$ISOLATED_DB"
  echo "▶ 隔離 DB 模式：reach_iam_test @ 127.0.0.1:55440"
else
  echo "▶ 無 DB 模式"
fi

echo "▶ worktree   : $(pwd)"
echo "▶ APP_ENV    : $APP_ENV"
echo "▶ DATA_DIR   : $REACH_DATA_DIR"
echo "▶ PORT       : $REACH_PORT"
echo "▶ .env       : 不存在 ✅"
echo "▶ API keys   : 已清空 ✅"
echo "▶ 執行       : $*"
echo

# 共用 .venv（唯讀使用，不修改）
PY="${SKL04_PYTHON:-/Users/sky/REACH-AI-Video-Studio/.venv/bin/python}"
exec "$PY" -m "$@"
