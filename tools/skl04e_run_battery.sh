#!/usr/bin/env bash
# SKL-04E r4 — N4：正式驗收電池（固定順序 A–I，同一 RUN_ID 綁定全流程）。
#
#   A. Candidate Freeze（tracked/staged 差異 → 中止；影響載入的 untracked → 中止）
#   B. 環境隔離初始化（由 C/E/G 各自執行器開頭執行；探針結果進報告）
#   C. 安全專項測試（無 DB，-v 收集完整 Test ID）
#   D. 安全專項 PASS Gate（C 失敗 → 不進 DB 階段）
#   E. 無 DB 全套件
#   F. 一次性 PostgreSQL 前置檢查（身分驗證由 G 執行器開頭 fail-closed 執行，結果回驗）
#   G. DB 全量測試（--with-db）
#   G2. 原 28 項 REQUIRED_BEFORE_MERGE 逐項 Test ID 驗證
#   H. Cleanup 驗證（本 run_id 容器零殘留）
#   I. 最終證據報告（JSON＋Markdown；verbose Test ID／skipped ID＋原因）
#
# 證據寫入 ${SKL04_BATTERY_OUT}（預設 /tmp/skl04e-r4-battery-<runid>），
# 不寫入 repo —— 不污染 Candidate（N3）。
set -u
export LANG="${LANG:-en_US.UTF-8}" LC_ALL="${LC_ALL:-en_US.UTF-8}"
PY="${SKL04_PYTHON:-/Users/sky/REACH-AI-Video-Studio/.venv/bin/python}"
TESTENV="$(dirname "$0")/skl04_test_env.sh"

RUN_ID="skl04e-r6-$(date +%Y%m%d%H%M%S)-$$"
OUT="${SKL04_BATTERY_OUT:-/tmp/skl04e-r6-battery-${RUN_ID}}"
mkdir -p "$OUT" || { echo "❌ 無法建立證據目錄 $OUT" >&2; exit 1; }
export SKL04_RUN_ID="$RUN_ID"   # N4/N8：每個階段的執行器都綁同一 Run ID

# N3（r6）：Candidate 必須由呼叫端明確指定（不得把電池當下的 HEAD 自動視為批准 Candidate）
EXPECTED_COMMIT="${SKL04_EXPECTED_COMMIT:-}"
EXPECTED_TREE="${SKL04_EXPECTED_TREE:-}"

log()  { echo "[$(date +%H:%M:%S)] $*" | tee -a "$OUT/battery.log"; }
fail() { log "❌ $*"; echo "$RUN_ID" > "$OUT/RUN_ID"; exit 1; }

STAGE_TS() { date +%Y-%m-%dT%H:%M:%S%z; }
declare -a STAGE_NAMES=() STAGE_STARTS=() STAGE_ENDS=() STAGE_RCS=()

record_stage() { # name rc start end
  STAGE_NAMES+=("$1"); STAGE_RCS+=("$2"); STAGE_STARTS+=("$3"); STAGE_ENDS+=("$4")
  log "階段 $1 結束 rc=$2（$3 → $4）"
}
run_stage() { # name -- command...
  local name="$1"; shift; shift
  local t0 t1 rc
  t0=$(STAGE_TS)
  log "▶ 階段 $name 開始"
  "$@" > "$OUT/stage_${name}.log" 2>&1
  rc=$?
  t1=$(STAGE_TS)
  record_stage "$name" "$rc" "$t0" "$t1"
  return $rc
}

# ============== A. Candidate Freeze ==============
log "=========== SKL-04E r4 驗收電池 run_id=${RUN_ID} ==========="
log "▶ 階段 A：Candidate Freeze（expected 由呼叫端指定）"
T0=$(STAGE_TS)
if [[ -z "$EXPECTED_COMMIT" || -z "$EXPECTED_TREE" ]]; then
  fail "A: 缺少 SKL04_EXPECTED_COMMIT／SKL04_EXPECTED_TREE（Candidate 必須明確指定）"
fi
if ! bash "$(dirname "$0")/skl04e_freeze_check.sh" "$(pwd)" \
     --expect-commit "$EXPECTED_COMMIT" --expect-tree "$EXPECTED_TREE" > "$OUT/stage_A_freeze.log" 2>&1; then
  cat "$OUT/stage_A_freeze.log" >&2
  fail "A: Candidate Freeze 未通過（見 stage_A_freeze.log）"
fi
HEAD_SHA="$(sed -n 's/^FREEZE head=//p' "$OUT/stage_A_freeze.log")"
HEAD_TREE="$(sed -n 's/^FREEZE head_tree=//p' "$OUT/stage_A_freeze.log")"
INDEX_TREE="$(sed -n 's/^FREEZE index_tree=//p' "$OUT/stage_A_freeze.log")"
N_UNTRACKED="$(sed -n 's/^FREEZE untracked_nonloading=//p' "$OUT/stage_A_freeze.log")"
T1=$(STAGE_TS)
record_stage "A_freeze" 0 "$T0" "$T1"
log "✅ A 通過：HEAD=${HEAD_SHA} tree=${HEAD_TREE} index=${INDEX_TREE}（untracked ${N_UNTRACKED} 個，皆不影響載入）"

