#!/usr/bin/env python3
"""SKL-05-R04 — 文件一致性檢查器的文件汙染負向測試。

每個案例都先跑**無污染控制組**（原 README，必須 exit 0 且零 FAIL），
再只注入一個指定缺陷，並要求檢查器：
  * exit code = 1
  * `主驗證器項數宣稱` 這一行為 FAIL
  * 輸出含 expected 與 actual

跑法：
  python3 tools/skl05_doc_consistency_negative_tests.py [--json]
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
CHECKER = ROOT / "tools" / "skl05_check_doc_consistency.py"
README = ROOT / "docs" / "audit" / "skl05" / "README.md"
CLAIM_LINE = re.compile(r"^主驗證器\s*\|", re.M)

PY = sys.executable


def run_checker(readme: Path) -> tuple[int, str]:
    env = dict(os.environ)
    env["SKL05_DOCFIXTURE_README"] = str(readme)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    p = subprocess.run([PY, str(CHECKER)], cwd=ROOT, capture_output=True, text=True,
                       timeout=900, env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def claim_status(out: str) -> str | None:
    for line in out.splitlines():
        if line.startswith(("PASS", "FAIL")) and "主驗證器項數宣稱" in line:
            return line.split()[0]
    return None


def fixture(tmp: Path, name: str, mutate) -> Path:
    text = README.read_text(encoding="utf-8")
    new = mutate(text)
    p = tmp / f"README.{name}.md"
    p.write_text(new, encoding="utf-8")
    return p


def has_expected_actual(out: str) -> bool:
    return "expected=" in out and "actual=" in out


def verdict(name: str, tmp: Path, mutate, *, expect_fail: bool) -> dict:
    # 1) 控制組：原 README 必須 PASS
    ctl_rc, ctl_out = run_checker(README)
    control_ok = ctl_rc == 0 and claim_status(ctl_out) == "PASS" and not out_has_fail(ctl_out)
    if not control_ok:
        return {"case": name, "verdict": "INVALID_FIXTURE",
                "control": {"exit": ctl_rc, "claim": claim_status(ctl_out),
                            "fails": [l for l in ctl_out.splitlines() if l.startswith("FAIL")][:5]}}

    # 2) 只注入一個缺陷
    readme = fixture(tmp, name, mutate)
    rc, out = run_checker(readme)
    st = claim_status(out)
    if expect_fail:
        # R05：expected／actual 必須真正納入判定（舊版 `A and f(...) or A`
        # 會因後半段 `or A` 而使 f() 被完全繞過）。
        ok = rc == 1 and st == "FAIL" and has_expected_actual(out)
    else:
        ok = rc == 0 and st == "PASS"
    return {
        "case": name,
        "verdict": "PASS" if ok else "FAIL",
        "control": {"exit": ctl_rc},
        "injected": {"exit": rc, "claim": st,
                     "detail": next((l for l in out.splitlines() if "主驗證器項數宣稱" in l), None)},
        "expect_fail": expect_fail,
    }


def out_has_fail(out: str) -> bool:
    return any(l.startswith("FAIL") for l in out.splitlines())


# ---------------------------------------------------------------------------
# 案例
# ---------------------------------------------------------------------------


def c_correct(tmp: Path) -> dict:
    """正確數字：不得注入任何變更（副本與原檔相同）。"""
    ctl_rc, ctl_out = run_checker(README)
    control_ok = ctl_rc == 0 and claim_status(ctl_out) == "PASS"
    if not control_ok:
        return {"case": "01_correct_counts", "verdict": "INVALID_FIXTURE",
                "control": {"exit": ctl_rc, "fails": [l for l in ctl_out.splitlines() if l.startswith("FAIL")][:5]}}
    copy = tmp / "README.copy.md"
    shutil.copy2(README, copy)
    rc, out = run_checker(copy)
    st = claim_status(out)
    ok = rc == 0 and st == "PASS"
    return {"case": "01_correct_counts", "verdict": "PASS" if ok else "FAIL",
            "control": {"exit": ctl_rc}, "injected": {"exit": rc, "claim": st}}


def c_wrong_passed(tmp: Path) -> dict:
    return verdict("02_wrong_passed_999_42", tmp,
                   lambda t: re.sub(r"\*\*(\d+)/(\d+) PASS\*\*", r"**999/\2 PASS**", t, count=1),
                   expect_fail=True)


def c_wrong_total(tmp: Path) -> dict:
    return verdict("03_wrong_total_42_999", tmp,
                   lambda t: re.sub(r"\*\*(\d+)/(\d+) PASS\*\*", r"**\1/999 PASS**", t, count=1),
                   expect_fail=True)


def c_missing_value(tmp: Path) -> dict:
    return verdict("04_missing_value", tmp,
                   lambda t: re.sub(r"主驗證器\s*\|[^\n]*", "主驗證器 | 定義見 tools/skl05_validate_data.py", t, count=1),
                   expect_fail=True)


def c_conflicting(tmp: Path) -> dict:
    def mutate(t: str) -> str:
        m = re.search(r"^\|\s*主驗證器\s*\|[^\n]*$", t, re.M)
        assert m, "找不到現行宣稱行"
        dup = m.group(0).replace("42/42", "40/42")
        return t + "\n" + dup + "\n"
    return verdict("05_conflicting_current_values", tmp, mutate, expect_fail=True)


def c_history_marked(tmp: Path) -> dict:
    """歷史數字（明確標記）不得被當成現行錯誤。"""
    def mutate(t: str) -> str:
        return t + "\n\n### 歷史記錄（HISTORICAL）\n\n| 主驗證器 | **27/29 PASS**（R01，舊版量測，非現行） |\n"
    return verdict("06_history_marked_not_current", tmp, mutate, expect_fail=False)


def c_bypass_history_marker(tmp: Path) -> dict:
    """R05／Codex R04 阻擋項：錯誤 999/42 ＋ HISTORICAL ＋ 額外正確 42/42 必須 FAIL。

    重現 Codex 的 `probe_history_marker_evasion.log`：
    把現行宣稱改成 999/42 並在**同一行／同一現行區塊**加歷史字樣，
    再於文件後段補一個正確的現行 42/42。舊版會因歷史 marker 略過 999/42，
    只看到後段的 42/42 而放行。
    """
    def mutate(t: str) -> str:
        m = re.search(r"^\|\s*主驗證器\s*\|[^\n]*$", t, re.M)
        assert m, "找不到現行宣稱行"
        bad = m.group(0).replace("**42/42", "**999/42")
        # 同一行加 HISTORICAL（真正讓舊版略過的關鍵），並在前面加「現行」標題
        bad_line = bad + "（HISTORICAL）"
        return t.replace(m.group(0), "## （現行）\n\n" + bad_line, 1) + "\n\n## 現行驗收\n\n| 主驗證器 | **42/42 PASS** |\n"
    return verdict("07_bypass_history_marker", tmp, mutate, expect_fail=True)


def c_bypass_current_label_conflict(tmp: Path) -> dict:
    """現行標著 + 歷史字樣矛盾：必須 fail closed。"""
    def mutate(t: str) -> str:
        m = re.search(r"^\|\s*主驗證器\s*\|[^\n]*$", t, re.M)
        assert m, "找不到現行宣稱行"
        bad = m.group(0).replace("**42/42", "**999/42")
        return t + "\n\n## 現行驗收（HISTORICAL 標記）\n\n" + bad + "\n"
    return verdict("08_bypass_current_label_conflict", tmp, mutate, expect_fail=True)


CASES = [c_correct, c_wrong_passed, c_wrong_total, c_missing_value, c_conflicting,
         c_history_marked, c_bypass_history_marker, c_bypass_current_label_conflict]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", default=None, help="結果輸出（預設寫到暫存；不得寫進 repo，否則會汙染控制組）")
    args = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="skl05-r04-doc-neg-"))
    results = []
    try:
        for fn in CASES:
            try:
                r = fn(tmp)
            except Exception as exc:
                r = {"case": fn.__name__, "verdict": "ERROR", "error": f"{type(exc).__name__}: {exc}"}
            results.append(r)
            print(f"{r['verdict']:15s} {r['case']}")
            if r.get("control", {}).get("fails"):
                for l in r["control"]["fails"]:
                    print(f"                   控制組失敗 {l}")
            if r["verdict"] == "FAIL":
                print(f"                   injected={r.get('injected')}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    out = (Path(args.out) if args.out
           else Path(tempfile.gettempdir()) / "skl05-r04-doc-consistency-results.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"schema_version": "1.0.0", "results": results},
                              ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    ok = sum(1 for r in results if r["verdict"] == "PASS")
    print(f"\n{ok}/{len(results)} 案例通過")
    if args.json:
        print(json.dumps({"results": results}, ensure_ascii=False, indent=2))
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
