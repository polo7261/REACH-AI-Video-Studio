#!/usr/bin/env python3
"""SKL-04C：將非標準頂層 frontmatter 欄位遷移至 metadata。

## 背景

官方 Skill 規格只允許頂層 `name`／`description`／`metadata` 等少數鍵
（`tests/test_skl01_topdown.py` 將頂層 `version`／`title`／`namespace` 視為違規）。
SKL-04B1 修復併入鍵時還原了 14 個頂層 `version`，使非標準頂層欄位由 11 筆增至 26 筆。

## 遷移規則（裁決 SKL-04C）

- 只搬移**頂層**的 `namespace`／`title`／`version`／`author` 至 `metadata.<同名鍵>`
- **不搬移 `category`**：`app.py:449` 只讀 `metadata.category`，將頂層 `category`
  搬入會使該 Skill 的分類由目錄分類改為該值（`processor.image` 不在 14 個分類中），
  屬行為變更 → 依裁決建立 Finding，不搬移
- `metadata` 已有同名鍵且內容不同 → **不覆蓋**，該鍵跳過並回報
- 保留原始值與型別（不字串化、不改寫）
- 不動 `name`／`description`／`metadata` 其他鍵／正文／meta.json

## 消費者查證（遷移前已完成）

| 位置 | 消費 | 遷移影響 |
|---|---|---|
| `app.py:466` | `meta.get("version") or fm.get("version")` | 26 筆的 meta.json 皆有 version → API 回傳值不變 |
| `app.py:449` | `fm["metadata"]["category"]` | 頂層 `category` 未被消費；搬移會改變分類 → 不搬移 |
| `reach_mcp/tools.py` | frontmatter 以原始字串回傳 | 不解析個別鍵 → 無影響 |
| `storyboard_import` / `package` | 未讀這些欄位 | 無影響 |
| UI 詳情頁 | 顯示 frontmatter 全部鍵值 | 顯示位置由頂層變為 `metadata.<鍵>` |

## 用法

    python3 tools/skl04c_migrate_to_metadata.py              # dry-run
    python3 tools/skl04c_migrate_to_metadata.py --apply
    python3 tools/skl04c_migrate_to_metadata.py --apply --report out.json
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

FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)

# 要遷移的頂層鍵
MIGRATE_KEYS = ("namespace", "title", "version", "author")
# 不遷移（建立 Finding）
SKIP_KEYS = ("category",)
# 頂層鍵行（不縮排）
TOP_KEY_RE = re.compile(r"^([A-Za-z][\w-]*)[ \t]*:(.*)$")


class Fail(Exception):
    """該檔不處理（回報原因）。"""


def split_fm(text: str) -> tuple[str, str]:
    norm = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    m = FM_RE.match(norm)
    if not m:
        raise Fail("no_frontmatter")
    return m.group(1), norm[m.end():]


def migrate(fm_raw: str) -> tuple[str, dict]:
    """回傳 (新 fm 原文, 遷移紀錄)。"""
    try:
        data = yaml.safe_load(fm_raw)
    except yaml.YAMLError as exc:
        raise Fail(f"yaml_error:{type(exc).__name__}") from exc
    if not isinstance(data, dict):
        raise Fail("fm_not_dict")

    present = [k for k in MIGRATE_KEYS if k in data]
    if not present:
        raise Fail("no_migratable_key")

    meta = data.get("metadata")
    if meta is not None and not isinstance(meta, dict):
        raise Fail("metadata_not_dict")

    # 衝突檢查：metadata 已有同名鍵且內容不同 → 不覆蓋
    conflicts = []
    if isinstance(meta, dict):
        for k in present:
            if k in meta and meta[k] != data[k]:
                conflicts.append({"key": k, "metadata_value": meta[k], "top_value": data[k]})
    if conflicts:
        raise Fail(f"metadata_conflict:{[c['key'] for c in conflicts]}")

    lines = fm_raw.split("\n")
    # 找出每個頂層鍵的行號（僅移除「值在同行」的單行鍵；多行值不處理）
    to_remove, moved = [], []
    for i, line in enumerate(lines):
        m = TOP_KEY_RE.match(line)
        if not m:
            continue
        key = m.group(1)
        if key not in present:
            continue
        raw_val = m.group(2).strip()
        if raw_val in ("", "|", ">", "|-", ">-", "|+", ">+"):
            raise Fail(f"multiline_value_not_supported:{key}")
        to_remove.append(i)
        moved.append((key, raw_val))

    if len(to_remove) != len(present):
        raise Fail(f"key_line_mismatch:{len(to_remove)}!={len(present)}")

    # 組新 fm：移除頂層鍵行，在 metadata 區塊補入（或新建 metadata）
    kept = [line for i, line in enumerate(lines) if i not in to_remove]
    new_fm = "\n".join(kept)

    insert_lines = [f"  {k}: {v}" for k, v in moved]
    meta_idx = next((i for i, line in enumerate(new_fm.split("\n"))
                     if re.fullmatch(r"metadata[ \t]*:[ \t]*", line)), None)
    new_lines = new_fm.split("\n")
    if meta_idx is None:
        new_lines = new_lines + ["metadata:"] + insert_lines
    else:
        # 插在 metadata 區塊最後（下一個頂層鍵之前）
        end = len(new_lines)
        for j in range(meta_idx + 1, len(new_lines)):
            if new_lines[j].strip() and not re.match(r"^[ \t]", new_lines[j]):
                end = j
                break
        new_lines = new_lines[:end] + insert_lines + new_lines[end:]
    new_fm = "\n".join(new_lines)

    # 驗證
    try:
        parsed = yaml.safe_load(new_fm)
    except yaml.YAMLError as exc:
        raise Fail(f"result_yaml_error:{type(exc).__name__}") from exc
    if not isinstance(parsed, dict):
        raise Fail("result_not_dict")
    new_meta = parsed.get("metadata")
    if not isinstance(new_meta, dict):
        raise Fail("result_metadata_missing")
    for key, raw_val in moved:
        if key in parsed:
            raise Fail(f"top_key_not_removed:{key}")
        if key not in new_meta:
            raise Fail(f"meta_key_missing:{key}")
        if new_meta[key] != data[key]:
            raise Fail(f"value_changed:{key}")
    # 其他頂層鍵不得遺失
    for k, v in data.items():
        if k in present:
            continue
        if k == "metadata":
            continue
        if parsed.get(k) != v:
            raise Fail(f"other_key_changed:{k}")

    return new_fm, {
        "migrated": [{"key": k, "value": data[k], "type": type(data[k]).__name__}
                     for k in present],
        "metadata_existed": isinstance(meta, dict),
        "skipped_keys": [k for k in SKIP_KEYS if k in data],
    }


def process(path: Path, apply: bool) -> dict:
    slug = path.parent.name
    category = path.parent.parent.name
    original = path.read_text(encoding="utf-8")
    sha_before = hashlib.sha256(path.read_bytes()).hexdigest()
    base = {"slug": slug, "category": category,
            "file": str(path.relative_to(ROOT)), "sha256_before": sha_before}
    try:
        fm_raw, body_after = split_fm(original)
        new_fm, info = migrate(fm_raw)
    except Fail as exc:
        return {**base, "status": "skipped", "reason": str(exc),
                "sha256_after": sha_before, "body_identical": True}

    norm = original.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    new_norm = f"---\n{new_fm}\n---\n" + body_after
    bom = "\ufeff" if original.startswith("\ufeff") else ""
    crlf = "\r\n" in original
    out = bom + (new_norm.replace("\n", "\r\n") if crlf else new_norm)
    sha_after = hashlib.sha256(out.encode("utf-8")).hexdigest()

    # 正文必須 byte-identical
    if split_fm(out)[1] != body_after:
        raise AssertionError(f"{slug}: 正文在重組後改變")

    if apply:
        path.write_text(out, encoding="utf-8", newline="")
    return {**base, "status": "applied" if apply else "would_apply",
            "sha256_after": sha_after, "body_identical": True, **info}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SKL-04C：非標準頂層欄位遷移至 metadata")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--report")
    args = ap.parse_args(argv)

    rows, done, skipped = [], 0, []
    for path in sorted(SKILL_ROOT.glob("*/*/SKILL.md")):
        try:
            fm_raw, _ = split_fm(path.read_text(encoding="utf-8"))
            data = yaml.safe_load(fm_raw)
        except (Fail, yaml.YAMLError):
            continue
        if not isinstance(data, dict):
            continue
        if not any(k in data for k in MIGRATE_KEYS + SKIP_KEYS):
            continue  # 無非標準頂層欄位 → 不碰
        row = process(path, args.apply)
        rows.append(row)
        if row["status"] in ("applied", "would_apply"):
            done += 1
            keys = ",".join(m["key"] for m in row["migrated"])
            sk = f" [保留 {','.join(row['skipped_keys'])}]" if row["skipped_keys"] else ""
            print(f"{row['status']:12} {row['category']}/{row['slug']}: {keys}{sk}")
        else:
            skipped.append(row)
            print(f"skipped      {row['category']}/{row['slug']}: {row['reason']}")

    print(f"\n{'applied' if args.apply else 'would apply'}: {done}/{len(rows)}"
          f"（跳過 {len(skipped)}）")
    if args.report:
        Path(args.report).write_text(json.dumps({
            "task": "SKL-04C", "applied": bool(args.apply),
            "migrate_keys": list(MIGRATE_KEYS), "skip_keys": list(SKIP_KEYS),
            "total": len(rows), "migrated": done, "skipped": len(skipped),
            "rows": rows,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"報告：{args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