# ============== C/D. 安全專項 → PASS Gate ==============
if ! run_stage "C_security" -- bash "$TESTENV" \
    --expect-commit "$EXPECTED_COMMIT" --expect-tree "$EXPECTED_TREE" -- pytest \
    tests/test_skl04e_env_guard.py tests/test_skl04e_patch_guard.py \
    tests/test_skl04a_name_alignment.py tests/test_skl04e_verify07_usage.py \
    tests/test_skl04e_network_guard.py tests/test_skl04e_freeze_check.py \
    tests/test_skl04e_gc_orphans.py tests/test_skl04e_r7_closure.py -v; then
  fail "D: 安全專項未通過——依裁決不進入 DB 階段"
fi
log "✅ D PASS Gate：安全專項通過（rc=0）"

# ============== E. 無 DB 全套件 ==============
if ! run_stage "E_nodb" -- bash "$TESTENV" \
    --expect-commit "$EXPECTED_COMMIT" --expect-tree "$EXPECTED_TREE" -- pytest tests/ -q -rs; then
  fail "E: 無 DB 全套件失敗"
fi
log "✅ E 通過"

# ============== F/G. 一次性 PG → DB 全量 ==============
command -v docker >/dev/null 2>&1 || fail "F: docker 不可用"
docker image inspect postgres:17-alpine >/dev/null 2>&1 || docker pull postgres:17-alpine >/dev/null || fail "F: 無法取得 PG 映像"
log "✅ F 前置通過（一次性容器＋身分驗證由 G 執行器開頭 fail-closed 執行）"
if ! run_stage "G_withdb" -- bash "$TESTENV" --with-db \
    --expect-commit "$EXPECTED_COMMIT" --expect-tree "$EXPECTED_TREE" -- pytest tests/ -q -rs; then
  fail "G: DB 全量失敗"
fi
grep -q "▶ DB 身分    : 驗證通過" "$OUT/stage_G_withdb.log" || fail "G: 執行器日誌缺身分驗證通過記錄"
log "✅ G 通過（身分驗證已於執行器開頭完成）"

# ============== G2. 原 28 項 REQUIRED_BEFORE_MERGE ==============
log "▶ 階段 G2：原 28 項必要測試逐項驗證"
T0=$(STAGE_TS)
declare -A EXPECT_COUNT=( [AuthzMatrixTest]=11 [M3RestTest]=6 [McpToolsSdkTest]=5 [R2Auth03IdemReplayReauthzTest]=6 )
G2_OK=1
: > "$OUT/stage_G2_ids.txt"
for cls in AuthzMatrixTest M3RestTest McpToolsSdkTest R2Auth03IdemReplayReauthzTest; do
  case "$cls" in
    AuthzMatrixTest) node="tests/test_authz_matrix.py::${cls}" ;;
    M3RestTest)      node="tests/test_m3_rest.py::${cls}" ;;
    *)               node="tests/test_mcp_tools.py::${cls}" ;;
  esac
  # 收集完整 Test ID（不得只以類別名稱推定）
  ids="$("$PY" -m pytest "$node" --collect-only -q 2>/dev/null | grep "::" || true)"
  n_expect="${EXPECT_COUNT[$cls]}"
  n_got="$(grep -c . <<<"$ids" || true)"
  if [[ "$n_got" != "$n_expect" ]]; then
    log "❌ G2: ${cls} 收集 ${n_got} 項（預期 ${n_expect}）——測試可能被改名或遺漏"
    G2_OK=0
  fi
  _g2_t0=$(STAGE_TS)
  bash "$TESTENV" --with-db \
    --expect-commit "$EXPECTED_COMMIT" --expect-tree "$EXPECTED_TREE" -- pytest "$node" -v > "$OUT/stage_G2_${cls}.log" 2>&1
  rc=$?
  record_stage "G2_${cls}" "$rc" "$_g2_t0" "$(date +%Y-%m-%dT%H:%M:%S%z)"
  [[ $rc -eq 0 ]] || { log "❌ G2: ${cls} 執行失敗"; G2_OK=0; }
  echo "$ids" >> "$OUT/stage_G2_ids.txt"
  # 逐 ID 比對 verbose 輸出：每個 collected ID 都必須以 PASSED 出現
  while IFS= read -r id; do
    [[ -z "$id" ]] && continue
    leaf="${id##*::}"
    grep -q "PASSED.*${leaf}\|${leaf} PASSED" "$OUT/stage_G2_${cls}.log" || {
      log "❌ G2: ${id} 未在 verbose 輸出通過"
      G2_OK=0
    }
  done <<<"$ids"
