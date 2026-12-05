#!/usr/bin/env bash
# SKL-04E r3 隔離測試執行器（R2-ENV-01／02／03 修復）
#
# 用法：
#   bash tools/skl04_test_env.sh -- pytest tests/ -q            # 無 DB 模式
#   bash tools/skl04_test_env.sh --with-db -- pytest tests/ -q  # 每次建立一次性 PG 容器
#
# R2-ENV-01 測試 DB fail-closed：
#   無 DB 模式：以「環境白名單」構造子程序（env -i），所有 DB 連線變數
#   （DATABASE_URL／TEST_DATABASE_URL／PG*）不得從外部繼承進子程序。
#   有 DB 模式：每次執行以 docker 建立一次性 postgres:17-alpine 容器
#   （唯一容器名／隨機 host port／隨機密碼／唯一 DB 名）；連線後驗證 DB 身分
#   （current_database、current_user、server port、正式 DB 不可見），任一不符即中止。
#   不存在正式 DB fallback；正式 DB 憑證不進入子程序；migration/TRUNCATE 前先驗身分。
#
# R2-ENV-02 憑證隔離：
#   子程序環境由白名單構造（env -i）；任何 *_API_KEY／*_TOKEN／*_SECRET 及
#   config.py key_env 清單上的憑證預設剔除。啟動時以探針驗證子程序讀不到
#   繼承憑證；憑證內容不寫入日誌。付費生成一律由測試 Mock 或未宣告憑證擋下。
#
# R2-ENV-03 cleanup 與 exit code：
#   不使用 exec——受測指令為子程序；EXIT／INT／TERM trap 執行 cleanup；
#   保留原始退出碼；cleanup 失敗記錄到 stderr 但不改變退出碼；
#   只清理本輪建立的資源（mktemp data dir、本輪容器、本輪日誌不刪）。
#   不清理其他 Agent 的 worktree；不使用 git clean。
#   SIGKILL 無法攔截——異常殘留容器可用 tools/skl04e_gc_orphans.sh 事後清理
#   （只刪 skl04e-pg- 前綴且屬本人的容器）。
set -uo pipefail
# bash 3.2（macOS /bin/bash）在 C locale 下對 multibyte 字串解析異常（誤報 unbound
# variable）——偵測到舊 bash 就 re-exec 到新版（此時尚未設 trap，安全）。
if [[ "${BASH_VERSINFO[0]:-0}" -lt 4 ]]; then
  for _nb in /opt/homebrew/bin/bash /usr/local/bin/bash; do
    if [[ -x "$_nb" ]]; then exec "$_nb" "$0" "$@"; fi
  done
  export LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
fi
export LANG="${LANG:-en_US.UTF-8}" LC_ALL="${LC_ALL:-en_US.UTF-8}"

EXPECTED_WTS=("REACH-AI-Video-Studio-SKL04" "REACH-AI-Video-Studio-SKL04E" "REACH-AI-Video-Studio-SKL04E-R4")
PG_IMAGE="postgres:17-alpine"

# ---- R2-ENV-02 憑證清單（reach_video/config.py key_env＋外部供應商常見名稱；
#      子程序環境必須不含以下任何一項）----
CRED_VARS=(
  ALIYUN_API_KEY ARK_API_KEY MINIMAX_API_KEY OPENAI_API_KEY ANTHROPIC_API_KEY
  GOOGLE_API_KEY GEMINI_API_KEY DASHSCOPE_API_KEY DEEPSEEK_API_KEY MOONSHOT_API_KEY
  LIBTV_ACCESS_TOKEN COMFYUI_API_KEY COMFYUI_LOCAL_API_KEY
  REACH_WAN_KEY REACH_LTX_KEY REACH_BM_KEY
  VOLC_API_KEY VOLC_PLAN_API_KEY
  GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET
  API_KEY ACCESS_TOKEN API_TOKEN CLIENT_SECRET
)

