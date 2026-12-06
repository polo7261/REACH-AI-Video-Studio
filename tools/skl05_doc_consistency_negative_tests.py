#!/usr/bin/env python3
"""SKL-05-R03 — 文件一致性檢查器的隔離負向測試（8 案）。

目的：證明 `tools/skl05_check_doc_consistency.py` 的「主驗證器項數宣稱」
守衛會真正比對 README 宣稱值與實跑結果，而不是只檢查數字 > 0。

原本的缺陷（R03 最終審查阻擋項）：
    doc_checks = int(m2.group(1))
    rep.add("主驗證器項數宣稱合理", doc_checks > 0, ...)
把 README 的 42/42 改成 999/42，檢查器仍回報 12/12 PASS。

設計原則：
  * 每案都在 `tempfile.mkdtemp()` 的**隔離副本**執行，不修改正式 README。
  * 先跑一次「未注入」的控制組，確認副本本身是 12/12 PASS；
    控制組失敗 → 標記 INVALID_FIXTURE，不把環境問題誤判為守衛生效。
  * 注入後要求：
      - 檢查器 exit != 0
      - **目標檢查項必須是 FAIL**（以檢查名稱定位，不是看任何 FAIL）
      - 錯誤訊息同時含宣稱值與實際值
  * 只複製檢查器執行所需的最小集合（`tools/`、`docs/audit/skl05/`、`skill/` hardlink）。

用法：
  python3 tools/skl05_doc_consistency_negative_tests.py
  python3 tools/skl05_doc_consistency_negative_tests.py --case 2
  python3 tools/skl05_doc_consistency_negative_tests.py --json

退出碼：0 = 全部案例 PASS。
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
CHECKER = "tools/skl05_check_doc_consistency.py"
README = Path("docs/audit/skl05/README.md")
TARGET_CHECK = "主驗證器項數宣稱"

CLAIM_LINE = re.compile(r"^.*主驗證器.*$", re.M)


def copy_minimal(dst: Path) -> None:
    """以 `git clone --shared` 建立乾淨隔離副本。

    主驗證器需要真實 git repo（且工作樹必須乾淨），因此不能用純目錄複製。
    每個案例各自 clone，互不影響，也不污染正式工作樹。
    """
    subprocess.run(["git", "clone", "-q", "--shared", str(ROOT), str(dst)],
                   check=True, capture_output=True, text=True, timeout=900)


def run_checker(dst: Path) -> tuple[int, list[dict]]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run([sys.executable, CHECKER, "--json"], cwd=dst,
                          capture_output=True, text=True, timeout=900, env=env)
    items: list[dict] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("[") and '"ok"' in line:
            try:
                items = json.loads(line)
            except json.JSONDecodeError:
                pass
    return proc.returncode, items


def target_items(items: list[dict]) -> list[dict]:
    return [i for i in items if i.get("name", "").startswith(TARGET_CHECK)]


def rewrite_readme(path: Path, fn) -> None:
    text = path.read_text(encoding="utf-8")
    path.write_text(fn(text), encoding="utf-8")


def case(name: str, tmp: Path, mutate, *, expect_fail: bool,
         must_mention: tuple[str, ...] = ()) -> dict:
    dst = tmp / name
    copy_minimal(dst)
    readme = dst / README

    ctl_rc, ctl_items = run_checker(dst)
    ctl_target = target_items(ctl_items)
    control_ok = (ctl_rc == 0 and len(ctl_target) == 1 and ctl_target[0]["ok"])
    if not control_ok:
        return {"case": name, "verdict": "INVALID_FIXTURE", "control_ok": False,
                "control": {"exit": ctl_rc, "target": ctl_target},
                "ok": False}

    mutate(readme)
    rc, items = run_checker(dst)
    tgt = target_items(items)
    hit = tgt[0] if tgt else None
    detail = (hit or {}).get("detail", "")

    if expect_fail:
        ok = rc != 0 and hit is not None and hit["ok"] is False and all(m in detail for m in must_mention)
        expected = f"exit!=0 且 {TARGET_CHECK}=FAIL"
    else:
        ok = rc == 0 and hit is not None and hit["ok"] is True
        expected = f"exit=0 且 {TARGET_CHECK}=PASS"

    return {"case": name, "control_ok": True, "control": {"exit": ctl_rc},
            "injected": {"exit": rc, "target": hit}, "expected": expected,
            "ok": ok, "detail": detail}


# --- 8 個案例 -------------------------------------------------------------

def c01_correct(tmp: Path) -> dict:
    """正確 42/42 → PASS（控制組即此情境，改動為 no-op）。"""
    return case("01_correct_42_42", tmp, lambda p: None, expect_fail=False)


def c02_wrong_999(tmp: Path) -> dict:
    """999/42 → FAIL。"""
    def m(p: Path) -> None:
        rewrite_readme(p, lambda t: t.replace("**42/42 PASS**", "**999/42 PASS**", 1))
    return case("02_wrong_passed_999", tmp, m, expect_fail=True,
                must_mention=("999/42", "42/42"))


def c03_wrong_41(tmp: Path) -> dict:
    """41/42 → FAIL。"""
    def m(p: Path) -> None:
        rewrite_readme(p, lambda t: t.replace("**42/42 PASS**", "**41/42 PASS**", 1))
    return case("03_wrong_passed_41", tmp, m, expect_fail=True,
                must_mention=("41/42", "42/42"))


def c04_wrong_total(tmp: Path) -> dict:
    """42/43（總數不符）→ FAIL。"""
    def m(p: Path) -> None:
        rewrite_readme(p, lambda t: t.replace("**42/42 PASS**", "**42/43 PASS**", 1))
    return case("04_wrong_total_43", tmp, m, expect_fail=True,
                must_mention=("42/43", "42/42"))


def c05_missing(tmp: Path) -> dict:
    """缺少宣稱 → FAIL（不得默默 PASS）。"""
    def m(p: Path) -> None:
        rewrite_readme(p, lambda t: CLAIM_LINE.sub("| 主驗證器 | 已通過 |", t, count=1))
    return case("05_missing_claim", tmp, m, expect_fail=True,
                must_mention=("缺少", "42/42"))


def c06_malformed(tmp: Path) -> dict:
    """格式錯誤（無 `/total`）→ FAIL。"""
    def m(p: Path) -> None:
        rewrite_readme(p, lambda t: t.replace("**42/42 PASS**", "**42 PASS**", 1))
    return case("06_malformed_total", tmp, m, expect_fail=True,
                must_mention=("缺少", "42/42"))


def c07_duplicate_conflict(tmp: Path) -> dict:
    """重複且互相矛盾 → FAIL。"""
    def m(p: Path) -> None:
        def f(t: str) -> str:
            return t + "\n| 主驗證器 | **41/42 PASS**（矛盾宣稱） |\n"
        rewrite_readme(p, f)
    return case("07_duplicate_conflict", tmp, m, expect_fail=True,
                must_mention=("2 處",))


def c08_duplicate_same(tmp: Path) -> dict:
    """重複但數字相同 → 仍 FAIL（必須唯一）。"""
    def m(p: Path) -> None:
        def f(t: str) -> str:
            return t + "\n| 主驗證器 | **42/42 PASS**（重複宣稱） |\n"
        rewrite_readme(p, f)
    return case("08_duplicate_same", tmp, m, expect_fail=True,
                must_mention=("2 處",))


CASES = [c01_correct, c02_wrong_999, c03_wrong_41, c04_wrong_total,
         c05_missing, c06_malformed, c07_duplicate_conflict, c08_duplicate_same]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    selected = [fn for fn in CASES
                if args.case is None or int(fn.__name__.split("_")[0][1:]) == args.case]
    tmp = Path(tempfile.mkdtemp(prefix="skl05-docneg-"))
    results = []
    try:
        for fn in selected:
            try:
                r = fn(tmp)
            except Exception as exc:
                r = {"case": fn.__name__, "ok": False,
                     "detail": f"case error: {type(exc).__name__}: {exc}"}
            results.append(r)
            print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['case']}")
            if r.get("control_ok") is False:
                print(f"      INVALID_FIXTURE（控制組未過）: {r.get('control')}")
            elif r.get("detail"):
                print(f"      {r['detail']}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 結果只寫到暫存目錄：本工具不得讓正式工作樹變 dirty，
    # 否則後續 clone 出來的控制組會因 scope.worktree 失敗。
    payload = json.dumps({"schema_version": "1.0.0", "results": results},
                         ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    out_dir = Path(tempfile.mkdtemp(prefix="skl05-docneg-out-"))
    (out_dir / "doc_consistency_negative_test_results.json").write_text(payload, encoding="utf-8")
    print(f"\n結果檔：{out_dir / 'doc_consistency_negative_test_results.json'}")
    if args.json:
        print(json.dumps({"results": results}, ensure_ascii=False, indent=2))
    ok_count = sum(1 for r in results if r["ok"])
    print(f"\n{ok_count}/{len(results)} 案例通過（預期全部為 PASS）")
    return 0 if ok_count == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
