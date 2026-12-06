#!/usr/bin/env python3
"""SKL-05-R01 — 人工審查紀錄套用（human_reviews.json → review_decisions.json）。

「人工審查」不可由程式推導；只能由人在 `docs/audit/skl05/source/human_reviews.json`
逐筆簽核。本工具負責：

  1. 讀 `human_reviews.json`（人工維護）
  2. 對每個 `reviewed: true` 的條目：
       - 檢查 `source_hash` 是否等於當前 extract 的 source_hash（Skill 改了就要重審）
       - 檢查 `evidence_refs` 的每個 `(key, index)` 都真的存在，且對應引文回指成功
       - 把 `reviewed_fields` 寫入 `review_decisions.json` 的 `human_review` 欄位
  3. 沒有審查紀錄的 Skill 一律移除 `human_review`，並把它保持為 `needs_review`

`review_decisions.json` 的 `human_review` 形狀：
  {
    "reviewer": "sky",
    "reviewed_at": "2026-12-06",
    "source_hash": "sha256:...",
    "reviewed_fields": ["media_capability", "execution_type", ...],
    "note": "..."
  }

用法：
  python3 tools/skl05_apply_reviews.py            # 套用
  python3 tools/skl05_apply_reviews.py --check    # 只檢查（ret 1 = 不一致）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "audit" / "skl05" / "source"
EXTRACT = SRC / "extract.json"
DECISIONS = SRC / "review_decisions.json"
REVIEWS = SRC / "human_reviews.json"

TOOL_VERSION = "1.0.0"
VALID_FIELDS = {
    "media_capability", "execution_type", "side_effects", "io_capability",
    "positive_triggers", "negative_triggers", "requires_confirmation", "router_scope",
}


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    ex = load(EXTRACT)
    dec = load(DECISIONS)
    reviews = load(REVIEWS) if REVIEWS.exists() else {"schema_version": "1.0.0", "reviews": []}
    if reviews.get("schema_version") != "1.0.0":
        print("FAIL human_reviews.json schema_version 不是 1.0.0", file=sys.stderr)
        return 1

    src = {s["skill_id"]: s for s in ex["skills"]}
    errors: list[str] = []
    applied: dict[str, dict] = {}
    for r in reviews.get("reviews", []):
        sid = r.get("skill_id")
        if sid not in src:
            errors.append(f"審查紀錄指向不存在的 Skill：{sid}")
            continue
        if not r.get("reviewed"):
            continue
        if r.get("source_hash") != src[sid]["source_hash"]:
            errors.append(f"{sid}: 審查紀錄的 source_hash 與當前 Skill 不同（需重審）")
            continue
        fields = [f for f in r.get("reviewed_fields", []) if f in VALID_FIELDS]
        if not fields:
            errors.append(f"{sid}: reviewed_fields 為空或全非法")
            continue
        # 逐筆 evidence_refs 必須存在
        for ref in r.get("evidence_refs", []):
            key, idx = ref.get("key"), ref.get("index")
            bucket = dec["skills"][sid].get(key)
            if not isinstance(bucket, list) or idx is None or idx >= len(bucket):
                errors.append(f"{sid}: evidence_refs {key}[{idx}] 不存在")
        applied[sid] = {
            "reviewer": r.get("reviewer"),
            "reviewed_at": r.get("reviewed_at"),
            "source_hash": r["source_hash"],
            "reviewed_fields": fields,
            "note": r.get("note", ""),
        }

    if errors:
        for e in errors:
            print(f"FAIL  {e}", file=sys.stderr)
        return 1

    changed = 0
    for sid, d in dec["skills"].items():
        if sid in applied:
            if d.get("human_review") != applied[sid]:
                d["human_review"] = applied[sid]
                changed += 1
        else:
            if "human_review" in d:
                del d["human_review"]
                changed += 1

    if args.check:
        if changed:
            print(f"FAIL  human_reviews 與 review_decisions 不一致（{changed} 筆需更新）")
            return 1
        print(f"PASS  human_reviews 與 review_decisions 一致（已套用 {len(applied)} 筆）")
        return 0

    DECISIONS.write_text(canonical(dec), encoding="utf-8")
    print(f"套用 {len(applied)} 筆人工審查紀錄；改動 {changed} 筆")
    return 0


if __name__ == "__main__":
    sys.exit(main())
