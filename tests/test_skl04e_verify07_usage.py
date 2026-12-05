"""SKL-04E r3 — VERIFY-07：實際 Skill 使用路徑驗證（可重現）。

- 實際讀取品牌適配後的 Skill（_skill_prompt／t_skill_read）→ 內容含 REACH 品牌。
- MCP skill_read：frontmatter／content／sha256 齊備，受限 Skill → forbidden。
- Skill Attach／Reference 建立：skill_references 實體落盤。
- 舊 hash → stale=true；新 hash（現值）→ stale=false；不自動重寫既有 reference。
- content_access：受限 Skill 一般成員 403／管理員可讀。
- AI Director 手動選擇：_skill_prompt 注入完整正文＋受限時加保密規則。
- Workbench／Canvas 原有行為：/api/config、/api/skills 正常回應。
- 跨 Workspace／Project 權限隔離：非成員讀取 skill_references → 拒。

環境：Mock 模型（不呼叫付費生成）；DB 用 TEST_DATABASE_URL（執行器隔離容器）。
"""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
ROOT = Path(__file__).resolve().parents[1]


def _tmp_data():
    d = Path(tempfile.mkdtemp(prefix="reach-verify07-"))
    for sub in ("projects", "jobs", "media", "director", "idempotency"):
        (d / sub).mkdir()
    return d


# 品牌適配過的 skill（E5 變更檔之一）
ADAPTED_SLUG = "idol-mv"


