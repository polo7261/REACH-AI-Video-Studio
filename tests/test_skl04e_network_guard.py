"""SKL-04E r6 — N2：網路隔離雙層防線測試。

r6 修復後的隔離架構（裁決 N2：優先程序／容器級隔離，避免無限擴充自製 NetGuard）：
- 第 1 層（OS 級，主要）：執行器以 macOS Seatbelt（sandbox-exec）包裹測試子程序——
  profile 為 `(deny network*)` ＋登記端點（隔離 DB localhost:port、docker socket）。
  覆蓋 connect／connect_ex／DNS／native SDK／subprocess（OS syscall 層，r5 指控的
  四項漏洞全部涵蓋）。執行器啟動時以 TEST-NET 洩漏探針 fail-closed 驗證。
- 第 2 層（in-process，輔助）：本檔的 NetGuard——patch `socket.socket.connect`、
  `socket.socket.connect_ex`、`socket.getaddrinfo`（r5 指控舊版只 patch connect），
  loopback 放行、外部記錄＋阻擋。

禁止連真正的正式服務做負向驗證：外部位址一律用 TEST-NET 文件保留段（203.0.113.x）。
唯一例外：`test_lan_comfy_blocked_at_os_level` 對正式 LAN host 的 `connect_ex`——
seatbelt 在 connect syscall 即以 EPERM 擋下（不送 SYN、無 HTTP 請求）；此為 r5 指控
「public_config 真實 GET 192.168.0.240:8188」的直接反向證據。若隔離失效，測試失敗，
代價僅一個無內容的 SYN。

本檔所有 OS 級 canary 測試「必須經執行器（seatbelt）執行」——裸跑時 seatbelt 斷言
會失敗（fail-closed），電池 C 階段經執行器涵蓋。
"""
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_ALLOWED_HOSTS = {"127.0.0.1", "::1", "localhost"}
# TEST-NET-3 文件保留位址（RFC 5737）——即使隔離失效也不會碰到任何正式服務
TESTNET_HOST = "203.0.113.7"
TESTNET_PORT = 9
# 正式 LAN ComfyUI（r5 指控的洩漏路徑；僅以被 EPERM 擋下的 connect_ex 驗證）
LAN_COMFY_HOST = "192.168.0.240"
LAN_COMFY_PORT = 8188


class ConnectionBlocked(ConnectionError):
    pass


class NetGuard:
    """in-process transport 守衛（第 2 層）：loopback 放行，其餘記錄＋阻擋。

    r6：同時 patch connect（含 urllib／requests 底層）、connect_ex、getaddrinfo（DNS）。
    """

    def __init__(self):
        self.attempts: list[tuple[str, int]] = []
        self.blocked: list[tuple[str, int]] = []
        self.dns_attempts: list[str] = []
        self._orig_connect = None
        self._orig_connect_ex = None
        self._orig_getaddrinfo = None

    def __enter__(self):
        guard = self

        def _guarded(sock, address, fn, exc):
            host = address[0] if isinstance(address, tuple) else str(address)
            port = address[1] if isinstance(address, tuple) and len(address) > 1 else -1
            guard.attempts.append((str(host), int(port)))
            if str(host) not in _ALLOWED_HOSTS:
                guard.blocked.append((str(host), int(port)))
                raise exc(f"netguard 阻擋外部連線: {host}:{port}")
            return fn(sock, address)

        self._orig_connect = socket.socket.connect
        self._orig_connect_ex = socket.socket.connect_ex
        self._orig_getaddrinfo = socket.getaddrinfo
        socket.socket.connect = lambda s, a: _guarded(s, a, self._orig_connect, ConnectionBlocked)
        socket.socket.connect_ex = lambda s, a: _guarded(s, a, self._orig_connect_ex, ConnectionBlocked)
        socket.getaddrinfo = lambda host, *a, **kw: _dns_guard(guard, host, *a, **kw)
        return self

    def __exit__(self, *exc):
        socket.socket.connect = self._orig_connect
        socket.socket.connect_ex = self._orig_connect_ex
        socket.getaddrinfo = self._orig_getaddrinfo
        return False


def _dns_guard(guard, host, *args, **kwargs):
    host_str = str(host)
    if host_str not in _ALLOWED_HOSTS and not host_str.replace(".", "").isdigit():
        guard.dns_attempts.append(host_str)
        guard.blocked.append((host_str, 53))
        raise ConnectionBlocked(f"netguard 阻擋外部 DNS: {host_str}")
    return guard._orig_getaddrinfo(host, *args, **kwargs)


def _isolated_env() -> dict:
    """執行器同款隔離：隔離 DATA_DIR＋隔離 HOME／XDG，繼承 hostile NETRC 以證明被剝離。"""
    data = tempfile.mkdtemp(prefix="skl04e-netguard-")
    home = Path(data) / "home"
    (home / ".config").mkdir(parents=True)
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


