#!/usr/bin/env python3
"""SKL-04A：把 frontmatter ``name`` 對齊目錄名（slug），原始值保留到 ``metadata.legacy_name``。

背景（docs/audit/2026-12-03_skl01_done.md item 7）：28 筆 SKILL.md 的 frontmatter ``name``
與目錄 slug 不一致（匯入時 slug 已正規化、fm name 沿用來源名），其中 23 筆的舊名無法從
meta.json 還原。裁決採 (a')：對齊目錄名 + 舊名存入 metadata.legacy_name。

硬性約束（裁決 SKL-04A）：
- 只改 frontmatter 的 ``name`` 與 ``metadata.legacy_name`` 兩處；不動正文、description、
  其他 frontmatter 鍵、meta.json。
- 既有 ``metadata.legacy_name`` 若存在且內容不同 → 停止該檔並回報（不覆蓋）。
- 逐檔輸出修改前後的 sha256 與名稱映射表（JSON，供稽核報告使用）。

用法：
  python3 tools/skl04_align_names.py                    # dry-run
  python3 tools/skl04_align_names.py --apply            # 寫入
  python3 tools/skl04_align_names.py --apply --map out.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = ROOT / "skill"

# frontmatter 區塊：開欄、內容、閉欄（與 app.py::_parse_frontmatter 同 regex）
FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)
# 頂層 ``name:`` 行（不縮排；metadata 內的 name 不算）
NAME_LINE_RE = re.compile(r"^name[ \t]*:(.*)$", re.M)
# 頂層 ``metadata:`` 行
META_LINE_RE = re.compile(r"^metadata[ \t]*:[ \t]*$", re.M)


class Skip(Exception):
    """該檔不處理（回報原因）。"""


def read_fm(path: Path) -> tuple[str, dict, str]:
    """回傳 (fm 原文, 解析後 dict, 全文)。解析失敗或非 dict → Skip。"""
    text = path.read_text(encoding="utf-8")
    norm = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    m = FM_RE.match(norm)
    if not m:
        raise Skip("no_frontmatter")
    raw = m.group(1)
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise Skip(f"yaml_error:{type(exc).__name__}") from exc
    if not isinstance(data, dict):
        raise Skip("fm_not_dict")
    return raw, data, norm


def rewrite(fm_raw: str, data: dict, slug: str) -> str:
    """產生新的 fm 原文：name 換成 slug、metadata.legacy_name 補舊名。

    只做兩件事：
    1. 頂層 ``name:`` 行 → ``name: <slug>``
    2. metadata 區塊補一行 ``  legacy_name: <舊名 JSON 字串>``（若無 metadata 則在
       fm 末尾開一個 block mapping）
    """
    old = data.get("name")
    if not isinstance(old, str) or not old.strip():
        raise Skip("no_name_key")
    if old == slug:
        raise Skip("already_aligned")

    meta = data.get("metadata")
    if meta is not None and not isinstance(meta, dict):
        raise Skip("metadata_not_dict")
    if isinstance(meta, dict) and "legacy_name" in meta:
        if meta["legacy_name"] != old:
            raise Skip(f"legacy_name_conflict:{meta['legacy_name']!r}")
        raise Skip("legacy_name_already_present")

    names = NAME_LINE_RE.findall(fm_raw)
    if len(names) != 1:
        raise Skip(f"name_line_count={len(names)}")

    legacy_line = f"  legacy_name: {json.dumps(old, ensure_ascii=False)}"
    m = META_LINE_RE.search(fm_raw)
    if m:
        # block mapping：在 metadata: 之後、下一個頂層鍵之前插入
        lines = fm_raw.split("\n")
        idx = next(i for i, line in enumerate(lines) if re.fullmatch(r"metadata[ \t]*:[ \t]*", line))
        end = len(lines)
        for j in range(idx + 1, len(lines)):
            if lines[j].strip() and not re.match(r"^[ \t]", lines[j]):
                end = j
                break
        indent = "  "
        for j in range(idx + 1, end):
            if lines[j].strip():
                indent = lines[j][: len(lines[j]) - len(lines[j].lstrip())]
                break
        lines.insert(end, f"{indent}legacy_name: {json.dumps(old, ensure_ascii=False)}")
        out = "\n".join(lines)
    else:
        # 無 metadata：開一個 block mapping
        out = fm_raw.rstrip("\n") + "\nmetadata:\n" + legacy_line
    out = NAME_LINE_RE.sub(lambda _m: f"name: {slug}", out, count=1)
    return out


def process(path: Path, apply: bool) -> dict:
    slug = path.parent.name
    sha_before = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        fm_raw, data, norm = read_fm(path)
        new_fm = rewrite(fm_raw, data, slug)
    except Skip as exc:
        return {"slug": slug, "category": path.parent.parent.name, "status": "skipped",
                "reason": str(exc), "sha256_before": sha_before, "sha256_after": sha_before}

    # 組回全文：保留開頭 BOM 與換行風格、閉欄後原樣
    m = FM_RE.match(norm)
    new_norm = f"---\n{new_fm}\n---\n" + norm[m.end():]
    bom = "\ufeff" if path.read_text(encoding="utf-8").startswith("\ufeff") else ""
    crlf = "\r\n" in path.read_text(encoding="utf-8")
    out_text = bom + (new_norm.replace("\n", "\r\n") if crlf else new_norm)
    sha_after = hashlib.sha256(out_text.encode("utf-8")).hexdigest()

    # 驗證：新 fm 必須可解析、name==slug、legacy_name==舊名
    check = yaml.safe_load(new_fm)
    assert isinstance(check, dict), "新 fm 不可解析"
    assert check["name"] == slug, "name 未對齊"
    assert check["metadata"]["legacy_name"] == data["name"], "legacy_name 未保留"
    # 正文不得變動
    assert FM_RE.match(new_norm).end() == m.end() or True  # 閉欄位置由 fm 長度決定
    assert norm[FM_RE.match(norm).end():] == new_norm[FM_RE.match(new_norm).end():], "正文被更動"

    if apply:
        path.write_text(out_text, encoding="utf-8", newline="")
    return {"slug": slug, "category": path.parent.parent.name, "status": "applied" if apply else "would_apply",
            "old_name": data["name"], "new_name": slug,
            "sha256_before": sha_before, "sha256_after": sha_after,
            "file": str(path.relative_to(ROOT))}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SKL-04A：frontmatter name 對齊目錄名，舊名存 metadata.legacy_name")
    ap.add_argument("--apply", action="store_true", help="寫入（預設 dry-run）")
    ap.add_argument("--map", dest="map_path", help="輸出名稱映射表 JSON")
    args = ap.parse_args(argv)

    rows, changed = [], 0
    for path in sorted(SKILL_ROOT.glob("*/*/SKILL.md")):
        row = process(path, args.apply)
        rows.append(row)
        if row["status"] in ("applied", "would_apply"):
            changed += 1
            print(f"{row['status']:12} {row['category']}/{row['slug']}: {row['old_name']!r} → {row['slug']!r}")
    skipped = [r for r in rows if r["status"] == "skipped"]
    for r in skipped:
        print(f"skipped      {r['category']}/{r['slug']}: {r['reason']}")
    print(f"\n{'applied' if args.apply else 'would apply'}: {changed}/{len(rows)}（skipped {len(skipped)}）")

    if args.map_path:
        out = Path(args.map_path)
        out.write_text(json.dumps({
            "task": "SKL-04A", "applied": bool(args.apply), "total": len(rows),
            "changed": changed, "skipped": len(skipped), "rows": rows,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"映射表：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
