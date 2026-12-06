#!/usr/bin/env python3
"""SKL-05-R02 — 離線資料驗證器（結構驗證 + 語意審查範圍宣告）。

## 輸出契約（負向測試依賴）

每項檢查輸出一行：

    CHECK <check_id> <PASS|FAIL> <error_code> [<detail>]

- `check_id` 穩定（例如 `state.transition`）；同一 id 只會出現一次。
- `error_code` 是穩定的英文代碼（例如 `E_UNKNOWN_TO_VERIFIED`）；
  PASS 時為 `OK`。負向測試以 (check_id, error_code) 精確比對，
  絕不搜尋一般字串。
- 人類可讀的 `FAIL  [category] name: detail` 仍並行輸出，供人閱讀。

## R02 相對 R01 的關鍵變更（回應第二輪稽核）

1. **證據所有權**（`evidence.ownership`）
   每個 Skill 的證據必須綁定「自己」的 source_path、line 與 source_hash；
   若引文存在於另一個 Skill，一律 `E_EVIDENCE_FOREIGN_SKILL`。
   —— R01 只驗「引文在該行存在」，會放過跨 Skill 錯綁。

2. **關係邊證據作用域**（`evidence.edge_scope`）
   邊的證據必須來自「邊的兩端」或「該管線入口 Skill」
   （`HOME_OF_ENTRY`，明列），不得任意跨 Skill 借用。

3. **完整 Schema**（`schema.decisions`、`schema.triggers`、`schema.relations`、`schema.conflicts`）
   `skill_schema.json` 新增 decisions/trigger/relation/conflict 四種定義，
   驗證器把正式物件全量送入。

4. **63 條原始關係處置覆蓋**（`relations.disposition_coverage`）
   `source/relation_dispositions.json` 必須逐條覆蓋 4d003af 的 63 條原始關係；
   每條有唯一處置，且處置與現行資料一致。

5. **前提條件作用域**（`relations.prerequisite_scope`）
   每一條 `prerequisite` 必須有非空的 `condition`。

6. **統計**（`stats.consistency`）
   重跑 builder 比對；且**不得**在驗證前先重建（汙染才能被看到）。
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
SRC = ROOT / "docs" / "audit" / "skl05" / "source"
GEN = ROOT / "docs" / "audit" / "skl05" / "generated"
EXTRACT = SRC / "extract.json"
DECISIONS = SRC / "review_decisions.json"
APPROVED_HASHES = SRC / "skl04e_approved_skill_hashes.csv"
DISPOSITIONS = SRC / "relation_dispositions.json"
CHANGE_MANIFEST = SRC / "change_manifest.json"
STATS = GEN / "registry_stats.json"
BUILDER = ROOT / "tools" / "skl05_build_registry.py"
SCHEMA_FILE = ROOT / "docs" / "audit" / "skl05" / "skill_schema.json"

SCHEMA = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))

FORBIDDEN_PREFIXES = (
    "app.py", "reach_video/", "reach_mcp/", "reach_mcp.py", "serve_asgi.py",
    "reach_cli/", "templates/", "static/", "schemas/", "skill/", "data/",
)
PROTECTED_OLD = (
    "docs/audit/skl05/skill_capabilities.json",
    "docs/audit/skl05/skill_triggers.json",
    "docs/audit/skl05/skill_relationships.json",
    "docs/audit/skl05/skill_conflicts_verified.json",
    "docs/audit/skl05/skl05_skills.json",
    "docs/audit/skl05/skl05_neighbors.json",
    "docs/audit/skl05/skl05_conflicts_raw.json",
)
VALID_EDGE_TYPES = {"alternative", "sequential", "prerequisite", "delegates_to",
                    "composable", "conflicting", "unknown"}
VALID_SUBTYPES = {"rework"}

# SKL-05 管轄路徑（r6 修正）：scope.committed（E_UNMANIFESTED_CHANGE）只比對這些路徑，
# 管轄範圍外的變更（如 reach_router/**、docs/governance/**）不列入，
# 以免合併其他工作線（router-p1、M4）時誤判越權。
# scope.forbidden 維持全域檢查，規則一字不改；命中禁區路徑的未列管變更
# 仍計入 scope.committed（負向測試 case_01 契約：app.py 注入必須同時觸發兩碼）。
GOVERNED_PREFIXES = (
    "docs/audit/skl05/",
    "tools/skl05_",
    "tests/test_skl05_",
    "skill/",
)


def _in_scope(path: str) -> bool:
    return path.startswith(GOVERNED_PREFIXES) or path.startswith(FORBIDDEN_PREFIXES)

# 管線入口 → 其內部階段（關係邊證據可來自入口）
HOME_OF_ENTRY: dict[str, set[str]] = {
    "short-drama": {
        "short-drama-develop", "short-drama-novel-analyze", "short-drama-write",
        "short-drama-assets", "short-drama-image-prompts", "short-drama-storyboard",
        "short-drama-video-prompts", "short-drama-produce", "short-drama-edit",
        "short-drama-review",
    },
}


# ---------------------------------------------------------------------------
# 結果容器：check_id / error_code 是負向測試的契約
# ---------------------------------------------------------------------------


class Result:
    def __init__(self) -> None:
        self.items: list[dict] = []
        self.seen_ids: set[str] = set()

    def add(self, check_id: str, error_code: str, ok: bool, detail: str = "", category: str = "") -> None:
        if check_id in self.seen_ids:
            raise RuntimeError(f"check_id 重複：{check_id}")
        self.seen_ids.add(check_id)
        self.items.append({"check_id": check_id, "ok": ok, "error_code": "OK" if ok else error_code,
                           "detail": detail, "category": category})
        if ok:
            print(f"CHECK {check_id} PASS OK")
        else:
            print(f"CHECK {check_id} FAIL {error_code}")
            print(f"FAIL  [{category}] {check_id}: {detail}")

    def ok(self) -> bool:
        return all(i["ok"] for i in self.items)


def run_git(*args: str) -> tuple[int, str]:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT,
                       capture_output=True, text=True, errors="replace")
    return r.returncode, r.stdout


def git_name_status(base: str, candidate: str) -> list[tuple[str, str, str]]:
    rc, out = run_git("diff", "--name-status", "-M", "-z", "--find-renames", base, candidate)
    if rc != 0:
        return []
    parts = out.split("\0")
    rows: list[tuple[str, str, str]] = []
    i, n = 0, len(parts)
    while i < n:
        st = parts[i]
        if not st:
            i += 1
            continue
        if st.startswith(("R", "C")):
            rows.append((st[0], parts[i + 1], parts[i + 2]))
            i += 3
        else:
            rows.append((st[0], parts[i + 1] if i + 1 < n else "", ""))
            i += 2
    return [r for r in rows if r[1] and r[0]]


# ---------------------------------------------------------------------------
# 檢查
# ---------------------------------------------------------------------------


def check_git_identity(res: Result, base: str, candidate: str) -> None:
    ok_all = True
    details = []
    for label, ref in (("base", base), ("candidate", candidate)):
        rc, out = run_git("rev-parse", "--verify", f"{ref}^{{commit}}")
        if rc != 0:
            ok_all = False
            details.append(f"{ref} 無法解析")
    res.add("git.identity", "E_GIT_REF_UNRESOLVED", ok_all, "; ".join(details))
    rc, _ = run_git("merge-base", "--is-ancestor", base, candidate)
    res.add("git.ancestry", "E_GIT_BASE_NOT_ANCESTOR", rc == 0, "" if rc == 0 else "base 不是 candidate 的祖先")


def load_manifest() -> dict:
    return json.loads(CHANGE_MANIFEST.read_text(encoding="utf-8")) if CHANGE_MANIFEST.exists() else {}


def check_scope_committed(res: Result, base: str, candidate: str) -> None:
    manifest = load_manifest().get("changed", [])
    if not manifest:
        res.add("scope.committed", "E_CHANGE_MANIFEST_MISSING", False, str(CHANGE_MANIFEST), "scope")
        return
    rows = git_name_status(base, candidate)
    if not rows:
        # base 與 candidate 相同（例如 base=HEAD）：無變更本身不是缺陷；
        # 但後續比對會因為 manifest 無對應而失敗，交由 scope.manifest_accuracy 判定。
        res.add("scope.committed", "E_NO_GIT_DIFF", True, "base 與 candidate 相同，僅檢查 manifest 一致性", "scope")
        rows = []
    forbidden, actual, in_scope = [], set(), set()
    for st, old, new in rows:
        path = new if st in ("R", "C") and new else old
        actual.add(path)
        if any(path.startswith(p) for p in FORBIDDEN_PREFIXES):
            forbidden.append(f"{st}:{path}")
        if _in_scope(path):
            in_scope.add(path)
    # scope.committed／renames／deletions 只看管轄（＋禁區）路徑；其餘路徑不列入。
    # manifest_accuracy 仍以完整 actual 比對，避免 manifest 虛報管轄外路徑。
    unexpected = sorted(in_scope - set(manifest))
    unrecorded = sorted(set(manifest) - actual)
    renamed = [f"{o}->{n}" for st, o, n in rows
               if st in ("R", "C") and (_in_scope(o) or _in_scope(n))]
    res.add("scope.forbidden", "E_SCOPE_FORBIDDEN", not forbidden, "; ".join(forbidden[:6]), "scope")
    res.add("scope.committed", "E_UNMANIFESTED_CHANGE", not unexpected, f"未授權={unexpected[:6]}", "scope")
    res.add("scope.manifest_accuracy", "E_MANIFEST_STALE", not unrecorded, f"虛報={unrecorded[:6]}", "scope")
    res.add("scope.renames", "E_UNAUTHORIZED_RENAME", not renamed, "; ".join(renamed[:3]), "scope")
    deleted = [o for st, o, _ in rows if st == "D" and _in_scope(o)]
    bad_del = [p for p in deleted if p in PROTECTED_OLD or p not in manifest]
    res.add("scope.deletions", "E_UNAUTHORIZED_DELETE", not bad_del, f"{bad_del[:5]}", "scope")


def check_scope_worktree(res: Result) -> None:
    rc, out = run_git("status", "--porcelain=v1")
    if rc != 0:
        res.add("scope.worktree", "E_GIT_STATUS_FAILED", False, "git status 失敗", "scope")
        return
    dirty = [l for l in out.splitlines() if l.strip()]
    res.add("scope.worktree", "E_WORKTREE_DIRTY", not dirty, "\n".join(dirty[:6]), "scope")


def check_skill_integrity(res: Result, ex: dict) -> None:
    import csv
    approved: dict[str, str] = {}
    if not APPROVED_HASHES.exists():
        res.add("integrity.manifest", "E_APPROVED_HASHES_MISSING", False, str(APPROVED_HASHES), "integrity")
        return
    with APPROVED_HASHES.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            approved[row["source_path"]] = row["approved_skl04e_sha256"]
    by_path = {s["source_path"]: s for s in ex["skills"]}
    missing, extra = set(approved) - set(by_path), set(by_path) - set(approved)
    path_ok = not missing and not extra
    res.add("integrity.path_set", "E_PATH_SET_MISMATCH", path_ok,
            f"缺={sorted(missing)[:3]} 多={sorted(extra)[:3]}", "integrity")
    bad = [p for p in approved if p in by_path and by_path[p]["source_hash"] != "sha256:" + approved[p]]
    res.add("integrity.hashes", "E_HASH_MISMATCH", not bad, f"不符={bad[:5]}", "integrity")
    rc, out = run_git("rev-parse", "HEAD:skill")
    tree_ok = rc == 0 and ex["skill_tree"] == out.strip()
    res.add("integrity.skill_tree", "E_SKILL_TREE_MISMATCH", tree_ok,
            f"extract={ex['skill_tree']} HEAD={out.strip() if rc == 0 else '?'}", "integrity")


def _jsonschema_validate(res: Result, check_id: str, instance, schema: dict, category: str) -> None:
    """以 SCHEMA 為根驗證單一 $defs 定義；schema 以 `_name` 標示定義名。"""
    try:
        import jsonschema  # type: ignore
    except ImportError:
        res.add(check_id, "E_JSONSCHEMA_MISSING", False, "jsonschema 未安裝；Schema 檢查不得略過", category)
        return
    # 以 SCHEMA 的 $defs 為命名空間，再用一個臨時根包住子定義
    root = {
        "$schema": SCHEMA.get("$schema"),
        "$defs": SCHEMA["$defs"],
        "$ref": "#/$defs/" + schema["_name"],
    }
    try:
        jsonschema.validate(instance=instance, schema=root)
    except jsonschema.ValidationError as exc:
        path = "/".join(map(str, exc.absolute_path))
        code = "E_SCHEMA_REQUIRED" if exc.validator == "required" else "E_SCHEMA_TYPE"
        res.add(check_id, code, False, f"{exc.message} at /{path}", category)
        return
    res.add(check_id, "E_SCHEMA_INVALID", True, "", category)


def check_schema(res: Result, ex: dict, dec: dict) -> None:
    # decisions：skills
    _jsonschema_validate(res, "schema.decisions",
                         {"schema_version": "1.0.0", "skills": list(dec["skills"].values())},
                         {**SCHEMA["$defs"]["decisions"], "_name": "decisions"}, "schema")
    # triggers
    trigger_objs = [dict(s["skill_id"] and {"skill_id": s["skill_id"],
                      "positive_triggers": s.get("positive_triggers", []),
                      "negative_triggers": s.get("negative_triggers", []),
                      "not_applicable_cases": s.get("not_applicable_cases", []),
                      "scope_limits": s.get("scope_limits", []),
                      "verification_status": s["verification_status"]})
                    for s in dec["skills"].values()]
    _jsonschema_validate(res, "schema.triggers", {"skills": trigger_objs},
                         {**SCHEMA["$defs"]["trigger_document"], "_name": "trigger_document"}, "schema")
    # relations
    _jsonschema_validate(res, "schema.relations", {"edges": dec["edges"]},
                         {**SCHEMA["$defs"]["relationship_document"], "_name": "relationship_document"}, "schema")
    # conflicts
    _jsonschema_validate(res, "schema.conflicts", {"conflicts": dec["conflicts"]},
                         {**SCHEMA["$defs"]["conflict_document"], "_name": "conflict_document"}, "schema")


def check_decision_hash_binding(res: Result, ex: dict, dec: dict) -> None:
    """decisions 的 source_hash 必須等於 extract 的 source_hash（證據所有權的一部分）。"""
    hashes = {s["skill_id"]: s["source_hash"] for s in ex["skills"]}
    bad = [f"{sid}: decisions hash 與 extract 不同" for sid, d in dec["skills"].items()
           if d.get("source_hash") != hashes.get(sid)]
    res.add("integrity.decisions_hashes", "E_HASH_MISMATCH", not bad, "; ".join(bad[:5]), "integrity")


def check_evidence(res: Result, ex: dict, dec: dict) -> None:
    """逐字回指 + 所有權（source_path 必須屬於該 Skill）。"""
    sid_by_path = {s["source_path"]: s["skill_id"] for s in ex["skills"]}
    lines = {s["skill_id"]: [t for _, t in s["lines"]] for s in ex["skills"]}
    hashes = {s["skill_id"]: s["source_hash"] for s in ex["skills"]}
    foreign: list[str] = []
    bad_line: list[str] = []
    bad_quote: list[str] = []
    total = 0

    def check_ev(owner_sid: str, ev: dict, where: str) -> None:
        nonlocal total
        total += 1
        path, line, quote = ev.get("source_path"), ev.get("line"), ev.get("quote", "")
        if not isinstance(path, str) or not isinstance(line, int) or not isinstance(quote, str) or not quote:
            bad_quote.append(f"{where}: 證據形狀不合法")
            return
        if path not in sid_by_path:
            bad_quote.append(f"{where}: source_path 不屬於任何 Skill")
            return
        ev_sid = sid_by_path[path]
        if owner_sid and ev_sid != owner_sid:
            foreign.append(f"{where}: 證據屬 {ev_sid}，已錯綁到 {owner_sid}")
            # 仍檢查引文位置，以區分「錯綁」與「引文也不存在」
            if 1 <= line <= len(lines[ev_sid]) and quote not in lines[ev_sid][line - 1]:
                bad_quote.append(f"{where}: 引文不在 {ev_sid}:{line}")
            return
        if line < 1 or line > len(lines[ev_sid]):
            bad_line.append(f"{where}: 行號 {line} 超出 {ev_sid}")
            return
        if quote not in lines[ev_sid][line - 1]:
            bad_quote.append(f"{where}: 引文不在 {ev_sid}:{line}")

    for sid, d in dec["skills"].items():
        for key in ("input_types_evidence", "output_types_evidence", "preconditions_evidence",
                    "required_actions_evidence", "prohibited_actions_evidence",
                    "postconditions_evidence", "media_evidence", "side_effects_evidence",
                    "positive_triggers", "negative_triggers", "not_applicable_cases", "scope_limits"):
            for i, ev in enumerate(d.get(key, [])):
                check_ev(sid, ev, f"{sid}.{key}[{i}]")

    res.add("evidence.line_ref", "E_EVIDENCE_LINE_INVALID", not bad_line, "; ".join(bad_line[:4]), "evidence")
    res.add("evidence.quote_ref", "E_EVIDENCE_QUOTE_MISMATCH", not bad_quote, "; ".join(bad_quote[:4]), "evidence")
    res.add("evidence.ownership", "E_EVIDENCE_FOREIGN_SKILL", not foreign, "; ".join(foreign[:4]), "evidence")


def check_edge_evidence(res: Result, ex: dict, dec: dict) -> None:
    """關係邊證據：必須來自兩端 Skill，或該管線入口 Skill。"""
    sid_by_path = {s["source_path"]: s["skill_id"] for s in ex["skills"]}
    lines = {s["skill_id"]: [t for _, t in s["lines"]] for s in ex["skills"]}
    out_of_scope, bad_quote = [], []
    for i, e in enumerate(dec["edges"]):
        ev = e["evidence"]
        sid = sid_by_path.get(ev["source_path"])
        if sid is None:
            out_of_scope.append(f"edges[{i}]: 證據路徑不屬於任何 Skill")
            continue
        a, b = e["from"], e["to"]
        allowed = {a, b}
        for entry, members in HOME_OF_ENTRY.items():
            if a in members and b in members:
                allowed.add(entry)
        if sid not in allowed:
            out_of_scope.append(f"edges[{i}] {a}->{b}: 證據屬 {sid}（不在端點或入口）")
            continue
        ln = ev["line"]
        if ln < 1 or ln > len(lines[sid]) or ev["quote"] not in lines[sid][ln - 1]:
            bad_quote.append(f"edges[{i}] {a}->{b}: 引文不在 {sid}:{ln}")
    res.add("evidence.edge_scope", "E_EDGE_EVIDENCE_OUT_OF_SCOPE", not out_of_scope,
            "; ".join(out_of_scope[:4]), "evidence")
    res.add("evidence.edge_backref", "E_EDGE_EVIDENCE_QUOTE_MISMATCH", not bad_quote,
            "; ".join(bad_quote[:4]), "evidence")


def check_relations(res: Result, ex: dict, dec: dict) -> None:
    ids = {s["skill_id"] for s in ex["skills"]}
    bad_target, bad_type, dup = [], [], []
    seen: dict[tuple, int] = {}
    for i, e in enumerate(dec["edges"]):
        for k in ("from", "to"):
            if e.get(k) not in ids:
                bad_target.append(f"edges[{i}].{k}={e.get(k)}")
        if e["type"] not in VALID_EDGE_TYPES:
            bad_type.append(f"edges[{i}].type={e['type']}")
        elif e.get("subtype") and e["subtype"] not in VALID_SUBTYPES:
            bad_type.append(f"edges[{i}].subtype={e['subtype']}")
        key = (e["from"], e["to"], e["type"], e.get("subtype") or "")
        if key in seen:
            dup.append(f"edges[{seen[key]}] == edges[{i}]")
        seen[key] = i
    res.add("relations.targets", "E_EDGE_TARGET_UNKNOWN", not bad_target, "; ".join(bad_target[:4]), "relations")
    res.add("relations.types", "E_EDGE_TYPE_INVALID", not bad_type, "; ".join(bad_type[:4]), "relations")
    res.add("relations.duplicates", "E_EDGE_DUPLICATE", not dup, "; ".join(dup[:3]), "relations")

    # prerequisite 必須有條件作用域
    no_cond = [f"{e['from']}->{e['to']}" for e in dec["edges"]
               if e["type"] == "prerequisite" and not (e.get("condition") or "").strip()]
    res.add("relations.prerequisite_scope", "E_PREREQUISITE_WITHOUT_CONDITION", not no_cond,
            f"{no_cond[:4]}", "relations")

    # 循環
    graph: dict[str, list[str]] = {}
    for e in dec["edges"]:
        if e["type"] in ("prerequisite", "sequential") and e.get("subtype") != "rework":
            graph.setdefault(e["from"], []).append(e["to"])
    color: dict[str, int] = {}
    cycles: list[str] = []

    def dfs(n: str, stack: list[str]) -> None:
        color[n] = 1
        stack.append(n)
        for m in graph.get(n, []):
            if color.get(m) == 1:
                cycles.append(" -> ".join(stack[stack.index(m):] + [m]))
            elif color.get(m, 0) == 0:
                dfs(m, stack)
        stack.pop()
        color[n] = 2

    for n in list(graph):
        if color.get(n, 0) == 0:
            dfs(n, [])
    res.add("relations.cycles", "E_DEPENDENCY_CYCLE", not cycles, "; ".join(cycles[:3]), "relations")


def check_dispositions(res: Result, dec: dict) -> None:
    if not DISPOSITIONS.exists():
        res.add("relations.disposition_coverage", "E_DISPOSITION_MISSING", False, str(DISPOSITIONS), "relations")
        return
    doc = json.loads(DISPOSITIONS.read_text(encoding="utf-8"))
    rows = doc.get("rows", [])
    numbers = [r.get("old_number") for r in rows]
    expected = list(range(1, 64))
    ok = sorted(numbers) == expected
    missing = [n for n in expected if n not in numbers]
    res.add("relations.disposition_coverage", "E_DISPOSITION_UNCOVERED", ok,
            f"缺={missing[:6]} 共 {len(rows)} 列", "relations")
    bad = [r["old_number"] for r in rows
           if not (r.get("disposition") or "").strip() or not (r.get("reason") or "").strip()
           or r.get("disposition") == "UNMAPPED"]
    res.add("relations.disposition_reasoned", "E_DISPOSITION_UNMAPPED", not bad, f"{bad[:6]}", "relations")
    # 處置必須與現行資料一致
    E = {(e["from"], e["to"]): e for e in dec["edges"]}
    NA = {(x["from"], x["to"]) for x in dec.get("triples_not_alternative", [])}
    CF = {(c["a"], c["b"]) for c in dec["conflicts"]}
    mismatch = []
    for r in rows:
        cur = r.get("current", {})
        kind = cur.get("kind")
        pair = (r["from"], r["to"])
        if kind == "edge":
            e = E.get(pair)
            if not e or e["type"] != cur.get("type") or (e.get("subtype") or None) != cur.get("subtype"):
                mismatch.append(f"#{r['old_number']} 標 edge({cur.get('type')}) 但現行不符")
        elif kind == "not_alternative":
            if pair not in NA:
                mismatch.append(f"#{r['old_number']} 標 not_alternative 但不在清單")
        elif kind == "conflict":
            if pair not in CF:
                mismatch.append(f"#{r['old_number']} 標 conflict({cur.get('id')}) 但不在衝突清單")
        elif kind == "none":
            if pair in E or pair in NA or pair in CF:
                mismatch.append(f"#{r['old_number']} 標 none 但現行仍有紀錄")
    res.add("relations.disposition_consistency", "E_DISPOSITION_STALE", not mismatch,
            "; ".join(mismatch[:5]), "relations")


def check_state(res: Result, dec: dict) -> None:
    """狀態機：直接把「verified 但欄位仍是 unknown」判為 E_UNKNOWN_TO_VERIFIED。

    這與 R01 不同：R01 只靠 gate / 審查證據間接攔下，`state.transition` 本身仍是 PASS。
    R02 起，狀態機自己必須拒絕。
    """
    unknown_to_verified, pending_verified, bad_unknown, router_unreviewed = [], [], [], []
    for sid, d in dec["skills"].items():
        st = d["verification_status"]
        nrf = d.get("needs_review_fields", [])
        if st == "verified":
            # verified 不得帶著任何 unknown 能力欄位
            if d["media_capability"] == "unknown":
                unknown_to_verified.append(f"{sid}: verified 但 media_capability=unknown")
            if d["execution_type"] == "unknown":
                unknown_to_verified.append(f"{sid}: verified 但 execution_type=unknown")
            if d["side_effects"].get("unknown") == "present":
                unknown_to_verified.append(f"{sid}: verified 但 side_effects.unknown=present")
            if nrf:
                pending_verified.append(f"{sid}: verified 但有待解欄位 {nrf}")
        if st == "unknown" and (d["media_capability"] != "unknown" or d["execution_type"] != "unknown"):
            bad_unknown.append(f"{sid}: unknown 但 media/exec 非 unknown")
        if d["execution_type"] == "router" and not d.get("execution_type_manual_verified", False):
            router_unreviewed.append(sid)
    res.add("state.transition", "E_UNKNOWN_TO_VERIFIED", not unknown_to_verified,
            "; ".join(unknown_to_verified[:5]), "state")
    res.add("state.pending", "E_VERIFIED_WITH_PENDING_FIELDS", not pending_verified,
            "; ".join(pending_verified[:5]), "state")
    res.add("state.unknown_consistency", "E_UNKNOWN_STATE_INCONSISTENT", not bad_unknown,
            "; ".join(bad_unknown[:5]), "state")
    res.add("state.router", "E_ROUTER_UNREVIEWED", not router_unreviewed,
            f"{router_unreviewed[:5]}", "state")


def check_verification(res: Result, dec: dict) -> None:
    ex = json.loads(EXTRACT.read_text(encoding="utf-8"))
    hashes = {s["skill_id"]: s["source_hash"] for s in ex["skills"]}
    no_evidence, no_review, stale_review = [], [], []
    for sid, d in dec["skills"].items():
        if d["verification_status"] != "verified":
            continue
        if d["media_capability"] in ("yes", "partial") and not d.get("media_evidence"):
            no_evidence.append(f"{sid}: verified 但 media 無證據")
        if d["side_effects"].get("unknown") == "present":
            no_evidence.append(f"{sid}: verified 但有 unknown 副作用")
        hr = d.get("human_review")
        if not hr:
            no_review.append(sid)
        elif hr.get("source_hash") != hashes.get(sid):
            stale_review.append(sid)
    res.add("state.verification", "E_VERIFIED_WITHOUT_EVIDENCE", not no_evidence,
            "; ".join(no_evidence[:5]), "state")
    res.add("state.human_review", "E_VERIFIED_WITHOUT_HUMAN_REVIEW", not no_review,
            f"{no_review[:5]}", "state")
    res.add("state.human_review_stale", "E_HUMAN_REVIEW_STALE", not stale_review,
            f"{stale_review[:5]}", "state")


def check_gate(res: Result, dec: dict) -> None:
    policy = dec.get("execution_gate_policy")
    bad, missing_policy = [], policy is None
    if policy:
        for sid, d in dec["skills"].items():
            if d["verification_status"] != "verified":
                continue
            if d["media_capability"] == "unknown" or d["side_effects"].get("unknown") == "present":
                bad.append(f"{sid}: verified 卻帶未知風險")
    res.add("gate.policy", "E_GATE_POLICY_MISSING", not missing_policy, "", "gate")
    res.add("gate.unknown_side_effects", "E_UNKNOWN_SIDE_EFFECT_EXECUTABLE", not bad,
            "; ".join(bad[:5]), "gate")


def check_coverage(res: Result, ex: dict, dec: dict) -> None:
    ids = [s["skill_id"] for s in ex["skills"]]
    res.add("coverage.total", "E_SKILL_COUNT", len(ids) == 297, f"{len(ids)}", "coverage")
    res.add("coverage.unique_ids", "E_DUPLICATE_SKILL_ID", len(ids) == len(set(ids)),
            f"unique={len(set(ids))}", "coverage")
    diff = set(ids) ^ set(dec["skills"])
    res.add("coverage.decisions_join", "E_DECISIONS_EXTRACT_MISMATCH", not diff,
            f"{sorted(diff)[:5]}", "coverage")


def check_stats(res: Result) -> None:
    cp = subprocess.run([sys.executable, str(BUILDER), "--check"], cwd=ROOT,
                        capture_output=True, text=True)
    out = (cp.stdout or "") + (cp.stderr or "")
    res.add("stats.consistency", "E_STATS_DRIFT", cp.returncode == 0, out.strip()[:300], "stats")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="4d003af163dec4da9d864f5449edb8cd445d8c99")
    # r7：candidate 預設取 change_manifest.candidate（SKL-05 最後交付的 commit），
    # 沒有這個欄位才退回 HEAD；明確傳入 --candidate 時以傳入值為準。
    ap.add_argument("--candidate", default=None,
                    help="預設取 change_manifest.candidate，無此欄位則 HEAD")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    candidate = args.candidate or load_manifest().get("candidate") or "HEAD"

    res = Result()
    rc, _ = run_git("rev-parse", "--verify", "HEAD")
    if rc != 0:
        res.add("git.repo", "E_NOT_A_GIT_REPO", False, "不是 git repo", "git")
        return 1

    ex = json.loads(EXTRACT.read_text(encoding="utf-8"))
    dec = json.loads(DECISIONS.read_text(encoding="utf-8"))

    checks = [
        ("git", lambda: (check_git_identity(res, args.base, candidate))),
        ("scope", lambda: (check_scope_committed(res, args.base, candidate),
                           check_scope_worktree(res))),
        ("integrity", lambda: (check_skill_integrity(res, ex), check_decision_hash_binding(res, ex, dec))),
        ("schema", lambda: check_schema(res, ex, dec)),
        ("evidence", lambda: (check_evidence(res, ex, dec), check_edge_evidence(res, ex, dec))),
        ("relations", lambda: (check_relations(res, ex, dec), check_dispositions(res, dec))),
        ("state", lambda: (check_state(res, dec), check_verification(res, dec))),
        ("gate", lambda: check_gate(res, dec)),
        ("coverage", lambda: check_coverage(res, ex, dec)),
        ("stats", lambda: check_stats(res)),
    ]
    for name, fn in checks:
        try:
            fn()
        except Exception as exc:
            res.add(f"crash.{name}", "E_CHECK_CRASH", False, f"{type(exc).__name__}: {exc}", "crash")

    ok = res.ok()
    if args.json:
        print(json.dumps({"ok": ok, "items": res.items}, ensure_ascii=False, indent=2))
    passed = sum(1 for i in res.items if i["ok"])
    print(f"\n總計：{passed}/{len(res.items)} 通過")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
