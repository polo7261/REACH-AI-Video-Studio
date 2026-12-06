#!/usr/bin/env python3
"""SKL-05-R01 — 原始 Skill 抽取器（決定性、無語意推論）。

用途：把 `skill/<category>/<skill_id>/SKILL.md` 的原文機械抽取成
`docs/audit/skl05/source/extract.json`，供 Registry Builder 使用；本工具
不做能力、關係、副作用等任何語意判斷，只回傳可由原文逐字回指的證據點。

保證：
  - 讀取 `skill/` tree 的固定 commit（預設 HEAD:skill tree hash），支援 `--skill-tree`。
  - 同一 `(skill_tree, extractor_version)` 必定產生相同 `extract.json`：
    輸出無時間戳、無絕對路徑、無 dict 順序依賴，keys 以 skill_id 排序。
  - 路徑使用 `/` 分隔、relative to repo root。

輸出結構（extract.json v2）：
  {
    "schema_version": "2.0.0",
    "skill_tree": "<40-hex>",
    "extractor_version": "1.0.0",
    "generated_from_commit": "<40-hex>",
    "skills": [
      {"skill_id", "category", "source_path", "source_hash", "raw_hash",
       "name", "description", "lines": [[n, text], ...]},
      ...
    ]
  }

`source_hash` = sha256 of file bytes（與 SKL-04E 核准清單相同定義）。
`raw_hash`    = sha256 of normalized newline contents（\r\n → \n），供比對。

用法：
  python3 tools/skl05_extract_sources.py            # 寫入 extract.json
  python3 tools/skl05_extract_sources.py --check    # 只比對，不寫入（ret 1 表示不同）
  python3 tools/skl05_extract_sources.py --skill-tree <hash>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "audit" / "skl05" / "source" / "extract.json"
EXTRACTOR_VERSION = "1.0.0"
SKILL_PATH_RE = re.compile(r"^skill/([^/]+)/([^/]+)/SKILL\.md$")


def git(*args: str) -> str:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT,
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {r.stderr.strip()[:200]}")
    return r.stdout


def resolve_skill_tree(explicit: str | None) -> tuple[str, str]:
    """回傳 (skill_tree_hash, commit_used_for_provenance)。"""
    if explicit:
        tree = git("rev-parse", "--verify", f"{explicit}^{{tree}}").strip()
        # 只有能 resolve 成 commit 的 hash 才記錄 commit；否則用 tree 自身
        commit = git("rev-parse", "--verify", f"{explicit}^{{commit}}").strip()
        return tree, commit
    commit = git("rev-parse", "HEAD").strip()
    tree = git("rev-parse", "HEAD:skill").strip()
    return tree, commit


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_blob(tree: str, path: str) -> bytes:
    r = subprocess.run(["git", "cat-file", "blob", f"{tree}:{path}"], cwd=ROOT,
                       capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"cannot read blob {tree}:{path}")
    return r.stdout


def parse_frontmatter(text: str) -> dict:
    """極簡 YAML frontmatter 讀取（只取 name / description 單行或雙行引號值）。"""
    fm = {"name": None, "description": None}
    if not text.startswith("---\n"):
        return fm
    end = text.find("\n---", 4)
    if end < 0:
        return fm
    block = text[4:end]
    name_m = re.search(r"^name:\s*(.+)$", block, re.M)
    if name_m:
        val = name_m.group(1).strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        fm["name"] = val
    desc_m = re.search(r"^description:\s*(.*)$", block, re.M)
    if desc_m:
        val = desc_m.group(1).strip()
        # 可能是 block scalar；退化成首行即可（證據完整性由行號 backref 檢查）
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        fm["description"] = val
    return fm


def build(skill_tree: str, commit: str) -> dict:
    listing = [p for p in git("ls-tree", "-r", "-z", "--name-only", skill_tree).split("\0") if p]
    rows = []
    for rel in listing:
        p = f"skill/{rel}"
        m = SKILL_PATH_RE.match(p)
        if not m:
            continue
        category, skill_id = m.group(1), m.group(2)
        data = read_blob(skill_tree, rel)
        text = data.decode("utf-8", errors="replace")
        normalized = text.replace("\r\n", "\n")
        fm = parse_frontmatter(normalized)
        lines = [ln for ln in normalized.split("\n")]
        rows.append({
            "skill_id": skill_id,
            "category": category,
            "source_path": p,
            "source_hash": "sha256:" + sha256_hex(data),
            "raw_hash": "sha256:" + sha256_hex(normalized.encode("utf-8")),
            "name": fm["name"],
            "description": fm["description"],
            "line_count": len(lines),
            "lines": [[i + 1, line] for i, line in enumerate(lines)],
        })
    rows.sort(key=lambda r: r["skill_id"])
    return {
        "schema_version": "2.0.0",
        "skill_tree": skill_tree,
        "extractor_version": EXTRACTOR_VERSION,
        "generated_from_commit": commit,
        "skills": rows,
    }


def canonical(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill-tree", default=None)
    ap.add_argument("--check", action="store_true", help="只比對現有 extract.json（ret 1 = 不同）")
    ap.add_argument("--json", action="store_true", help="輸出 JSON 報表")
    args = ap.parse_args()

    tree, commit = resolve_skill_tree(args.skill_tree)
    payload = build(tree, commit)
    text = canonical(payload)

    if args.check:
        if not OUT.exists():
            print(f"DRIFT extract.json 不存在：{OUT}", file=sys.stderr)
            return 1
        existing = json.loads(OUT.read_text(encoding="utf-8"))
        # drift 只看「內容」：skill_tree、extractor_version 與全部 skills；
        # generated_from_commit 是產生當時的 HEAD，可能隨 commit 前進，不列入 drift。
        def content(obj: dict) -> dict:
            return {k: obj[k] for k in ("schema_version", "skill_tree", "extractor_version", "skills")}
        ok = canonical(content(existing)) == canonical(content(payload))
        print(f"{'PASS' if ok else 'FAIL'} extract.json: skill_tree={tree} skills={len(payload['skills'])} drift={not ok}")
        return 0 if ok else 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} skills={len(payload['skills'])} skill_tree={tree} extractor={EXTRACTOR_VERSION}")
    if args.json:
        print(json.dumps({"skill_tree": tree, "skills": len(payload["skills"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
