"""r2-1：MCP 相依（mcp/anyio/httpx2/starlette/uvicorn/a2wsgi）為選用——
未安裝時 CLI（含 --help、token、project list）與 `import app` 仍可用；
`reach mcp stdio` 回明確錯誤（exit 非 0、提示 pip install）。

以 subprocess＋sys.modules 遮蔽模擬「未安裝」：將模組快取設為 None，
import 即拋 ImportError（等效於未安裝），不需另建 venv。
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

_MASK = (
    "import sys\n"
    "for _m in ('mcp', 'anyio', 'httpx2', 'starlette', 'uvicorn', 'a2wsgi'):\n"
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

    def test_app_server_boots_without_mcp_packages(self):
        """python app.py（waitress）在缺 MCP 套件時可啟動並接受連線。"""
        import socket
        import time

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        code = (_MASK + "import runpy; runpy.run_path('app.py', run_name='__main__')")
        proc = subprocess.Popen([PY, "-c", code], cwd=str(ROOT),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                env={**os.environ, "REACH_PORT": str(port),
                                     "DATABASE_URL": "", "APP_ENV": "development"})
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


if __name__ == "__main__":
    unittest.main()
