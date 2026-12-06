#!/usr/bin/env python3
"""SKL-05-R02 — 24 個隔離負向測試（每個案例附「無污染控制組」）。

## 與 R01 版本的根本差異（回應第二輪稽核 F6）

1. **控制組必須先 PASS**
   每個案例先在一份乾淨 fixture 上跑 `skl05_validate_data.py`，必須 exit 0、
   且沒有任何 FAIL 行；否則該案例直接判定 FAIL，不進行注入。

2. **fixture 是真實 Git 倉庫**
   以 `git clone --shared <本工作樹> <tmp>/template` 建立一次模板，
   再對每個案例 `cp -a` 複製。`skill/` 的 Git tree 與 `extract.json` 的
   `skill_tree` 因而必然一致（R01 的 hardlink 做法會改變 tree hash）。

3. **每次只注入指定缺陷，並重跑 Builder**
   修改 `source/review_decisions.json`（或 git commit）後，一律執行
   `tools/skl05_build_registry.py` 重新生成 Registry，避免「污染被 Builder 抹去」。

4. **只比對 FAIL 行，並以 error_code 判定**
   驗證器每項檢查都輸出 `CHECK <check_id> <STATUS> <error_code>`，
   案例以 (check_id, error_code) 精確比對；絕不搜尋整份輸出的泛字串。
   若同一 check_id 在控制組已 FAIL，該案例無效。

5. **結構化輸出**
   每案輸出 `{case, control: {exit, statuses}, injected: {...}, expected, actual, verdict}`。

用法：
  python3 tools/skl05_negative_tests.py                # 全部
  python3 tools/skl05_negative_tests.py --case 14      # 單一
  python3 tools/skl05_negative_tests.py --json

產物寫入（G-10 修正，2026-12-07 社長指令 5）：
  預設**不寫入 repo**——結果只輸出 stdout；若設 $REACH_DATA_DIR，
  另存 `$REACH_DATA_DIR/skl05/generated/negative_test_results.json`。
  唯有加 `--write-artifact` 才會更新 repo 內的
  `docs/audit/skl05/generated/negative_test_results.json`。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
PY = sys.executable
VALIDATOR = "tools/skl05_validate_data.py"
BUILDER = "tools/skl05_build_registry.py"

CHECK_LINE = re.compile(r"^CHECK\s+(\S+)\s+(PASS|FAIL)\s+(\S+)")
# change_manifest 的 base（驗證器與 fixture 都以此比較）
MANIFEST_BASE = "4d003af163dec4da9d864f5449edb8cd445d8c99"
CHANGE_MANIFEST = ROOT / "docs" / "audit" / "skl05" / "source" / "change_manifest.json"


def manifest_candidate() -> str:
    """change_manifest.candidate（SKL-05 最後交付的 commit）；沒有這個欄位才退回 HEAD（r7）。"""
    try:
        return json.loads(CHANGE_MANIFEST.read_text(encoding="utf-8")).get("candidate") or "HEAD"
    except (OSError, json.JSONDecodeError):
        return "HEAD"


# r7：控制組固定比對 manifest.candidate（與 validator 預設一致），
# 管轄外的合併（如 M4 改 app.py）不會影響控制組；
# 注入後的驗證一律以 HEAD 比對，注入的 commit 才會進入 base..candidate 差集。
CONTROL_CANDIDATE = manifest_candidate()
INJECTED_CANDIDATE = "HEAD"


# ---------------------------------------------------------------------------
# fixture
# ---------------------------------------------------------------------------


def make_template(tmp: Path) -> Path:
    """建立一次乾淨 clone（不污染原 repo）。"""
    tpl = tmp / "_template"
    r = subprocess.run(["git", "clone", "-q", "--shared", "--no-hardlinks", str(ROOT), str(tpl)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"clone 失敗：{r.stderr[:300]}")
    subprocess.run(["git", "config", "user.name", "test"], cwd=tpl, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tpl, check=True)
    return tpl


def fresh_case(tpl: Path, tmp: Path, name: str) -> Path:
    dst = tmp / name
    shutil.copytree(tpl, dst, symlinks=True)
    return dst


def run(repo: Path, *cmd: str) -> tuple[int, str]:
    r = subprocess.run([PY, *cmd], cwd=repo, capture_output=True, text=True, timeout=600)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def run_git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr[:300]}")
    return r.stdout.strip()


def statuses(out: str) -> dict[str, str]:
    """解析 `CHECK <id> <STATUS> <code>` → {id: (STATUS, code)}。"""
    result: dict[str, tuple[str, str]] = {}
    for line in out.splitlines():
        m = CHECK_LINE.match(line)
        if m:
            result[m.group(1)] = (m.group(2), m.group(3))
    return result  # type: ignore[return-value]


def fail_lines(out: str) -> list[str]:
    return [l for l in out.splitlines() if l.startswith("FAIL")]


def validate(repo: Path, *extra: str) -> tuple[int, str, dict]:
    rc, out = run(repo, VALIDATOR, *extra)
    return rc, out, statuses(out)


def rebuild(repo: Path) -> None:
    rc, out = run(repo, BUILDER)
    if rc != 0:
        raise RuntimeError(f"builder 失敗：{out[-400:]}")


def patch_json(repo: Path, rel: str, fn) -> None:
    p = repo / rel
    data = json.loads(p.read_text(encoding="utf-8"))
    fn(data)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def review_decisions(repo: Path) -> Path:
    return repo / "docs" / "audit" / "skl05" / "source" / "review_decisions.json"


def case(
    name: str,
    tpl: Path,
    tmp: Path,
    expectation: list[tuple[str, str]],
    inject,
    *,
    use_base: bool = True,
) -> dict:
    """通用案例流程：控制組 → 注入 → 重建 → 驗證 → 比對。

    expectation: [(check_id, error_code), ...]；注入後必須全部出現。
    """
    repo = fresh_case(tpl, tmp, name)
    # fixture 的 base 必須與 change_manifest 的 base 一致（4d003af）：
    # clone 帶完整歷史，因此 base..candidate 就是 baseline 之後的受檢變更。
    base = MANIFEST_BASE if use_base else None
    extra = ["--base", base] if base else []
    ctl_extra = [*extra, "--candidate", CONTROL_CANDIDATE]
    inj_extra = [*extra, "--candidate", INJECTED_CANDIDATE]

    # 1) 控制組
    ctl_rc, ctl_out, ctl_st = validate(repo, *ctl_extra)
    control_ok = ctl_rc == 0 and not fail_lines(ctl_out)
    if not control_ok:
        return {
            "case": name, "verdict": "INVALID_FIXTURE", "control_ok": False,
            "control": {"exit": ctl_rc, "failed": fail_lines(ctl_out)[:6]},
            "expected": expectation, "actual": None,
        }

    # 2) 注入（只注入指定缺陷）
    inject(repo)

    # 3) 重建 registry（若有）
    try:
        rebuild(repo)
    except Exception as exc:  # 某些污染讓 builder 直接拒絕，這也是有效的攔截
        rebuild_error = str(exc)
    else:
        rebuild_error = None

    # 4) 驗證
    inj_rc, inj_out, inj_st = validate(repo, *inj_extra)
    actual = [(cid, inj_st[cid][1]) for cid, _ in expectation if cid in inj_st and inj_st[cid][0] == "FAIL"]
    missing = [e for e in expectation if e not in actual]
    ok = inj_rc != 0 and not missing
    return {
        "case": name,
        "control_ok": True,
        "control": {"exit": ctl_rc},
        "injected": {
            "exit": inj_rc,
            "failed_checks": [f"{cid}={inj_st[cid][1]}" for cid in sorted(inj_st) if inj_st[cid][0] == "FAIL"],
            "builder_error": rebuild_error,
        },
        "expected": [f"{c}={e}" for c, e in expectation],
        "actual": [f"{c}={e}" for c, e in actual],
        "verdict": "PASS" if ok else "FAIL",
    }


# ---------------------------------------------------------------------------
# 案例定義
# ---------------------------------------------------------------------------


def case_01(tpl, tmp):
    def inj(repo: Path) -> None:
        (repo / "app.py").write_text("print('tampered')\n", encoding="utf-8")
        run_git(repo, "add", "app.py")
        run_git(repo, "commit", "-m", "inject: app.py")
    return case("01_committed_scope_violation", tpl, tmp,
                [("scope.forbidden", "E_SCOPE_FORBIDDEN"), ("scope.committed", "E_UNMANIFESTED_CHANGE")], inj)


def case_02(tpl, tmp):
    def inj(repo: Path) -> None:
        (repo / "app.py").write_text("print('dirty')\n", encoding="utf-8")
    return case("02_uncommitted_scope_violation", tpl, tmp,
                [("scope.worktree", "E_WORKTREE_DIRTY")], inj)


def case_03(tpl, tmp):
    def inj(repo: Path) -> None:
        p = repo / "skill" / "MV音樂" / "idol-mv" / "SKILL.md"
        p.write_text(p.read_text(encoding="utf-8") + "\n<!-- tampered -->\n", encoding="utf-8")
        run_git(repo, "add", "-A")
        run_git(repo, "commit", "-m", "inject: tamper skill body")
    return case("03_skill_body_modified", tpl, tmp,
                [("integrity.skill_tree", "E_SKILL_TREE_MISMATCH")], inj)


def case_04(tpl, tmp):
    def inj(repo: Path) -> None:
        (repo / "skill" / "MV音樂" / "idol-mv" / "SKILL.md").unlink()
        run_git(repo, "add", "-A")
        run_git(repo, "commit", "-m", "inject: delete skill")
    return case("04_skill_deleted", tpl, tmp,
                [("integrity.skill_tree", "E_SKILL_TREE_MISMATCH")], inj)


def case_05(tpl, tmp):
    """重複 Skill ID：在 extract.json 注入重複 skill_id（decisions 本身用 dict 無法重複）。"""
    def inj(repo: Path) -> None:
        def f(ex):
            ex["skills"].append(dict(ex["skills"][0]))
        patch_json(repo, "docs/audit/skl05/source/extract.json", f)
    return case("05_duplicate_skill_id", tpl, tmp,
                [("coverage.total", "E_SKILL_COUNT"), ("coverage.unique_ids", "E_DUPLICATE_SKILL_ID")], inj)


def case_06(tpl, tmp):
    def inj(repo: Path) -> None:
        def g(d):
            d["skills"].pop(sorted(d["skills"])[0])
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", g)
    return case("06_missing_skill", tpl, tmp,
                [("coverage.decisions_join", "E_DECISIONS_EXTRACT_MISMATCH")], inj)


def case_07(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["skills"]["idol-mv"]["source_hash"] = "sha256:" + "0" * 64
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("07_fake_source_hash", tpl, tmp,
                [("integrity.decisions_hashes", "E_HASH_MISMATCH")], inj)


def case_08(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["skills"]["idol-mv"]["media_evidence"][0]["line"] = 99999
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("08_wrong_evidence_line", tpl, tmp,
                [("evidence.line_ref", "E_EVIDENCE_LINE_INVALID")], inj)


def case_09(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["skills"]["idol-mv"]["media_evidence"][0]["quote"] = "這段文字不在原文中"
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("09_quote_mismatch", tpl, tmp,
                [("evidence.quote_ref", "E_EVIDENCE_QUOTE_MISMATCH")], inj)


def case_10(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["edges"][0]["to"] = "does-not-exist-skill"
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("10_missing_edge_target", tpl, tmp,
                [("relations.targets", "E_EDGE_TARGET_UNKNOWN")], inj)


def case_11(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["edges"][0]["type"] = "supersedes"
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("11_illegal_relation_type", tpl, tmp,
                [("relations.types", "E_EDGE_TYPE_INVALID")], inj)


def case_12(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["skills"]["idol-mv"].pop("media_capability")
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("12_missing_required_field", tpl, tmp,
                [("schema.decisions", "E_SCHEMA_REQUIRED")], inj)


def case_13(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["skills"]["idol-mv"]["media_capability"] = 42
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("13_wrong_field_type", tpl, tmp,
                [("schema.decisions", "E_SCHEMA_TYPE")], inj)


def case_14(tpl, tmp):
    """unknown → verified：'狀態轉換' 本身必須拒絕（不能再靠其他檢查）。"""
    def inj(repo: Path) -> None:
        def f(d):
            for sid in sorted(d["skills"]):
                s = d["skills"][sid]
                if s["verification_status"] == "unknown":
                    s["verification_status"] = "verified"
                    s["needs_review_fields"] = []
                    break
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("14_unknown_marked_verified", tpl, tmp,
                [("state.transition", "E_UNKNOWN_TO_VERIFIED")], inj)


def case_15(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["skills"]["idol-mv"]["verification_status"] = "verified"
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("15_needs_review_marked_verified", tpl, tmp,
                [("state.pending", "E_VERIFIED_WITH_PENDING_FIELDS")], inj)


def case_16(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            s = d["skills"]["idol-mv"]
            s["media_evidence"] = []
            s["verification_status"] = "verified"
            s["needs_review_fields"] = []
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("16_verified_without_evidence", tpl, tmp,
                [("state.verification", "E_VERIFIED_WITHOUT_EVIDENCE")], inj)


def case_17(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            base = d["edges"][0]
            d["edges"].append({"from": base["to"], "to": base["from"], "type": "prerequisite",
                               "evidence": dict(base["evidence"])})
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("17_dependency_cycle", tpl, tmp,
                [("relations.cycles", "E_DEPENDENCY_CYCLE")], inj)


def case_18(tpl, tmp):
    """統計不一致：污染 generated/registry_stats.json，且不得先重建掩蓋。"""
    def inj(repo: Path) -> None:
        def f(s):
            s["total_skills"] = 999
        patch_json(repo, "docs/audit/skl05/generated/registry_stats.json", f)
    # 特例：此案注入後**不重建**（重建會抹去污染）；由 case() 的 rebuild 參數控制
    repo = fresh_case(tpl, tmp, "18_stats_mismatch")
    base = MANIFEST_BASE
    ctl_rc, ctl_out, ctl_st = validate(repo, "--base", base, "--candidate", CONTROL_CANDIDATE)
    if ctl_rc != 0 or fail_lines(ctl_out):
        return {"case": "18_stats_mismatch", "verdict": "INVALID_FIXTURE", "control_ok": False,
                "control": {"exit": ctl_rc, "failed": fail_lines(ctl_out)[:6]},
                "expected": ["stats.consistency=E_STATS_DRIFT"], "actual": None}
    inj(repo)
    rc, out, st = validate(repo, "--base", base, "--candidate", INJECTED_CANDIDATE)
    hit = st.get("stats.consistency")
    ok = rc != 0 and hit is not None and hit[0] == "FAIL" and hit[1] == "E_STATS_DRIFT"
    return {"case": "18_stats_mismatch", "control_ok": True, "control": {"exit": ctl_rc},
            "injected": {"exit": rc, "stats_check": hit,
                         "failed_checks": [f"{c}={st[c][1]}" for c in sorted(st) if st[c][0] == "FAIL"]},
            "expected": ["stats.consistency=E_STATS_DRIFT"],
            "actual": [f"stats.consistency={hit[1]}"] if hit and hit[0] == "FAIL" else [],
            "verdict": "PASS" if ok else "FAIL"}


def case_19(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            d["edges"].append(dict(d["edges"][0]))
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("19_duplicate_relation_edge", tpl, tmp,
                [("relations.duplicates", "E_EDGE_DUPLICATE")], inj)


def case_20(tpl, tmp):
    """未知副作用可自動執行：必須由 gate 檢查直接拒絕。"""
    def inj(repo: Path) -> None:
        def f(d):
            for sid in sorted(d["skills"]):
                s = d["skills"][sid]
                if s["side_effects"]["unknown"] == "present":
                    s["verification_status"] = "verified"
                    s["needs_review_fields"] = []
                    s["media_capability"] = "no"
                    s["execution_type"] = "atomic"
                    break
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("20_unknown_side_effect_executable", tpl, tmp,
                [("gate.unknown_side_effects", "E_UNKNOWN_SIDE_EFFECT_EXECUTABLE")], inj)


def case_21(tpl, tmp):
    def inj(repo: Path) -> None:
        def f(d):
            s = d["skills"]["image-hd-remaster"]
            s["verification_status"] = "verified"
            s["needs_review_fields"] = []
            s.pop("human_review", None)
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("21_verified_without_human_review", tpl, tmp,
                [("state.human_review", "E_VERIFIED_WITHOUT_HUMAN_REVIEW")], inj)


def case_22(tpl, tmp):
    """跨 Skill 證據錯綁：引文在別的 Skill 存在，但所有權錯誤。"""
    def inj(repo: Path) -> None:
        def f(d):
            d["skills"]["short-drama"]["positive_triggers"][0] = {
                "source_path": "skill/劇本喜劇/script-writing-studio/SKILL.md",
                "line": 2,
                "quote": "name: script-writing-studio",
            }
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("22_cross_skill_evidence_ownership", tpl, tmp,
                [("evidence.ownership", "E_EVIDENCE_FOREIGN_SKILL")], inj)


def case_23(tpl, tmp):
    """關係邊證據引用非端點、非入口 Skill 的原文。"""
    def inj(repo: Path) -> None:
        def f(d):
            d["edges"][0]["evidence"] = {
                "source_path": "skill/電商帶貨/ugc-video-sales-script/SKILL.md",
                "line": 3,
                "quote": "description: \"真實口播種草、生活化鏡頭、角色場景參考，打造高轉化短影片。\"",
            }
        patch_json(repo, "docs/audit/skl05/source/review_decisions.json", f)
    return case("23_edge_evidence_out_of_scope", tpl, tmp,
                [("evidence.edge_scope", "E_EDGE_EVIDENCE_OUT_OF_SCOPE")], inj)


def case_24(tpl, tmp):
    """63 條原始關係處置表缺一筆。"""
    def inj(repo: Path) -> None:
        def f(t):
            t["rows"] = t["rows"][1:]
        patch_json(repo, "docs/audit/skl05/source/relation_dispositions.json", f)
    return case("24_disposition_coverage_gap", tpl, tmp,
                [("relations.disposition_coverage", "E_DISPOSITION_UNCOVERED")], inj)


CASES = [
    case_01, case_02, case_03, case_04, case_05, case_06,
    case_07, case_08, case_09, case_10, case_11, case_12,
    case_13, case_14, case_15, case_16, case_17, case_18,
    case_19, case_20, case_21, case_22, case_23, case_24,
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--candidate", default=None,
                    help="覆寫 candidate（預設：控制組取 change_manifest.candidate，"
                         "注入後取 HEAD；r7）")
    ap.add_argument("--write-artifact", action="store_true",
                    help="更新 docs/audit/skl05/generated/negative_test_results.json"
                         "（預設不寫 repo；設 $REACH_DATA_DIR 時改寫該目錄）")
    args = ap.parse_args()
    global CONTROL_CANDIDATE, INJECTED_CANDIDATE
    if args.candidate:
        CONTROL_CANDIDATE = args.candidate
        INJECTED_CANDIDATE = args.candidate

    selected = [fn for fn in CASES if args.case is None or int(fn.__name__.split("_")[1]) == args.case]
    tmp = Path(tempfile.mkdtemp(prefix="skl05-r02-neg-"))
    results = []
    try:
        tpl = make_template(tmp)
        for fn in selected:
            try:
                r = fn(tpl, tmp)
            except Exception as exc:
                r = {"case": fn.__name__, "verdict": "ERROR",
                     "error": f"{type(exc).__name__}: {exc}"}
            results.append(r)
            print(f"{r['verdict']:15s} {r['case']}")
            if r.get("control_ok") is False:
                for l in r["control"]["failed"]:
                    print(f"                   控制組失敗 {l}")
            elif r["verdict"] != "PASS":
                print(f"                   期望={r.get('expected')} 實際={r.get('actual')}")
                print(f"                   failed_checks={(r.get('injected') or {}).get('failed_checks')}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    payload = json.dumps({"schema_version": "2.0.0", "results": results},
                         ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.write_artifact:
        out_path = ROOT / "docs" / "audit" / "skl05" / "generated" / "negative_test_results.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")
        print(f"artifact 已更新：{out_path}")
    else:
        data_dir = os.environ.get("REACH_DATA_DIR")
        if data_dir:
            sink = Path(data_dir) / "skl05" / "generated" / "negative_test_results.json"
            sink.parent.mkdir(parents=True, exist_ok=True)
            sink.write_text(payload, encoding="utf-8")
            print(f"artifact 已寫入 $REACH_DATA_DIR：{sink}")
        else:
            print("artifact 未寫入 repo（預設；--write-artifact 才會更新 repo 產物）")
    ok = sum(1 for r in results if r["verdict"] == "PASS")
    print(f"\n{ok}/{len(results)} 案例通過")
    if args.json:
        print(json.dumps({"results": results}, ensure_ascii=False, indent=2))
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
