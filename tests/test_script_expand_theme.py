"""劇本展開：主角為選項（無角色 → 主題短片模式）、主題元素、旁白草稿。providers.chat 全 mock。"""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}
LLM = json.dumps({
    "elements": ["鹽酥雞攤", "珍珠奶茶", "叫賣聲", "霓虹招牌"],
    "beats": [{"beat": "建立", "description": "入夜"}, {"beat": "結局", "description": "人潮"}],
    "shots": [{"beat": "建立", "framing": "wide", "camera": "drone", "action": "a", "lighting": "neon",
               "positive_prompt": "night market aerial", "character_ids": ["C9"]},
              {"beat": "結局", "framing": "close", "camera": "bogus", "action": "b", "lighting": "warm",
               "positive_prompt": "fried chicken close up", "character_ids": []}],
    "narration": "夜色降臨，高雄的另一種生命才正要開始。",
}, ensure_ascii=False)


class ScriptExpandThemeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        cls.appmod, cls.store = appmod, store
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.multiple(self.store, PROJECTS=Path(self.tmp, "projects"),
                                MEDIA=Path(self.tmp, "media"), JOBS=Path(self.tmp, "jobs"))
        p.start(); self.addCleanup(p.stop)
        c = mock.patch.object(self.appmod.providers, "chat", return_value=LLM)
        self.chat = c.start(); self.addCleanup(c.stop)

    def _pid(self):
        r = self.client.post("/api/projects", json={"idea": "高雄夜市短影音", "duration": 24}, headers=H)
        return r.get_json()["plan"]["id"]

    def test_theme_mode_without_cast(self):
        pid = self._pid()
        plan = self.store.load_project(pid); plan["narration"] = ""; self.store.save_project(plan)
        r = self.client.post(f"/api/projects/{pid}/script/expand", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        plan = r.get_json()["plan"]
        self.assertEqual(plan["script"]["mode"], "theme")
        self.assertIn("鹽酥雞攤", plan["script"]["elements"])
        self.assertTrue(all(s["character_ids"] == [] for s in plan["shots"]))  # LLM 亂填的 C9 被濾掉
        self.assertEqual(plan["shots"][1]["camera"], "locked")
        self.assertTrue(plan["narration"].startswith("夜色降臨"))
        sent = self.chat.call_args[0][2][0]["content"]
        self.assertIn("沒有固定主角", sent)
        self.assertIn("character_ids 一律填 []", sent)

    def test_unapproved_cast_blocked(self):
        pid = self._pid()
        plan = self.store.load_project(pid)
        plan["cast"] = [{"id": "C1", "name": "x", "description": "y", "status": "draft"}]
        self.store.save_project(plan)
        r = self.client.post(f"/api/projects/{pid}/script/expand", json={}, headers=H)
        self.assertEqual(r.status_code, 400)

    def test_existing_narration_not_overwritten(self):
        pid = self._pid()
        plan = self.store.load_project(pid); plan["narration"] = "我自己寫的"; self.store.save_project(plan)
        r = self.client.post(f"/api/projects/{pid}/script/expand", json={}, headers=H)
        self.assertEqual(r.get_json()["plan"]["narration"], "我自己寫的")


if __name__ == "__main__":
    unittest.main()
