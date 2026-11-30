"""M1-8：reach_mcp.py 直連模式在多使用者伺服器預設拒絕啟動。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PING = b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n'


class ReachMcpGuardTest(unittest.TestCase):
    def run_mcp(self, **env):
        base = {k: v for k, v in os.environ.items() if k not in ("APP_ENV", "DATABASE_URL", "MCP_STDIO_DIRECT")}
        # 空字串會擋住 config.load_env() 從 .env 讀值（setdefault），確保測試不受本機 .env 影響
        base.update({"APP_ENV": "", "DATABASE_URL": "", "MCP_STDIO_DIRECT": "", "PYTHONDONTWRITEBYTECODE": "1"})
        base.update(env)
        return subprocess.run([sys.executable, str(ROOT / "reach_mcp.py")], input=PING, env=base,
                              capture_output=True, timeout=30, cwd=str(ROOT))

    def test_refuses_in_multi_user_production(self):
        r = self.run_mcp(APP_ENV="production", DATABASE_URL="postgresql://x@127.0.0.1/none")
        self.assertEqual(r.returncode, 2)
        self.assertIn("MCP_STDIO_DIRECT=1", r.stderr.decode())
        self.assertEqual(r.stdout, b"")

    def test_explicit_opt_in_allows_with_warning(self):
        r = self.run_mcp(APP_ENV="production", DATABASE_URL="postgresql://x@127.0.0.1/none", MCP_STDIO_DIRECT="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(b'"id": 1', r.stdout)
        self.assertIn("警告", r.stderr.decode())

    def test_single_user_without_db_still_works(self):
        r = self.run_mcp(APP_ENV="production")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(b'"result"', r.stdout)

    def test_development_works(self):
        r = self.run_mcp(APP_ENV="development", DATABASE_URL="postgresql://x@127.0.0.1/none")
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
