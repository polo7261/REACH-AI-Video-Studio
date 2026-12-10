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


class AutoTitleTest(ScriptExpandThemeTest):
    """專案標題：不在句子中間硬切；劇本展開時 AI 命名只取代暫定標題。"""
    def test_theme_mode_without_cast(self):
        pass

    def test_unapproved_cast_blocked(self):
        pass

    def test_existing_narration_not_overwritten(self):
        pass

    def test_auto_title_cuts_at_punctuation(self):
        t = self.appmod._auto_title
        self.assertEqual(t("一個人走進去了一個暗黑森林，暗黑森林散發出一股讓人無法置信的感受"), "一個人走進去了一個暗黑森林")
        self.assertTrue(t("這是一段完全沒有任何標點符號而且非常非常長的一句話主題").endswith("…"))

    def test_ai_title_replaces_only_auto_title(self):
        import json as _j
        llm = _j.loads(LLM); llm["title"] = "「暗林迷蹤」"
        self.chat.return_value = _j.dumps(llm, ensure_ascii=False)
        r = self.client.post("/api/projects", json={"idea": "一個人走進暗黑森林，感受難以置信"}, headers=H)
        pid = r.get_json()["plan"]["id"]
        self.assertEqual(r.get_json()["plan"]["title"], "一個人走進暗黑森林")
        plan = self.client.post(f"/api/projects/{pid}/script/expand", json={}, headers=H).get_json()["plan"]
        self.assertEqual(plan["title"], "暗林迷蹤")
        r = self.client.post("/api/projects", json={"idea": "同上", "title": "我的片名"}, headers=H)
        pid2 = r.get_json()["plan"]["id"]
        plan2 = self.client.post(f"/api/projects/{pid2}/script/expand", json={}, headers=H).get_json()["plan"]
        self.assertEqual(plan2["title"], "我的片名")


class CreateTitleTest(ScriptExpandThemeTest):
    """START-01 P0-1：建立專案不再同步呼叫 LLM 命名——一律截句暫定（title_source="cut"、
    title_auto=True）；AI 命名移到劇本展開時（社長裁示 2026-12-10）。"""
    def test_theme_mode_without_cast(self):
        pass

    def test_unapproved_cast_blocked(self):
        pass

    def test_existing_narration_not_overwritten(self):
        pass

    def test_create_does_not_call_llm(self):
        idea = "一個人走進去了一個暗黑森林，暗黑森林散發出一股讓人無法置信的感受"
        with mock.patch.dict(os.environ, {"REACH_AI_TITLE": "1"}):
            p = self.client.post("/api/projects", json={"idea": idea}, headers=H).get_json()["plan"]
        self.assertEqual(p["title"], "一個人走進去了一個暗黑森林")  # 截句暫定，不是 AI 命名
        self.assertEqual((p["title_source"], p["title_auto"]), ("cut", True))
        self.chat.assert_not_called()  # 建立專案 0 次 LLM 呼叫

    def test_user_title_not_replaced(self):
        p = self.client.post("/api/projects", json={"idea": "一個人走進暗黑森林", "title": "我的片名"},
                             headers=H).get_json()["plan"]
        self.assertEqual((p["title"], p["title_source"]), ("我的片名", "user"))
        self.assertNotIn("title_auto", p)
        self.chat.assert_not_called()


class TitleEditTest(ScriptExpandThemeTest):
    def test_theme_mode_without_cast(self):
        pass

    def test_unapproved_cast_blocked(self):
        pass

    def test_existing_narration_not_overwritten(self):
        pass

    def test_user_rename_sticks(self):
        p = self.client.post("/api/projects", json={"idea": "一個人走進暗黑森林，感受難以置信"}, headers=H).get_json()["plan"]
        r = self.client.put(f"/api/projects/{p['id']}/title", json={"title": "  幽林  "}, headers=H)
        self.assertEqual(r.get_json()["title"], "幽林")
        self.assertEqual(self.client.put(f"/api/projects/{p['id']}/title", json={"title": " "}, headers=H).status_code, 400)
        import json as _j
        llm = _j.loads(LLM); llm["title"] = "AI 改的名"
        self.chat.return_value = _j.dumps(llm, ensure_ascii=False)
        plan = self.client.post(f"/api/projects/{p['id']}/script/expand", json={}, headers=H).get_json()["plan"]
        self.assertEqual((plan["title"], plan["title_source"]), ("幽林", "user"))  # 自訂後 AI 不再改名


class DescZhTest(ScriptExpandThemeTest):
    """分鏡中文說明：補寫只填空白、可 PATCH 修改、劇本 prompt 要求 desc_zh。"""
    def test_theme_mode_without_cast(self):
        pass

    def test_unapproved_cast_blocked(self):
        pass

    def test_existing_narration_not_overwritten(self):
        pass

    def _pid(self):
        return self.client.post("/api/projects", json={"idea": "高雄夜市"}, headers=H).get_json()["plan"]["id"]

    def test_describe_fills_only_blank(self):
        pid = self._pid()
        plan = self.store.load_project(pid)
        plan["shots"][0]["desc_zh"] = "我寫的"
        self.store.save_project(plan)
        ids = [s["id"] for s in plan["shots"]]
        import json as _j
        self.chat.return_value = _j.dumps({i: f"{i} 說明" for i in ids}, ensure_ascii=False)
        r = self.client.post(f"/api/projects/{pid}/shots/describe-zh", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["updated"], len(ids) - 1)
        shots = self.store.load_project(pid)["shots"]
        self.assertEqual(shots[0]["desc_zh"], "我寫的")
        self.assertEqual(shots[1]["desc_zh"], f"{ids[1]} 說明")

    def test_patch_desc(self):
        pid = self._pid()
        sid = self.store.load_project(pid)["shots"][0]["id"]
        r = self.client.patch(f"/api/projects/{pid}/shots/{sid}", json={"desc_zh": " 老闆翻炒 "}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(self.store.load_project(pid)["shots"][0]["desc_zh"], "老闆翻炒")
