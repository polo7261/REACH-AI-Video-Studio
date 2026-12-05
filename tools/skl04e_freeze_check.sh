#!/usr/bin/env bash
# SKL-04E r6 — N3：Candidate Freeze（可獨立執行與測試）。
# 於受測 worktree 內執行（或以 $1 指定路徑）。任何未批准差異 → exit 1。
#
# r6 修復（r5 指控）：
#   1. 必須接收明確的 expected commit／tree（--expect-commit／--expect-tree），
#      不得把「當下 HEAD」自動視為批准 Candidate（錯誤 Candidate 也 PASS 的漏洞）。
#   2. untracked 以 --untracked-files=all 遞迴列舉——`?? injected_pkg/` 目錄條目
#      不得遮蔽其中的 .py／conftest／sitecustomize（r5 指控的非遞迴漏洞）。
#   3. 支援測後模式（--post）：與測前記錄的 expected 比對，驗證測試期間
#      Candidate 未被竄改。電池在 stage A（測前）與測後各跑一次。
#
#   檢查：HEAD commit／HEAD tree／git index（write-tree）／tracked working tree／
#         可能影響程式載入的 untracked（*.py、*.pth、.env、conftest、sitecustomize、
#         pytest 設定）。單純文件／日誌 untracked → 記錄但不擋。
# 輸出機器可讀行（FREEZE key=value）＋人讀訊息。
set -u
WT=""
EXPECT_COMMIT=""
EXPECT_TREE=""
POST_MODE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --expect-commit) EXPECT_COMMIT="$2"; shift 2 ;;
    --expect-tree) EXPECT_TREE="$2"; shift 2 ;;
    --post) POST_MODE=1; shift ;;
    --) shift; break ;;
    -h|--help) echo "用法：skl04e_freeze_check.sh [worktree] --expect-commit <sha> --expect-tree <tree> [--post]" >&2; exit 0 ;;
    *) if [[ -z "$WT" && "$1" != -* ]]; then WT="$1"; shift; else echo "❌ freeze: 未知參數：$1" >&2; exit 2; fi ;;
  esac
done
WT="${WT:-$(pwd)}"
cd "$WT" || { echo "❌ freeze: 無法進入 $WT" >&2; exit 1; }

if [[ -z "$EXPECT_COMMIT" || -z "$EXPECT_TREE" ]]; then
  echo "❌ freeze: 缺少 --expect-commit／--expect-tree（Candidate 必須明確指定，不得自動取當下 HEAD）" >&2
  exit 1
fi

HEAD_SHA="$(git rev-parse HEAD)" || { echo "❌ freeze: 無 HEAD" >&2; exit 1; }
HEAD_TREE="$(git rev-parse 'HEAD^{tree}')" || { echo "❌ freeze: 無 HEAD tree" >&2; exit 1; }
INDEX_TREE="$(git write-tree 2>/dev/null)" || { echo "❌ freeze: git write-tree 失敗（index 損毀）" >&2; exit 1; }

rc=0
if [[ "$HEAD_SHA" != "$EXPECT_COMMIT" ]]; then
  echo "❌ freeze: HEAD ${HEAD_SHA} ≠ expected commit ${EXPECT_COMMIT}" >&2
  rc=1
fi
if [[ "$HEAD_TREE" != "$EXPECT_TREE" || "$INDEX_TREE" != "$EXPECT_TREE" ]]; then
  echo "❌ freeze: tree 不一致（HEAD tree=${HEAD_TREE} index=${INDEX_TREE} expected=${EXPECT_TREE}）" >&2
  rc=1
fi
if ! git diff-index --quiet HEAD --; then
  echo "❌ freeze: tracked working tree 與 HEAD 不一致：" >&2
  git diff --name-only HEAD | sed 's/^/    /' >&2
  rc=1
fi
if ! git diff --cached --quiet; then
  echo "❌ freeze: 存在 staged 變更：" >&2
  git diff --cached --name-only | sed 's/^/    /' >&2
  rc=1
fi
# r6：--untracked-files=all 遞迴列舉（避免 `?? dir/` 遮蔽其中的載入面檔案）
BAD_UT="$(git -c core.quotepath=false status --porcelain --untracked-files=all | grep -E '^\?\?' | cut -c4- |
  grep -E '(^|/)(conftest\.py|sitecustomize\.py|pytest\.ini|pyproject\.toml|setup\.cfg|tox\.ini|\.env)$|\.pth$|\.py$' || true)"
if [[ -n "$BAD_UT" ]]; then
  echo "❌ freeze: 可能影響程式載入的 untracked 檔案：" >&2
  echo "$BAD_UT" | sed 's/^/    /' >&2
  rc=1
fi
N_UNTRACKED="$(git -c core.quotepath=false status --porcelain --untracked-files=all | grep -cE '^\?\?' || true)"

echo "FREEZE head=$HEAD_SHA"
echo "FREEZE head_tree=$HEAD_TREE"
echo "FREEZE index_tree=$INDEX_TREE"
echo "FREEZE untracked_nonloading=$N_UNTRACKED"
echo "FREEZE mode=$( [[ $POST_MODE -eq 1 ]] && echo post || echo pre )"
if [[ $rc -eq 0 ]]; then
  echo "✅ freeze: Candidate 一致性驗證通過（$( [[ $POST_MODE -eq 1 ]] && echo 測後 || echo 測前 )）"
else
  echo "❌ freeze: 受測內容與 Candidate 不一致——正式驗收中止"
fi
exit "$rc"
