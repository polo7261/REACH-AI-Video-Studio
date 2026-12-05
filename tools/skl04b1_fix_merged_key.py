#!/usr/bin/env python3
"""SKL-04B1：修復 SKILL.md frontmatter 中「併入鍵」造成的 YAML 解析失敗。

## 問題成因

`tools/repair_skill_escapes.py` 的 `MERGED_KEY_RE` 在修「併行鍵」時，把被併入鍵的結尾引號
搬到了行尾，產生如下畸形 YAML（`tools/repair_skill_escapes.py` 自身反而修不了，
因其 regex 要求 ``\\`` 分隔符）：

    description: "……內文……" version: 1.5.2"

`yaml.safe_load` 對此回 ``ParserError``，而 `app.py::_parse_frontmatter` 的失敗路徑是
``return {}, text``——整份 frontmatter 被丟棄，`name` 連帶讀不到。

## 修復原則（裁決 SKL-04B1）

只修**語法**，不改語意：

- 只處理「尾端恰有一個併入鍵」且切分無歧義的檔案
- description 本文原樣保留（逐字，不重編碼、不折行、不改標點）
- 併入鍵還原為獨立頂層鍵；不新增、不刪除、不合併任何欄位
- 不使用 YAML serializer 重寫整份 frontmatter（避免改動其他鍵的格式）
- 下列情況**跳過並標記人工裁決**，不自行選擇：
  - 尾端併入鍵超過一個（如 ``metadata: namespace: … title: … version: …``）
  - description 本文含未跳脫雙引號，切分點有歧義
  - 修復後仍無法解析

## 用法

    python3 tools/skl04b1_fix_merged_key.py              # dry-run
    python3 tools/skl04b1_fix_merged_key.py --apply
    python3 tools/skl04b1_fix_merged_key.py --apply --report docs/audit/skl04b1_report.json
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

# 與 app.py::_parse_frontmatter 同一條 regex
FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)

# 尾端單一併入鍵：
#   description: "<本文>"<空白><key>: <value>"
# 末尾的 " 是被 repair_skill_escapes.py 搬過來的殘留引號，屬 value 的結尾。
TAIL_ONE_KEY = re.compile(
    r'^(?P<head>description:[ \t]*")(?P<body>.*)(?P<close>"[ \t]+)'
    r'(?P<key>[A-Za-z][\w-]*):[ \t]*(?P<val>.*)"[ \t]*$',
    re.S,
)
# 尾端出現多個 " key: " 樣式 → 語意不明，不自行切分
MULTI_KEY_HINT = re.compile(r'["\s](?:metadata|[A-Za-z][\w-]*):[ \t]*"?')


class Verdict(Exception):
    """該檔不自動修復（標記人工裁決）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def split_fm(text: str) -> tuple[str, str, str]:
    """回傳 (fm 原文, fm 之後的正文, 開頭 BOM)。"""
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    norm = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    m = FM_RE.match(norm)
    if not m:
        raise Verdict("no_frontmatter")
    return m.group(1), norm[m.end():], bom


def build_fix(fm_raw: str) -> tuple[str, dict]:
    """回傳 (修復後 fm 原文, 欄位差異)。無法無損修復 → Verdict。"""
    try:
        yaml.safe_load(fm_raw)
    except yaml.YAMLError:
        pass
    else:
        raise Verdict("already_parses")

    lines = fm_raw.split("\n")
    desc_idx = [i for i, line in enumerate(lines)
                if re.match(r"^description[ \t]*:", line)]
    if len(desc_idx) != 1:
        raise Verdict("desc_line_count", f"{len(desc_idx)}")
    i = desc_idx[0]
    if i != len(lines) - 1:
        raise Verdict("desc_not_last_line",
                      f"description 在 L{i + 1}，其後尚有 {len(lines) - 1 - i} 行")

    m = TAIL_ONE_KEY.match(lines[i])
    if not m:
        raise Verdict("tail_pattern_unmatched", lines[i][-60:])

    body = m.group("body")
    key = m.group("key")
    val = m.group("val")

    # 切分無歧義性檢查
    if '"' in body:
        raise Verdict("ambiguous_inner_quote",
                      f"description 本文含 {body.count(chr(34))} 個雙引號，切分點可能非邊界")
    if MULTI_KEY_HINT.search(body):
        raise Verdict("multi_key_merged", "description 本文內含其他鍵樣式")
    if '"' in val:
        raise Verdict("value_has_quote", val[:40])

    new_line = f'{m.group("head")}{body}{m.group("close")[0]}'
    new_lines = lines[:i] + [new_line, f"{key}: {val}"]
    new_fm = "\n".join(new_lines)

    # 驗證：必須可解析，且 description 逐字保留、鍵集合只增不減
    try:
        parsed = yaml.safe_load(new_fm)
    except yaml.YAMLError as exc:
        raise Verdict("still_fails", f"{type(exc).__name__}") from exc
    if not isinstance(parsed, dict):
        raise Verdict("result_not_dict")
    if parsed.get("description") != body:
        raise Verdict("description_altered")

    return new_fm, {
        "merged_key": key,
        "merged_value": val,
        "description_length": len(body),
        "keys_before": sorted(re.findall(r"^([A-Za-z][\w-]*)[ \t]*:", fm_raw, re.M)),
        "keys_after": sorted(parsed),
    }


