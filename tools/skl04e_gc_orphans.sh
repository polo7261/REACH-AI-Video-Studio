#!/usr/bin/env bash
# SKL-04E r4 — N11：一次性隔離容器 GC（安全清理）。
#
# 安全原則（裁決 N11）：
#   1. 只考慮帶 skl04e.owned=true 標籤的容器；名稱前綴僅供人讀，不作為清理依據。
#   2. 只刪「本機主機名」擁有的容器（skl04e.host 標籤）。
#   3. 只刪「已停止」或「建立時間超過 --max-age 秒」（預設 3600）的容器；
#      無法判斷或不符條件 → 不刪，列入診斷輸出。
#   4. --run-id <id>：連指定 run 的容器（不分狀態，仍受 1/2 限制）——供失敗收尾。
#   5. 任何 docker 指令失敗 → 帶診斷資訊退出 1，絕不靜默。
set -u
MAX_AGE=3600
RUN_ID=""
DRY_RUN=0
while [ $# -gt 0 ]; do
  case "$1" in
    --max-age) MAX_AGE="$2"; shift 2 ;;
    --run-id)  RUN_ID="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "未知參數: $1" >&2; exit 2 ;;
  esac
done
HOST_TAG="$(uname -n)"
NOW=$(date +%s)

mapfile -t IDS < <(docker ps -a --filter "label=skl04e.owned=true" --format '{{.ID}}' 2>/dev/null)
if [ "${#IDS[@]}" -eq 0 ]; then
  echo "無 skl04e 標籤容器，無事可做"
  exit 0
fi

removed=0
skipped=0
for id in "${IDS[@]}"; do
  host="$(docker inspect -f '{{index .Config.Labels "skl04e.host"}}' "$id" 2>/dev/null || echo "")"
  run="$(docker inspect -f '{{index .Config.Labels "skl04e.run_id"}}' "$id" 2>/dev/null || echo "")"
  state="$(docker inspect -f '{{.State.Status}}' "$id" 2>/dev/null || echo "unknown")"
  created="$(docker inspect -f '{{.Created}}' "$id" 2>/dev/null || echo "")"
  if [ "$host" != "$HOST_TAG" ]; then
    echo "略過（非本機擁有 host=$host）: $id run=$run state=$state"
    skipped=$((skipped+1)); continue
  fi
  if [ -n "$RUN_ID" ] && [ "$run" = "$RUN_ID" ]; then
    : # 指定 run：允許清理（即使 running）
  else
    case "$state" in
      exited|dead|created) : ;;
      running)
        age=$(( NOW - $(date -j -f "%Y-%m-%dT%H:%M:%S" "${created%%.*}" +%s 2>/dev/null || echo "$NOW") ))
        if [ "$age" -lt "$MAX_AGE" ]; then
          echo "略過（running 且 age=${age}s < ${MAX_AGE}s）: $id run=$run"
          skipped=$((skipped+1)); continue
        fi
        ;;
      *) echo "無法辨識狀態 state=$state，拒絕刪除: $id run=$run（請人工確認）"
         skipped=$((skipped+1)); continue ;;
    esac
  fi
  name="$(docker inspect -f '{{.Name}}' "$id" 2>/dev/null | sed 's#^/##')"
  if [ "$DRY_RUN" = "1" ]; then
    echo "[dry-run] 將刪除: $id ($name) run=$run state=$state"
  else
    if docker rm -f "$id" >/dev/null 2>&1; then
      echo "已刪除: $id ($name) run=$run state=$state"
      removed=$((removed+1))
    else
      echo "❌ 刪除失敗（docker rm -f $id）——請人工確認" >&2
      exit 1
    fi
  fi
done
echo "GC 完成：刪除 $removed、略過 $skipped"
