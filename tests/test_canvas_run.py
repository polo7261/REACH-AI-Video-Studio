"""畫布文字節點脈絡回歸（N3 案例）：未連接上游的 text 節點執行時，應帶入專案內
各作品的腳本與分鏡作為脈絡，讓「請補完分鏡 8」這類指示有依據，而不是憑空杜撰。
有上游時維持原行為（上游文字＋節點 prompt），專案無任何脈絡時也維持原樣。
（Flask test_client，providers.chat 一律 mock，不連真實 Provider、不付費。）"""
import os
import unittest
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}


class CanvasTextContextTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        cls.appmod = appmod
        cls.store = store
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile_dir()
        self.p = mock.patch.multiple(self.store,
                                     PROJECTS=self.store.Path(self.tmp, "projects"),
                                     MEDIA=self.store.Path(self.tmp, "media"),
                                     JOBS=self.store.Path(self.tmp, "jobs"))
        self.p.start()
        self.addCleanup(self.p.stop)
        self.chat = mock.patch.object(self.appmod.providers, "chat", return_value="AI 回覆")
        self.mchat = self.chat.start()
        self.addCleanup(self.chat.stop)

    # ---- helpers ----
    def _project(self):
        r = self.client.post("/api/projects", json={"idea": "一句話故事", "title": "脈絡測試"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["plan"]["id"]

    def _session(self, pid, title, script, shots):
        r = self.client.post(f"/api/projects/{pid}/workbench", json={"title": title}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        sid = r.get_json()["session"]["id"]
        rev = r.get_json()["session"]["rev"]
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"script": script, "shots": shots, "rev": rev}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return sid

    def _put_canvas(self, pid, extra_nodes, edges=()):
        r = self.client.get(f"/api/projects/{pid}/canvas", headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        canvas = r.get_json()["canvas"]
        canvas["nodes"] = [*(canvas.get("nodes") or []), *extra_nodes]
        canvas["edges"] = list(edges)
        r = self.client.put(f"/api/projects/{pid}/canvas", json=canvas, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())

    @staticmethod
    def _text_node(nid, prompt):
        return {"id": nid, "kind": "text", "title": "劇本原創・文字", "x": 0, "y": 0, "prompt": prompt}

    def _run(self, pid, nid):
        return self.client.post(f"/api/projects/{pid}/canvas/run", json={"node_id": nid}, headers=H)

    def _shot(self, i):
        return {"title": f"鏡{i}", "seconds": 5, "desc": f"畫面{i}", "camera": "固定",
                "prompt": f"cinematic shot {i}", "negative": "", "motion": "static"}

    # ---- tests ----
    def test_no_upstream_includes_work_context(self):
        pid = self._project()
        self._session(pid, "紅傘：幽靈協議", "# 紅傘腳本內容\n\n數位聖戰。", [self._shot(i) for i in range(1, 4)])
        self._put_canvas(pid, [self._text_node("N9", "請補完分鏡 8")])

        r = self._run(pid, "N9")
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["node"]["output"]["text"], "AI 回覆")

        msgs = self.mchat.call_args[0][2]
        self.assertEqual(msgs[0]["role"], "system")
        user = msgs[1]["content"]
        self.assertIn("脈絡資料", user)
        self.assertIn("紅傘：幽靈協議", user)          # 作品名稱
        self.assertIn("紅傘腳本內容", user)            # 劇本
        self.assertIn("現有分鏡", user)
        self.assertIn("1. 鏡1（5秒）— 畫面1", user)    # 分鏡清單
        self.assertIn("請補完分鏡 8", user)            # 使用者指示保留在最後

    def test_no_upstream_lists_every_work(self):
        pid = self._project()
        self._session(pid, "作品甲", "甲的腳本", [])
        self._session(pid, "作品乙", "乙的腳本", [])
        self._put_canvas(pid, [self._text_node("N9", "請補完分鏡 8")])

        r = self._run(pid, "N9")
        self.assertEqual(r.status_code, 200, r.get_json())
        user = self.mchat.call_args[0][2][1]["content"]
        self.assertIn("作品甲", user)
        self.assertIn("作品乙", user)
        self.assertIn("甲的腳本", user)
        self.assertIn("乙的腳本", user)

    def test_with_upstream_keeps_plain_prompt(self):
        pid = self._project()
        self._session(pid, "不該出現的作品", "機密腳本", [self._shot(1)])
        self._put_canvas(pid, [self._text_node("N90", "產生上游劇本"), self._text_node("N91", "續寫下一鏡")],
                         edges=[{"from": "N90", "to": "N91"}])
        self.mchat.return_value = "上游劇本文字"
        self.assertEqual(self._run(pid, "N90").status_code, 200)
        self.mchat.return_value = "AI 回覆"

        r = self._run(pid, "N91")
        self.assertEqual(r.status_code, 200, r.get_json())
        user = self.mchat.call_args[0][2][1]["content"]
        self.assertEqual(user, "上游劇本文字\n續寫下一鏡")  # 原行為：上游＋prompt，不注入脈絡
        self.assertNotIn("機密腳本", user)

    def test_no_upstream_falls_back_to_title_idea(self):
        pid = self._project()
        self._put_canvas(pid, [self._text_node("N9", "寫一句口號")])

        r = self._run(pid, "N9")
        self.assertEqual(r.status_code, 200, r.get_json())
        user = self.mchat.call_args[0][2][1]["content"]
        self.assertIn("專案：脈絡測試", user)          # 無作品時至少帶入專案名與構想
        self.assertIn("故事構想：一句話故事", user)
        self.assertTrue(user.endswith("請依據上述脈絡執行使用者指示：寫一句口號"))


def tempfile_dir():
    import tempfile
    return tempfile.mkdtemp(prefix="reach_canvas_ctx_")


if __name__ == "__main__":
    unittest.main()
