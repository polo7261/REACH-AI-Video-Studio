"""Canvas DAG 純函式：驗證、環偵測、自動排版。不做 I/O，回傳新物件不改輸入。"""
from __future__ import annotations

from collections import defaultdict, deque

NODE_KINDS = ("text", "image", "video", "audio", "compose")  # 與後端 CANVAS_KINDS 一致
MAX_NODES = 200
MAX_EDGES = 400
COL_GAP = 320
ROW_GAP = 180


def find_cycle(nodes: list[dict], edges: list[dict]) -> list[str] | None:
    """回傳一條環上的節點 id（Kahn 剩餘節點），無環回傳 None。"""
    ids = [n["id"] for n in nodes]
    indeg = {i: 0 for i in ids}
    out = defaultdict(list)
    for e in edges:
        if e["from"] in indeg and e["to"] in indeg:
            out[e["from"]].append(e["to"])
            indeg[e["to"]] += 1
    queue = deque(i for i in ids if indeg[i] == 0)
    seen = 0
    while queue:
        cur = queue.popleft()
        seen += 1
        for nxt in out[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    return None if seen == len(ids) else sorted(i for i in ids if indeg[i] > 0)


def validate(canvas: dict) -> list[str]:
    """回傳問題清單（空表示通過）。"""
    nodes, edges = canvas.get("nodes") or [], canvas.get("edges") or []
    problems: list[str] = []
    if len(nodes) > MAX_NODES:
        problems.append(f"節點數 {len(nodes)} 超過上限 {MAX_NODES}")
    if len(edges) > MAX_EDGES:
        problems.append(f"連線數 {len(edges)} 超過上限 {MAX_EDGES}")
    ids = [n.get("id") for n in nodes]
    if len(set(ids)) != len(ids):
        problems.append("節點 id 重複")
    known = set(ids)
    for n in nodes:
        if n.get("kind") not in NODE_KINDS:
            problems.append(f"節點 {n.get('id')} 的 kind 不支援：{n.get('kind')!r}")
    pairs = set()
    for e in edges:
        a, b = e.get("from"), e.get("to")
        if a not in known or b not in known:
            problems.append(f"連線 {a}->{b} 指向不存在的節點")
        elif a == b:
            problems.append(f"連線 {a}->{b} 為自我迴圈")
        elif (a, b) in pairs:
            problems.append(f"連線 {a}->{b} 重複")
        pairs.add((a, b))
    cycle = find_cycle(nodes, [e for e in edges if e.get("from") in known and e.get("to") in known])
    if cycle:
        problems.append(f"存在環：{', '.join(cycle)}")
    return problems


def next_node_id(nodes: list[dict]) -> str:
    used = {int(n["id"][1:]) for n in nodes if str(n.get("id", "")).startswith("N") and n["id"][1:].isdigit()}
    return f"N{max(used, default=0) + 1}"


def auto_layout(canvas: dict) -> dict:
    """依拓撲層級由左至右排版；回傳新 canvas（需已無環）。"""
    nodes, edges = canvas["nodes"], canvas["edges"]
    preds = defaultdict(list)
    for e in edges:
        preds[e["to"]].append(e["from"])
    level: dict[str, int] = {}

    def depth(nid: str) -> int:
        if nid not in level:
            level[nid] = 1 + max((depth(p) for p in preds[nid]), default=-1)
        return level[nid]

    rows: dict[int, int] = defaultdict(int)
    placed = []
    for n in nodes:
        col = depth(n["id"])
        placed.append({**n, "x": col * COL_GAP, "y": rows[col] * ROW_GAP})
        rows[col] += 1
    return {**canvas, "nodes": placed}
