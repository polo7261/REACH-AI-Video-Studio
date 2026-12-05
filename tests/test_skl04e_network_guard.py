"""SKL-04E r4 — N2 負向測試：網路 transport 層阻擋＋HOME/.netrc/XDG 隔離。

原則（裁決 N2）：
- 在最外層網路 transport（socket.socket.connect）Mock／阻擋，不 Mock 業務邏輯；
- 任何未宣告的外部連線嘗試：記錄並阻擋（測試斷言其被擋下，而非真實送出）；
- 允許：loopback（127.0.0.1／::1）——本輪隔離 PostgreSQL／測試服務；
- 禁止連真正的正式服務做負向驗證（位址用 TEST-NET 文件保留段）。

涵蓋：假 .netrc 憑證繼承、HOME/XDG 正式設定繼承、public_config 冷啟動
（含 LAN ComfyUI GET）、未宣告 Provider Endpoint、Mock 未命中時的真實網路 fallback。
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = "/Users/sky/REACH-AI-Video-Studio/.venv/bin/python"

_ALLOWED_HOSTS = {"127.0.0.1", "::1", "localhost"}


class ConnectionBlocked(ConnectionError):
    pass


class NetGuard:
    """最外層 transport 守衛：loopback 放行，其餘記錄＋阻擋。"""

    def __init__(self):
        self.attempts: list[tuple[str, int]] = []
        self.blocked: list[tuple[str, int]] = []
        self._orig_connect = None

    def __enter__(self):
        guard = self

        def guarded(sock, address):
            host, port = address[0], address[1]
            guard.attempts.append((str(host), int(port)))
            if str(host) not in _ALLOWED_HOSTS:
                guard.blocked.append((str(host), int(port)))
                raise ConnectionBlocked(f"netguard 阻擋外部連線: {host}:{port}")
            return guard._orig_connect(sock, address)

        self._orig_connect = socket.socket.connect
        socket.socket.connect = guarded
        return self

    def __exit__(self, *exc):
        socket.socket.connect = self._orig_connect
        return False


def _isolated_env() -> dict:
    """執行器同款隔離：隔離 DATA_DIR＋隔離 HOME／XDG，繼承 hostile NETRC 以證明被剝離。"""
    data = tempfile.mkdtemp(prefix="skl04e-netguard-")
    home = Path(data) / "home"
    (home / ".config").mkdir(parents=True)
    os.environ  # noqa: B018 — 保持匯入一致
    return {
        "REACH_DATA_DIR": data,
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "NETRC": "/nonexistent/netrc",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


class N2NetrcHomeIsolationTest(unittest.TestCase):
    """N2：執行器必須剝離 NETRC，HOME/XDG 必須指向本輪隔離目錄。"""

    HOSTILE = {
        "NETRC": str(Path.home() / ".netrc"),  # 假設正式使用者有 .netrc——值不應繼承
        "DATABASE_URL": "postgresql://formal:secret@127.0.0.1:55440/reach_iam",
    }

    def test_netrc_and_home_stripped(self):
        from tests.test_skl04e_env_guard import probe_child_env
        env = probe_child_env(self.HOSTILE)
        self.assertEqual(env.get("NETRC"), None, "NETRC 不得繼承進子程序")
        child_home = env.get("HOME", "")
        self.assertNotEqual(child_home, str(Path.home()), "子程序 HOME 不得是正式 HOME")
        self.assertIn("skl04", child_home, "子程序 HOME 應為本輪隔離目錄")
        for xdg in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            self.assertTrue(env.get(xdg, "").startswith(child_home),
                            f"{xdg} 必須在隔離 HOME 下")

    def test_real_netrc_file_not_readable_via_home(self):
        """正向證明：隔離 HOME 內無 .netrc——即使正式 HOME 有，子程序也讀不到。"""
        from tests.test_skl04e_env_guard import probe_child_env
        env = probe_child_env(self.HOSTILE)
        self.assertFalse(Path(env["HOME"], ".netrc").exists(),
                         "隔離 HOME 內不得出現 .netrc")


class N2TransportGuardTest(unittest.TestCase):
    """N2：public_config 冷啟動／ComfyUI LAN GET／未宣告端點——transport 層阻擋。"""

    @classmethod
    def setUpClass(cls):
        os.environ.update(_isolated_env())

    def test_cold_start_public_config_lan_get_blocked(self):
        """public_config 冷啟動會探測 ComfyUI LAN（192.168.0.240:8188）——
        必須被 transport 守衛阻擋且優雅降級，不得真實送出。"""
        import importlib
        from reach_video import config as cfg
        importlib.reload(cfg)
        with NetGuard() as g:
            pc = cfg.public_config()  # 內部 refresh_comfy() 打 LAN——應被擋下並降級
        self.assertEqual(pc.get("providers") is not None, True, "冷啟動須仍回傳設定骨架")
        lan_attempts = [(h, p) for h, p in g.blocked if not h.startswith("127.")]
        self.assertTrue(lan_attempts, f"冷啟動應嘗試 ComfyUI LAN 探測並被阻擋（實際 blocked={g.blocked}）")

    def test_undeclared_endpoint_blocked(self):
        """未宣告 Provider Endpoint（TEST-NET 文件位址）→ 阻擋，無真實流量。"""
        import requests
        with NetGuard() as g:
            with self.assertRaises((ConnectionError, requests.exceptions.ConnectionError)):
                requests.post("http://203.0.113.7:9/v1/generate", timeout=3)
        self.assertIn(("203.0.113.7", 9), g.blocked, "未宣告端點必須被守衛記錄並阻擋")

    def test_mock_miss_no_real_network_fallback(self):
        """Mock 模式下「未命中」（未知 provider/model）：mock 直接回覆，不得 fallback 到真實網路。"""
        import importlib
        os.environ["REACH_MOCK_CHAT"] = "1"
        try:
            from reach_video import providers
            importlib.reload(providers)
            with NetGuard() as g:
                reply = providers.chat("nonexistent-provider", "x",
                                       [{"role": "user", "content": "hi"}])
            self.assertIsInstance(reply, str, "mock 必須回覆字串（不走真實網路）")
            ext = [(h, p) for h, p in g.attempts if h not in ("127.0.0.1", "::1", "localhost")]
            self.assertEqual(ext, [], f"Mock 未命中不得真實上網（外部嘗試={ext}）")
        finally:
            os.environ.pop("REACH_MOCK_CHAT", None)

    def test_transport_guard_positive_control_loopback_allowed(self):
        """正向控制：loopback 連線不被守衛阻擋。"""
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        try:
            with NetGuard() as g:
                c = socket.socket()
                c.settimeout(3)
                c.connect(("127.0.0.1", port))
                c.close()
            self.assertEqual(g.blocked, [], "loopback 必須放行")
        finally:
            srv.close()


if __name__ == "__main__":
    unittest.main()
