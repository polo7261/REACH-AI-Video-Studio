"""M2-11：`reach mcp stdio`——本機 stdio → 轉呼叫 HTTP `/mcp`（帶 REACH_TOKEN）。

取代 `reach_mcp.py` 直連模式（M1 行為不刪除）；本代理不維持 MCP session
（/mcp 為 stateless），每個 JSON-RPC 訊息各 POST 一次，回應寫回 stdout。
通知（無 id 的 request/notification）只轉發不回寫。
"""
from __future__ import annotations

import os

import anyio
import httpx2
from mcp.server.stdio import stdio_server
from mcp.shared.message import SessionMessage
from mcp.types import jsonrpc_message_adapter

PROTOCOL_VERSION = "2026-07-28"


async def _respond(write_stream, payload: dict) -> None:
    # 回應（有 id）才寫回；notification 無對應回應。payload 即 JSON-RPC envelope。
    if "id" not in payload:
        return
    if "error" in payload:
        m = jsonrpc_message_adapter.validate_python(
            {"jsonrpc": "2.0", "id": payload["id"], "error": payload["error"]})
    else:
        m = jsonrpc_message_adapter.validate_python(
            {"jsonrpc": "2.0", "id": payload["id"], "result": payload.get("result")})
    await write_stream.send(SessionMessage(message=m))


async def run_proxy(base_url: str, token: str, stdin=None, stdout=None) -> None:
    headers = {"Authorization": f"Bearer {token}",
               "Accept": "application/json, text/event-stream"}
    # 不自行帶 MCP-Protocol-Version：SDK server 對 2026-07-28 要求每個請求的
    # params._meta 帶 protocolVersion＋clientCapabilities；缺省時以最新協定接受裸請求。
    async with httpx2.AsyncClient(headers=headers, timeout=120) as http:
        async with stdio_server(stdin=stdin, stdout=stdout) as (read_stream, write_stream):
            async for sm in read_stream:
                wire = sm.message.model_dump(mode="json", by_alias=True, exclude_none=True)
                rpc = wire.get("jsonrpc")
                body = {"jsonrpc": rpc or "2.0", "method": wire.get("method")}
                if wire.get("id") is not None:
                    body["id"] = wire["id"]
                if wire.get("params") is not None:
                    body["params"] = wire["params"]
                try:
                    resp = await http.post(base_url, json=body)
                    payload = resp.json() if resp.status_code != 202 else {}
                    if resp.status_code >= 400 and isinstance(payload, dict) and "error" not in payload:
                        payload = {"jsonrpc": "2.0", "id": wire.get("id"),
                                   "error": {"code": -32603, "message": f"HTTP {resp.status_code}"}}
                    await _respond(write_stream, payload)
                except Exception as exc:  # 連線失敗：以 JSON-RPC error 回報
                    if wire.get("id") is not None:
                        err = jsonrpc_message_adapter.validate_python({
                            "jsonrpc": "2.0", "id": wire["id"],
                            "error": {"code": -32000, "message": f"MCP server 無法連線：{exc}"}})
                        await write_stream.send(SessionMessage(message=err))
            # stdin EOF：stdout_writer 只在送端關閉後才結束（SDK stdio.py 的 task group 會等它）
            await write_stream.aclose()


def main(client, args) -> int:
    port = args.port or int(os.environ.get("REACH_PORT", "35350"))
    base = args.base_url or os.environ.get("REACH_MCP_URL") or f"http://127.0.0.1:{port}/mcp"
    if not base.endswith("/mcp"):
        base = base.rstrip("/") + "/mcp"
    token_env = args.token_env or "REACH_TOKEN"
    token = os.environ.get(token_env, "")
    if not token:
        from .client import CliError, EXIT_USAGE
        raise CliError(f"缺少 {token_env} 環境變數（PAT）", EXIT_USAGE)
    anyio.run(run_proxy, base, token)
    raise SystemExit(0)  # stdout 是 MCP 通道；不得讓 dispatch 再 _emit JSON 尾行
