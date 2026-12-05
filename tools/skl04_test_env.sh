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
# bash 3.2（macOS /bin/bash）對「裸 $var 緊跟多位元組字元」解析異常（誤報 unbound
# variable）——r7（F3）已將所有此類位置改為 ${var} 形式；偵測到舊 bash 仍先嘗試
# re-exec 到新版（此時尚未設 trap，安全），找不到新版則以 3.2 繼續（r7 已驗證可完整執行）。
if [[ "${BASH_VERSINFO[0]:-0}" -lt 4 ]]; then
  for _nb in /opt/homebrew/bin/bash /usr/local/bin/bash; do
    if [[ -x "$_nb" ]]; then exec "$_nb" "$0" "$@"; fi
  done
  export LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
fi
export LANG="${LANG:-en_US.UTF-8}" LC_ALL="${LC_ALL:-en_US.UTF-8}"

# r7（F3）：trap 必須在啟動段之前設妥——SIGINT／SIGTERM 在啟動早期到達時
# （沙箱內啟動較慢，測試端 sleep 3 後 killpg 可能早於舊位置）不得被吞。
CHILD_PID=""
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

EXPECTED_WTS=("REACH-AI-Video-Studio-SKL04" "REACH-AI-Video-Studio-SKL04E" "REACH-AI-Video-Studio-SKL04E-R4" "REACH-AI-Video-Studio-SKL04E-R6" "REACH-AI-Video-Studio-SKL04E-R7")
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
NET_ALLOW=()          # N2：登記放行的端點（host:port 或 unix socket 路徑）
EXPECT_COMMIT=""      # N3：期望 Candidate commit（不得把當下 HEAD 自動視為批准）
EXPECT_TREE=""        # N3：期望 Candidate tree

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-db) WITH_DB=1; shift ;;
    --db-mem-mb) DB_MEM_MB="$2"; shift 2 ;;
    --net-allow) NET_ALLOW+=("$2"); shift 2 ;;
    --expect-commit) EXPECT_COMMIT="$2"; shift 2 ;;
    --expect-tree) EXPECT_TREE="$2"; shift 2 ;;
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

# ---- N3（r6）：執行器必須接收明確的 expected Commit／Tree，不得把當下 HEAD
#      自動視為批准 Candidate；任何不一致 → fail-closed 中止 ----
if [[ -z "$EXPECT_COMMIT" || -z "$EXPECT_TREE" ]]; then
  echo "❌ N3 fail-closed：缺少 --expect-commit／--expect-tree（受測 Candidate 必須明確指定）" >&2
  exit 1
fi
[[ "$GIT_SHA" == "$EXPECT_COMMIT" ]] \
  || { echo "❌ N3 fail-closed：HEAD ${GIT_SHA} ≠ expected commit ${EXPECT_COMMIT}" >&2; exit 1; }
[[ "$TREE_SHA" == "$EXPECT_TREE" ]] \
  || { echo "❌ N3 fail-closed：index/tree ${TREE_SHA} ≠ expected tree ${EXPECT_TREE}" >&2; exit 1; }
if ! git diff-index --quiet HEAD --; then
  echo "❌ N3 fail-closed：tracked working tree 與 expected 不一致" >&2
  git diff --name-only HEAD | sed 's/^/    /' >&2
  exit 1
fi
if ! git diff --cached --quiet; then
  echo "❌ N3 fail-closed：存在 staged 變更" >&2
  exit 1
fi
# 遞迴列舉 untracked（--untracked-files=all，避免目錄條目遮蔽其中的載入檔）
BAD_UT="$(git -c core.quotepath=false status --porcelain --untracked-files=all | grep -E '^\?\?' | cut -c4- |
  grep -E '(^|/)(conftest\.py|sitecustomize\.py|pytest\.ini|pyproject\.toml|setup\.cfg|tox\.ini|\.env)$|\.pth$|\.py$' || true)"
if [[ -n "$BAD_UT" ]]; then
  echo "❌ N3 fail-closed：可能影響程式載入的 untracked 檔案：" >&2
  echo "$BAD_UT" | sed 's/^/    /' >&2
  exit 1
fi

RUN_TAG="${SKL04_RUN_ID:-skl04e-$(date +%Y%m%d%H%M%S)-$$}"   # N4/N8：可由電池 runner 以 SKL04_RUN_ID 綁定同一 Run ID
PG_CONTAINER="skl04e-pg-${RUN_TAG}"
PG_USER="skl04e_runner"
PG_PASSWORD="$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 22)"
PG_DB="skl04e_test_${RUN_TAG//-/_}"
PG_PORT=""
CHILD_DB_URL=""
PG_CID=""

