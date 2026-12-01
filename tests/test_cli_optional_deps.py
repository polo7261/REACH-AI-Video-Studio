"""r2-1：MCP 相依（mcp/anyio/httpx2/starlette/uvicorn/a2wsgi）為選用——
未安裝時 CLI（含 --help、token、project list）與 `import app` 仍可用；
`reach mcp stdio` 回明確錯誤（exit 非 0、提示 pip install）。

以 subprocess＋sys.modules 遮蔽模擬「未安裝」：將模組快取設為 None，
import 即拋 ImportError（等效於未安裝），不需另建 venv。
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

_MASK = (
    "import sys\n"
    "for _m in ('mcp', 'anyio', 'httpx2', 'starlette', 'uvicorn', 'a2wsgi'):\n"
    "    sys.modules[_m] = None\n"
)

# M2c：OAuth OIDC 相依（PyJWT／cryptography）為選用——未裝時 import app 與 python app.py 仍可用
_MASK_OAUTH = (
    "import sys\n"
    "for _m in ('jwt', 'cryptography'):\n"
    "    sys.modules[_m] = None\n"
)


def _run(code: str, *argv: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run([PY, "-c", code, *argv], capture_output=True, text=True,
                          timeout=timeout, cwd=str(ROOT))


class CliOptionalDepsTest(unittest.TestCase):
    def test_import_app_without_mcp_packages(self):
        r = _run(_MASK + "import app")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_cli_help_without_mcp_packages(self):
        r = _run(_MASK + "import sys; sys.argv=['reach', '--help']; "
                         "from reach_cli.main import main; sys.exit(main(['--help']))")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("usage", (r.stdout + r.stderr).lower())

    def test_cli_mcp_stdio_clear_error_without_packages(self):
        r = _run(_MASK + "from reach_cli.main import main; sys.exit(main(['mcp', 'stdio']))")
        self.assertNotEqual(r.returncode, 0)
        blob = r.stdout + r.stderr
        self.assertIn("pip install", blob)  # 明確提示安裝方式

    def test_import_app_without_oauth_deps(self):
        r = _run(_MASK_OAUTH + "import app")
        self.assertEqual(r.returncode, 0, r.stderr)

    def _assert_server_boots(self, code_mask: str):
        """python app.py（waitress）在缺選用相依時可啟動並接受連線（子程序隔離）。"""
        import socket
        import time

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        code = (code_mask + "import runpy; runpy.run_path('app.py', run_name='__main__')")
        env = {**os.environ, "REACH_PORT": str(port),
               "REACH_HOST": "127.0.0.1",  # M2-R2-02：不得繼承 0.0.0.0（LAN 暴露）
               "REACH_DATA_DIR": tempfile.mkdtemp(prefix="reach-m2r2-boot-"),
               "DATABASE_URL": "", "APP_ENV": "development"}
        self.assertEqual(env.get("REACH_HOST"), "127.0.0.1",
                         "啟動測試須固定 REACH_HOST=127.0.0.1（不得繼承 0.0.0.0）")
        self.assertTrue(env.get("REACH_DATA_DIR", "").startswith(tempfile.gettempdir()),
                        f"REACH_DATA_DIR 須為暫存目錄，得：{env.get('REACH_DATA_DIR')!r}（不得用正式 data/）")
        self.assertEqual(env.get("DATABASE_URL"), "", "須清除繼承的 DATABASE_URL")
        proc = subprocess.Popen([PY, "-c", code], cwd=str(ROOT),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                env=env)
        try:
            deadline = time.time() + 15
            while time.time() < deadline:
                if proc.poll() is not None:
                    self.fail(f"app.py 提前結束（{proc.returncode}）：\n"
                              f"{proc.stdout.read()}\n{proc.stderr.read()}")
                with socket.socket() as s:
                    if s.connect_ex(("127.0.0.1", port)) == 0:
                        return  # 已可接受連線
                time.sleep(0.1)
            self.fail("app.py 15 秒內未開始監聽")
        finally:
            proc.terminate()
            proc.wait(timeout=10)

    def test_app_server_boots_without_mcp_packages(self):
        self._assert_server_boots(_MASK)

    def test_app_server_boots_without_oauth_deps(self):
        self._assert_server_boots(_MASK_OAUTH)


if __name__ == "__main__":
    unittest.main()