# ---- 子程序環境白名單（R2-ENV-02：白名單制，非黑名單）----
ENV_ALLOW_PREFIXES=(PYTHON LC LANG SSL_ DYLD_ TMPDIR XDG_)
ENV_ALLOW_VARS=(PATH HOME USER LOGNAME SHELL TERM APP_ENV
                REACH_DATA_DIR REACH_PORT REACH_HOST REACH_MOCK_CHAT REACH_SKILL_CONTENT
                REACH_WORKFLOWS_DIR REACH_DB_CONNECT_TIMEOUT PYTHONDONTWRITEBYTECODE)

WITH_DB=0
DB_MEM_MB=512

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-db) WITH_DB=1; shift ;;
    --db-mem-mb) DB_MEM_MB="$2"; shift 2 ;;
    --) shift; break ;;
    *) echo "未知參數：$1" >&2; exit 2 ;;
  esac
done
if [[ $# -eq 0 ]]; then
  echo "用法：bash tools/skl04_test_env.sh [--with-db] -- <python -m 參數...>" >&2
  exit 2
fi

START_TS="$(date +%Y-%m-%dT%H:%M:%S%z)"
EXEC_SHA="$(shasum -a 256 "$0" | cut -d' ' -f1)"

# ---- 前置檢查（fail-closed）----
WT="$(basename "$(pwd)")"
WT_OK=0
for e in "${EXPECTED_WTS[@]}"; do [[ "$WT" == "$e" ]] && WT_OK=1 && break; done
if [[ "$WT_OK" -ne 1 ]]; then
  echo "❌ 必須在 ${EXPECTED_WTS[*]} 其中之一執行（目前：${WT}）" >&2
  exit 1
fi
if [[ -e .env ]]; then
  echo "❌ 偵測到 .env——禁止使用正式環境設定。請先移除。" >&2
  exit 1
fi
if [[ "${APP_ENV:-}" == "production" ]]; then
  echo "❌ 外部環境 APP_ENV=production；請 unset 後再執行。" >&2
  exit 1
fi

GIT_SHA="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
TREE_SHA="$(git write-tree 2>/dev/null || git rev-parse 'HEAD^{tree}' 2>/dev/null || echo unknown)"
if git diff-index --quiet HEAD -- 2>/dev/null; then DIRTY=clean; else DIRTY=dirty; fi

RUN_TAG="${SKL04_RUN_ID:-skl04e-$(date +%Y%m%d%H%M%S)-$$}"   # N4/N8：可由電池 runner 以 SKL04_RUN_ID 綁定同一 Run ID
PG_CONTAINER="skl04e-pg-${RUN_TAG}"
PG_USER="skl04e_runner"
PG_PASSWORD="$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 22)"
PG_DB="skl04e_test_${RUN_TAG//-/_}"
PG_PORT=""
CHILD_DB_URL=""
PG_CID=""

DATA_DIR="$(mktemp -d -t skl04-data-XXXXXXXX)"
CHILD_ERRLOG="$(mktemp -t skl04-child-XXXXXXXX)"

# ---- N1：隔離目錄初始化 fail-closed ----
# mktemp 失敗/空路徑/目錄不存在/非本輪專屬/權限不足 → 立即中止；
# 不得回退 ROOT/data 或任何非隔離資料目錄。
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
require_data_dir() {
  local dir="$1" what="$2"
  if [[ -z "$dir" ]]; then
    echo "❌ N1 fail-closed：$what 路徑為空（mktemp 失敗）" >&2; exit 1
  fi
  if [[ ! -d "$dir" ]]; then
    echo "❌ N1 fail-closed：$what 不存在: $dir" >&2; exit 1
  fi
  if [[ "$dir" != "$REPO_ROOT"/data* && "$dir" == "$REPO_ROOT"* ]]; then
    echo "❌ N1 fail-closed：$what 落在 repo 內（不得回退 repo 資料目錄）: $dir" >&2; exit 1
  fi
  local owner
  owner="$(stat -f '%u' "$dir" 2>/dev/null || stat -c '%u' "$dir" 2>/dev/null || echo "?")"
  if [[ "$owner" != "$(id -u)" ]]; then
    echo "❌ N1 fail-closed：$what 非本輪使用者擁有（owner=$owner）: $dir" >&2; exit 1
  fi
  if [[ ! -w "$dir" ]]; then
    echo "❌ N1 fail-closed：$what 不可寫: $dir" >&2; exit 1
  fi
  if [[ "$dir" == "$HOME" || "$dir" == "$HOME"/* ]]; then
    echo "❌ N1 fail-closed：$what 不得位於正式 HOME 下: $dir" >&2; exit 1
  fi
}
require_data_dir "$DATA_DIR" "DATA_DIR"
# CHILD_ERRLOG 是檔案（mktemp 無 -d）：存在、非空路徑、本輪使用者、可寫
if [[ -z "$CHILD_ERRLOG" || ! -e "$CHILD_ERRLOG" ]]; then
  echo "❌ N1 fail-closed：CHILD_ERRLOG 未建立（mktemp 失敗）: ${CHILD_ERRLOG:-<空>}" >&2; exit 1
fi
case "$CHILD_ERRLOG" in */skl04-child-*) : ;; *) echo "❌ N1 fail-closed：CHILD_ERRLOG 非本輪專屬命名: $CHILD_ERRLOG" >&2; exit 1 ;; esac
_errlog_owner="$(stat -f '%u' "$CHILD_ERRLOG" 2>/dev/null || echo "?")"
[[ "$_errlog_owner" == "$(id -u)" && -w "$CHILD_ERRLOG" ]] \
  || { echo "❌ N1 fail-closed：CHILD_ERRLOG 權限驗證失敗: $CHILD_ERRLOG" >&2; exit 1; }

# ---- N2：本輪專屬隔離 HOME（.netrc／SDK 設定／XDG 全部不繼承正式使用者）----
RUN_HOME="$DATA_DIR/home"
mkdir -p "$RUN_HOME/.config" "$RUN_HOME/.local/share" "$RUN_HOME/.cache" \
  || { echo "❌ N2 fail-closed：無法建立隔離 HOME $RUN_HOME" >&2; exit 1; }

child_env=()   # env -i 之後的顯式賦值（陣列）
env_kv() { child_env+=("$1=$2"); }

build_child_env() {
  # 白名單構造：明確變數優先取外部值（僅非敏感者），其餘前綴比對
  local v
  for v in "${ENV_ALLOW_VARS[@]}"; do
    if [[ -n "${!v:-}" ]]; then env_kv "$v" "${!v}"; fi
  done
  local declared
  # LC_*/LANG 等前綴：遍歷外部環境，值屬白名單前綴才帶入
  while IFS='=' read -r declared _; do
    for pre in "${ENV_ALLOW_PREFIXES[@]}"; do
      [[ "$declared" == "$pre"* ]] && env_kv "$declared" "${!declared:-}"
    done
  done < <(printenv | cut -d= -f1 | sort -u)
  env_kv "APP_ENV" "test"
  env_kv "REACH_DATA_DIR" "$DATA_DIR"
  env_kv "REACH_PORT" "${REACH_PORT:-35404}"
  env_kv "PYTHONDONTWRITEBYTECODE" "1"
  # N2：HOME 與 XDG_* 一律指向本輪專屬隔離目錄——
  # 不得繼承正式 .netrc／Provider 憑證／SDK 預設認證／正式服務設定
  env_kv "HOME" "$RUN_HOME"
  env_kv "XDG_CONFIG_HOME" "$RUN_HOME/.config"
  env_kv "XDG_DATA_HOME" "$RUN_HOME/.local/share"
  env_kv "XDG_CACHE_HOME" "$RUN_HOME/.cache"
  if [[ $WITH_DB -eq 1 ]]; then
    env_kv "TEST_DATABASE_URL" "$CHILD_DB_URL"
    env_kv "DATABASE_URL" "$CHILD_DB_URL"
  fi
}

# ---- R2-ENV-02 探針：驗證子程序環境讀不到任何憑證（fail-closed）----
verify_no_credentials() {
  local probe
  probe="$(env -i "${child_env[@]}" /bin/sh -c 'env' 2>/dev/null || true)"
  local bad=()
  local v
  for v in "${CRED_VARS[@]}"; do
    if grep -qE "^${v}=" <<<"$probe"; then bad+=("$v"); fi
  done
  if [[ ${#bad[@]} -gt 0 ]]; then
    echo "❌ 憑證隔離驗證失敗：子程序環境仍含 ${bad[*]}（值不印出）" >&2
    return 1
  fi
  # N2：HOME 必須指向本輪隔離目錄；NETRC 不得繼承；XDG_* 不得指向正式路徑
  if ! grep -qE "^HOME=${RUN_HOME}(/.*)?$" <<<"$probe"; then
    echo "❌ N2 隔離驗證失敗：子程序 HOME 未指向本輪隔離目錄（值不印出）" >&2
    return 1
  fi
  if grep -qE "^NETRC=" <<<"$probe"; then
    echo "❌ N2 隔離驗證失敗：NETRC 繼承進子程序" >&2
    return 1
  fi
  for xdg in XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME; do
    if grep -qE "^${xdg}=" <<<"$probe" && ! grep -qE "^${xdg}=${RUN_HOME%/}" <<<"$probe"; then
      echo "❌ N2 隔離驗證失敗：${xdg} 未指向本輪隔離目錄" >&2
      return 1
    fi
  done
  echo "▶ N2 HOME/XDG : 探針通過（隔離 HOME＋XDG 三目錄；NETRC 未繼承）"
  # 有 DB 模式：子程序的 DB URL 必須指向本輪隔離實例，不得殘留正式 DB 位址
  if [[ $WITH_DB -eq 1 ]]; then
    if grep -qE "^(DATABASE_URL|TEST_DATABASE_URL)=(.*)(55440|reach_iam)" <<<"$probe"; then
      echo "❌ DB 隔離驗證失敗：子程序 DB URL 指向正式實例（fail-closed）" >&2
      return 1
    fi
  fi
  echo "▶ 憑證隔離   : 探針通過（${#CRED_VARS[@]} 個憑證名皆未進入子程序）"
}

cleanup() {
  local rc=$?
  trap - EXIT INT TERM
  if [[ -n "$CHILD_PID" ]] && kill -0 "$CHILD_PID" 2>/dev/null; then
    kill "$CHILD_PID" 2>/dev/null
    wait "$CHILD_PID" 2>/dev/null
  fi
  if [[ -n "$PG_CID" ]]; then
    # N8：以精確 Container ID 清理，不掃描名稱前綴；找不到 → 明確報錯
    if ! docker rm -f "$PG_CID" >/dev/null 2>&1; then
      echo "❌ cleanup 失敗：無法移除本輪容器 ${PG_CID}（${PG_CONTAINER}；請手動確認）" >&2
    fi
  fi
  if ! rm -rf "$DATA_DIR" "$CHILD_ERRLOG" 2>/dev/null; then
    echo "❌ cleanup 失敗：無法移除 $DATA_DIR / $CHILD_ERRLOG" >&2
  fi
  echo "▶ cleanup    : 完成（rc=${rc}）"
  exit "$rc"
}
CHILD_PID=""
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "=========== SKL-04E r4 隔離執行器 ==========="
echo "▶ 執行開始   : $START_TS"
echo "▶ run_id     : ${RUN_TAG}"
echo "▶ worktree   : $(pwd)"
echo "▶ candidate  : git ${GIT_SHA}（tree ${TREE_SHA}，${DIRTY}）"
echo "▶ 執行器     : ${0}（sha256 ${EXEC_SHA}）"
echo "▶ 指令       : $*"
echo "▶ DATA_DIR   : $DATA_DIR"

# ---- R2-ENV-01 有 DB 模式：一次性容器＋身分驗證 ----
if [[ $WITH_DB -eq 1 ]]; then
  command -v docker >/dev/null 2>&1 || { echo "❌ --with-db 需要 docker（無法建立隔離 DB）" >&2; exit 1; }
  docker image inspect "$PG_IMAGE" >/dev/null 2>&1 || docker pull "$PG_IMAGE" >/dev/null
  PG_PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
  PG_CID="$(docker run -d --rm --name "$PG_CONTAINER" \
    --label "skl04e.owned=true" \
    --label "skl04e.host=$(uname -n)" \
    --label "skl04e.run_id=${RUN_TAG}" \
    -e POSTGRES_USER="$PG_USER" -e POSTGRES_PASSWORD="$PG_PASSWORD" -e POSTGRES_DB="$PG_DB" \
    -e POSTGRES_INITDB_ARGS="--auth=md5" \
    -p "127.0.0.1:${PG_PORT}:5432" -m "${DB_MEM_MB}m" "$PG_IMAGE")" \
    || { echo "❌ 隔離 DB 容器建立失敗（fail-closed，不 fallback 到任何現存 DB）" >&2; exit 1; }
  # N8：以精確 Container ID 清理（名稱前綴僅供人讀）
  CHILD_DB_URL="postgresql://${PG_USER}:${PG_PASSWORD}@127.0.0.1:${PG_PORT}/${PG_DB}"

  # 等 ready（最多 60 秒）
  ok=0
  for _ in $(seq 1 60); do
    if docker exec "$PG_CONTAINER" pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then ok=1; break; fi
    sleep 1
  done
  if [[ $ok -ne 1 ]]; then
    echo "❌ 隔離 DB 60 秒內未就緒（fail-closed）" >&2
    exit 1
  fi

  # ---- 身分驗證（任何 migration／TRUNCATE／DROP 之前；fail-closed）----
  _psql() { docker exec -e PGPASSWORD="$PG_PASSWORD" "$PG_CONTAINER" psql -U "$PG_USER" -d "$PG_DB" "$@"; }
  idrow="$(_psql -Atc \
    "SELECT current_database()||'|'||current_user||'|'||current_setting('port')" 2>/dev/null || true)"
  [[ "$idrow" == "${PG_DB}|${PG_USER}|5432" ]] \
    || { echo "❌ DB 身分驗證失敗：got '$idrow'（fail-closed）" >&2; exit 1; }
  formal_cnt="$(_psql -Atc \
    "SELECT count(*) FROM pg_database WHERE datname IN ('reach_iam','reach_iam_test','postgres_backup')" 2>/dev/null || echo err)"
  [[ "$formal_cnt" == "0" ]] \
    || { echo "❌ 隔離實例可見正式 DB（count=${formal_cnt}，fail-closed）" >&2; exit 1; }
  # 子程序的 DB URL 不得含正式實例位址（正式憑證不進子程序——env 探針另行驗證）
  echo "▶ 隔離 DB    : 容器 ${PG_CONTAINER}（cid ${PG_CID}，labels skl04e.run_id=${RUN_TAG}）（127.0.0.1:$PG_PORT/${PG_DB}，user ${PG_USER}）"
  echo "▶ DB 身分    : 驗證通過（db/user/port 一致；正式 DB 不可見）"
else
  echo "▶ DB 模式    : 無 DB（連線變數不繼承）"
fi

build_child_env
verify_no_credentials || exit 1
echo "▶ 執行       : $*"
echo "============================================="

PY="${SKL04_PYTHON:-/Users/sky/REACH-AI-Video-Studio/.venv/bin/python}"
# 慣例：第一個參數為模組名 → python -m <module> …；以 - 開頭（如 -c）→ python <args>
if [[ "$1" == -* ]]; then
  env -i "${child_env[@]}" "$PY" "$@" &
else
  env -i "${child_env[@]}" "$PY" -m "$@" &
fi
CHILD_PID=$!
wait "$CHILD_PID"
RC=$?
CHILD_PID=""
echo "▶ 測試結束   : $(date +%Y-%m-%dT%H:%M:%S%z)（exit code ${RC}）"
exit "$RC"