# ---- N1（r6）/ F2（r7）：隔離目錄初始化 fail-closed ----
# r7 加強（F2）：1) mktemp 以「驗證過的絕對路徑」呼叫（PATH stub 無法攔截）；
#   2) 所有本輪資源建在「本輪私有暫存根 PRIVROOT」內（該根本身由同一 mktemp
#      原子建立）——DATA_DIR 必須位於 PRIVROOT 之下，既有空目錄不可能被誤認；
#   3) 保留 inode／birth／canonical path 守衛為縱深驗證；建立時間僅輔助資訊，
#      不作為所有權證據；4) 無法證明歸屬 → 拒絕使用及刪除。
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"

MKTEMP_BIN="${SKL04_MKTEMP_BIN:-/usr/bin/mktemp}"
case "$MKTEMP_BIN" in
  /usr/bin/mktemp|/bin/mktemp|/usr/local/bin/mktemp|/opt/homebrew/bin/mktemp) : ;;
  /*) # env override（測試鉤）：必須是絕對路徑且可執行；PATH 解析值一律不採用
      [[ -x "$MKTEMP_BIN" ]] || { echo "❌ F2 fail-closed：SKL04_MKTEMP_BIN 不可執行：${MKTEMP_BIN}" >&2; exit 1; }
      echo "▶ F2 警告   : 使用非預設 mktemp（${MKTEMP_BIN}；僅限測試環境）" >&2 ;;
  "")  echo "❌ F2 fail-closed：找不到 mktemp（/usr/bin/mktemp 不存在）" >&2; exit 1 ;;
  *)   echo "❌ F2 fail-closed：mktemp 必須以絕對路徑指定（不得信任 PATH 解析）：${MKTEMP_BIN}" >&2; exit 1 ;;
esac

_tmpbase="${TMPDIR:-/tmp}"
[[ "$_tmpbase" == */ ]] || _tmpbase="${_tmpbase}/"
PRIVROOT=""
PRIVROOT="$("$MKTEMP_BIN" -d "${_tmpbase}skl04-run-XXXXXXXXXX")" || _PRIV_RC=$?
if [[ "${_PRIV_RC:-0}" -ne 0 || -z "$PRIVROOT" ]]; then
  echo "❌ F2 fail-closed：私有暫存根建立失敗（rc=${_PRIV_RC:-?}）" >&2; exit 1
fi

# 以獨立呼叫取得 rc——命令替換會吞掉 mktemp 的退出狀態
DATA_DIR=""; _DATA_RC=0
DATA_DIR="$("$MKTEMP_BIN" -d "$PRIVROOT/data-XXXXXXXX")" || _DATA_RC=$?
CHILD_ERRLOG=""; _ERR_RC=0
CHILD_ERRLOG="$("$MKTEMP_BIN" "$PRIVROOT/child-XXXXXXXX")" || _ERR_RC=$?

# 本輪新建證據：mktemp 之前該路徑必須不存在。
# 實作：mktemp 成功後立即記錄 inode＋建立時戳；清理前比對同一組值。
_data_ino=""
_data_birth=""
_err_ino=""
_err_birth=""
if [[ $_DATA_RC -ne 0 ]]; then
  echo "❌ N1 fail-closed：DATA_DIR mktemp 失敗（rc=${_DATA_RC}）" >&2; exit 1