done
[[ $G2_OK -eq 1 ]] || fail "G2: 28 項必要測試驗證未全數通過"
T1=$(STAGE_TS)
record_stage "G2_required28" 0 "$T0" "$T1"
log "✅ G2 通過：28/28 項逐項 PASSED（清單見 stage_G2_ids.txt）"

# ============== G3. 測後 Freeze（Candidate 不得在測試期間被竄改）==============
log "▶ 階段 G3：測後 Freeze（--post，expected 同測前）"
T0=$(STAGE_TS)
if ! bash "$(dirname "$0")/skl04e_freeze_check.sh" "$(pwd)" \
     --expect-commit "$EXPECTED_COMMIT" --expect-tree "$EXPECTED_TREE" --post \
     > "$OUT/stage_G3_post_freeze.log" 2>&1; then
  fail "G3: 測後 Freeze 未通過——測試期間 Candidate 被竄改（見 stage_G3_post_freeze.log）"
fi
grep -q "FREEZE mode=post" "$OUT/stage_G3_post_freeze.log" || fail "G3: 測後 Freeze 日誌缺 post 模式記錄"
T1=$(STAGE_TS)
record_stage "G3_post_freeze" 0 "$T0" "$T1"
log "✅ G3 通過：測試前後 Candidate 一致（commit=${EXPECTED_COMMIT}）"

# ============== H. Cleanup 驗證 ==============
T0=$(STAGE_TS)
LEFT="$(docker ps -a --filter "label=skl04e.run_id=${RUN_ID}" --format '{{.ID}}' 2>/dev/null | wc -l | tr -d ' ')"
[[ "$LEFT" == "0" ]] || fail "H: 本 run 容器殘留 ${LEFT} 個"
T1=$(STAGE_TS)
record_stage "H_cleanup_check" 0 "$T0" "$T1"
log "✅ H 通過：本 run_id 容器零殘留"

# ============== I. 最終證據報告 ==============
T0=$(STAGE_TS)
"$PY" - "$OUT" "$RUN_ID" "$HEAD_SHA" "$HEAD_TREE" "$INDEX_TREE" "$N_UNTRACKED" <<'PYEOF'
import json, re, sys
out, run_id, sha, tree, index_tree, n_ut = sys.argv[1:7]
report = {"run_id": run_id, "battery": "SKL-04E r4（N4 固定順序 A–I）",
          "candidate": {"head": sha, "head_tree": tree, "index_tree": index_tree,
                        "untracked_nonloading": int(n_ut)},
          "stages": [], "skipped": {}, "required28": {}}
import glob
for i, logp in enumerate(sorted(glob.glob(out + "/stage_*.log"))):
    name = logp.split("stage_")[1].rsplit(".", 1)[0]
    txt = open(logp, encoding="utf-8", errors="replace").read()
    m = re.search(r"(\d+) passed(?:, (\d+) failed)?(?:, (\d+) skipped)?", txt)
    stage = {"stage": name, "exit": "see battery.log"}
    if m:
        stage["passed"] = int(m.group(1))
        stage["failed"] = int(m.group(2) or 0)
        stage["skipped"] = int(m.group(3) or 0)
    sk = re.findall(r"^SKIPPED \[\d+\] (tests/[^:]+:\d+): (.*)$", txt, re.M)
    if sk:
        report["skipped"][name] = [{"id": a, "reason": b} for a, b in sk]
    if name.startswith("G2_") and name != "G2_required28":
        ids = re.findall(r"^(tests/\S+::\S+) PASSED", txt, re.M)
        report["required28"][name] = {"passed_ids": ids, "count": len(ids)}
    report["stages"].append(stage)
# skipped 匯總（-rs 的 tests/ 摘要）
json.dump(report, open(out + "/report.json", "w"), ensure_ascii=False, indent=2)
lines = ["# SKL-04E r4 驗收電池報告", "",
         f"- run_id: `{run_id}`", f"- Candidate HEAD: `{sha}`", f"- HEAD tree: `{tree}`",
         f"- index tree: `{index_tree}`", f"- untracked（不影響載入）: {n_ut}", ""]
lines += ["| 階段 | passed | failed | skipped |", "|---|---|---|---|"]
for s in report["stages"]:
    if "passed" in s:
        lines.append(f"| {s['stage']} | {s['passed']} | {s['failed']} | {s['skipped']} |")
    else:
        lines.append(f"| {s['stage']} | — | — | — |")
lines.append("")
lines.append(f"- G2 必要測試: " + ", ".join(f"{k}={v['count']}" for k, v in report["required28"].items()))
lines.append(f"- skipped 明細: " + json.dumps(report["skipped"], ensure_ascii=False))
open(out + "/report.md", "w").write("\n".join(lines) + "\n")
print(f"report: {out}/report.md")
PYEOF
T1=$(STAGE_TS)
record_stage "I_report" 0 "$T0" "$T1"
echo "$RUN_ID" > "$OUT/RUN_ID"
log "✅ I 完成：報告於 $OUT/report.md"
log "電池完成（run_id=${RUN_ID}）"
