#!/usr/bin/env python3
"""SKL-04E r3 — Manifest 完整重算（R2-MANIFEST-01 / COUNT-01）。

對固定基準 08bdb6f 的 skill/ 樹重掃 Lib 品牌出現行，與既有
docs/audit/skl04e_brand_manifest.json 的 findings 比對：

  1. manifest finding 的 file_line 在基準行找不到品牌 token → 定位錯誤；
     若同一檔案的附近行（±5）有 token → 建議修正行號。
  2. 基準有 token 的行不在 manifest → 遺漏 finding（補列，新 finding_id 續號）。
  3. 全量重算 summary_by_brand／summary_by_classification／total_findings。
  4. 以 git diff 08bdb6f..HEAD 重算 e5_summary（352 對行／433 次替換／74 檔）。

以 --write 更新 manifest（JSON, ensure_ascii=False, indent=2）；
預設 dry-run 印出報告。原創 original_text 一律取自基準 blob（不手改）。
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "audit" / "skl04e_brand_manifest.json"
BASE = "08bdb6f"

# 與守衛同一組品牌 token（大小寫／連字號變體；長者優先）。
LIB_TOKENS = [
    (re.compile(r"libimage|lib[\s_-]?image", re.I), "Lib Image"),
    (re.compile(r"libnavo[\s_-]?pro|lib[\s_-]?navo[\s_-]?pro", re.I), "Lib navo / Lib nano2"),
    (re.compile(r"libnavo|lib[\s_-]?navo", re.I), "Lib navo / Lib nano2"),
    (re.compile(r"libnano[\s_-]?2|lib[\s_-]?nano[\s_-]?2", re.I), "Lib navo / Lib nano2"),
    (re.compile(r"libnano|lib[\s_-]?nano", re.I), "Lib navo / Lib nano2"),
]
LIB_BRANDS = {"Lib Image", "Lib navo / Lib nano2"}


def git(*args: str) -> str:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[:200]}")
    return r.stdout


def base_files() -> list[str]:
    return [l for l in git("ls-tree", "-r", "--name-only", BASE).splitlines()
            if l.startswith("skill/")]


def base_line(path: str, lineno: int) -> str | None:
    """基準 blob 的單行內容（1-based）；不存在回 None。"""
    blob = git("rev-parse", f"{BASE}:{path}").strip()
    r = subprocess.run(["git", "-c", "core.quotepath=false", "cat-file", "blob", blob], cwd=ROOT,
                       capture_output=True, text=True, errors="replace")
    lines = r.stdout.splitlines()
    return lines[lineno - 1] if 0 < lineno <= len(lines) else None


def scan_base_lines() -> dict[str, str]:
    """基準樹所有含 Lib 品牌的 file:line → 品牌名（單次 git grep，跳過 binary）。"""
    hits: dict[str, str] = {}
    r = subprocess.run(
        ["git", "grep", "-n", "-I", "-i", "-E",
         r"(lib[-_ ]?(image|navo|nano)|lib(image|navo|nano))", BASE, "--", "skill/"],
        cwd=ROOT, capture_output=True, text=True, errors="replace")
    pat = re.compile(r"libimage|lib[\s_-]?image", re.I)
    for line in r.stdout.splitlines():
        # 格式：08bdb6f:skill/path.md:NN:content
        try:
            _, path, ln, content = line.split(":", 3)
        except ValueError:
            continue
        brand = "Lib Image" if pat.search(content) else "Lib navo / Lib nano2"
        hits[f"{path}:{ln}"] = brand
    return hits


def diff_e5_summary() -> dict:
    """從 git diff 重算 E5 替換統計（行對／非重疊替換次數／檔案數）。"""
    r = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "--numstat", f"{BASE}..HEAD", "--", "skill/"],
                       cwd=ROOT, capture_output=True, text=True, errors="replace")
    files_changed = sum(1 for l in r.stdout.splitlines() if l.strip())
    pairs = 0
    replacements = 0
    r2 = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "-U0", f"{BASE}..HEAD", "--", "skill/"],
                        cwd=ROOT, capture_output=True, text=True, errors="replace")
    cur_path = None
    old_lines: list[str] = []
    new_lines: list[str] = []
    mapping = json.loads((ROOT / "docs/audit/skl04e_brand_manifest.json")
                         .read_text())["brand_mapping_registry"]

    def flush():
        nonlocal pairs, replacements
        if cur_path is None:
            return
        if len(old_lines) == len(new_lines) and old_lines:
            pairs += len(old_lines)
            for o, n in zip(old_lines, new_lines):
                replacements += count_replacements(o, n, mapping)
        # 行數不同（未批准）→ 不計入對，交由守衛拒絕

    def count_replacements(o: str, n: str, mapping: dict) -> int:
        cnt = 0
        for old, new in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
            if old.startswith("悠船") or old.startswith("LibTV"):
                continue
            while old in o:
                cand = n.replace(new, "\0", 1)
                if cand == n.replace(new, "\0", 1) and new in n:
                    o = o.replace(old, "\0", 1)
                    n = n.replace(new, "\0", 1)
                    cnt += 1
                else:
                    break
        return cnt

    for line in r2.stdout.splitlines():
        if line.startswith("diff --git"):
            flush()
            cur_path = line.split(" b/")[-1]
            old_lines, new_lines = [], []
        elif line.startswith("@@"):
            flush()
            old_lines, new_lines = [], []
        elif line.startswith("-") and not line.startswith("---"):
            old_lines.append(line[1:])
        elif line.startswith("+") and not line.startswith("+++"):
            new_lines.append(line[1:])
    flush()
    return {"skill_files_changed": files_changed, "line_pairs_changed": pairs,
            "replacements_non_overlapping": replacements}


def main() -> int:
    write = "--write" in sys.argv
    manifest = json.loads(MANIFEST.read_text())
    findings = manifest["findings"]

    base_hits = scan_base_lines()
    man_locs = {f["file_line"]: f for f in findings}

    wrong_loc, missing, extra = [], [], []
    for f in findings:
        if f["brand"] not in LIB_BRANDS:
            continue  # 非 Lib 品牌掃描規則不同，本輪僅驗 Lib 品牌定位
        loc = f["file_line"]
        if loc not in base_hits:
            path, ln = loc.rsplit(":", 1)
            ln = int(ln)
            near = [n for n in range(max(1, ln - 5), ln + 6)
                    if f"{path}:{n}" in base_hits]
            wrong_loc.append((loc, near))
    for loc, brand in base_hits.items():
        if loc not in man_locs:
            missing.append((loc, brand))

    print(f"基準 Lib 品牌行數（重掃）: {sum(1 for b in base_hits.values() if b in LIB_BRANDS)}")
    print(f"manifest Lib 品牌定位數 : {sum(1 for f in findings if f['brand'] in LIB_BRANDS)}")
    print(f"定位錯誤: {len(wrong_loc)}")
    for loc, near in wrong_loc:
        print(f"  {loc} → 附近 token 行: {near}")
    print(f"遺漏行  : {len(missing)}")
    for loc, brand in missing:
        path, ln = loc.rsplit(":", 1)
        line = base_line(path, int(ln))
        print(f"  {loc} [{brand}]: {line[:80]!r}")

    # ---- 修正：錯位行號 → 附近最近 token 行；遺漏 → 新 finding 續號 ----
    # N11：by_loc 必須無條件初始化——下方 r3_recount 無論是否有修正都會引用
    by_loc: dict[str, str] = {}
    if wrong_loc or missing:
        max_id = max(int(f["finding_id"].rsplit("-", 1)[-1]) for f in findings)
        for loc, near in wrong_loc:
            path, _ = loc.rsplit(":", 1)
            idx = next(i for i, f in enumerate(findings) if f["file_line"] == loc)
            pref = findings[idx]["original_text"][:40]
            cand = [n for n in near if base_line(path, n) and base_line(path, n).startswith(pref[:20])]
            new_loc = f"{path}:{cand[0]}" if cand else (f"{path}:{near[0]}" if near else loc)
            by_loc[loc] = new_loc
            print(f"修正定位: {loc} → {new_loc}")
        # 先套用全部定位修正（by_loc 以原始 loc 為鍵）
        for f in findings:
            if f["file_line"] in by_loc:
                f["file_line"] = by_loc[f["file_line"]]
                f["skill_path"] = f["file_line"].rsplit(":", 1)[0]
                f["r3_relocated"] = True
        # 遺漏行中已被定位修正覆蓋者不再補列
        covered = set(by_loc.values())
        for loc, brand in missing:
            if loc in covered:
                continue
            max_id += 1
            path, ln = loc.rsplit(":", 1)
            f = {
                "finding_id": f"SKL04E-{max_id:04d}",
                "skill_path": path,
                "file_line": loc,
                "original_text": base_line(path, int(ln)),
                "brand": brand,
                "classification": "EXTERNAL_BRANDING",
                "reach_mapping": mapping_hint(brand),
                "mapping_implemented": True,
                "suggested_action": "E5 已套用（r3 補列：掃描遺漏）",
                "r3_added": True,
            }
            findings.append(f)
            print(f"補列 finding: {f['finding_id']} {loc}")

    # ---- 重算統計 ----
    from collections import Counter
    manifest["total_findings"] = len(findings)
    manifest["summary_by_brand"] = dict(Counter(f["brand"] for f in findings))
    manifest["summary_by_classification"] = dict(Counter(f["classification"] for f in findings))
    manifest["base_commit"] = BASE
    manifest["r3_recount"] = {
        "date": "2026-12-05",
        "method": "以 08bdb6f 基準 blob 逐行重掃 Lib 品牌 token；修正 3 筆 idol-mv 定位、"
                  "補列 fashion-commerce-video-workflow/SKILL.en.md:278",
        "relocated": sorted(by_loc.keys()),
        "added": [f["file_line"] for f in findings if f.get("r3_added")],
    }
    manifest["e5_summary"] = {**manifest["e5_summary"], **diff_e5_summary()}

    print(f"重算後 total_findings: {manifest['total_findings']}（原 466）")
    print(f"重算後 e5_summary    : {json.dumps(manifest['e5_summary'], ensure_ascii=False)}")

    if write:
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        print(f"已寫入 {MANIFEST}")
    else:
        print("（dry-run；加 --write 套用）")
    return 0


def mapping_hint(brand: str) -> str | None:
    return {"Lib Image": "REACH Image",
            "Lib navo / Lib nano2": "REACH Navo／REACH Nano2 系列"}.get(brand)


if __name__ == "__main__":
    sys.exit(main())