fi
if [[ $_ERR_RC -ne 0 ]]; then
  echo "❌ N1 fail-closed：CHILD_ERRLOG mktemp 失敗（rc=${_ERR_RC}）" >&2
  [[ -n "$DATA_DIR" && "$DATA_DIR" == "$PRIVROOT"/* ]] && rm -rf "$DATA_DIR" 2>/dev/null
  exit 1
fi

require_data_dir() {
  local dir="$1" what="$2"
  if [[ -z "$dir" ]]; then
    echo "❌ N1 fail-closed：$what 路徑為空（mktemp 失敗）" >&2; exit 1
  fi
  # F2（r7）：資源必須位於本輪私有暫存根內——任何 PRIVROOT 之外的路徑
  #（含 stub／PATH 污染回傳的既有目錄）一律拒絕。
  if [[ "$dir" != "$PRIVROOT"/* ]]; then
    echo "❌ F2 fail-closed：$what 不在本輪私有暫存根內（拒絕任何既有／外部路徑）: $dir" >&2; exit 1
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
    echo "❌ N1 fail-closed：$what 非本輪使用者擁有（owner=${owner}）: $dir" >&2; exit 1
  fi
  if [[ ! -w "$dir" ]]; then
    echo "❌ N1 fail-closed：$what 不可寫: $dir" >&2; exit 1
  fi
  if [[ "$dir" == "$HOME" || "$dir" == "$HOME"/* ]]; then
    echo "❌ N1 fail-closed：$what 不得位於正式 HOME 下: $dir" >&2; exit 1
  fi
  # r6：必須是本輪 mktemp 新建的空目錄——既有目錄（即使同 UID、可寫）一律拒絕，
  #     否則 cleanup 的 rm -rf 會刪掉他人資源。
  if [[ -n "$(ls -A "$dir" 2>/dev/null)" ]]; then
    echo "❌ N1 fail-closed：$what 非本輪新建（目錄非空，既有資源拒絕使用）: $dir" >&2; exit 1
  fi
  local age
  age="$(( $(date +%s) - $(stat -f '%B' "$dir" 2>/dev/null || stat -c '%W' "$dir" 2>/dev/null || echo 0) ))"
  if [[ "$age" -gt 300 ]]; then
    echo "❌ N1 fail-closed：$what 建立時間早於本輪（age=${age}s > 300s，既有目錄）: $dir" >&2; exit 1
  fi
}
require_data_dir "$DATA_DIR" "DATA_DIR"
# 記錄本輪資源身分（inode ＋ 建立時戳），cleanup 前必須完全相符
_data_ino="$(stat -f '%i' "$DATA_DIR" 2>/dev/null || echo "?")"
_data_birth="$(stat -f '%B' "$DATA_DIR" 2>/dev/null || echo "?")"

# CHILD_ERRLOG 是檔案（mktemp 無 -d）：存在、非空路徑、本輪使用者、可寫
if [[ -z "$CHILD_ERRLOG" || ! -e "$CHILD_ERRLOG" ]]; then
  echo "❌ N1 fail-closed：CHILD_ERRLOG 未建立（mktemp 失敗）: ${CHILD_ERRLOG:-<空>}" >&2; exit 1
fi
case "$CHILD_ERRLOG" in "$PRIVROOT"/child-*) : ;; *) echo "❌ N1 fail-closed：CHILD_ERRLOG 非本輪私有根內專屬命名: $CHILD_ERRLOG" >&2; exit 1 ;; esac
_errlog_owner="$(stat -f '%u' "$CHILD_ERRLOG" 2>/dev/null || echo "?")"
[[ "$_errlog_owner" == "$(id -u)" && -w "$CHILD_ERRLOG" ]] \
  || { echo "❌ N1 fail-closed：CHILD_ERRLOG 權限驗證失敗: $CHILD_ERRLOG" >&2; exit 1; }
_err_ino="$(stat -f '%i' "$CHILD_ERRLOG" 2>/dev/null || echo "?")"
_err_birth="$(stat -f '%B' "$CHILD_ERRLOG" 2>/dev/null || echo "?")"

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
  # N3（r6）：測後 Freeze——驗證 Candidate 在整輪測試期間未被竄改
  if [[ -n "${EXPECT_COMMIT:-}" && -n "${EXPECT_TREE:-}" ]]; then
    _post_sha="$(git rev-parse HEAD 2>/dev/null || echo unknown)"
    # r7（F3）：並行執行器實例（N8 雙 Run）可能同時觸發 git 操作——write-tree
    # 偶發失敗（unknown）造成 freeze 誤報——有限重試後仍失敗才判定
    _post_tree=""
    for _tw in 1 2 3 4 5; do
      if _post_tree="$(git write-tree 2>/dev/null)" && [[ -n "$_post_tree" ]]; then break; fi
      _post_tree=""
      sleep 0.3
    done
    [[ -n "$_post_tree" ]] || _post_tree="unknown"
    _post_dirty=0
    git diff-index --quiet HEAD -- 2>/dev/null || _post_dirty=1
    git diff --cached --quiet 2>/dev/null || _post_dirty=1
    _post_badut="$(git -c core.quotepath=false status --porcelain --untracked-files=all 2>/dev/null | grep -E '^\?\?' | cut -c4- |
      grep -E '(^|/)(conftest\.py|sitecustomize\.py|pytest\.ini|pyproject\.toml|setup\.cfg|tox\.ini|\.env)$|\.pth$|\.py$' || true)"
    if [[ "$_post_sha" != "$EXPECT_COMMIT" || "$_post_tree" != "$EXPECT_TREE" || $_post_dirty -ne 0 || -n "$_post_badut" ]]; then
      echo "❌ N3 測後 Freeze FAIL：Candidate 在測試期間被竄改（sha=$_post_sha tree=$_post_tree dirty=${_post_dirty}）" >&2
      [[ -n "$_post_badut" ]] && echo "$_post_badut" | sed 's/^/    untracked: /' >&2
      rc=90
    else
      echo "▶ 測後 freeze : PASS（commit/tree 與測前一致，無載入面 untracked）"
    fi
  fi
  if [[ -n "${PG_CID:-}" ]]; then
    # N8：以精確 Container ID 清理，不掃描名稱前綴；找不到 → 明確報錯
    # Docker Desktop 偶發瞬斷（rm 失敗但容器仍在）——有限重試 3 次
    _rm_ok=0
    for _try in 1 2 3; do
      if docker rm -f "$PG_CID" >/dev/null 2>&1; then _rm_ok=1; break; fi
      sleep 2
    done
    if [[ $_rm_ok -ne 1 ]]; then
      echo "❌ cleanup 失敗：無法移除本輪容器 ${PG_CID}（${PG_CONTAINER}；請手動確認）" >&2
      # F3（r7）：cleanup 失敗不得被吞——保留 freeze rc（90），否則至少回報非零
      [[ "$rc" -eq 0 ]] && rc=1
    fi
  fi
  # N1（r6）：清理前再次驗證資源身分——inode／建立時戳必須與本輪記錄完全相符；
  # 無法證明所有權 → 拒絕刪除並給診斷（絕不 rm -rf 他人資源）
  _still_ours_dir=1
  if [[ -n "${DATA_DIR:-}" && -e "$DATA_DIR" ]]; then
    _now_ino="$(stat -f '%i' "$DATA_DIR" 2>/dev/null || echo "?")"
    _now_birth="$(stat -f '%B' "$DATA_DIR" 2>/dev/null || echo "?")"
    if [[ "$_now_ino" != "$_data_ino" || "$_now_birth" != "$_data_birth" ]]; then
      echo "❌ cleanup 拒絕：DATA_DIR 身分與本輪記錄不符（inode ${_data_ino}→${_now_ino} / birth ${_data_birth}→${_now_birth}）：${DATA_DIR}" >&2
      _still_ours_dir=0
    fi
  fi
  _still_ours_err=1
  if [[ -n "${CHILD_ERRLOG:-}" && -e "$CHILD_ERRLOG" ]]; then
    _eino="$(stat -f '%i' "$CHILD_ERRLOG" 2>/dev/null || echo "?")"
    _ebirth="$(stat -f '%B' "$CHILD_ERRLOG" 2>/dev/null || echo "?")"
    if [[ "$_eino" != "$_err_ino" || "$_ebirth" != "$_err_birth" ]]; then
      echo "❌ cleanup 拒絕：CHILD_ERRLOG 身分與本輪記錄不符：$CHILD_ERRLOG" >&2
      _still_ours_err=0
    fi
  fi
  if [[ $_still_ours_dir -eq 1 && $_still_ours_err -eq 1 ]]; then
    # F2（r7）：DATA_DIR 與 CHILD_ERRLOG 皆位於本輪 PRIVROOT 內且身分相符——
    # 以 PRIVROOT 為單位一次清理（涵蓋隔離 HOME／探針暫存等）；任一失敗 → 錯誤碼不吞
    if ! rm -rf "${PRIVROOT:-/nonexistent}" 2>/dev/null; then
      echo "❌ cleanup 失敗：無法移除私有暫存根 $PRIVROOT" >&2
      [[ "$rc" -eq 0 ]] && rc=1
    fi
  else
    echo "⚠️ cleanup 保留：無法證明所有權的資源未刪除（請人工確認）: PRIVROOT=${PRIVROOT:-?}" >&2
    [[ "$rc" -eq 0 ]] && rc=1
  fi
  echo "▶ cleanup    : 完成（rc=${rc}）"
  exit "$rc"
}
CHILD_PID=""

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
  # 並行雙 Run 時，隨機 port 可能在取用與 docker run 之間被對方搶走——
  # 有限重試 3 次（每次重新取 port）；仍失敗即 fail-closed。
  PG_CID=""
  for _try in 1 2 3; do
    PG_PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"
    PG_CID="$(docker run -d --rm --name "$PG_CONTAINER" \
      --label "skl04e.owned=true" \
      --label "skl04e.host=$(uname -n)" \
      --label "skl04e.run_id=${RUN_TAG}" \
      -e POSTGRES_USER="$PG_USER" -e POSTGRES_PASSWORD="$PG_PASSWORD" -e POSTGRES_DB="$PG_DB" \
      -e POSTGRES_INITDB_ARGS="--auth=md5" \
      -p "127.0.0.1:${PG_PORT}:5432" -m "${DB_MEM_MB}m" "$PG_IMAGE" 2>/dev/null)" && break
    PG_CID=""
    sleep 2
  done
  [[ -n "$PG_CID" ]] \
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
  # Docker Desktop 剛就緒的容器偶爾 exec 短暫失敗（並行建立時更明顯）——
  # 有限重試 3 次（間隔 2s），重試後仍失敗即 fail-closed 中止。
  _psql() { docker exec -e PGPASSWORD="$PG_PASSWORD" "$PG_CONTAINER" psql -U "$PG_USER" -d "$PG_DB" "$@"; }
  idrow=""
  for _try in 1 2 3; do
    idrow="$(_psql -Atc \
      "SELECT current_database()||'|'||current_user||'|'||current_setting('port')" 2>/dev/null || true)"
    [[ -n "$idrow" ]] && break
    sleep 2
  done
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

# ---- N2（r6）：套件級網路隔離（預設拒絕）----
# macOS Seatbelt（sandbox-exec，OS 層級）：子程序與其子孫全部覆蓋
# （connect／connect_ex／DNS／native SDK／subprocess），不依賴 in-process patch。
# 放行清單：--net-allow 登記項；with-db 模式自動登記 localhost:$PG_PORT 與 docker socket。
SBEXEC="$(command -v sandbox-exec || echo /usr/bin/sandbox-exec)"
if [[ ! -x "$SBEXEC" ]]; then
  echo "❌ N2 fail-closed：找不到 sandbox-exec（無法建立網路隔離 → 拒絕執行測試流程）" >&2
  exit 1
fi
if [[ $WITH_DB -eq 1 && -n "$PG_PORT" ]]; then
  NET_ALLOW+=("localhost:${PG_PORT}")
fi
DOCKER_SOCK="${DOCKER_HOST:-}"
if [[ "$DOCKER_SOCK" == unix://* ]]; then
  DOCKER_SOCK="${DOCKER_SOCK#unix://}"
elif [[ -S "$HOME/.docker/run/docker.sock" ]]; then
  DOCKER_SOCK="$HOME/.docker/run/docker.sock"
else
  DOCKER_SOCK="/var/run/docker.sock"
fi
[[ -S "$DOCKER_SOCK" ]] && NET_ALLOW+=("$DOCKER_SOCK")

SB_PROFILE="(version 1)(allow default)(deny network*)(allow network-bind)(allow network-inbound)(allow network-outbound (remote tcp \"localhost:*\"))"
# 說明：network-bind／network-inbound 無位址 filter（macOS 語法限制）；本機監聽
# （loopback fixture）需要這兩項。outbound 僅放行 loopback（本輪隔離 DB／測試
# fixture；正式 DB 防護靠憑證剝離，N8 身分驗證另測）；LAN／外部／DNS 仍被
# deny network* 擋下（洩漏探針驗證）。
for _ep in "${NET_ALLOW[@]}"; do
  if [[ "$_ep" == */* && "$_ep" != *:* ]]; then
    # unix socket 路徑（如 docker.sock）
    SB_PROFILE+="(allow network-outbound (literal \"${_ep}\"))"
  else
    SB_PROFILE+="(allow network-outbound (remote tcp \"${_ep}\"))"
  fi