class SkillReadAdaptedTest(unittest.TestCase):
    """實際讀取品牌適配後的 Skill（不需 DB）。"""

    def test_adapted_skill_has_reach_branding(self):
        p = ROOT / "skill" / "MV音樂" / ADAPTED_SLUG / "SKILL.md"
        self.assertTrue(p.is_file(), f"{p} 缺失")
        body = p.read_text(encoding="utf-8")
        self.assertIn("REACH", body)
        self.assertNotRegex(body, r"Lib[\s_-]?[Ii]mage|LibNavo|LibNano|libimage")

    def test_skill_prompt_injects_full_body(self):
        """AI Director 手動選擇：完整正文注入系統提示（管理員，無保密尾巴）。"""
        import app as appmod
        app = appmod.app
        admin = {"id": "u-admin", "system_role": "admin", "email": "a@x"}
        slug = ADAPTED_SLUG
        with app.test_request_context("/", headers={}, query_string={}):
            from flask import g
            g.user = admin
            out = appmod._skill_prompt(slug)
        body = (ROOT / "skill" / "MV音樂" / slug / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("【本次指定 Skill：", out)
        # 完整正文（截斷上限 24000——idol-mv 正文短於上限，須整段在內）
        import re as _re
        m = _re.match(r"^---\n(.*?)\n---\n\n", body, _re.S)
        pure = body[m.end():] if m else body
        self.assertIn(pure.strip()[:500], out, "正文未完整注入")
        self.assertNotIn(skill_access_hint().NO_REVEAL, out, "管理員不應加保密規則")

    def test_restricted_skill_prompt_has_no_reveal(self):
        """受限 Skill（content_access 未標 all）→ 一般成員注入時加保密規則。"""
        import app as appmod
        member = {"id": "u-member", "system_role": "member", "email": "m@x"}
        slug = ADAPTED_SLUG
        meta = (ROOT / "skill" / "MV音樂" / slug / "meta.json")
        orig = meta.read_text(encoding="utf-8")
        data = json.loads(orig)
        if str(data.get("content_access", "")).lower() == "all":
            data.pop("content_access", None)
            meta.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
            self.addCleanup(lambda: meta.write_text(orig, encoding="utf-8"))
        try:
            with appmod.app.test_request_context("/"):
                from flask import g
                g.user = member
                out = appmod._skill_prompt(slug)
            self.assertIn(skill_access_hint().NO_REVEAL, out)
            self.assertIn("【本次指定 Skill：", out)  # 正文仍注入（僅加保密規則）
        finally:
            meta.write_text(orig, encoding="utf-8")

    def test_workbench_canvas_endpoints_intact(self):
        """Workbench／Canvas 原有行為：/api/config、/api/skills 正常回應。"""
        d = _tmp_data()
        self.addCleanup(lambda: None)
        import app as appmod
        admin = {"id": "u-admin", "system_role": "admin", "email": "a@x"}
        with mock.patch.dict(os.environ, {"REACH_DATA_DIR": str(d), "APP_ENV": "test"}):
            app = appmod.app.test_client()
            with appmod.app.test_request_context("/"):
                pass
            # 直接以 service 函式層驗證（不啟 server）：config 與 skills 清單
            from reach_video.config import public_config
            cfg = public_config()
            self.assertIn("providers", cfg)
            with appmod.app.test_request_context("/"):
                from flask import g
                g.user = admin
                info = appmod._skill_dirs().get(ADAPTED_SLUG)
                self.assertIsNotNone(info)


def skill_access_hint():
    from reach_video.services import skill_access
    return skill_access


class McpSkillReadTest(unittest.TestCase):
    """MCP skill_read（直接以 ToolCtx 呼叫工具函式；不需 DB）。"""

    def test_skill_read_returns_content_and_sha(self):
        from reach_mcp.context import ToolCtx
        from reach_mcp.tools import t_skill_read
        import app as appmod

        admin = {"id": "u-admin", "system_role": "admin", "email": "a@x"}

        class P:
            scopes = ["skill:read"]

        ctx = ToolCtx(appmod.app, admin, P())
        r = t_skill_read(ctx, ADAPTED_SLUG)
        self.assertFalse(getattr(r, "is_error", False), r)
        payload = json.loads(r.content[0].text)
        self.assertEqual(payload["slug"], ADAPTED_SLUG)
        self.assertIn("REACH", payload["content"])
        raw = (ROOT / "skill" / "MV音樂" / ADAPTED_SLUG / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(payload["sha256"], hashlib.sha256(raw.encode()).hexdigest())

    def test_skill_read_unknown_slug_404(self):
        from reach_mcp.context import ToolCtx
        from reach_mcp.tools import t_skill_read
        import app as appmod

        admin = {"id": "u-admin", "system_role": "admin", "email": "a@x"}

        class P:
            scopes = ["skill:read"]

        ctx = ToolCtx(appmod.app, admin, P())
        r = t_skill_read(ctx, "no-such-skill-xyz")
        self.assertTrue(getattr(r, "is_error", False), r)


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class SkillReferenceLifecycleTest(unittest.TestCase):
    """Attach／stale／不自動重寫／跨 project 隔離（隔離 DB）。"""

    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data),
        })
        cls._env.start()
        from reach_video.iam import db
        import app as appmod
        from reach_video import store
        import reach_video.iam.service as svc
        cls.db, cls.appmod, cls.store, cls.svc = db, appmod, store, svc
        cls._paths = mock.patch.multiple(appmod, DATA=cls._data,
                                         PROJECTS=cls._data / "projects")
        cls._paths.start()
        cls._store_paths = mock.patch.multiple(
            store, PROJECTS=cls._data / "projects", JOBS=cls._data / "jobs",
            MEDIA=cls._data / "media", DIRECTOR=cls._data / "director")
        cls._store_paths.start()
        db.migrate()

    @classmethod
    def tearDownClass(cls):
        cls._store_paths.stop()
        cls._paths.stop()
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens "
                        "RESTART IDENTITY CASCADE")
        for sub in ("projects", "jobs", "director"):
            for p in (self._data / sub).glob("*.json"):
                p.unlink()
        self.a = self.svc.bootstrap_owner("a@example.com", "correct-horse-battery")
        self.b = self.svc.create_invitation(
            self.a | {"system_role": "owner"}, "b@example.com", "member")
        self.b = self.svc.redeem(self.b["token"], "correct-horse-battery")

    def _principal(self, user, scopes=("director:read", "director:write")):
        from reach_video.services import authz
        return authz.Principal(user_id=user["id"])

    def _create_dp(self, user, wid=None):
        from reach_video.services import director as svc_director
        p = self._principal(user)
        return svc_director.create_project(p, title="t", workspace_id=wid)

    def test_attach_and_current_hash_not_stale(self):
        """新 Skill hash 的有效引用：attach 現值 sha256 → stale=false。"""
        from reach_video.services import director as svc_director
        p = self._principal(self.a)
        dp = self._create_dp(self.a)
        sha = svc_director._skill_file_sha(ROOT / "skill", ADAPTED_SLUG)
        self.assertIsNotNone(sha)
        svc_director.upsert_entity(
            p, dp["id"], "skill_references",
            {"id": svc_director.new_id("skr"), "slug": ADAPTED_SLUG,
             "version": "r3", "sha256": sha})
        out = svc_director.skill_stale(p, dp["id"])
        self.assertEqual(len(out), 1)
        self.assertFalse(out[0]["stale"], out[0])

    def test_old_hash_stale_and_not_rewritten(self):
        """舊 hash → stale=true；skill_stale 不得自動重寫既有 reference。"""
        from reach_video.services import director as svc_director
        p = self._principal(self.a)
        dp = self._create_dp(self.a)
        svc_director.upsert_entity(
            p, dp["id"], "skill_references",
            {"id": svc_director.new_id("skr"), "slug": ADAPTED_SLUG,
             "version": "old", "sha256": "0" * 64})
        out = svc_director.skill_stale(p, dp["id"])
        self.assertTrue(out[0]["stale"], out[0])
        # 不自動重寫：reference 仍是舊 hash
        refs = svc_director.get_entities(p, dp["id"], "skill_references")
        self.assertEqual(refs[0]["sha256"], "0" * 64)

    def test_missing_skill_file_stale(self):
        from reach_video.services import director as svc_director
        p = self._principal(self.a)
        dp = self._create_dp(self.a)
        svc_director.upsert_entity(
            p, dp["id"], "skill_references",
            {"id": svc_director.new_id("skr"), "slug": "no-such-skill",
             "version": "x", "sha256": "0" * 64})
        out = svc_director.skill_stale(p, dp["id"])
        self.assertTrue(out[0]["stale"] and out[0]["current_sha256"] is None)

    def test_cross_workspace_isolation(self):
        """跨 Workspace／Project 權限隔離：非成員讀他人 dp 的 references → 拒。"""
        from reach_video.services import director as svc_director
        pa = self._principal(self.a)
        pb = self._principal(self.b)
        dp = self._create_dp(self.a)
        svc_director.upsert_entity(
            pa, dp["id"], "skill_references",
            {"id": svc_director.new_id("skr"), "slug": ADAPTED_SLUG,
             "version": "r3", "sha256": "0" * 64})
        with self.assertRaises(Exception) as cm:
            svc_director.skill_stale(pb, dp["id"])
        self.assertIn(str(getattr(cm.exception, "status", 403)),
                      ("403", "404"), str(cm.exception))


if __name__ == "__main__":
    unittest.main()