class N2SeatbeltTest(unittest.TestCase):
    """N2（r6）：OS 級 seatbelt 斷言——必須經執行器（--net sandbox）執行。"""

    def test_testnet_connect_ex_blocked_at_os_level(self):
        """TEST-NET connect_ex 必須被 OS 擋下（rc≠0）。裸跑（無 seatbelt）會失敗。"""
        rc = socket.socket().connect_ex((TESTNET_HOST, TESTNET_PORT))
        self.assertNotEqual(rc, 0,
                            "203.0.113.7 connect_ex 成功——seatbelt 未生效；"
                            "本測試必須經 tools/skl04_test_env.sh 執行")

    def test_dns_blocked_at_os_level(self):
        """外部 DNS 解析必須被 OS 擋下（gaierror）。"""
        with self.assertRaises(socket.gaierror):
            socket.gethostbyname("example.com")

    def test_lan_comfy_blocked_at_os_level(self):
        """正式 LAN ComfyUI（r5 洩漏路徑 192.168.0.240:8188）的 connect 必須被 OS 擋下。

        seatbelt 在 syscall 層 EPERM（無 SYN、無 HTTP）；若隔離失效僅送出一個無內容 SYN。
        """
        s = socket.socket()
        s.settimeout(3)
        rc = s.connect_ex((LAN_COMFY_HOST, LAN_COMFY_PORT))
        s.close()
        self.assertNotEqual(rc, 0,
                            f"LAN {LAN_COMFY_HOST}:{LAN_COMFY_PORT} connect_ex 成功（rc=0）——"
                            "網路隔離失效，public_config 會真實 GET 正式服務")

    def test_subprocess_inherits_sandbox(self):
        """子孫程序繼承 sandbox：spawn 的 python 對 TEST-NET 也必須被擋。"""
        code = ("import socket,sys\n"
                f"rc=socket.socket().connect_ex((\"{TESTNET_HOST}\",{TESTNET_PORT}))\n"
                "print('CHILD_RC', rc); sys.exit(0 if rc != 0 else 3)\n")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(r.returncode, 0,
                         f"子程序穿透 sandbox 連出（rc={r.returncode}）：{r.stdout}{r.stderr}")


class N2TransportGuardTest(unittest.TestCase):
    """N2：public_config 冷啟動／ComfyUI LAN GET／未宣告端點——transport 層阻擋。"""

    @classmethod
    def setUpClass(cls):
        os.environ.update(_isolated_env())

    def test_cold_start_public_config_lan_get_blocked(self):
        """public_config 冷啟動（r5 洩漏路徑）：refresh_comfy → LAN GET 必被擋且優雅降級。

        第 1 層（seatbelt）已擋下 syscall；此處再加第 2 層 NetGuard 斷言「有嘗試、
        被記錄、被阻擋、無真實流量」，雙層證據。
        """
        import importlib
        from reach_video import config as cfg
        importlib.reload(cfg)
        from reach_video import comfyui
        comfyui._INSTALLED.clear()  # 清快取：前序測試可能已填充（ttl 60s），確保本例真實嘗試
        with NetGuard() as g:
            pc = cfg.public_config()  # 內部 refresh_comfy() 打 LAN——應被擋下並降級
        self.assertTrue(pc.get("providers") is not None, "冷啟動須仍回傳設定骨架")
        lan_attempts = [(h, p) for h, p in g.blocked if not h.startswith("127.")]
        self.assertTrue(lan_attempts, f"冷啟動應嘗試 ComfyUI LAN 探測並被阻擋（實際 blocked={g.blocked}）")

    def test_undeclared_endpoint_blocked(self):
        """未宣告 Provider Endpoint（TEST-NET 文件位址）→ 阻擋，無真實流量。"""
        import urllib.request
        with NetGuard() as g:
            with self.assertRaises((ConnectionError, OSError)):
                urllib.request.urlopen(f"http://{TESTNET_HOST}:{TESTNET_PORT}/v1/generate", timeout=3)
        self.assertIn((TESTNET_HOST, TESTNET_PORT), g.blocked, "未宣告端點必須被守衛記錄並阻擋")

    def test_connect_ex_blocked(self):
        """r5 指控漏洞：connect_ex 繞過 connect patch——r6 NetGuard 必須覆蓋。

        阻擋語意：raise ConnectionBlocked（連線嘗試不得觸及目標）。
        """
        with NetGuard() as g:
            with self.assertRaises(ConnectionBlocked):
                socket.socket().connect_ex((TESTNET_HOST, TESTNET_PORT))
        self.assertIn((TESTNET_HOST, TESTNET_PORT), g.blocked, "connect_ex 必須被守衛記錄並阻擋")

    def test_dns_blocked(self):
        """r5 指控漏洞：DNS 解析（getaddrinfo）不受 connect patch 影響——r6 必須覆蓋。"""
        with NetGuard() as g:
            with self.assertRaises(ConnectionBlocked):
                socket.getaddrinfo("example.com", 443)
        self.assertIn(("example.com", 53), g.blocked, "外部 DNS 必須被守衛記錄並阻擋")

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
