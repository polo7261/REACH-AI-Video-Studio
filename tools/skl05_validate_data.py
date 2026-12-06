#!/usr/bin/env python3
"""SKL-05 前置 1/2 離線資料驗證（唯讀）。

驗證項目（對應 ATT#7 §8）：
  1. 297 個 Skill 全數覆蓋、Skill ID 唯一
  2. Schema 驗證（jsonschema，若可用）
  3. source_hash 與實際檔案一致
  4. 所有依賴／關係引用的目標都存在
  5. 依賴型邊（prerequisite／sequential 非 rework）無循環
  6. 所有規則具原文證據（line 可回指、quote 可在該行找到）
  7. 未解項目列管（needs_review / unknown 計數）
  8. 本階段變更檔案皆在 docs/audit/skl05/ 之下

用法：python3 tools/skl05_validate_data.py [--json]
退出碼：0＝全數通過；1＝有失敗項。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "audit" / "skl05"
SKILL_ROOT = ROOT / "skill"


class Result:
    def __init__(self) -> None:
        self.items: list[tuple[str, bool, str]] = []

    def add(self, name: str, ok: bool, detail: str) -> None:
        self.items.append((name, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

    @property
    def ok(self) -> bool:
        return all(ok for _, ok, _ in self.items)


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def check_coverage(res: Result) -> None:
    caps = load("skill_capabilities.json")
    skills = caps["skills"]
    on_disk = {p.parent.name for p in SKILL_ROOT.glob("*/*/SKILL.md")}
    ids = [s["skill_id"] for s in skills]
    res.add("覆蓋數 297", len(skills) == 297, f"capabilities={len(skills)}, disk={len(on_disk)}")
    res.add("Skill ID 唯一", len(ids) == len(set(ids)), f"unique={len(set(ids))}")
    res.add("覆蓋集合一致", set(ids) == on_disk, f"缺={sorted(on_disk - set(ids))[:5]} 多={sorted(set(ids) - on_disk)[:5]}")


def check_schema(res: Result) -> None:
    try:
        import jsonschema  # type: ignore
    except ImportError:
        res.add("Schema 驗證", False, "jsonschema 未安裝（未新增依賴，屬於環境缺口）")
        return
    schema = load("skill_schema.json")
    caps = load("skill_capabilities.json")
    try:
        jsonschema.validate(instance=caps, schema=schema)
        res.add("Schema 驗證", True, "skill_capabilities.json 通過 jsonschema draft2020-12 驗證")
    except jsonschema.ValidationError as exc:  # pragma: no cover - 診斷用
        res.add("Schema 驗證", False, f"{exc.message} at {'/'.join(map(str, exc.absolute_path))}")


def check_hashes(res: Result) -> None:
    caps = load("skill_capabilities.json")
    bad = []
    for s in caps["skills"]:
        p = ROOT / s["source_path"]
        if not p.exists() or sha256(p) != s["source_hash"]:
            bad.append(s["skill_id"])
    res.add("source_hash 一致", not bad, f"不符={bad[:5]}")


def check_refs(res: Result) -> None:
    caps = load("skill_capabilities.json")
    rel = load("skill_relationships.json")
    ids = {s["skill_id"] for s in caps["skills"]}
    bad_dep = [(s["skill_id"], d["target"]) for s in caps["skills"] for d in s["dependencies"] if d["target"] not in ids]
    bad_edge = [(e["from"], e["to"]) for e in rel["edges"] if e["from"] not in ids or e["to"] not in ids]
    res.add("依賴目標存在", not bad_dep, f"無效={bad_dep[:5]}")
    res.add("關係引用有效", not bad_edge, f"無效={bad_edge[:5]}（edges={len(rel['edges'])}）")


def check_cycles(res: Result) -> None:
    rel = load("skill_relationships.json")
    graph: dict[str, list[str]] = defaultdict(list)
    for e in rel["edges"]:
        if e["type"] in ("prerequisite", "sequential") and e.get("subtype") != "rework":
            graph[e["from"]].append(e["to"])
    cycles: list[list[str]] = []
    def dfs(node: str, stack: list[str], seen: set[str]) -> None:
        for nxt in graph.get(node, []):
            if nxt in stack:
                cycles.append(stack[stack.index(nxt):] + [nxt])
            elif nxt not in seen:
                seen.add(nxt)
                dfs(nxt, stack + [nxt], seen)
    for n in list(graph):
        dfs(n, [n], set())
    res.add("依賴無循環", not cycles, f"cycles={cycles[:3]}")


def check_evidence(res: Result) -> None:
    caps = load("skill_capabilities.json")
    trig = load("skill_triggers.json")
    missing = 0
    mismatched = 0
    total = 0
    for s in caps["skills"]:
        for key in ("required_actions", "prohibited_actions", "preconditions", "postconditions"):
            for ev in s[key]:
                total += 1
                p = ROOT / ev["source_path"]
                if not p.exists():
                    missing += 1
                    continue
                lines = p.read_text(encoding="utf-8", errors="replace").split("\n")
                if ev["line"] < 1 or ev["line"] > len(lines) or ev["quote"].strip()[:40] not in lines[ev["line"] - 1]:
                    mismatched += 1
    res.add("規則具原文證據", missing == 0 and mismatched == 0,
            f"證據條目={total} 缺檔={missing} 行對不上={mismatched}")
    trig_total = sum(len(t["positive_triggers"]) + len(t["negative_triggers"]) for t in trig["skills"])
    res.add("觸發條件條目", trig_total > 0, f"條目={trig_total}（skills={len(trig['skills'])}）")


def check_unknowns(res: Result) -> None:
    caps = load("skill_capabilities.json")
    trig = load("skill_triggers.json")
    stats = {
        "capabilities.unknown": sum(1 for s in caps["skills"] if s["verification_status"] == "unknown"),
        "capabilities.needs_review": sum(1 for s in caps["skills"] if s["verification_status"] == "needs_review"),
        "triggers.needs_review": sum(1 for t in trig["skills"] if t["verification_status"] == "needs_review"),
    }
    managed = sum(stats.values())
    res.add("未解項目列管", managed > 0, f"{stats}")


def check_scope(res: Result) -> None:
    try:
        out = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except Exception as exc:  # pragma: no cover
        res.add("變更範圍", False, f"git status 失敗：{exc}")
        return
    allowed_prefix = "docs/audit/skl05/"
    allowed_files = {"tools/skl05_validate_data.py"}
    bad = []
    for line in out.splitlines():
        path = line[3:].strip()
        if path.startswith(allowed_prefix) or path in allowed_files:
            continue
        bad.append(path)
    res.add("變更範圍合格", not bad, f"範圍外={bad[:5]}")


def check_integrity(res: Result) -> None:
    """SKILL_INTEGRITY：skills 相對本階段基線 commit 未被修改。"""
    base = "a1fb154"
    try:
        out = subprocess.run(["git", "diff", "--name-only", base, "--", "skill/"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        res.add("SKILL_INTEGRITY", out == "", f"skill/ 變更={len(out.splitlines()) if out else 0} 檔")
    except Exception as exc:  # pragma: no cover
        res.add("SKILL_INTEGRITY", False, f"git diff 失敗：{exc}")


def check_no_forbidden(res: Result) -> None:
    base = "a1fb154"
    guarded = ["app.py", "reach_video/", "templates/", "static/"]
    try:
        out = subprocess.run(["git", "diff", "--name-only", base, "--", *guarded],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        res.add("禁區未修改", out == "", f"變更={out.splitlines()[:5] if out else '無'}")
    except Exception as exc:  # pragma: no cover
        res.add("禁區未修改", False, f"git diff 失敗：{exc}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true", help="輸出 JSON 摘要")
    args = parser.parse_args()
    res = Result()
    for fn in (check_coverage, check_schema, check_hashes, check_refs, check_cycles,
               check_evidence, check_unknowns, check_scope, check_integrity, check_no_forbidden):
        try:
            fn(res)
        except Exception as exc:  # pragma: no cover
            res.add(fn.__name__, False, f"執行例外：{exc}")
    if args.json:
        print(json.dumps([{"name": n, "ok": ok, "detail": d} for n, ok, d in res.items], ensure_ascii=False))
    print(f"\n總計：{sum(1 for _, ok, _ in res.items if ok)}/{len(res.items)} 通過")
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
