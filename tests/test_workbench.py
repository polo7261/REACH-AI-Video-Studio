"""Skill 工作台 API 測試：to-project 搬移／複製、重新命名、list 形狀（Flask test_client，資料落在 tmp）。"""
import os
import tempfile
import unittest
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}
SHOTS = [
    {"title": "開場", "seconds": 5, "desc": "空拍城市", "camera": "航拍推進", "prompt": "aerial city, cinematic", "negative": "", "motion": "slow push in"},
    {"title": "主角", "seconds": 6, "desc": "主角回頭", "camera": "手持跟拍", "prompt": "close-up portrait", "negative": "blurry", "motion": "handheld"},
]


class WorkbenchApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        cls.store = store
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_wb_test_")
        self.p = mock.patch.multiple(self.store, PROJECTS=self.store.Path(self.tmp, "projects"), MEDIA=self.store.Path(self.tmp, "media"))
        self.p.start()
        self.addCleanup(self.p.stop)

    def _project(self, title):
        r = self.client.post("/api/projects", json={"idea": "測試", "title": title}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["plan"]

    def _session(self, pid, title="自由創作"):
        r = self.client.post(f"/api/projects/{pid}/workbench", json={"title": title}, headers=H)
        self.assertEqual(r.status_code, 200)
        return r.get_json()["session"]

    def _with_shots(self, pid, sid):
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"shots": SHOTS, "script": "# 測試劇本\n開場白"}, headers=H)
        self.assertEqual(r.status_code, 200)
        return r.get_json()["session"]

    def test_move_to_project(self):
        src = self._project("來源專案")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "new", "title": "新專案A"}, headers=H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(body["created"])
        self.assertTrue(body["moved"])  # 不帶 copy → 預設搬移（相容舊行為）
        new = self.client.get(f"/api/projects/{body['pid']}", headers=H).get_json()["plan"]
        self.assertIn(sid, new["workbench"]["sessions"])  # 對話搬到新專案
        self.assertEqual(len(new["shots"]), 2)
        self.assertEqual(new["script"]["source"], "workbench")
        old = self.client.get(f"/api/projects/{pid}/workbench", headers=H).get_json()["sessions"]
        self.assertNotIn(sid, [s["id"] for s in old])  # 原專案 session 已消失

    def test_copy_to_project_keeps_source(self):
        src = self._project("來源專案B")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "new", "title": "新專案B", "copy": True}, headers=H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(body["created"])
        self.assertFalse(body["moved"])  # copy=true → 原專案保留
        new = self.client.get(f"/api/projects/{body['pid']}", headers=H).get_json()["plan"]
        self.assertEqual(len(new["shots"]), 2)
        old = self.client.get(f"/api/projects/{pid}/workbench", headers=H).get_json()["sessions"]
        self.assertIn(sid, [s["id"] for s in old])  # 原專案 session 仍在

    def test_to_project_without_shots_rejected(self):
        src = self._project("來源專案C")
        sid = self._session(src["id"])["id"]
        r = self.client.post(f"/api/projects/{src['id']}/workbench/{sid}/to-project", json={"mode": "new"}, headers=H)
        self.assertEqual(r.status_code, 400)

    def test_rename_title(self):
        src = self._project("來源專案D")
        sid = self._session(src["id"], "舊名")["id"]
        r = self.client.put(f"/api/projects/{src['id']}/workbench/{sid}", json={"title": "新作品名"}, headers=H)
        self.assertEqual(r.get_json()["session"]["title"], "新作品名")
        listing = self.client.get(f"/api/projects/{src['id']}/workbench", headers=H).get_json()["sessions"]
        self.assertEqual(listing[0]["title"], "新作品名")
        # 空字串不會清掉標題
        r = self.client.put(f"/api/projects/{src['id']}/workbench/{sid}", json={"title": ""}, headers=H)
        self.assertEqual(r.get_json()["session"]["title"], "新作品名")

    def test_list_shape(self):
        src = self._project("來源專案E")
        s = self._session(src["id"], "形狀檢查")
        self._with_shots(src["id"], s["id"])
        listing = self.client.get(f"/api/projects/{src['id']}/workbench", headers=H).get_json()["sessions"]
        self.assertEqual(listing[0]["id"], s["id"])
        for key in ("title", "skill", "skill_name", "updated", "shots", "has_script"):
            self.assertIn(key, listing[0])
        self.assertTrue(listing[0]["has_script"])
        self.assertEqual(listing[0]["shots"], 2)


if __name__ == "__main__":
    unittest.main()
