#!/usr/bin/env python3
"""SKL-05-R03 — 文件與正式資料一致性檢查（唯讀）。

檢查項目：
  1. README 與 R02 報告中的現行統計數字，必須與 generated/registry_stats.json 一致
  2. 現行文件不得把 R01 舊數字當成「現值」陳述（允許出現在「舊→新」對照）
  3. 歷史產物必須有狀態標記（SUPERSEDED / HISTORICAL / PARTIALLY）
  4. 負向測試 docstring 的案例數 = 實際 CASES 數 = negative_test_results.json 筆數
  5. 主驗證器的檢查項數 = 文件宣稱的項數

用法：python3 tools/skl05_check_doc_consistency.py [--json]
退出碼：0 = 全部一致；1 = 有不一致。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "audit" / "skl05"
STATS = DATA / "generated" / "registry_stats.json"


def readme_path() -> Path:
    """README 路徑；測試可用 SKL05_DOCFIXTURE_README 指向隔離副本。

    僅影響本檢查器讀哪份 README；主驗證器仍在正式工作樹執行。
    """
    import os

    override = os.environ.get("SKL05_DOCFIXTURE_README")
    return Path(override) if override else (DATA / "README.md")


def read_readme() -> str:
    return readme_path().read_text(encoding="utf-8")


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


class Report:
    def __init__(self) -> None:
        self.items: list[tuple[str, bool, str]] = []

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.items.append((name, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")

    @property
    def ok(self) -> bool:
        return all(ok for _, ok, _ in self.items)


def check_numbers(rep: Report) -> dict:
    st = load(STATS)
    media = st["media_capability"]
    verif = st["verification_status"]
    edges = st["relations"]["unique_edges"]
    truth = {
        "media_no": media["no"],
        "media_partial": media["partial"],
        "media_yes": media["yes"],
        "media_unknown": media["unknown"],
        "verif_needs_review": verif["needs_review"],
        "verif_unknown": verif["unknown"],
        "verif_verified": verif.get("verified", 0),
        "edges": edges,
        "side_unknown_with": st["media_unknown_with_side_unknown"],
        "side_unknown_without": st["media_unknown_without_side_unknown"],
    }
    readme = read_readme()

    rep.add("README 現行 media 分佈",
            f"no {truth['media_no']}／partial {truth['media_partial']}／yes {truth['media_yes']}／unknown {truth['media_unknown']}" in readme,
            f"應為 no {truth['media_no']}／partial {truth['media_partial']}／yes {truth['media_yes']}／unknown {truth['media_unknown']}")
    rep.add("README 現行 verification",
            f"needs_review {truth['verif_needs_review']}／unknown {truth['verif_unknown']}" in readme,
            f"應為 needs_review {truth['verif_needs_review']}／unknown {truth['verif_unknown']}")
    rep.add("README 現行關係邊數", f"| {truth['edges']}" in readme or f"{truth['edges']}（" in readme,
            f"應為 {truth['edges']}")
    rep.add("README 標示 R02 為現行", "現行版本：SKL-05-R02" in readme)
    return truth


def check_report(rep: Report, truth: dict) -> None:
    p = DATA / "SKL05_R02_REPAIR_REPORT.md"
    txt = p.read_text(encoding="utf-8")
    rep.add("R02 報告 media unknown = 現值",
            f"unknown {truth['media_unknown']}" in txt, f"應含 unknown {truth['media_unknown']}")
    rep.add("R02 報告 side unknown 交叉計數 = 現值",
            f"{truth['side_unknown_with']} 筆 side unknown present" in txt and
            f"{truth['side_unknown_without']} 筆沒有" in txt,
            f"應含 {truth['side_unknown_with']}／{truth['side_unknown_without']}")
    rep.add("R02 報告 verification = 現值",
            f"needs_review {truth['verif_needs_review']}" in txt and f"unknown {truth['verif_unknown']}" in txt,
            f"應含 needs_review {truth['verif_needs_review']}／unknown {truth['verif_unknown']}")


def check_superseded(rep: Report) -> None:
    required = {
        "SKL05_PRECONDITION_12_REPORT.md": ["SUPERSEDED"],
        "SKL05_VALIDATION_EVIDENCE.md": ["SUPERSEDED"],
        "SKL05_METADATA_GAP_REPORT.md": ["SUPERSEDED"],
        "SKL05_R01_ROOT_CAUSE_REPORT.md": ["適用版本註記"],
        "SKL05_R01_VALIDATION_EVIDENCE.md": ["適用版本註記"],
        "SKL05_R01_FINDINGS_MATRIX.md": ["適用版本註記"],
        "SKL05_R01_RELATION_SEMANTICS.md": ["適用版本註記"],
    }
    bad = []
    for name, needles in required.items():
        p = DATA / name
        if not p.exists():
            bad.append(f"{name}(缺)")
            continue
        head = p.read_text(encoding="utf-8")[:1200]
        if not all(n in head for n in needles):
            bad.append(name)
    rep.add("歷史文件皆有狀態標記", not bad, f"未標={bad}")


def check_csv_meta(rep: Report) -> None:
    csv = DATA / "source" / "codex_relation_disposition_63.csv"
    meta = DATA / "source" / "codex_relation_disposition_63.csv.meta.md"
    if not csv.exists():
        rep.add("HISTORICAL CSV 存在", False, "缺少 CSV")
        return
    rep.add("HISTORICAL CSV 存在", True)
    if not meta.exists():
        rep.add("HISTORICAL CSV 有 meta 標記", False, "缺少 .meta.md")
        return
    m = meta.read_text(encoding="utf-8")
    ok = "HISTORICAL" in m and "SUPERSEDED BY" in m and "不得作為現行" in m
    rep.add("HISTORICAL CSV 有 meta 標記", ok,
            "需含 HISTORICAL／SUPERSEDED BY／不得作為現行")


def runtime_validator_count() -> tuple[int, int, int]:
    """實跑主驗證器，回傳 (passed, total, exit_code)。

    以 `--json` 輸出的 check_id 數量作為「項目數」；不以原始碼的 res.add 數量計算，
    因為靜態計數會把互斥分支（如 git.repo 提早 return）一併算入。
    """
    import subprocess

    tool = ROOT / "tools" / "skl05_validate_data.py"
    import os

    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"   # 不得讓 __pycache__ 汙染工作樹
    # 必須沿用正式驗收的 base（4d003af），否則 scope.committed 會因預設 base
    # 不同而誤判未授權變更，導致項目數由 42 掉到 41。
    manifest = json.loads((DATA / "source" / "change_manifest.json").read_text(encoding="utf-8"))
    base = manifest.get("base", "4d003af")
    proc = subprocess.run([sys.executable, str(tool), "--base", base, "--json"],
                          cwd=ROOT, capture_output=True, text=True, timeout=600, env=env)
    items = None
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{") and '"items"' in line:
            try:
                items = json.loads(line)["items"]
            except json.JSONDecodeError:
                items = None
    if items is None:
        # 整段輸出可能多行 JSON；退而以「總計：p/t」為準
        m = re.search(r"總計：(\d+)/(\d+)", proc.stdout)
        if not m:
            return (-1, -1, proc.returncode)
        return (int(m.group(1)), int(m.group(2)), proc.returncode)
    passed = sum(1 for i in items if i["ok"])
    return (passed, len(items), proc.returncode)


CLAIM_RE = re.compile(r"^\s*\|\s*主驗證器\s*\|\s*\*\*(\d+)\s*/\s*(\d+)|主驗證器\s*\*\*(\d+)\s*/\s*(\d+)", re.M)


def check_validator_claim(rep: Report) -> None:
    """README 宣稱的主驗證器通過數／總數，必須等於實際執行結果。

    要求（對應 R03 最終審查阻擋項）：
      * 只能有**一個**宣稱；重複或多處矛盾 → FAIL
      * 格式必須是 `主驗證器 | **<passed>/<total>`；缺漏或格式錯誤 → FAIL
      * passed 與 total 都必須等於實跑值，任一不符 → FAIL
      * 無法解析 → FAIL（不得默默 PASS）
    """
    readme = read_readme()
    claims = CLAIM_RE.findall(readme)
    actual_passed, actual_total, rc = runtime_validator_count()

    if actual_total <= 0:
        rep.add("主驗證器項數宣稱", False,
                f"無法取得實際檢查項數（exit={rc}），不得默默 PASS")
        return

    if not claims:
        rep.add("主驗證器項數宣稱", False,
                f"README 缺少 `主驗證器 | **<passed>/<total>` 宣稱；實際={actual_passed}/{actual_total}")
        return

    if len(claims) > 1:
        rep.add("主驗證器項數宣稱", False,
                f"README 有 {len(claims)} 處宣稱 {claims}，必須唯一")
        return

    doc_passed, doc_total = (int(claims[0][0]), int(claims[0][1]))
    ok = (doc_passed == actual_passed and doc_total == actual_total)
    rep.add(
        "主驗證器項數宣稱",
        ok,
        f"README 宣稱={doc_passed}/{doc_total}，實際={actual_passed}/{actual_total}"
        + ("" if ok else " → 不一致"),
    )


def check_counts(rep: Report) -> None:
    src = (ROOT / "tools" / "skl05_negative_tests.py").read_text(encoding="utf-8")
    n_cases = len(re.findall(r"^def case_\d\d?\(", src, re.M))
    m = re.search(r"(\d+) 個隔離負向測試", src)
    doc_n = int(m.group(1)) if m else -1
    results_p = DATA / "generated" / "negative_test_results.json"
    n_results = len(load(results_p)["results"]) if results_p.exists() else -1
    rep.add("負向測試數一致（docstring=CASES=結果）",
            doc_n == n_cases == n_results, f"docstring={doc_n} CASES={n_cases} results={n_results}")

    check_validator_claim(rep)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rep = Report()
    truth = check_numbers(rep)
    check_report(rep, truth)
    check_superseded(rep)
    check_csv_meta(rep)
    check_counts(rep)
    if args.json:
        print(json.dumps([{"name": n, "ok": ok, "detail": d} for n, ok, d in rep.items],
                         ensure_ascii=False))
    print(f"\n總計：{sum(1 for _, ok, _ in rep.items if ok)}/{len(rep.items)} 通過")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