done

# N2/F1（r7）洩漏探針（fail-closed）：對 TEST-NET-3 位址（203.0.113.7:9，文件保留
# 位址——即使隔離失效也不會碰到任何正式服務）的 TCP connect **只有 EPERM（errno 1）
# 才能證明 OS 層隔離生效**。r6 舊判準「rc != 0 即 blocked」無法區分
# ETIMEDOUT／ECONNREFUSED／其他錯誤——r7 修復：
#   rc=0 → EPERM，隔離證明（PASS）
#   rc=3 → 連線成功（LEAK）
#   rc=4 → ETIMEDOUT（探針逾時——逾時必須 FAIL）
#   rc=5 → ECONNREFUSED（無法證明隔離）
#   rc=6 → 其他錯誤（無法證明隔離）
# 探針具明確逾時上限（settimeout(8)）；DNS 解析結果僅作分類輸出，不作為 PASS 證據。
_probe_host="${SKL04_PROBE_HOST:-203.0.113.7}"   # r7 測試鉤：預設 TEST-NET-3；覆寫值仍須 TEST-NET／本機
_leak_probe="import socket, errno, sys
def out(tag): print(tag, flush=True)
try:
    socket.getaddrinfo('example.com', 443); out('DNS:RESOLVED(leak-evidence)')
