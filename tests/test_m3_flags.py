"""M3-0 驗收：feature flags（MIGRATION_PLAN.md §4）＋Legacy 寫入 gate＋前端資產改名。

- flags：DIRECTOR_V3（預設 off）、DIRECTOR_LEGACY_WRITE（預設 on）——env 控制、型別寬鬆解析
- /director：DIRECTOR_V3=on → V3 頁（templates/director3.html 存在）；off → Legacy 頁
- Legacy 寫入路由（/api/projects/<pid>/director/*）在 DIRECTOR_LEGACY_WRITE=off → 403（唯讀）
- 前端資產：director.js/director.html 改名 director_legacy.*（保留；引用已更新）
"""
import os
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"


def _tmp_data():
    import tempfile

    d = Path(tempfile.mkdtemp(prefix="reach-m3-flags-"))
    for sub in ("projects", "jobs", "media", "director", "idempotency"):
        (d / sub).mkdir()
    return d


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class M3FlagsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data), "PAT_ENABLED": "true",
        })
        cls._env.start()
        from reach_video.iam import db
        from reach_video.services import flags

        cls.db = db
        cls.flags = flags
        cls.appmod = __import__("app", fromlist=["x"])
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        db.migrate()

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens RESTART IDENTITY CASCADE")
        for sub in ("projects", "director"):
            for p in (self._data / sub).rglob("*.json"):
                p.unlink()
        self.http = self.appmod.iam_http
        self.http._attempts.clear()  # 限流是模組級 60s 窗：前面的測試檔（如 m2c_oauth）會吃滿 20/min
        self.c = self.appmod.app.test_client()
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        r = self.c.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()

    def _mkplan(self, title="M3 legacy"):
        # 走正規 API：ownership／workspace 由 app.py 設定（多使用者模式必須，否则授權 404）
        r = self.c.post("/api/projects", json={"title": title, "idea": "m3 測試"}, headers=H)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["plan"]["id"]

    # ---- flags 解析 ----
    def test_flag_defaults_and_parsing(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DIRECTOR_V3", None)
            os.environ.pop("DIRECTOR_LEGACY_WRITE", None)
            self.assertFalse(self.flags.director_v3())          # 預設 off
            self.assertTrue(self.flags.legacy_write())          # 預設 on
        for v in ("1", "true", "TRUE", "on", "yes"):
            with mock.patch.dict(os.environ, {"DIRECTOR_V3": v}):
                self.assertTrue(self.flags.director_v3(), v)
        with mock.patch.dict(os.environ, {"DIRECTOR_LEGACY_WRITE": "false"}):
            self.assertFalse(self.flags.legacy_write())

    # ---- /director 分流 ----
    def test_director_route_routes_by_flag(self):
        pid = self._mkplan()
        # pid 由 API 簽發（10 hex）
        with mock.patch.dict(os.environ, {"DIRECTOR_V3": "false"}):
            r = self.c.get("/director")
            self.assertEqual(r.status_code, 200)
            self.assertIn(b"dr-msgs", r.data)  # Legacy 頁特徵
        with mock.patch.dict(os.environ, {"DIRECTOR_V3": "true"}):
            r = self.c.get("/director")
            self.assertEqual(r.status_code, 200)
            self.assertIn("dv3".encode(), r.data)  # V3 頁特徵
            # Legacy 深連結轉址
            r2 = self.c.get(f"/director?pid={pid}&conv=c1")
            self.assertEqual(r2.status_code, 302)
            self.assertTrue(r2.headers["Location"].startswith("/director/legacy"))

    # ---- Legacy 寫入 gate ----
    def test_legacy_write_gate(self):
        pid = self._mkplan()
        # pid 由 API 簽發（10 hex）
        # on：可寫（建立對話）
        with mock.patch.dict(os.environ, {"DIRECTOR_LEGACY_WRITE": "true"}):
            r = self.c.post(f"/api/projects/{pid}/director", json={"title": "對話"}, headers=H)
            self.assertEqual(r.status_code, 200, r.get_json())
            conv_id = r.get_json()["conversation"]["id"]
            r2 = self.c.post(f"/api/projects/{pid}/director/{conv_id}/chat",
                             json={"text": "你好"}, headers=H)
            # 模型可能未設定 → 502/200 皆可；不得 403
            self.assertIn(r2.status_code, (200, 502), r2.get_json())
        # off：寫入一律 403；讀取仍 200
        with mock.patch.dict(os.environ, {"DIRECTOR_LEGACY_WRITE": "false"}):
            r3 = self.c.post(f"/api/projects/{pid}/director", json={"title": "x"}, headers=H)
            self.assertEqual(r3.status_code, 403)
            r4 = self.c.get(f"/api/projects/{pid}/director")
            self.assertEqual(r4.status_code, 200)
            r5 = self.c.post(f"/api/projects/{pid}/director/{conv_id}/to-workbench", json={}, headers=H)
            self.assertEqual(r5.status_code, 403)
            r6 = self.c.delete(f"/api/projects/{pid}/director/{conv_id}", headers=H)
            self.assertEqual(r6.status_code, 403)

    # ---- M3-6：Legacy 升級入口（V3 on → 頁面出現升級 banner；off → 無） ----
    def test_legacy_upgrade_banner_shown_when_v3_on(self):
        pid = self._mkplan()
        with mock.patch.dict(os.environ, {"DIRECTOR_V3": "true"}):
            r = self.c.get("/director/legacy")
            self.assertEqual(r.status_code, 200)
            self.assertIn("dv3-upgrade".encode(), r.data)
        with mock.patch.dict(os.environ, {"DIRECTOR_V3": "false"}):
            r = self.c.get("/director/legacy")
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("dv3-upgrade".encode(), r.data)

    # ---- 前端資產改名 ----
    def test_legacy_assets_renamed(self):
        static = Path(self.appmod.__file__).parent / "static"
        self.assertTrue((static / "director_legacy.js").exists(), "director_legacy.js 應存在")
        self.assertFalse((static / "director.js").exists(), "director.js 應已改名")
        tpl = Path(self.appmod.__file__).parent / "templates"
        self.assertTrue((tpl / "director_legacy.html").exists())
        self.assertFalse((tpl / "director.html").exists())
        legacy_html = (tpl / "director_legacy.html").read_text(encoding="utf-8")
        self.assertIn("director_legacy.js", legacy_html)


if __name__ == "__main__":
    unittest.main()
