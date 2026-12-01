"""工具呼叫稽核（MCP_SERVER.md §6）：ToolCall 表＋audit_logs；參數只存 hash 與大小。"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any


def args_fingerprint(args: dict) -> tuple[str, int]:
    """回 (sha256, size)：正規化 JSON 為準（穩定序列化）；zip 等二位元由呼叫端先摘要。"""
    blob = json.dumps(args, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(blob).hexdigest(), len(blob)


def record_tool_call(user_id: int | None, tool: str, scope: str, args: dict,
                     status: str, *, error_code: str | None = None,
                     side_effect: str = "none", duration_ms: int = 0,
                     job_ids: list | None = None) -> None:
    """寫 tool_calls（agent_run_id NULL）＋ audit_logs(action="mcp.tool_call")。

    失敗不得影響工具結果：稽核寫入失敗時吞掉（註記於 stderr）。
    """
    import sys

    try:
        from reach_video.iam import db
        from reach_video.iam.service import audit as iam_audit

        args_sha, args_size = args_fingerprint(args)
        detail = {"tool": tool, "args_sha256": args_sha, "args_size": args_size,
                  "result_status": status, "side_effect": side_effect}
        if error_code:
            detail["error_code"] = error_code
        from psycopg.types.json import Jsonb
        with db.tx() as cur:
            cur.execute(
                "INSERT INTO tool_calls (tool, scope, args_sha256, args_size, result_status, "
                "error_code, side_effect, job_ids, duration_ms) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (tool, scope, args_sha, args_size, status, error_code, side_effect,
                 Jsonb(job_ids or []), duration_ms))
            iam_audit(cur, "mcp.tool_call", user_id, tool, "", detail)
    except Exception as exc:  # 稽核不阻斷工具呼叫
        print(f"mcp audit failed: {exc}", file=sys.stderr)


def audit_denied(user_id: int | None, tool: str, scope: str) -> None:
    """授權失敗（scope 不足）：audit_logs(action="mcp.denied")，含 scope，不含參數內容。"""
    import sys

    try:
        from reach_video.iam import db
        from reach_video.iam.service import audit as iam_audit

        with db.tx() as cur:
            iam_audit(cur, "mcp.denied", user_id, tool or "", "", {"scope": scope})
    except Exception as exc:
        print(f"mcp denied audit failed: {exc}", file=sys.stderr)


def now_ms() -> int:
    return int(time.time() * 1000)
