#!/usr/bin/env python3
"""SKL-05-R01 — 20 個隔離負向測試（validator negative cases）。

設計原則：
  * 每個案例都在**暫存副本**（tempfile.mkdtemp）中執行，不污染正式工作樹或 skill/。
  * 每個案例都執行 `tools/skl05_validate_data.py`（或等價的檢查函式），
    並要求**退出碼 1 且出現該案例對應的錯誤訊息**； bukan 「程式沒崩潰」。
  * 某些案例需要改動 Git 樹（例如已 commit 的越權檔案），
    會在暫存目錄初始化一個假的 git repo，並把「data / generated / tools」複製進去。
  * 結果寫入 stdout，也存到 `docs/audit/skl05/SKL05_R01_NEGATIVE_TEST_RESULTS.json`。

用法：
  python3 tools/skl05_negative_tests.py             # 執行全部 20 個案例
  python3 tools/skl05_negative_tests.py --json       # 同時輸出 JSON 摘要
  python3 tools/skl05_negative_tests.py --case 3     # 只跑單一案例
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "skl05_validate_data.py"
SYSTEM_PY = str(Path(sys.executable))
EXIT_EXPECT = 1

# ---------------------------------------------------------------------------
# 輔助
# ---------------------------------------------------------------------------


def copy_project(dst: Path) -> None:
    """把驗證所需的最小集合複製到暫存目錄；不複製整個 repo（skill/ 用 hardlink 節省空間）。"""
    (dst / "docs" / "audit" / "skl05").mkdir(parents=True, exist_ok=True)
    (dst / "tools").mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "docs" / "audit" / "skl05", dst / "docs" / "audit" / "skl05", dirs_exist_ok=True)
    shutil.copy2(TOOL, dst / "tools" / "skl05_validate_data.py")
    shutil.copy2(ROOT / "tools" / "skl05_build_registry.py", dst / "tools" / "skl05_build_registry.py")
    # skill/ 用 hardlink 複製（節省空間、且不改原檔）
    if not (dst / "skill").exists():
        (dst / "skill").mkdir()
        for cat in (ROOT / "skill").iterdir():
            (dst / "skill" / cat.name).mkdir(exist_ok=True)
            for skilldir in cat.iterdir():
                target = dst / "skill" / cat.name / skilldir.name
                target.mkdir(exist_ok=True)
                for f in skilldir.iterdir():
                    try:
                        (target / f.name).hardlink_to(f)
                    except OSError:
                        if f.is_file():
                            shutil.copy2(f, target / f.name)


def git(dst: Path, *args: str) -> str:
    r = subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=t@t", *args], cwd=dst,
                       capture_output=True, text=True)
    return r.stdout


def init_repo(dst: Path) -> str:
    """初始化暫存 repo 並回傳 fixture base commit（所有案例的 base 都是它）。

    驗證器必須接受明確的 --base／--candidate；暫存 repo 內不存在 a1fb154，
    因此任何案例都不得依賴預設 base。
    """
    if (dst / ".git").exists():
        shutil.rmtree(dst / ".git")
    git(dst, "init", "-q")
    git(dst, "add", "-A")
    git(dst, "commit", "-qm", "fixture base")
    return git(dst, "rev-parse", "HEAD").strip()


def write(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")


def run_validator(dst: Path, *args: str) -> tuple[int, str]:
    r = subprocess.run([SYSTEM_PY, str(dst / "tools" / "skl05_validate_data.py"), *args],
                       cwd=dst, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def fail_lines(out: str) -> list[str]:
    return [l for l in out.splitlines() if l.startswith("FAIL")]


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def patch_decisions(dst: Path, fn) -> None:
    """fn(dec) -> None 就地修改 review_decisions.json。"""
    p = dst / "docs" / "audit" / "skl05" / "source" / "review_decisions.json"
    dec = load_json(p)
    fn(dec)
    save_json(p, dec)


def patch_registry(dst: Path, fn) -> None:
    """fn(stats) -> None 就地修改 registry_stats.json。"""
    p = dst / "docs" / "audit" / "skl05" / "generated" / "registry_stats.json"
    st = load_json(p)
    fn(st)
    save_json(p, st)


def rebuild_registry(dst: Path) -> None:
    """注入 decisions 之後必須重建衍生資料，否則驗證器讀到的是舊 registry。"""
    subprocess.run([SYSTEM_PY, str(dst / "tools" / "skl05_build_registry.py")],
                   cwd=dst, capture_output=True, text=True, timeout=300)


def expect_fail(name: str, dst: Path, need_re: str, base: str | None = None,
                rebuild: bool = True) -> dict:
    """base 預設為暫存 repo 的第一個 commit（不是 a1fb154）。

    rebuild=True 時，先由（可能已被篡改的）review_decisions.json 重建衍生資料，
    確保驗證器看到的是注入後的狀態，而不是舊 registry。
    """
    if base is None and (dst / ".git").exists():
        first = git(dst, "rev-list", "--max-parents=0", "HEAD").strip().splitlines()
        base = first[0] if first else None
    if rebuild and (dst / "tools" / "skl05_build_registry.py").exists():
        rebuild_registry(dst)
    rc, out = (run_validator(dst, "--base", base, "--candidate", "HEAD") if base else run_validator(dst))
    ok = rc == EXIT_EXPECT and re.search(need_re, out) is not None
    return {"case": name, "exit": rc, "ok": ok, "matched": re.search(need_re, out).group(0) if re.search(need_re, out) else None,
            "snippet": out.strip().splitlines()[:4]}


# ---------------------------------------------------------------------------
# 20 個案例
# ---------------------------------------------------------------------------


def case_01_committed_scope(tmp: Path) -> dict:
    """已提交的越權變更：建立 base commit 後，再 commit 一個 app.py 變更。

    驗證器必須因「變更不在 change_manifest / 禁區」而 fail；
    若因「base 不可解析」而 fail，屬假陽性，不算通過。
    """
    dst = tmp / "c01"
    copy_project(dst)
    init_repo(dst)
    base = git(dst, "rev-parse", "HEAD").strip()
    write(dst / "app.py", "print('tampered')\n")
    git(dst, "add", "-A")
    git(dst, "commit", "-qm", "tamper app.py")
    rc, out = run_validator(dst, "--base", base, "--candidate", "HEAD")
    fails = fail_lines(out)
    hit = next((l for l in fails if re.search(r"\[scope\] 已 commit 的變更全部在 change_manifest", l)), None)
    ok = rc == 1 and hit is not None
    return {"case": "01_committed_scope", "exit": rc, "ok": ok, "matched": hit,
            "fails": fails[:6], "snippet": fails[:6]}


def case_02_uncommitted_scope(tmp: Path) -> dict:
    """未提交的越權變更：把 app.py 改成 dirty。"""
    dst = tmp / "c02"
    copy_project(dst)
    init_repo(dst)
    write(dst / "app.py", "print('dirty')\n")
    return expect_fail("02_uncommitted_scope", dst, r"\[scope\] 工作樹乾淨")


def case_03_skill_body_modified(tmp: Path) -> dict:
    """Skill 正文遭修改（hash 不符）。"""
    dst = tmp / "c03"
    copy_project(dst)
    init_repo(dst)
    p = dst / "skill" / "MV音樂" / "idol-mv" / "SKILL.md"
    p.unlink()  # 先解除 hardlink 再寫，避免改到原檔
    write(p, p.read_text(encoding="utf-8", errors="replace") + "\n<!-- tampered -->\n") if p.exists() else write(p, "tampered\n")
    return expect_fail("03_skill_body_modified", dst, r"\[integrity\] 逐檔 hash 與 SKL-04E 核准清單一致")


def case_04_skill_renamed_or_deleted(tmp: Path) -> dict:
    """Skill 檔案遭重新命名或刪除。"""
    dst = tmp / "c04"
    copy_project(dst)
    init_repo(dst)
    src = dst / "skill" / "MV音樂" / "idol-mv" / "SKILL.md"
    if src.exists():
        src.unlink()
    return expect_fail("04_skill_renamed_or_deleted", dst, r"\[integrity\] 297 個 Skill 路徑集合一致|\[integrity\] 逐檔 hash")


def case_05_duplicate_skill_id(tmp: Path) -> dict:
    """重複 Skill ID。"""
    dst = tmp / "c05"
    copy_project(dst)
    init_repo(dst)
    patch_decisions(dst, lambda d: None)
    # 直接用 extract.json 注入重複 ID（extract 是唯一來源）
    ex = load_json(dst / "docs" / "audit" / "skl05" / "source" / "extract.json")
    ex["skills"].append(dict(ex["skills"][0]))
    save_json(dst / "docs" / "audit" / "skl05" / "source" / "extract.json", ex)
    return expect_fail("05_duplicate_skill_id", dst, r"\[coverage\] Skill ID 唯一")


def case_06_missing_skill(tmp: Path) -> dict:
    """缺漏 Skill。"""
    dst = tmp / "c06"
    copy_project(dst)
    init_repo(dst)
    ex = load_json(dst / "docs" / "audit" / "skl05" / "source" / "extract.json")
    ex["skills"] = ex["skills"][:-1]
    save_json(dst / "docs" / "audit" / "skl05" / "source" / "extract.json", ex)
    return expect_fail("06_missing_skill", dst, r"\[coverage\] 297 個 Skill 覆蓋")


def case_07_fake_source_hash(tmp: Path) -> dict:
    """偽造來源 Hash。"""
    dst = tmp / "c07"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        dec["skills"]["idol-mv"]["source_hash"] = "sha256:" + "0" * 64
    patch_decisions(dst, f)
    return expect_fail("07_fake_source_hash", dst, r"\[integrity\] 逐檔 hash 與 SKL-04E 核准清單一致")


def case_08_wrong_evidence_line(tmp: Path) -> dict:
    """錯誤原文行號。"""
    dst = tmp / "c08"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        ev = dec["skills"]["idol-mv"]["media_evidence"][0]
        ev["line"] = 99999
    patch_decisions(dst, f)
    return expect_fail("08_wrong_evidence_line", dst, r"\[evidence\] 全部證據逐字回指")


def case_09_quote_mismatch(tmp: Path) -> dict:
    """原文引文不符。"""
    dst = tmp / "c09"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        dec["skills"]["idol-mv"]["media_evidence"][0]["quote"] = "這段文字不在原文中"
    patch_decisions(dst, f)
    return expect_fail("09_quote_mismatch", dst, r"\[evidence\] 全部證據逐字回指")


def case_10_missing_edge_target(tmp: Path) -> dict:
    """不存在的關係目標。"""
    dst = tmp / "c10"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        dec["edges"][0]["to"] = "does-not-exist-skill"
    patch_decisions(dst, f)
    return expect_fail("10_missing_edge_target", dst, r"\[relations\] (關係目標存在且型別合法|edges\[0\]\.[a-z]+ 目標存在|edges\[0\]\.type 合法)")


def case_11_illegal_relation_type(tmp: Path) -> dict:
    """非法關係型別。"""
    dst = tmp / "c11"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        dec["edges"][0]["type"] = "supersedes"  # 未定義
    patch_decisions(dst, f)
    return expect_fail("11_illegal_relation_type", dst, r"\[relations\] (關係目標存在且型別合法|edges\[0\]\.[a-z]+ 目標存在|edges\[0\]\.type 合法)")


def case_12_missing_required_field(tmp: Path) -> dict:
    """缺少必要欄位。"""
    dst = tmp / "c12"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        del dec["skills"]["idol-mv"]["media_capability"]
    patch_decisions(dst, f)
    return expect_fail("12_missing_required_field", dst, r"\[schema\] skill_schema 完整驗證")


def case_13_wrong_field_type(tmp: Path) -> dict:
    """欄位型別錯誤。"""
    dst = tmp / "c13"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        dec["skills"]["idol-mv"]["media_capability"] = 42
    patch_decisions(dst, f)
    return expect_fail("13_wrong_field_type", dst, r"\[schema\] skill_schema 完整驗證")


def case_14_unknown_marked_verified(tmp: Path) -> dict:
    """unknown 被標記 verified（狀態轉換非法）。"""
    dst = tmp / "c14"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        for sid, d in dec["skills"].items():
            if d["verification_status"] == "unknown":
                d["verification_status"] = "verified"
                d["needs_review_fields"] = []
                break
    patch_decisions(dst, f)
    return expect_fail("14_unknown_marked_verified", dst, r"\[state\] 狀態轉換合法")


def case_15_needs_review_marked_verified(tmp: Path) -> dict:
    """needs_review 被錯誤放行。"""
    dst = tmp / "c15"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        dec["skills"]["idol-mv"]["verification_status"] = "verified"
        # 故意保留 needs_review_fields
    patch_decisions(dst, f)
    return expect_fail("15_needs_review_marked_verified", dst, r"\[state\] 狀態轉換合法")


def case_16_verified_without_evidence(tmp: Path) -> dict:
    """無有效審查證據卻標記 verified。"""
    dst = tmp / "c16"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        d = dec["skills"]["idol-mv"]
        # 讓它「沒有審查證據」：清空 media_evidence，但 media_capability 仍為 yes/partial
        d["media_evidence"] = []
        d["verification_status"] = "verified"
        d["needs_review_fields"] = []
    patch_decisions(dst, f)
    return expect_fail("16_verified_without_evidence", dst, r"\[state\] verified 皆有對應審查證據|\[state\] verified 且具媒體能力者皆有 media_evidence")


def case_17_dependency_cycle(tmp: Path) -> dict:
    """依賴循環。"""
    dst = tmp / "c17"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        base = dec["edges"][0]
        dec["edges"].append({
            "from": base["to"], "to": base["from"], "type": "prerequisite",
            "evidence": dict(base["evidence"]),
        })
    patch_decisions(dst, f)
    return expect_fail("17_dependency_cycle", dst, r"\[relations\] 已建模依賴無循環")


def case_18_stats_mismatch(tmp: Path) -> dict:
    """統計報告與 JSON 不一致。"""
    dst = tmp / "c18"
    copy_project(dst)
    init_repo(dst)
    patch_registry(dst, lambda s: s.__setitem__("total_skills", 999))
    return expect_fail("18_stats_mismatch", dst, r"\[stats\] registry 與 generated/ 一致")


def case_19_duplicate_relation_edge(tmp: Path) -> dict:
    """重複關係邊。"""
    dst = tmp / "c19"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        dec["edges"].append(dict(dec["edges"][0]))
    patch_decisions(dst, f)
    return expect_fail("19_duplicate_relation_edge", dst, r"\[relations\] 無重複邊")


def case_20_unknown_side_effect_executable(tmp: Path) -> dict:
    """未知副作用被標記為可自動執行。"""
    dst = tmp / "c20"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        # 找一個 side_effects.unknown=present 的 Skill，強制 verified 且 needs_review_fields 清空
        for sid, d in dec["skills"].items():
            if d["side_effects"]["unknown"] == "present":
                d["verification_status"] = "verified"
                d["needs_review_fields"] = []
                d["media_capability"] = "no"
                d["execution_type"] = "atomic"
                break
    patch_decisions(dst, f)
    return expect_fail("20_unknown_side_effect_executable", dst, r"\[state\] 狀態轉換合法")


def case_21_verified_without_human_review(tmp: Path) -> dict:
    """verified 卻沒有 human_review 簽核。"""
    dst = tmp / "c21"
    copy_project(dst)
    init_repo(dst)
    def f(dec):
        d = dec["skills"]["image-hd-remaster"]
        d["verification_status"] = "verified"
        d["needs_review_fields"] = []
        d.pop("human_review", None)
    patch_decisions(dst, f)
    return expect_fail("21_verified_without_human_review", dst,
                       r"\[state\] verified 皆有有效人工審查紀錄|\[state\] 狀態轉換合法")


CASES = [
    (21, case_21_verified_without_human_review),
    (1, case_01_committed_scope), (2, case_02_uncommitted_scope),
    (3, case_03_skill_body_modified), (4, case_04_skill_renamed_or_deleted),
    (5, case_05_duplicate_skill_id), (6, case_06_missing_skill),
    (7, case_07_fake_source_hash), (8, case_08_wrong_evidence_line),
    (9, case_09_quote_mismatch), (10, case_10_missing_edge_target),
    (11, case_11_illegal_relation_type), (12, case_12_missing_required_field),
    (13, case_13_wrong_field_type), (14, case_14_unknown_marked_verified),
    (15, case_15_needs_review_marked_verified), (16, case_16_verified_without_evidence),
    (17, case_17_dependency_cycle), (18, case_18_stats_mismatch),
    (19, case_19_duplicate_relation_edge), (20, case_20_unknown_side_effect_executable),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    selected = [(n, fn) for n, fn in CASES if args.case is None or args.case == n]
    tmp = Path(tempfile.mkdtemp(prefix="skl05-neg-"))
    results = []
    try:
        for n, fn in selected:
            try:
                r = fn(tmp)
            except Exception as e:  # 案例本身出錯 → 記錄失敗
                r = {"case": f"{n:02d}", "exit": -1, "ok": False, "matched": None,
                     "snippet": [f"case error: {type(e).__name__}: {e}"]}
            results.append(r)
            status = "PASS" if r["ok"] else "FAIL"
            print(f"{status}  {r['case']}: exit={r['exit']} matched={r['matched']!r}")
            for line in r.get("snippet", []):
                print(f"      {line}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    out = ROOT / "docs" / "audit" / "skl05" / "generated" / "negative_test_results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    save_json(out, {"schema_version": "1.0.0", "results": results})
    if args.json:
        print(json.dumps({"results": results}, ensure_ascii=False, indent=2))
    ok_count = sum(1 for r in results if r["ok"])
    print(f"\n{ok_count}/{len(results)} 案例通過（預期全部為 PASS）")
    return 0 if ok_count == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
