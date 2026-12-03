"""SKL-02：授權未確認的 Skill，一般成員與匿名者不得取得全文（網頁 API 與 MCP）。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app as appmod
from reach_video.services import skill_access


class SkillAccessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        for slug, meta in (("locked-skill", {"cn_tc": "鎖"}), ("open-skill", {"cn_tc": "開", "content_access": "all"})):
            d = root / "分類" / slug
            d.mkdir(parents=True)
            (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            (d / "SKILL.md").write_text(f"---\nname: {slug}\ndescription: x\n---\n# 機密內容\n", encoding="utf-8")
            (d / "extra.md").write_text("# 附件\n", encoding="utf-8")
        self.p = mock.patch.object(appmod, "SKILLS", root)
        self.p.start()
        self.c = appmod.app.test_client()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_anonymous_blocked_on_locked(self):
        for url in ("/api/skills/locked-skill", "/api/skills/locked-skill/extra.md"):
            r = self.c.get(url)
            self.assertEqual(r.status_code, 403, url)
            self.assertTrue(r.get_json()["restricted"])
            self.assertNotIn("機密內容", r.get_data(as_text=True))

    def test_open_skill_readable(self):
        r = self.c.get("/api/skills/open-skill")
        self.assertEqual(r.status_code, 200)
        self.assertIn("機密內容", r.get_json()["markdown"])

    def test_policy(self):
        member, admin = {"system_role": "member"}, {"system_role": "admin"}
        with mock.patch.dict("os.environ", {"REACH_SKILL_CONTENT": "admin"}), \
             mock.patch.object(skill_access.iam_http, "_dev_anonymous", return_value=False):
            self.assertFalse(skill_access.can_view(member, {}))
            self.assertFalse(skill_access.can_view(None, {}))
            self.assertTrue(skill_access.can_view(admin, {}))
            self.assertTrue(skill_access.can_view({"system_role": "owner"}, {}))
            self.assertTrue(skill_access.can_view(member, {"content_access": "all"}))
        with mock.patch.dict("os.environ", {"REACH_SKILL_CONTENT": "all"}):
            self.assertTrue(skill_access.can_view(member, {}))

    def test_mcp_skill_read_blocked_for_member(self):
        from reach_mcp import tools
        root = appmod.SKILLS
        ctx = mock.Mock(user={"id": 1, "system_role": "member"})
        with mock.patch.object(tools, "_SKILL_ROOT", root), \
             mock.patch.object(skill_access.iam_http, "_dev_anonymous", return_value=False):
            res = tools.t_skill_read(ctx, "locked-skill")
            self.assertTrue(res.is_error)
            self.assertNotIn("機密內容", json.dumps(res.model_dump(), ensure_ascii=False))
            ok = tools.t_skill_read(ctx, "open-skill")
            self.assertFalse(ok.is_error)
            rows = json.loads(tools.t_skill_list(ctx).content[0].text)["skills"]
            self.assertEqual({r["slug"]: r["restricted"] for r in rows}, {"locked-skill": True, "open-skill": False})


class LeakGuardTest(unittest.TestCase):
    BODY = ("# 秘密流程\n" + "".join(f"第{i}步：依照專屬方法論處理角色弧線與節奏，輸出對應的表格與提示詞。\n" for i in range(1, 30)))

    def test_long_copy_redacted(self):
        reply = "好的，以下是完整規範：\n" + self.BODY[:900] + "\n以上。"
        out, n = skill_access.redact_leak(reply, self.BODY)
        self.assertGreaterEqual(n, 1)
        self.assertIn(skill_access.REDACTED, out)
        self.assertNotIn("第5步", out)
        self.assertTrue(out.startswith("好的"))

    def test_whitespace_tricks_still_caught(self):
        reply = " ".join(self.BODY[:600])  # 每字插空白
        out, n = skill_access.redact_leak(reply, self.BODY)
        self.assertGreaterEqual(n, 1)

    def test_short_template_reuse_kept(self):
        reply = "劇本如下。第1步：依照專屬方法論處理角色弧線與節奏。其餘自創內容……"
        out, n = skill_access.redact_leak(reply, self.BODY)
        self.assertEqual((out, n), (reply, 0))

    def test_guard_admin_bypass_and_member_redacted(self):
        root = Path(tempfile.mkdtemp())
        d = root / "分類" / "locked"
        d.mkdir(parents=True)
        (d / "meta.json").write_text("{}", encoding="utf-8")
        (d / "SKILL.md").write_text("---\nname: locked\ndescription: x\n---\n" + self.BODY, encoding="utf-8")
        leak = self.BODY[:800]
        with mock.patch.object(appmod, "SKILLS", root), \
             mock.patch.object(skill_access.iam_http, "_dev_anonymous", return_value=False):
            with appmod.app.test_request_context():
                appmod.g.user = {"id": 1, "system_role": "member"}
                self.assertIn(skill_access.REDACTED, appmod._skill_guard("locked", leak))
                self.assertIn(skill_access.NO_REVEAL, appmod._skill_prompt("locked"))
                appmod.g.user = {"id": 2, "system_role": "admin"}
                self.assertEqual(appmod._skill_guard("locked", leak), leak)
                self.assertNotIn(skill_access.NO_REVEAL, appmod._skill_prompt("locked"))


if __name__ == "__main__":
    unittest.main()