def process(path: Path, apply: bool) -> dict:
    slug = path.parent.name
    category = path.parent.parent.name
    original = path.read_text(encoding="utf-8")
    sha_before = hashlib.sha256(path.read_bytes()).hexdigest()
    base = {"slug": slug, "category": category,
            "file": str(path.relative_to(ROOT)), "sha256_before": sha_before}

    try:
        fm_raw, body_after, bom = split_fm(original)
        new_fm, diff = build_fix(fm_raw)
    except Verdict as v:
        return {**base, "status": "needs_manual",
                "reason": v.code, "detail": v.detail,
                "sha256_after": sha_before, "body_identical": True}

    crlf = "\r\n" in original
    new_norm = f"---\n{new_fm}\n---\n" + body_after
    out = bom + (new_norm.replace("\n", "\r\n") if crlf else new_norm)
    sha_after = hashlib.sha256(out.encode("utf-8")).hexdigest()

    # 正文必須 byte-identical（fm 閉欄之後）
    if body_after != split_fm(out)[1]:
        raise AssertionError(f"{slug}: 正文在重組後改變")

    if apply:
        path.write_text(out, encoding="utf-8", newline="")

    return {**base, "status": "applied" if apply else "would_apply",
            "sha256_after": sha_after, "body_identical": True,
            "yaml_error": "ParserError", "fix": "split_merged_key",
            **diff}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SKL-04B1：修復併入鍵造成的 YAML 解析失敗")
    ap.add_argument("--apply", action="store_true", help="寫入（預設 dry-run）")
    ap.add_argument("--report", help="輸出逐筆報告 JSON")
    args = ap.parse_args(argv)

    rows, fixed, manual = [], 0, []
    for path in sorted(SKILL_ROOT.glob("*/*/SKILL.md")):
        # 只處理「有 frontmatter 區塊但 YAML 解析失敗」的檔案。
        # 無 frontmatter（SKL-04B2 範圍）與可解析者一律跳過，不碰。
        try:
            fm_raw, _body, _bom = split_fm(path.read_text(encoding="utf-8"))
        except Verdict:
            continue  # 無 frontmatter → 屬 SKL-04B2
        try:
            yaml.safe_load(fm_raw)
            continue  # 可解析 → 跳過
        except yaml.YAMLError:
            pass  # 解析失敗 → 本工具目標
        row = process(path, args.apply)
        rows.append(row)
        if row["status"] in ("applied", "would_apply"):
            fixed += 1
            print(f"{row['status']:12} {row['category']}/{row['slug']}: "
                  f"拆出 {row['merged_key']}: {row['merged_value']!r}")
        else:
            manual.append(row)
            print(f"needs_manual {row['category']}/{row['slug']}: "
                  f"{row['reason']} {row.get('detail', '')}")

    print(f"\n{'applied' if args.apply else 'would apply'}: {fixed}/{len(rows)}"
          f"（需人工裁決 {len(manual)}）")
    if args.report:
        Path(args.report).write_text(json.dumps({
            "task": "SKL-04B1", "applied": bool(args.apply),
            "total_broken": len(rows), "fixed": fixed, "needs_manual": len(manual),
            "rows": rows,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"報告：{args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
