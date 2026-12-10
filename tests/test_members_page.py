"""成員管理頁 /members：路由須宣告 account:admin（D16a），匿名不可進入；模板與前端腳本存在。"""
import os
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class MembersPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import workspace as ws
        cls.appmod, cls.ws = appmod, ws

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def test_route_declared_admin(self):
        self.assertEqual(self.ws.REQUIREMENTS.get(("/members", "GET")), "account:admin")

    def test_assets_exist(self):
        self.assertTrue((ROOT / "templates/members.html").is_file())
        js = (ROOT / "static/members.js").read_text(encoding="utf-8")
        for needle in ("/api/admin/users", "/api/admin/invitations", '"PATCH"'):
            self.assertIn(needle, js)

    def test_base_link_admin_only(self):
        base = (ROOT / "templates/base.html").read_text(encoding="utf-8")
        i = base.index('href="/members"')
        self.assertIn('g.user.system_role in ("owner", "admin")', base[max(0, i - 200):i])


if __name__ == "__main__":
    unittest.main()
