#!/usr/bin/env bash
# SKL-04E r4 — N3：Candidate Freeze（可獨立執行與測試）。
# 於受測 worktree 內執行（或以 $1 指定路徑）。任何未批准差異 → exit 1。
#   檢查：HEAD commit／HEAD tree／git index（write-tree）／tracked working tree／
#         可能影響程式載入的 untracked（*.py、*.pth、.env、conftest、sitecustomize、
#         pytest 設定）。單純文件／日誌 untracked → 記錄但不擋。
# 輸出機器可讀行（FREEZE key=value）＋人讀訊息。
set -u
WT="${1:-$(pwd)}"
cd "$WT" || { echo "❌ freeze: 無法進入 $WT" >&2; exit 1; }

HEAD_SHA="$(git rev-parse HEAD)" || { echo "❌ freeze: 無 HEAD" >&2; exit 1; }
HEAD_TREE="$(git rev-parse 'HEAD^{tree}')" || { echo "❌ freeze: 無 HEAD tree" >&2; exit 1; }
INDEX_TREE="$(git write-tree 2>/dev/null)" || { echo "❌ freeze: git write-tree 失敗（index 損毀）" >&2; exit 1; }

rc=0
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
BAD_UT="$(git status --porcelain | grep -E '^\?\?' | cut -c4- |
  grep -E '(^|/)(conftest\.py|sitecustomize\.py|pytest\.ini|pyproject\.toml|setup\.cfg|tox\.ini|\.env)$|\.pth$|\.py$' || true)"
if [[ -n "$BAD_UT" ]]; then
  echo "❌ freeze: 可能影響程式載入的 untracked 檔案：" >&2
  echo "$BAD_UT" | sed 's/^/    /' >&2
  rc=1
fi
N_UNTRACKED="$(git status --porcelain | grep -cE '^\?\?' || true)"

echo "FREEZE head=$HEAD_SHA"
echo "FREEZE head_tree=$HEAD_TREE"
echo "FREEZE index_tree=$INDEX_TREE"
echo "FREEZE untracked_nonloading=$N_UNTRACKED"
if [[ $rc -eq 0 ]]; then
  echo "✅ freeze: Candidate 一致性驗證通過"
else
  echo "❌ freeze: 受測內容與 Candidate 不一致——正式驗收中止"
fi
exit "$rc"
