#!/usr/bin/env bash
# SKL-04E r6 — N11：一次性隔離容器 GC（安全清理）。
#
# 安全原則（裁決 N11；r6 修復 r5 指控）：
#   1. 只考慮帶 skl04e.owned=true 標籤的容器；名稱前綴僅供人讀，不作為清理依據。
#   2. 只刪「本機主機名」擁有的容器（skl04e.host 標籤）。
#   3. **running 一律跳過**（r5 指控：超齡 running 仍會被刪，可能砍掉他人進行中的
#      測試 Run）——只有 exited／dead／created 允許刪；無法辨識狀態 → 不刪。
#   4. --run-id <id> 只做**過濾**（限定處理該 run），**不得繞過狀態檢查**
#      （r5 指控：指定 run 的 running 容器會被強刪）；running 仍一律跳過。
#   5. 所有權不明（缺 run_id／缺 host 標籤）→ 不刪，列入診斷輸出。
#   6. bash 3.2 相容：不使用 mapfile（macOS /bin/bash 3.2 無此 builtin）；
#      以 while IFS= read -r 迴圈列舉。
#   7. 任何 docker 指令失敗 → 帶診斷資訊退出 1，絕不靜默。
set -u
# bash 3.2（macOS /bin/bash）multibyte 解析 bug——re-exec 到新版 bash
if [[ "${BASH_VERSINFO[0]:-0}" -lt 4 ]]; then
  for _nb in /opt/homebrew/bin/bash /usr/local/bin/bash; do
    if [[ -x "$_nb" ]]; then exec "$_nb" "$0" "$@"; fi
  done
fi
RUN_ID=""
DRY_RUN=0
while [ $# -gt 0 ]; do
  case "$1" in
    --max-age) echo "ℹ️ --max-age 已停用（running 一律跳過）" >&2; shift 2 ;;
    --run-id)  RUN_ID="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "未知參數: $1" >&2; exit 2 ;;
  esac
done
HOST_TAG="$(uname -n)"
NOW=$(date +%s)

IDS_FILE="$(mktemp -t skl04-gc-ids-XXXXXXXX)"
trap 'rm -f "$IDS_FILE"' EXIT
docker ps -a --filter "label=skl04e.owned=true" --format '{{.ID}}' > "$IDS_FILE" 2>/dev/null
n_ids=0; [ -s "$IDS_FILE" ] && n_ids=$(grep -c . "$IDS_FILE")
if [ "$n_ids" -eq 0 ]; then
  echo "無 skl04e 標籤容器，無事可做"
  exit 0
fi

removed=0
skipped=0
while IFS= read -r id; do
  [ -n "$id" ] || continue
  if [ -n "$RUN_ID" ]; then
    run="$(docker inspect -f '{{index .Config.Labels "skl04e.run_id"}}' "$id" 2>/dev/null || echo "")"
    if [ "$run" != "$RUN_ID" ]; then
      continue  # --run-id 只做過濾：其他 run 完全不在處理範圍（連 skipped 都不計）
    fi
  fi
  host="$(docker inspect -f '{{index .Config.Labels "skl04e.host"}}' "$id" 2>/dev/null || echo "")"
  run="$(docker inspect -f '{{index .Config.Labels "skl04e.run_id"}}' "$id" 2>/dev/null || echo "")"
  state="$(docker inspect -f '{{.State.Status}}' "$id" 2>/dev/null || echo "unknown")"
  if [ -z "$host" ]; then
    echo "拒絕刪除（所有權不明：缺 host 標籤）: ${id} run=${run} state=${state}"
    skipped=$((skipped+1)); continue
  fi
  if [ -z "$run" ]; then
    echo "拒絕刪除（所有權不明：缺 run_id 標籤）: ${id} host=${host} state=${state}"
    skipped=$((skipped+1)); continue
  fi
  if [ "$host" != "$HOST_TAG" ]; then
    echo "略過（非本機擁有 host=${host}）: ${id} run=${run} state=${state}"
    skipped=$((skipped+1)); continue
  fi
  # r6：running 一律跳過（不論 age；--run-id 也不得繞過）
  if [ "$state" = "running" ]; then
    echo "略過（running 一律不刪）: ${id} run=${run}"
    skipped=$((skipped+1)); continue
  fi
  case "$state" in
    exited|dead|created) : ;;
    *) echo "無法辨識狀態 state=${state}，拒絕刪除: ${id} run=${run}（請人工確認）"
       skipped=$((skipped+1)); continue ;;
  esac
  name="$(docker inspect -f '{{.Name}}' "$id" 2>/dev/null | sed 's#^/##')"
  if [ "$DRY_RUN" = "1" ]; then
    echo "[dry-run] 將刪除: ${id} (${name}) run=${run} state=${state}"
  else
    if docker rm "$id" >/dev/null 2>&1; then
      echo "已刪除: ${id} (${name}) run=${run} state=${state}"
      removed=$((removed+1))
    else
      echo "❌ 刪除失敗（docker rm ${id}）——請人工確認" >&2
      exit 1
    fi
  fi
done < "$IDS_FILE"
echo "GC 完成：刪除 ${removed}、略過 ${skipped}"