except OSError: out('DNS:FAIL(blocked-or-offline)')
s = socket.socket(); s.settimeout(8)
try:
    s.connect(('${_probe_host}', 9)); out('TCP:CONNECTED_LEAK'); sys.exit(3)
except socket.timeout: out('TCP:ETIMEDOUT(timeout)'); sys.exit(4)
except ConnectionRefusedError: out('TCP:ECONNREFUSED'); sys.exit(5)
except OSError as e:
    if e.errno == errno.EPERM: out('TCP:EPERM_BLOCKED'); sys.exit(0)
    if e.errno == errno.ETIMEDOUT: out('TCP:ETIMEDOUT'); sys.exit(4)
    if e.errno == errno.ECONNREFUSED: out('TCP:ECONNREFUSED'); sys.exit(5)
    out(f'TCP:OTHER errno={e.errno}'); sys.exit(6)
"
_probe_err="$DATA_DIR/netprobe.err"

# 巢狀執行器：外層已套用 seatbelt（macOS 不允許巢狀 sandbox-exec）→
# 沿用外層規則，但**必須以探針實證 OS-level 隔離已繼承**（只有 EPERM 算證明）；
# SKL04_NET_SANDBOX 僅為流程識別，不是授權憑據——無法證明 → 禁止執行後續測試。
if [[ "${SKL04_NET_SANDBOX:-0}" == "1" ]]; then
  child_env+=("SKL04_NET_SANDBOX=1")
  if env -i "${child_env[@]}" "$PY" -c "$_leak_probe" 2>"$_probe_err"; then
    echo "▶ 網路沙箱   : 沿用外層 seatbelt（洩漏探針 EPERM 實證 PASS）"
    rm -f "$_probe_err"
  else
    _lrc=$?
    echo "❌ N2 fail-closed：外層沙箱無法實證（探針 rc=${_lrc}；僅 EPERM 可證明隔離）" >&2
    sed 's/^/    probe: /' "$_probe_err" >&2 2>/dev/null || true
    exit 1
  fi
  if [[ "$1" == -* ]]; then
    env -i "${child_env[@]}" "$PY" "$@" &
  else
    env -i "${child_env[@]}" "$PY" -m "$@" &
  fi
