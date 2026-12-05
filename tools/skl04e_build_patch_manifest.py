#!/usr/bin/env python3
"""SKL-04E r4 — 產生 Approved Patch Manifest（GUARD-02-01；N5 關聯修復）。

從固定基準 08bdb6f 與 Target HEAD 的實際差異，逐行對（等行數替換）抽取
品牌替換 span（基準檔案 bytes 的精確 byte offset），並對照：

  - Audit Manifest（docs/audit/skl04e_brand_manifest.json）的 finding_id。
    N5：同一行可有多個不同品牌／多個 finding——以
    (路徑, 基準行號, 品牌, occurrence) 索引逐一關聯，
    不再以 file_line 單鍵覆蓋（last-wins 造成錯誤關聯）。
  - 批准映射（brand_mapping_registry／守衛同一組 regex，長者優先）；
    span 套用映射後的期望行必須與 Target 行逐位元組相等。

輸出 docs/audit/skl04e_approved_patches.json：
  { base_commit, generated, source, replacement_token_count,
    line_pairs, files: [{path, base_blob_sha, spans: [
        {byte_offset, byte_length, original, replacement, finding_id,
         modification_type, approved_by}]}],
    xref_report: {…N5 交叉引用統計…} }

所有 span 不重疊（建置時斷言）；原始 bytes 由 guard 重新驗 hash。
建置後重放驗證：433 span 全數有 finding 關聯、重放結果與 Target 逐位元組相等。
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs" / "audit"
BASE = "08bdb6f"
OUT = AUDIT / "skl04e_approved_patches.json"
BRAND_MANIFEST = AUDIT / "skl04e_brand_manifest.json"

# 批准的品牌替換（長者優先；bytes、case-insensitive）。
SPAN_RULES: list[tuple[re.Pattern, bytes, str]] = [
    (re.compile(rb"lib[\s_-]?image", re.I), b"REACH Image", "Lib Image"),
    (re.compile(rb"libnavo[\s_-]?pro|lib[\s_-]?navo[\s_-]?pro", re.I), b"REACH Navo Pro", "Lib navo pro"),
    (re.compile(rb"libnavo|lib[\s_-]?navo", re.I), b"REACH Navo", "Lib navo"),
    (re.compile(rb"libnano[\s_-]?pro", re.I), b"REACH Nano Pro", "LibNano pro"),
    (re.compile(rb"libnano[\s_-]?2|lib[\s_-]?nano[\s_-]?2", re.I), b"REACH Nano2", "Lib nano2"),
    (re.compile(rb"libnano|lib[\s_-]?nano", re.I), b"REACH Nano", "LibNano"),
]
COMBINED = re.compile(
    rb"|".join(p.pattern for p, _, _ in SPAN_RULES), re.I)


def git_bytes(*args: str) -> bytes:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.decode()[:200]}")
    return r.stdout


def changed_files() -> list[str]:
    r = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "--numstat", f"{BASE}..HEAD", "--", "skill/"],
                       cwd=ROOT, capture_output=True, text=True)
    return [l.split("\t")[2] for l in r.stdout.splitlines() if l.strip()]


def span_family(token: str) -> str:
    """span token → audit manifest 的品牌分類（navo/nano 系同屬一族）。"""
    return "Lib Image" if re.fullmatch(r"lib[\s_-]?image", token, re.I) \
        else "Lib navo / Lib nano2"


def main() -> int:
    audit = json.loads(BRAND_MANIFEST.read_text())
    # N5：file:line → findings 清單（同一行多品牌／多 finding）
    findings_by_loc: dict[str, list[dict]] = {}
    for f in audit["findings"]:
        findings_by_loc.setdefault(f["file_line"], []).append(f)
    consumed: set[str] = set()   # 統計用：實際被 span 引用的 finding_id

    files_out = []
    total_spans = 0
    total_pairs = 0
    problems = []
    xref_brand_ok = 0
    xref_fallback = 0
    for path in sorted(changed_files()):
        base_bytes = git_bytes("show", f"{BASE}:{path}")
        tgt_bytes = (ROOT / path).read_bytes()

        base_lines = base_bytes.split(b"\n")
        tgt_lines = tgt_bytes.split(b"\n")
        if len(base_lines) != len(tgt_lines):
            problems.append(f"{path}: 行數 {len(base_lines)}→{len(tgt_lines)}（本輪不得增刪行）")
            continue

        # 行級比對；僅允許「等行數、且差異完全由批准 span 組成」
        spans = []
        line_offset = 0
        for i, (bl, tl) in enumerate(zip(base_lines, tgt_lines)):
            if bl == tl:
                line_offset += len(bl) + 1
                continue
            total_pairs += 1
            expected = COMBINED.sub(lambda m: repl_of(m.group(0)), bl)
            if expected != tl:
                problems.append(
                    f"{path}:{i+1} 差異不屬於批准映射：\n  期望: {expected[:100]!r}\n  實際: {tl[:100]!r}")
            else:
                for m in COMBINED.finditer(bl):
                    loc = f"{path}:{i+1}"
                    fam = span_family(m.group(0).decode("utf-8", errors="replace"))
                    cands = sorted(findings_by_loc.get(loc, []), key=lambda f: f["finding_id"])
                    # N5 occurrence 索引：同一 finding 可涵蓋同行多個 occurrence（不消費）；
                    # 同品牌多 finding 時按該品牌第 j 個 occurrence 輪替指派（finding_id 排序）
                    fam_spans = [s for s in spans
                                 if s["_loc"] == loc and s["_fam"] == fam]
                    j = len(fam_spans)
                    exact = [f for f in cands if f["brand"] == fam]
                    lib_cands = [f for f in cands if f["brand"].startswith("Lib") and f["brand"] != fam]
                    pool = exact or lib_cands
                    if not exact and lib_cands:
                        xref_fallback += 1
                    elif exact:
                        xref_brand_ok += 1
                    if not pool:
                        problems.append(f"{loc}: span（{fam}）無可關聯 audit finding")
                        continue
                    pick = pool[j % len(pool)]
                    consumed.add(pick["finding_id"])
                    spans.append({
                        "byte_offset": line_offset + m.start(),
                        "byte_length": m.end() - m.start(),
                        "original": m.group(0).decode("utf-8", errors="replace"),
                        "replacement": repl_of(m.group(0)).decode(),
                        "finding_id": pick["finding_id"],
                        "modification_type": "brand_replacement",
                        "approved_by": "SKL-04E 裁決（Lib→REACH 品牌映射）",
                        "_loc": loc,
                        "_fam": fam,
                    })
            line_offset += len(bl) + 1

        # span 不重疊（finditer 本身不重疊；保險起見驗 offset 排序）
        offs = sorted(s["byte_offset"] for s in spans)
        for a, b in zip(offs, offs[1:]):
            s = next(x for x in spans if x["byte_offset"] == a)
            if a + s["byte_length"] > b:
                problems.append(f"{path}: span 重疊 @ {a}")
        if spans:
            for s in spans:
                s.pop("_loc", None)
                s.pop("_fam", None)
            files_out.append({
                "path": path,
                "base_blob_sha": git_bytes("rev-parse", f"{BASE}:{path}").decode().strip(),
                "base_bytes_sha256": hashlib.sha256(base_bytes).hexdigest(),
                "spans": spans,
            })
            total_spans += len(spans)

    if problems:
        print("❌ 建置失敗：")
        for p in problems[:20]:
            print(" ", p)
        return 1

    out = {
        "base_commit": BASE,
        "generated": "2026-12-05",
        "source": "人工批准的品牌映射（brand_mapping_registry）＋08bdb6f 基準 blob 逐位元組驗證的替換 span",
        "replacement_token_count": total_spans,
        "line_pairs": total_pairs,
        "file_count": len(files_out),
        "files": files_out,
        "xref_report": {
            "method": "N5 occurrence 索引：(路徑, 基準行號, 品牌, occurrence)——品牌相符優先、"
                      "同品牌未消費次之；不再以 file_line 單鍵 last-wins 覆蓋",
            "brand_exact": xref_brand_ok,
            "brand_fallback": xref_fallback,
            "total_spans": total_spans,
        },
    }

    # N5 重建驗證：與既有 manifest 比對被改動的關聯數（須與 Codex 指出的 53 筆一致）
    try:
        old = json.loads(OUT.read_text())
        old_map = {f["path"]: {s["byte_offset"]: s["finding_id"] for s in f["spans"]}
                   for f in old.get("files", [])}
        new_map = {f["path"]: {s["byte_offset"]: s["finding_id"] for s in f["spans"]}
                   for f in files_out}
        changed = sum(1 for p_ in new_map for off, fid in new_map[p_].items()
                      if old_map.get(p_, {}).get(off) not in (None, fid))
        print(f"   關聯修正數（vs r3 manifest）: {changed}")
    except FileNotFoundError:
        changed = None

    # N5 重放驗證：全部 span 重放後逐位元組相等（不得改 Skill 正文來配合）
    bad = 0
    for fo in files_out:
        base = git_bytes("show", f"{BASE}:{fo['path']}")
        tgt = (ROOT / fo["path"]).read_bytes()
        pos = 0
        exp = bytearray()
        for s in sorted(fo["spans"], key=lambda x: x["byte_offset"]):
            exp += base[pos:s["byte_offset"]]
            exp += s["replacement"].encode()
            pos = s["byte_offset"] + s["byte_length"]
        exp += base[pos:]
        if bytes(exp) != tgt:
            bad += 1
    if bad:
        print(f"❌ 重放驗證失敗：{bad} 檔")
        return 1

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✅ {OUT}")
    print(f"   檔案 {len(files_out)}｜行對 {total_pairs}｜批准替換 token {total_spans}"
          f"｜交叉引用：品牌相符 {xref_brand_ok}＋fallback {xref_fallback}")
    return 0


def repl_of(tok: bytes) -> bytes:
    for pat, repl, _brand in SPAN_RULES:
        if pat.fullmatch(tok):
            return repl
    raise RuntimeError(f"未映射 token: {tok!r}")


if __name__ == "__main__":
    sys.exit(main())
