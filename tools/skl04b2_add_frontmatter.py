#!/usr/bin/env python3
"""SKL-04B2：為無 frontmatter 的 SKILL.md 補上 name + description。

依 `docs/audit/skl04b2_description_manifest.json`（社長 2026-12-05 裁決的
Evidence-based Description Reconstruction）逐筆寫入。

## 硬性約束

- `name` = 目錄 slug
- `description` 完全取自 Manifest（不得由本腳本生成或改寫）
- **不修改正文**：原檔全文逐字保留為 frontmatter 之後的正文
- 不修改 meta.json、skillKey
- 不新增 Manifest 未列出的欄位

## 用法

    python3 tools/skl04b2_add_frontmatter.py              # dry-run
    python3 tools/skl04b2_add_frontmatter.py --apply
    python3 tools/skl04b2_add_frontmatter.py --apply --report out.json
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
MANIFEST = ROOT / "docs" / "audit" / "skl04b2_description_manifest.json"

# 與 app.py::_parse_frontmatter 同一條 regex
FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)


class Fail(Exception):
    """該筆不可寫入。"""


def build_fm(slug: str, description: str) -> str:
    """產生 frontmatter 原文。description 以 JSON 字串字面值輸出（安全跳脫）。"""
    return "\n".join([
        f"name: {slug}",
        f"description: {json.dumps(description, ensure_ascii=False)}",
    ])


def process(entry: dict, apply: bool) -> dict:
    slug = entry["slug"]
    category = entry["category"]
    matches = list(SKILL_ROOT.glob(f"*/{slug}/SKILL.md"))
    if len(matches) != 1:
        raise Fail(f"slug 解析到 {len(matches)} 個路徑")
    path = matches[0]
    if path.parent.parent.name != category:
        raise Fail(f"分類不符：{path.parent.parent.name} != {category}")

    original = path.read_text(encoding="utf-8")
    sha_before = hashlib.sha256(path.read_bytes()).hexdigest()

    # 不得已有 frontmatter（避免覆蓋）
    norm = original.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if FM_RE.match(norm):
        raise Fail("已有 frontmatter")

    desc = entry["final_description"]
    if not desc or not desc.strip():
        raise Fail("final_description 為空")
    if slug in desc and len(desc) < 20:
        raise Fail("description 疑似未填入")

    fm = build_fm(slug, desc)
    bom = "\ufeff" if original.startswith("\ufeff") else ""
    crlf = "\r\n" in original
    new_norm = f"---\n{fm}\n---\n\n" + norm
    out = bom + (new_norm.replace("\n", "\r\n") if crlf else new_norm)

    # 驗證：frontmatter 可解析、name/description 正確、正文逐字保留
    m = FM_RE.match(new_norm)
    if not m:
        raise Fail("新 frontmatter 不可解析")
    try:
        parsed = yaml.safe_load(m.group(1))
    except yaml.YAMLError as exc:
        raise Fail(f"YAML 錯誤：{type(exc).__name__}") from exc
    if not isinstance(parsed, dict):
        raise Fail("frontmatter 非 dict")
    if parsed.get("name") != slug:
        raise Fail("name 不等於 slug")
    if parsed.get("description") != desc:
        raise Fail("description 解析後與 Manifest 不符")
    if set(parsed) != {"name", "description"}:
        raise Fail(f"欄位超出預期：{sorted(parsed)}")

    # 正文必須等於原檔全文（逐字）
    new_body = new_norm[m.end():]
    if new_body.lstrip("\n") != norm:
        raise Fail("正文與原檔不符")

    sha_after = hashlib.sha256(out.encode("utf-8")).hexdigest()
    if apply:
        path.write_text(out, encoding="utf-8", newline="")

    return {
        "slug": slug, "category": category,
        "file": str(path.relative_to(ROOT)),
        "status": "applied" if apply else "would_apply",
        "classification": entry["classification"],
        "semantic_change": entry.get("semantic_change", False),
        "change_type": entry.get("change_type"),
        "sha256_before": sha_before, "sha256_after": sha_after,
        "body_identical": True,
        "description_length": len(desc),
        "evidence_count": len(entry.get("evidence") or []),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SKL-04B2：依 Manifest 補上 frontmatter")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--report")
    args = ap.parse_args(argv)

    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries = data["entries"]
    rows, failed = [], []
    for e in entries:
        try:
            row = process(e, args.apply)
        except Fail as exc:
            failed.append({"slug": e["slug"], "reason": str(exc)})
            print(f"FAILED       {e['category']}/{e['slug']}: {exc}")
            continue
        rows.append(row)
        mark = " [semantic_change]" if row["semantic_change"] else ""
        print(f"{row['status']:12} {row['category']}/{row['slug']} "
              f"({row['classification']}, {row['description_length']} 字元){mark}")

    print(f"\n{'applied' if args.apply else 'would apply'}: {len(rows)}/{len(entries)}"
          f"（失敗 {len(failed)}）")
    if failed:
        print("\n失敗清單：")
        for f in failed:
            print(f"  {f['slug']}: {f['reason']}")
    if args.report:
        Path(args.report).write_text(json.dumps({
            "task": "SKL-04B2", "applied": bool(args.apply),
            "total": len(entries), "written": len(rows), "failed": len(failed),
            "rows": rows, "failures": failed,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"報告：{args.report}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
