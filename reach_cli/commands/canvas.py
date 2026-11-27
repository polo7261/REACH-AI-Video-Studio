"""Phase 3 命令：canvas / node / edge（讀寫既有 /canvas REST，不觸發任何生成）。

後端目前整份 PUT 取代且無 revision：寫入採「GET → 本地修改 → 本地驗證 → PUT」，
並在 PUT 前重讀比對，偵測到期間被他人改動就中止（盡力而為，非原子；樂觀鎖待後端提供）。
"""
from __future__ import annotations

import re

from .. import dag
from ..client import CliError, EXIT_USAGE
from .basic import PID_RE, _check_id

NODE_RE = re.compile(r"N\d{1,5}")
PROMPT_MAX = 4000
TITLE_MAX = 60


def _path(args) -> str:
    return f"/api/projects/{_check_id(args.project_id, PID_RE, 'project id')}/canvas"


def _load(client, path: str) -> dict:
    canvas = client.get(path).get("canvas")
    if not isinstance(canvas, dict):
        raise CliError("伺服器回應缺少 canvas", 5)
    return {"nodes": list(canvas.get("nodes") or []), "edges": list(canvas.get("edges") or []),
            "viewport": canvas.get("viewport") or {"x": 0, "y": 0, "k": 1}}


def _node_id(value: str) -> str:
    if not NODE_RE.fullmatch(value):
        raise CliError(f"node id 格式不正確：{value!r}（例 N3）", EXIT_USAGE)
    return value


def _commit(client, path: str, before: dict, after: dict, dry_run: bool, summary: dict) -> dict:
    problems = dag.validate(after)
    if problems:
        raise CliError("；".join(problems), EXIT_USAGE)
    if dry_run:
        return {"dry_run": True, "would_put": path, **summary, "nodes": len(after["nodes"]), "edges": len(after["edges"])}
    if _load(client, path) != before:
        raise CliError("canvas 在讀取後被他人修改，已中止；請重新 canvas get 後再試", 1, 409)
    client.put(path, after)
    return {"dry_run": False, **summary, "nodes": len(after["nodes"]), "edges": len(after["edges"])}


def canvas_get(client, args) -> dict:
    return client.get(_path(args))


def canvas_validate(client, args) -> dict:
    problems = dag.validate(_load(client, _path(args)))
    return {"valid": not problems, "problems": problems}


def canvas_layout(client, args) -> dict:
    path = _path(args)
    before = _load(client, path)
    problems = dag.validate(before)
    if problems:
        raise CliError("；".join(problems), EXIT_USAGE)
    return _commit(client, path, before, dag.auto_layout(before), args.dry_run, {"action": "layout"})


def node_list(client, args) -> dict:
    nodes = _load(client, _path(args))["nodes"]
    return {"nodes": [{k: n.get(k) for k in ("id", "kind", "title", "model", "status")} for n in nodes]}


def node_add(client, args) -> dict:
    path = _path(args)
    before = _load(client, path)
    if args.kind not in dag.NODE_KINDS:
        raise CliError(f"kind 需為 {', '.join(dag.NODE_KINDS)}", EXIT_USAGE)
    if len(args.prompt) > PROMPT_MAX or len(args.title) > TITLE_MAX:
        raise CliError(f"prompt 上限 {PROMPT_MAX}、title 上限 {TITLE_MAX} 字", EXIT_USAGE)
    nid = dag.next_node_id(before["nodes"])
    node = {"id": nid, "kind": args.kind, "title": args.title or f"{args.kind} {nid}",
            "x": args.x, "y": args.y, "prompt": args.prompt, "model": args.model, "mode": "", "params": {}}
    after = {**before, "nodes": [*before["nodes"], node]}
    return _commit(client, path, before, after, args.dry_run, {"action": "node_add", "node_id": nid})


def node_remove(client, args) -> dict:
    path = _path(args)
    nid = _node_id(args.node_id)
    before = _load(client, path)
    if nid not in {n["id"] for n in before["nodes"]}:
        raise CliError(f"找不到節點 {nid}", 4, 404)
    after = {**before,
             "nodes": [n for n in before["nodes"] if n["id"] != nid],
             "edges": [e for e in before["edges"] if nid not in (e["from"], e["to"])]}
    return _commit(client, path, before, after, args.dry_run, {"action": "node_remove", "node_id": nid})


def edge_add(client, args) -> dict:
    path = _path(args)
    a, b = _node_id(args.src), _node_id(args.dst)
    before = _load(client, path)
    after = {**before, "edges": [*before["edges"], {"from": a, "to": b}]}
    return _commit(client, path, before, after, args.dry_run, {"action": "edge_add", "edge": f"{a}->{b}"})


def edge_remove(client, args) -> dict:
    path = _path(args)
    a, b = _node_id(args.src), _node_id(args.dst)
    before = _load(client, path)
    kept = [e for e in before["edges"] if (e["from"], e["to"]) != (a, b)]
    if len(kept) == len(before["edges"]):
        raise CliError(f"找不到連線 {a}->{b}", 4, 404)
    return _commit(client, path, before, {**before, "edges": kept}, args.dry_run, {"action": "edge_remove", "edge": f"{a}->{b}"})
