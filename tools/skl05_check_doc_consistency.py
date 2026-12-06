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

    def add(self, name: str, ok: bool, detail: str = "", *, expected: str | None = None,
            actual: str | None = None) -> None:
        """expected/actual 讓 FAIL 可被機器判讀（負向測試依賴）。"""
        self.items.append((name, ok, detail))
        ea = ""
        if not ok and (expected is not None or actual is not None):
            ea = f" [expected={expected} actual={actual}]"
        print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}{ea}")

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


HISTORICAL_REGISTRY = ("skill_capabilities.json", "skill_triggers.json",
                      "skill_conflicts_verified.json")


def check_historical_registry(rep: Report) -> None:
    """R05 registry 契約：三份舊 JSON 必須標記為歷史，且不得被宣稱由 builder 產出。

    檢查：
      1. 每份舊 JSON 都有同名 .meta.md（HISTORICAL／SUPERSEDED BY／不得作為現行）
      2. README 不得把這些檔列為 builder 輸出
      3. README 必須明示 builder 實際輸出為 3＋1 檔
    """
    missing = []
    for name in HISTORICAL_REGISTRY:
        meta = DATA / f"{name}.meta.md"
        if not meta.exists():
            missing.append(f"{name}(缺 meta)")
            continue
        text = meta.read_text(encoding="utf-8")[:1500]
        for needle in ("HISTORICAL", "SUPERSEDED BY", "不得作為"):
            if needle not in text:
                missing.append(f"{name}(缺 {needle})")
                break
    rep.add("舊 Registry JSON 標記為歷史", not missing, f"問題={missing}")

    readme = read_readme()
    claims = []
    # 舊版錯誤契約：把 4 份 JSON 一起列為 builder 產出
    bad_row = re.search(r"^.*由 builder 產出的正式衍生資料.*$", readme, re.M)
    if bad_row and "skill_capabilities" in bad_row.group(0):
        claims.append(bad_row.group(0)[:80])
    rep.add("README 未把舊 JSON 列為 builder 輸出", not claims,
            f"殘留={claims}" if claims else "")

    has_contract = "3＋1" in readme or "3+1" in readme
    rep.add("README 說明 builder 實際輸出 3＋1 檔", has_contract)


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


CLAIM_RE = re.compile(
    r"^\s*\|\s*主驗證器\s*\|\s*\*\*(\d+)\s*/\s*(\d+)"      # 表格列：| 主驗證器 | **42/42
    r"|主驗證器\s*\*\*(\d+)\s*/\s*(\d+)",                       # 行內：主驗證器 **42/42
    re.M,
)
LOOSE_CLAIM_RE = re.compile(r"^\s*\|?\s*主驗證器[^\n]*?\*\*([^*]*?)\*\*", re.M)
# 只有「明確標示為歷史」的措辭才算；不得把 R01/R02/R03 這種版本號當成歷史標記。
HISTORY_MARKERS = ("HISTORICAL", "歷史", "SUPERSEDED", "舊版", "既往", "曾為", "非現行")
# 宣稱所在區塊若自稱為「現行」，即使標題含歷史字樣也不得被略過（R05 反規避）。
CURRENT_MARKERS = ("現行", "CURRENT", "ACTIVE")


def _is_history(text: str) -> bool:
    return any(m in text for m in HISTORY_MARKERS)


NEGATED_CURRENT = ("非現行", "不是現行", "並非現行")


def _is_current(text: str) -> bool:
    """是否自稱現行；「非現行」等否定式不算現行。"""
    stripped = text
    for neg in NEGATED_CURRENT:
        stripped = stripped.replace(neg, "")
    return any(m in stripped for m in CURRENT_MARKERS)


def _heading_chain(readme: str) -> list[tuple[int, str]]:
    """回傳每一行對應的 (行號, 標題鏈字串)。標題鏈 = 所有上層標題串接。"""
    out: list[tuple[int, str]] = []
    stack: list[tuple[int, str]] = []      # (level, text)
    for idx, line in enumerate(readme.splitlines(), 1):
        st = line.lstrip()
        if st.startswith("#"):
            level = len(st) - len(st.lstrip("#"))
            stack = [x for x in stack if x[0] < level]
            stack.append((level, st))
            out.append((idx, " / ".join(t for _, t in stack)))
        else:
            out.append((idx, " / ".join(t for _, t in stack)))
    return out