else
  child_env+=("SKL04_NET_SANDBOX=1")
  if env -i "${child_env[@]}" "$SBEXEC" -p "$SB_PROFILE" "$PY" -c "$_leak_probe" 2>"$_probe_err"; then
    echo "▶ 網路沙箱   : 啟用（deny network*；放行 ${#NET_ALLOW[@]} 項登記端點；洩漏探針 EPERM 實證 PASS）"
    rm -f "$_probe_err"
  else
    _lrc=$?
    echo "❌ N2 fail-closed：隔離無法實證（探針 rc=${_lrc}；3=LEAK 4=ETIMEDOUT 5=ECONNREFUSED 6=OTHER）——sandbox 未生效" >&2
    sed 's/^/    probe: /' "$_probe_err" >&2 2>/dev/null || true
    exit 1
  fi
  # 慣例：第一個參數為模組名 → python -m <module> …；以 - 開頭（如 -c）→ python <args>
  if [[ "$1" == -* ]]; then
    env -i "${child_env[@]}" "$SBEXEC" -p "$SB_PROFILE" "$PY" "$@" &
  else
    env -i "${child_env[@]}" "$SBEXEC" -p "$SB_PROFILE" "$PY" -m "$@" &
  fi
fi
CHILD_PID=$!
wait "$CHILD_PID"
RC=$?
CHILD_PID=""
echo "▶ 測試結束   : $(date +%Y-%m-%dT%H:%M:%S%z)（exit code ${RC}）"
exit "$RC"
