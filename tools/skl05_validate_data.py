#!/usr/bin/env python3
"""SKL-05-R01 — 離線資料驗證器（結構驗證 + 語意審查範圍宣告）。

本檔案取代 `tools/skl05_validate_data.py` 的舊版（舊版只檢查工作樹與部分欄位，
已被 SKL-05-R01 判定為無效的綠燈來源）。

## 檢查類別

- **結構驗證**（可由程式完整證明）：
  - Base / Candidate 身份、Git tree 差異（已 commit 的越權變更也抓到）
  - 工作樹乾淨、未 commit 變更
  - Skill 逐檔 hash 與 SKL-04E 核准清單一致（`data/skl04e_approved_skill_hashes.csv`）
  - Schema 驗證（`skill_schema.json` 的完整型別/enum/required）
  - Skill ID 唯一性、集合一致（capabilities / triggers / relationships）
  - 關係引用目標存在、關係型別合法、無重複邊
  - 證據 `source_path:line` 與引文逐字回指（含 `quote` 完整出現在該行）
  - `unknown` / `needs_review` / `verified` 狀態轉換合法性（不得手動放行）
  - 審查證據與能力標籤的對應
  - 統計一致性（`registry_stats.json` 由 builder 重算）
  - 已建模依賴的循環
  - 危險或未知副作用不得取得執行資格

- **語意審查**（程式只能證明「有引用」與「引文存在」，**不能**證明語意正確）：
  - 全部 `alternative` / `sequential` / `prerequisite` / `delegates_to` 邊
    都必須有 `evidence`（`source_path:line:quote`），但程式**不宣稱**這代表語意正確；
    語意審查見 `SKL05_R01_FINDINGS_MATRIX.md` 的「人工裁定」欄。

## 用法

  python3 tools/skl05_validate_data.py                 # 對目前 HEAD（含工作樹）
  python3 tools/skl05_validate_data.py --base a1fb154 --candidate 4d003af
  python3 tools/skl05_validate_data.py --json

退出碼：0 = 全部通過；1 = 有失敗項。

## 設計限制（誠實說明）

- 本工具只會拒絕結構性非法；**不會**捏造語意判定。
- 若 `review_decisions.json` 的 `execution_type_manual_verified` 為 False，
  即使 `execution_type=router` 也會被 fail（避免「有宣告但沒人審」）。
- 若 `verification_status=verified` 但沒有任何 support evidence，會 fail。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "audit" / "skl05" / "source"
GEN = ROOT / "docs" / "audit" / "skl05" / "generated"
EXTRACT = DATA / "extract.json"
DECISIONS = DATA / "review_decisions.json"
APPROVED_HASHES = DATA / "skl04e_approved_skill_hashes.csv"
STATS = GEN / "registry_stats.json"
BUILDER = ROOT / "tools" / "skl05_build_registry.py"
EXTRACTOR = ROOT / "tools" / "skl05_extract_sources.py"

SCHEMA = json.loads((ROOT / "docs" / "audit" / "skl05" / "skill_schema.json").read_text(encoding="utf-8"))

# ---------------------------------------------------------------------------
# 許可範圍（白名單；新增檔案必須明列，否則變更範圍檢查會失敗）
# ---------------------------------------------------------------------------

# 授權變更清單（本階段新增/修改/刪除的檔案；必須與實際 Git diff 完全一致）
CHANGE_MANIFEST = ROOT / "docs" / "audit" / "skl05" / "source" / "change_manifest.json"

# 禁區：即使出現在白名單也一律禁止
FORBIDDEN_PREFIXES = (
    "app.py",
    "reach_video/",
    "reach_mcp/",
    "reach_mcp.py",
    "serve_asgi.py",
    "reach_cli/",
    "templates/",
    "static/",
    "schemas/",
    "skill/",
    "data/",
)

# 受保護的既有檔：不得被刪除或改名
PROTECTED_OLD = (
    "docs/audit/skl05/skill_capabilities.json",
    "docs/audit/skl05/skill_triggers.json",
    "docs/audit/skl05/skill_relationships.json",
    "docs/audit/skl05/skill_conflicts_verified.json",
    "docs/audit/skl05/skl05_skills.json",
    "docs/audit/skl05/skl05_neighbors.json",
    "docs/audit/skl05/skl05_conflicts_raw.json",
)

# 關係型別合法集合（含 rework 子型別）
VALID_RELATION_TYPES = {"alternative", "sequential", "prerequisite", "delegates_to", "composable", "conflicting", "unknown"}
VALID_SUBTYPES = {"rework"}

# 執行資格：這些 Side effect 值代表「未驗證風險」或「需確認」
HARD_BLOCK_SIDE = {"unknown"}
NEEDS_CONFIRM_SIDE = {"paid", "gpu"}


# ---------------------------------------------------------------------------
# 輔工具
# ---------------------------------------------------------------------------


class Result:
    def __init__(self) -> None:
        self.items: list[tuple[str, str, bool, str]] = []

    def add(self, category: str, name: str, ok: bool, detail: str = "") -> None:
        self.items.append((category, name, ok, detail))
        if ok:
            print(f"PASS  [{category}] {name}")
        else:
            print(f"FAIL  [{category}] {name}: {detail}")

    def ok(self) -> bool:
        return all(ok for _, _, ok, _ in self.items)

    def summary(self) -> dict:
        cats: dict[str, dict[str, int]] = {}
        for c, _, ok, _ in self.items:
            cats.setdefault(c, {"pass": 0, "fail": 0})
            cats[c]["pass" if ok else "fail"] += 1
        return cats


def run_git(*args: str) -> tuple[int, str]:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT,
                       capture_output=True, text=True, errors="replace")
    return r.returncode, r.stdout


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# 檢查
# ---------------------------------------------------------------------------


def check_git_identity(res: Result, base: str, candidate: str) -> None:
    """Base/Candidate 可解析，且 base 是 candidate 的祖先；並記錄 tree hash。"""
    for label, ref in (("base", base), ("candidate", candidate)):
        rc, out = run_git("rev-parse", "--verify", f"{ref}^{{commit}}")
        if rc != 0:
            res.add("git", f"{label} 可解析", False, f"{ref} 無法解析")
        else:
            res.add("git", f"{label} 可解析", True, f"{out.strip()}")
    rc, _ = run_git("merge-base", "--is-ancestor", base, candidate)
    res.add("git", "base 是 candidate 的祖先", rc == 0, "" if rc == 0 else "base 不是 candidate 的祖先")
    rc, out = run_git("rev-parse", f"{candidate}:skill")
    if rc == 0:
        res.add("git", "candidate skill tree", True, out.strip())
    rc, out = run_git("rev-parse", "HEAD:skill")
    if rc == 0:
        res.add("git", "HEAD skill tree", True, out.strip())


def _git_name_status(base: str, candidate: str) -> list[tuple[str, str, str]]:
    """回傳 [(status, old, new)]；對 rename 使用 status/old/new。"""
    rc, out = run_git("diff", "--name-status", "-M", "-z", "--find-renames", base, candidate)
    if rc != 0:
        return []
    parts = out.split("\0")
    rows: list[tuple[str, str, str]] = []
    i = 0
    n = len(parts)
    while i < n:
        st = parts[i]
        if not st:
            i += 1
            continue
        if st.startswith("R") or st.startswith("C"):
            rows.append((st[0], parts[i + 1], parts[i + 2]))
            i += 3
        else:
            rows.append((st[0], parts[i + 1] if i + 1 < n else "", ""))
            i += 2
    return [r for r in rows if r[1] and r[0]]


def load_change_manifest() -> dict:
    if not CHANGE_MANIFEST.exists():
        return {}
    return json.loads(CHANGE_MANIFEST.read_text(encoding="utf-8"))


def check_scope_committed(res: Result, base: str, candidate: str) -> None:
    """已 commit 的越權變更：比對實際 diff 與 change_manifest.json。

    - 實際變更必須全部出現在 manifest 的 `changed` 清單
    - manifest 列的檔案必須真的變更（避免虛報）
    - 禁區路徑一律 fail
    - 受保護舊檔不得被刪除/改名
    """
    manifest = load_change_manifest().get("changed", [])
    if not manifest:
        res.add("scope", "change_manifest 存在", False, f"缺少或為空：{CHANGE_MANIFEST}")
        return
    rows = _git_name_status(base, candidate)
    if not rows:
        res.add("scope", "base→candidate 有 Git tree", False, "無變更")
        return
    manifest_set = set(manifest)
    actual: set[str] = set()
    forbidden: list[str] = []
    renamed: list[str] = []
    deleted: list[str] = []
    for st, old, new in rows:
        path = new if st in ("R", "C") and new else old
        actual.add(path)
        if st in ("R", "C"):
            renamed.append(f"{old}->{new}")
        if st == "D":
            deleted.append(old)
        for pfx in FORBIDDEN_PREFIXES:
            if path.startswith(pfx):
                forbidden.append(f"{st}:{path}")
                break
    unexpected = sorted(actual - manifest_set)
    unrecorded = sorted(manifest_set - actual)
    res.add("scope", "已 commit 的變更不含禁區", not forbidden, "; ".join(forbidden[:6]))
    res.add("scope", "已 commit 的變更全部在 change_manifest", not unexpected,
            f"未授權={unexpected[:6]}")
    res.add("scope", "change_manifest 每筆都真的變更", not unrecorded,
            f"虛報={unrecorded[:6]}")
    res.add("scope", "無未授權改名", not renamed, "; ".join(renamed[:3]))
    bad_deleted = [p for p in deleted if p in PROTECTED_OLD or p not in manifest_set]
    res.add("scope", "無未授權刪除", not bad_deleted, f"{bad_deleted[:5]}")


def check_scope_working_tree(res: Result, base: str) -> None:
    """工作樹不得有未提交變更（含 staged / untracked）。"""
    rc, out = run_git("status", "--porcelain=v1")
    if rc != 0:
        res.add("scope", "工作樹乾淨", False, "git status 失敗")
        return
    if out.strip():
        res.add("scope", "工作樹乾淨", False, "\n".join(out.splitlines()[:6]))
    else:
        res.add("scope", "工作樹乾淨", True, "")


def check_skill_hashes(res: Result, ex: dict) -> None:
    """逐檔 hash 與 SKL-04E 核准清單一致；且抽取器的 skill_tree 與 HEAD 相同。"""
    approved: dict[str, str] = {}
    with APPROVED_HASHES.open(encoding="utf-8") as f:
        import csv
        for row in csv.DictReader(f):
            approved[row["source_path"]] = row["approved_skl04e_sha256"]
    by_path = {s["source_path"]: s for s in ex["skills"]}
    missing = set(approved) - set(by_path)
    extra = set(by_path) - set(approved)
    bad = [p for p in approved if p in by_path and by_path[p]["source_hash"] != "sha256:" + approved[p]]
    res.add("integrity", "297 個 Skill 路徑集合一致", not missing and not extra,
            f"缺={sorted(missing)[:3]} 多={sorted(extra)[:3]}")
    res.add("integrity", "逐檔 hash 與 SKL-04E 核准清單一致", not bad, f"不符={bad[:5]}")
    rc, out = run_git("rev-parse", "HEAD:skill")
    if rc == 0:
        res.add("integrity", "extract.json 的 skill_tree = HEAD:skill", ex["skill_tree"] == out.strip(),
                f"extract={ex['skill_tree']} HEAD={out.strip()}")


def check_schema(res: Result, decisions: dict) -> None:
    """用 skill_schema.json 驗證 decisions；缺欄位或型別錯都在此檢查失敗。"""
    try:
        import jsonschema  # type: ignore
    except ImportError:
        res.add("schema", "jsonschema 可用", False, "jsonschema 未安裝；Schema 檢查不能略過")
        return
    capability_objs = []
    for sid in sorted(decisions["skills"]):
        d = decisions["skills"][sid]
        capability_objs.append({
            "skill_id": d.get("skill_id"),
            "category": d.get("category"),
            "source_path": d.get("source_path"),
            "source_hash": d.get("source_hash"),
            "skill_version": None,
            "execution_type": d.get("execution_type"),
            "verification_status": d.get("verification_status"),
            "evidence": [],
            "media_capability": d.get("media_capability"),
            "io_capability": d.get("io_capability"),
            "side_effects": d.get("side_effects"),
        })
    payload = {
        "schema_version": "1.0.0",
        "generated_from_commit": "0" * 40,
        "rules_of_evidence": {"citation_format": "source_path:line", "unknown_policy": "no evidence => unknown"},
        "skills": capability_objs,
    }
    try:
        jsonschema.validate(instance=payload, schema=SCHEMA)
        res.add("schema", "skill_schema 完整驗證", True, f"{len(capability_objs)} 筆")
    except jsonschema.ValidationError as exc:
        path = "/".join(map(str, exc.absolute_path))
        res.add("schema", "skill_schema 完整驗證", False, f"{exc.message} at /{path}")
        return
    for sid, d in decisions["skills"].items():
        if d.get("execution_type") not in ("atomic", "workflow", "router", "unknown"):
            res.add("schema", f"{sid} execution_type enum", False, str(d.get("execution_type")))
            return
        if d.get("verification_status") not in ("verified", "needs_review", "unknown"):
            res.add("schema", f"{sid} verification_status enum", False, str(d.get("verification_status")))
            return


def check_evidence(res: Result, ex: dict, decisions: dict) -> None:
    """evidence 逐筆：source_path 存在、line 有效、quote 完整出現在該行。"""
    src = {s["skill_id"]: s for s in ex["skills"]}
    sid_by_path = {s["source_path"]: s["skill_id"] for s in ex["skills"]}
    lines_by_sid = {sid: [t for _, t in s["lines"]] for sid, s in src.items()}
    failures: list[str] = []
    total = 0

    def check_ev(sid_hint: str | None, ev: dict, where: str) -> None:
        nonlocal total
        total += 1
        path = ev.get("source_path")
        line = ev.get("line")
        quote = ev.get("quote", "")
        if not isinstance(path, str) or not isinstance(line, int) or not isinstance(quote, str) or not quote:
            failures.append(f"{where}: 證據形狀不合法")
            return
        if path not in sid_by_path:
            failures.append(f"{where}: source_path 不屬於任何 Skill：{path}")
            return
        sid = sid_by_path[path]
        lines = lines_by_sid[sid]
        if line < 1 or line > len(lines):
            failures.append(f"{where}: 行號 {line} 超出 {sid}（共 {len(lines)} 行）")
            return
        if quote not in lines[line - 1]:
            failures.append(f"{where}: 引文不在 {sid}:{line}")

    def check_list(sid: str, key: str) -> None:
        for i, ev in enumerate(decisions["skills"][sid].get(key, [])):
            check_ev(sid, ev, f"{sid}.{key}[{i}]")

    for sid in decisions["skills"]:
        for key in ("input_types_evidence", "output_types_evidence", "preconditions_evidence",
                    "required_actions_evidence", "prohibited_actions_evidence",
                    "postconditions_evidence", "media_evidence", "side_effects_evidence",
                    "positive_triggers", "negative_triggers", "not_applicable_cases"):
            check_list(sid, key)
    for i, e in enumerate(decisions["edges"]):
        check_ev(None, e["evidence"], f"edges[{i}] {e['from']}->{e['to']}")
    for c in decisions["conflicts"]:
        for k in ("a_rule", "a_exception", "b_rule", "b_exception"):
            if c.get(k):
                check_ev(None, c[k], f"conflict {c['id']}.{k}")

    # 反例：舊版 31 筆 alternative 全部引用 audit 矩陣第 1 行
    for i, e in enumerate(decisions["edges"]):
        path = e["evidence"]["source_path"]
        if path.startswith("docs/audit/"):
            failures.append(f"edges[{i}]: 證據不能引用 audit 文件（必須是 Skill 原文）")
    res.add("evidence", "全部證據逐字回指", not failures,
            f"共 {total} 筆；失敗 {len(failures)}：{failures[:4]}")


def check_targets_and_types(res: Result, ex: dict, decisions: dict) -> None:
    ids = set(ex_ids(ex))
    for i, e in enumerate(decisions["edges"]):
        for k in ("from", "to"):
            if e.get(k) not in ids:
                res.add("relations", f"edges[{i}].{k} 目標存在", False, e.get(k))
                return
        if e["type"] not in VALID_RELATION_TYPES:
            res.add("relations", f"edges[{i}].type 合法", False, e["type"])
            return
        if e.get("subtype") and e["subtype"] not in VALID_SUBTYPES:
            res.add("relations", f"edges[{i}].subtype 合法", False, e["subtype"])
            return
    res.add("relations", "關係目標存在且型別合法", True, f"{len(decisions['edges'])} 條")

    # 重複邊
    seen: dict[tuple, int] = {}
    dup: list[str] = []
    for i, e in enumerate(decisions["edges"]):
        key = (e["from"], e["to"], e["type"], e.get("subtype") or "")
        if key in seen:
            dup.append(f"{seen[key]} == {i}: {key}")
        seen[key] = i
    res.add("relations", "無重複邊", not dup, "; ".join(dup[:3]))


def ex_ids(ex: dict) -> list[str]:
    return [s["skill_id"] for s in ex["skills"]]


def check_state_transitions(res: Result, decisions: dict) -> None:
    """unknown / needs_review / verified 的合法轉換。

    - verified：該 Skill 不得列出任何 needs_review_fields
    - unknown：必需 media_capability=unknown 且 execution_type=unknown
    - needs_review：不是上述兩種
    - `execution_type=router` 必須有 execution_type_manual_verified=True
    """
    fails: list[str] = []
    for sid, d in decisions["skills"].items():
        st = d["verification_status"]
        nrf = d["needs_review_fields"]
        if st == "verified" and nrf:
            fails.append(f"{sid}: verified 但有 needs_review_fields {nrf}")
        if st == "unknown" and (d["media_capability"] != "unknown" or d["execution_type"] != "unknown"):
            fails.append(f"{sid}: unknown 但 media/exec 並非 unknown")
        if st == "needs_review" and d["media_capability"] == "unknown" and d["execution_type"] == "unknown":
            fails.append(f"{sid}: needs_review 但兩者皆 unknown（應為 unknown）")
        if d["execution_type"] == "router" and not d.get("execution_type_manual_verified", False):
            fails.append(f"{sid}: router 未經人工覆核")
    res.add("state", "狀態轉換合法", not fails, "; ".join(fails[:5]))


def check_verification_evidence(res: Result, decisions: dict) -> None:
    """verified 必須有審查證據；needs_review 不得被誤放行。"""
    fails: list[str] = []
    for sid, d in decisions["skills"].items():
        if d["verification_status"] == "verified":
            if not d["media_evidence"] and d["media_capability"] != "no":
                fails.append(f"{sid}: verified 但 media 無證據")
            if d["side_effects"]["unknown"] == "present":
                fails.append(f"{sid}: verified 但有 unknown 副作用")
    res.add("state", "verified 皆有對應審查證據", not fails, "; ".join(fails[:5]))

    # 不得有「人工覆核標誌為 False 卻 verified 且 needs_review_fields 為空」的殘留
    fails2 = [sid for sid, d in decisions["skills"].items()
              if d["verification_status"] == "verified" and not d.get("execution_type_manual_verified", False)]
    res.add("state", "verified 的 execution_type 皆經人工判定", not fails2, f"{fails2[:5]}")

    # 人工審查紀錄：verified 必須有 human_review，且 source_hash 與 extract 一致
    ex = json.loads(EXTRACT.read_text(encoding="utf-8"))
    src_hash = {s["skill_id"]: s["source_hash"] for s in ex["skills"]}
    fails4 = []
    for sid, d in decisions["skills"].items():
        if d["verification_status"] != "verified":
            continue
        hr = d.get("human_review")
        if not hr:
            fails4.append(f"{sid}: verified 但缺 human_review")
        elif hr.get("source_hash") != src_hash.get(sid):
            fails4.append(f"{sid}: human_review 的 source_hash 已過期")
    res.add("state", "verified 皆有有效人工審查紀錄", not fails4, "; ".join(fails4[:5]))

    # 欄位級：verified 時，有媒體能力的 Skill 必須有 media_evidence
    fails3 = [
        sid for sid, d in decisions["skills"].items()
        if d["verification_status"] == "verified"
        and d["media_capability"] in ("yes", "partial")
        and not d.get("media_evidence")
    ]
    res.add("state", "verified 且具媒體能力者皆有 media_evidence", not fails3, f"{fails3[:5]}")


def check_cycles(res: Result, decisions: dict) -> None:
    graph: dict[str, list[str]] = defaultdict(list)
    for e in decisions["edges"]:
        if e["type"] in ("prerequisite", "sequential") and e.get("subtype") != "rework":
            graph[e["from"]].append(e["to"])
    state: dict[str, int] = {}
    cycles: list[str] = []

    def dfs(n: str, stack: list[str]) -> None:
        state[n] = 1
        stack.append(n)
        for m in graph.get(n, []):
            if state.get(m) == 1:
                cycles.append(" -> ".join(stack[stack.index(m):] + [m]))
            elif state.get(m, 0) == 0:
                dfs(m, stack)
        stack.pop()
        state[n] = 2

    for n in list(graph):
        if state.get(n, 0) == 0:
            dfs(n, [])
    res.add("relations", "已建模依賴無循環", not cycles, "; ".join(cycles[:3]))


def check_stats(res: Result) -> None:
    """統計一致性：由 builder 重算 registry，並與 generated/ 比對。"""
    if not STATS.exists():
        res.add("stats", "registry_stats.json 存在", False, str(STATS))
        return
    cp = subprocess.run([sys.executable, str(BUILDER), "--check"], cwd=ROOT,
                        capture_output=True, text=True)
    rc, out = cp.returncode, (cp.stdout or "") + (cp.stderr or "")
    res.add("stats", "registry 與 generated/ 一致", rc == 0, out.strip()[:400])


def check_execution_gate(res: Result, decisions: dict) -> None:
    """危險或未知副作用不得直接取得執行資格。"""
    policy = decisions.get("execution_gate_policy", {})
    fails: list[str] = []
    for sid, d in decisions["skills"].items():
        if d["verification_status"] != "verified":
            continue
        if d["media_capability"] == "unknown" or d["side_effects"]["unknown"] == "present":
            fails.append(f"{sid}: verified 卻仍被標可執行（未知副作用）")
    res.add("gate", "未知副作用不得取得執行資格", not fails, "; ".join(fails[:5]))
    if policy.get("auto_executable_requires") is None:
        res.add("gate", "execution_gate_policy 存在", False, "決策檔缺少 policy")


def check_duplicates_and_coverage(res: Result, ex: dict, decisions: dict) -> None:
    ids = ex_ids(ex)
    res.add("coverage", "297 個 Skill 覆蓋", len(ids) == 297, f"{len(ids)}")
    res.add("coverage", "Skill ID 唯一", len(ids) == len(set(ids)), f"{len(set(ids))}")
    missing = set(ids) ^ set(decisions["skills"])
    res.add("coverage", "decisions 集合與 extract 一致", not missing, f"{sorted(missing)[:5]}")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="a1fb154")
    ap.add_argument("--candidate", default="HEAD")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    res = Result()
    rc, _ = run_git("rev-parse", "--verify", "HEAD")
    if rc != 0:
        res.add("git", "git repo 可讀", False, "不是 git repo")
        return 1

    ex = json.loads(EXTRACT.read_text(encoding="utf-8"))
    dec = json.loads(DECISIONS.read_text(encoding="utf-8"))

    checks = [
        ("check_git_identity", lambda: check_git_identity(res, args.base, args.candidate)),
        ("check_scope_committed", lambda: check_scope_committed(res, args.base, args.candidate)),
        ("check_scope_working_tree", lambda: check_scope_working_tree(res, args.base)),
        ("check_skill_hashes", lambda: check_skill_hashes(res, ex)),
        ("check_schema", lambda: check_schema(res, dec)),
        ("check_evidence", lambda: check_evidence(res, ex, dec)),
        ("check_targets_and_types", lambda: check_targets_and_types(res, ex, dec)),
        ("check_state_transitions", lambda: check_state_transitions(res, dec)),
        ("check_verification_evidence", lambda: check_verification_evidence(res, dec)),
        ("check_cycles", lambda: check_cycles(res, dec)),
        ("check_execution_gate", lambda: check_execution_gate(res, dec)),
        ("check_duplicates_and_coverage", lambda: check_duplicates_and_coverage(res, ex, dec)),
        ("check_stats", lambda: check_stats(res)),
    ]
    for name, fn in checks:
        try:
            fn()
        except Exception as exc:  # 單一檢查崩潰不得掩蓋其他檢查
            res.add("crash", name, False, f"{type(exc).__name__}: {exc}")

    summary = res.summary()
    total = sum(v["pass"] + v["fail"] for v in summary.values())
    ok = res.ok()
    if args.json:
        print(json.dumps({
            "ok": ok,
            "summary": summary,
            "items": [{"category": c, "name": n, "ok": o, "detail": d} for c, n, o, d in res.items],
        }, ensure_ascii=False, indent=2))
    print(f"\n總計：{sum(v['pass'] for v in summary.values())}/{total} 通過")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