def find_current_claims(readme: str) -> tuple[list[tuple[str, str]], list[str]]:
    """回傳 (strict, malformed)，只取**現行**宣稱。

    R05 修復（Codex R04 阻擋項）：舊版只要該行或最近標題含任一歷史 marker 就略過，
    因此「999/42 + HISTORICAL」可被當成歷史而逃檢。現行規則：

      1. 該行或其所屬完整標題鏈自稱「現行／CURRENT／ACTIVE」→ **一律視為現行**
         （歷史字樣與現行標籤矛盾時 fail closed，不略過）
      2. 否則，該行或標題鏈含歷史 marker → 視為歷史，略過
      3. 其餘 → 現行

    合法的歷史記錄（整段在歷史標題下、且未自稱現行）仍正常保留。
    """
    strict: list[tuple[str, str]] = []
    malformed: list[str] = []
    chain = {idx: h for idx, h in _heading_chain(readme)}
    for idx, line in enumerate(readme.splitlines(), 1):
        if "主驗證器" not in line:
            continue
        context = chain.get(idx, "")
        nearest = context.split(" / ")[-1] if context else ""
        # 現行標籤只看「最近一層標題」與該行本身；整條標題鏈常含文件的現行/歷史
        # 混合字樣，拿來判定會誤殺合法歷史段。
        if not (_is_current(nearest) or _is_current(line)):
            if _is_history(nearest) or _is_history(line):
                continue
        m = CLAIM_RE.search(line)
        if m:
            g = [x for x in m.groups() if x is not None]
            strict.append((g[0], g[1]))
            continue
        loose = LOOSE_CLAIM_RE.search(line)
        if loose:
            malformed.append(loose.group(1).strip())
    return strict, malformed


def check_validator_claim(rep: Report) -> None:
    """README 的**現行**主驗證器通過數／總數，必須等於實跑結果。

    對應 R03 最終審查阻擋項（誤把 999/42 判為 PASS）：
      * 必須有且只有一個現行宣稱；重複或互相矛盾 → FAIL
      * 必須可解析為 `<passed>/<total>`；缺值或格式錯 → FAIL
      * passed 與 total 各自都要等於實跑值 → 任一不符即 FAIL
      * 明確標記為歷史的數字（HISTORICAL／SUPERSEDED／舊版／R01–R03…）不參與判定
      * 取不到實跑值 → FAIL（不得默默 PASS）
      * FAIL 時輸出 expected 與 actual
    """
    readme = read_readme()
    strict, malformed = find_current_claims(readme)
    actual_passed, actual_total, rc = runtime_validator_count()
    actual = f"{actual_passed}/{actual_total}"

    if actual_total <= 0:
        rep.add("主驗證器項數宣稱", False,
                f"無法取得實際檢查項數（exit={rc}），不得默默 PASS", expected="<實跑值>", actual="<不可得>")
        return

    if malformed:
        rep.add("主驗證器項數宣稱", False,
                f"現行宣稱缺少可解析的 passed/total：{malformed}",
                expected=actual, actual=";".join(malformed))
        return

    if not strict:
        rep.add("主驗證器項數宣稱", False,
                f"README 缺少現行 `| 主驗證器 | **<passed>/<total>` 宣稱",
                expected=actual, actual="<missing>")
        return

    distinct = sorted(set(strict))
    if len(distinct) > 1:
        rep.add("主驗證器項數宣稱", False,
                f"README 有 {len(strict)} 處現行宣稱且互相矛盾：{distinct}",
                expected=actual, actual=" / ".join(f"{a}/{b}" for a, b in strict))
        return

    doc_passed, doc_total = int(strict[0][0]), int(strict[0][1])
    problems = []
    if doc_passed != actual_passed:
        problems.append(f"passed 宣稱 {doc_passed} ≠ 實際 {actual_passed}")
    if doc_total != actual_total:
        problems.append(f"total 宣稱 {doc_total} ≠ 實際 {actual_total}")
    rep.add(
        "主驗證器項數宣稱",
        not problems,
        f"README 宣稱={doc_passed}/{doc_total}，實際={actual}"
        + ("；" + "；".join(problems) if problems else ""),
        expected=actual,
        actual=f"{doc_passed}/{doc_total}",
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
    check_historical_registry(rep)
    check_csv_meta(rep)
    check_counts(rep)
    if args.json:
        print(json.dumps([{"name": n, "ok": ok, "detail": d} for n, ok, d in rep.items],
                         ensure_ascii=False))
    print(f"\n總計：{sum(1 for _, ok, _ in rep.items if ok)}/{len(rep.items)} 通過")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
