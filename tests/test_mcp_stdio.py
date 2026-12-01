"""M2-11：stdio 代理轉發單元測試（mock httpx2，不碰網路）。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import anyio

from reach_cli.commands import mcp as mcp_stdio


class _FakeResp:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload


class _FakeClient:
    calls = []

    def __init__(self, **kw):
        self._kw = kw

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None):
        _FakeClient.calls.append({"url": url, "body": json, "headers": self._kw.get("headers")})
        return _FakeResp({"jsonrpc": "2.0", "id": json["id"], "result": {"echo": json["method"]}})


class StdioProxyTest(unittest.TestCase):
    def _run(self, lines):
        tmp = Path(tempfile.mkdtemp(prefix="mcp-stdio-test-"))
        (tmp / "in.jsonl").write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lines),
                                      encoding="utf-8")
        out_path = tmp / "out.jsonl"

        async def go():
            fin = await anyio.open_file(tmp / "in.jsonl", encoding="utf-8")
            fout = await anyio.open_file(out_path, "w", encoding="utf-8")
            try:
                await mcp_stdio.run_proxy("http://127.0.0.1:9/mcp", "pat_x", stdin=fin, stdout=fout)
            finally:
                await fin.aclose()
                await fout.aclose()

        anyio.run(go)
        return [json.loads(x) for x in out_path.read_text(encoding="utf-8").splitlines()]

    def test_request_forwarded_with_bearer(self):
        _FakeClient.calls = []
        with mock.patch.object(mcp_stdio.httpx2, "AsyncClient", _FakeClient):
            out = self._run([{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}])
        call = _FakeClient.calls[0]
        self.assertEqual(call["url"], "http://127.0.0.1:9/mcp")
        self.assertEqual(call["headers"]["Authorization"], "Bearer pat_x")
        self.assertEqual(call["body"]["method"], "tools/list")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], 1)
        self.assertEqual(out[0]["result"], {"echo": "tools/list"})

    def test_notification_not_responded(self):
        _FakeClient.calls = []
        with mock.patch.object(mcp_stdio.httpx2, "AsyncClient", _FakeClient):
            out = self._run([
                {"jsonrpc": "2.0", "method": "notifications/initialized"},  # 無 id：不回寫
                {"jsonrpc": "2.0", "id": 7, "method": "ping", "params": {}},
            ])
        self.assertEqual(len(_FakeClient.calls), 2)  # 通知仍轉發
        self.assertEqual(len(out), 1)  # stdout 只有 id=7 的回應
        self.assertEqual(out[0]["id"], 7)

    def test_http_error_mapped_to_jsonrpc_error(self):
        class _ErrClient(_FakeClient):
            async def post(self, url, json=None):
                return _FakeResp({}, status_code=401)

        _FakeClient.calls = []
        with mock.patch.object(mcp_stdio.httpx2, "AsyncClient", _ErrClient):
            out = self._run([{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["id"], 2)
        self.assertEqual(out[0]["error"]["code"], -32603)
        self.assertIn("401", out[0]["error"]["message"])


if __name__ == "__main__":
    unittest.main()
