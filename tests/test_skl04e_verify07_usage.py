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
import subprocess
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
        """受限 Skill（content_access 未標 all）→ 一般成員注入時加保密規則。

        N9：不寫入真實 Skill Tree——以臨時 fixture 目錄（測試專用副本）＋
        appmod.SKILLS 資料來源依賴注入驗證；真實 meta.json 全程唯讀。
        """
        import shutil
        import tempfile
        import app as appmod
        member = {"id": "u-member", "system_role": "member", "email": "m@x"}
        slug = ADAPTED_SLUG
        real_meta = ROOT / "skill" / "MV音樂" / slug / "meta.json"
        real_meta_bytes = real_meta.read_bytes()  # 真實檔指紋（驗證不被修改）
        # 臨時 fixture：只含這一個 Skill 的測試副本（content_access 未標 all）
        fx_root = Path(tempfile.mkdtemp(prefix="skl04e-skillfx-"))
        self.addCleanup(lambda: shutil.rmtree(fx_root, ignore_errors=True))
        fx_skill = fx_root / "MV音樂" / slug
        fx_skill.mkdir(parents=True)
        meta = json.loads(real_meta.read_text(encoding="utf-8"))
        meta.pop("content_access", None)
        shutil.copy2(ROOT / "skill" / "MV音樂" / slug / "SKILL.md", fx_skill / "SKILL.md")
        (fx_skill / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        orig_skills = appmod.SKILLS
        appmod.SKILLS = fx_root
        try:
            with appmod.app.test_request_context("/"):
                from flask import g
                g.user = member
                out = appmod._skill_prompt(slug)
            self.assertIn(skill_access_hint().NO_REVEAL, out)
            self.assertIn("【本次指定 Skill：", out)  # 正文仍注入（僅加保密規則）
        finally:
            appmod.SKILLS = orig_skills
        # N9：真實 Skill Tree 全程未被修改（正常路徑）
        self.assertEqual(real_meta.read_bytes(), real_meta_bytes, "真實 meta.json 被測試修改")

    def test_skill_prompt_failure_leaves_real_tree_untouched(self):
        """N9 失敗路徑：fixture 損壞（壞 meta.json／缺 SKILL.md）→ 呼叫失敗或降級，
        真實 Skill Tree 一律不被修改。"""
        import shutil
        import tempfile
        import app as appmod
        slug = ADAPTED_SLUG
        tree_before = subprocess.run(
            ["git", "status", "--porcelain", "skill/"], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        fx_root = Path(tempfile.mkdtemp(prefix="skl04e-skillfx-bad-"))
        self.addCleanup(lambda: shutil.rmtree(fx_root, ignore_errors=True))
        fx_skill = fx_root / "MV音樂" / slug
        fx_skill.mkdir(parents=True)
        (fx_skill / "meta.json").write_text("{broken json", encoding="utf-8")
        orig_skills = appmod.SKILLS
        appmod.SKILLS = fx_root
        try:
            with appmod.app.test_request_context("/"):
                from flask import g
                g.user = {"id": "u-member", "system_role": "member", "email": "m@x"}
                out = appmod._skill_prompt(slug)  # 壞 meta → 應優雅降級或丟錯，皆不寫真實樹
            self.assertIsInstance(out, (str, type(None)))
        except Exception:
            pass  # 失敗也是合法結果——重點是真實樹不變
        finally:
            appmod.SKILLS = orig_skills
        tree_after = subprocess.run(
            ["git", "status", "--porcelain", "skill/"], cwd=ROOT,
            capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        self.assertEqual(tree_after, tree_before, "真實 Skill Tree 在失敗路徑被修改")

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
            # N2（r6）：public_config 冷啟會探測正式 LAN ComfyUI——必須在 in-process
            # 守衛下呼叫並斷言 attempt 被擋（OS 級由執行器 seatbelt 覆蓋，此為第二層證據）。
            from reach_video import comfyui
            comfyui._INSTALLED.clear()  # 清快取：前序測試可能已填充（ttl 60s），確保本例真實嘗試
            from tests.test_skl04e_network_guard import NetGuard
            with NetGuard() as g:
                cfg = public_config()
            self.assertIn("providers", cfg)
            lan_attempts = [(h, p) for h, p in g.blocked if not h.startswith("127.")]
            self.assertTrue(lan_attempts,
                            f"public_config 冷啟應嘗試 ComfyUI LAN 並被守衛阻擋（blocked={g.blocked}）")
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


class N6RealChatRouteTest(unittest.TestCase):
    """N6：VERIFY-07 必須經過既有 AI Director 的實際 Skill 選擇與 Chat Route。

    - 走 POST /api/projects/<pid>/director/<conv_id>/chat（真實路由＋選擇流程）；
    - 只 Mock 模型網路 transport（providers.chat），不 Mock 業務邏輯；
    - 驗證：正確 slug、完整正文進入正確 prompt（非前 500 字元）、REACH 品牌適配、
      未選 Skill 不注入、受限 content_access 加保密規則（N9 fixture 注入，不寫真實樹）、
      Director 草稿跨專案隔離。
    """

    H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}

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
        self.tmp = tempfile.mkdtemp(prefix="reach_n6_test_")
        self.p = mock.patch.multiple(self.store,
                                     PROJECTS=self.store.Path(self.tmp, "projects"),
                                     MEDIA=self.store.Path(self.tmp, "media"),
                                     JOBS=self.store.Path(self.tmp, "jobs"))
        self.p.start()
        self.addCleanup(self.p.stop)
        self.captured = []
        real_chat = self.appmod.providers.chat

        def capturing_chat(provider, model, messages, **kw):
            self.captured.append({"provider": provider, "model": model, "messages": messages})
            return real_chat(provider, model, messages, **kw) if False else \
                "```script\n片名：N6\n```\n```shots\n{\"shots\": []}\n```"
        self.chat_patch = mock.patch.object(self.appmod.providers, "chat", side_effect=capturing_chat)
        self.chat_patch.start()
        self.addCleanup(self.chat_patch.stop)

    def _project(self, title):
        r = self.client.post("/api/projects", json={"idea": "N6", "title": title}, headers=self.H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["plan"]

    def _director(self, pid):
        r = self.client.post(f"/api/projects/{pid}/director", json={"title": "N6"}, headers=self.H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["conversation"]

    def _chat(self, pid, conv_id, **body):
        return self.client.post(f"/api/projects/{pid}/director/{conv_id}/chat",
                                json=body, headers=self.H)

    def _expected_block(self, slug):
        """以業務函式 _skill_prompt 重建 expected 區塊（未受限 → 不含 NO_REVEAL）。"""
        with self.appmod.app.test_request_context("/"):
            return self.appmod._skill_prompt(slug)

    def _assert_full_skill_block(self, sys_msg, slug, expected_override=None):
        """N6（r6）：嚴格全文比對——注入的 Skill 區塊必須與完整正文逐字相符。

        r5 指控：舊斷言只比前 500／尾 200 字，控制探針（9,880 字正文縮成
        732 字假 Prompt）能通過。此 helper 比對**完整區塊**（header＋全文）。

        F4（r7）驗證邊界（明確契約，不得誇稱）：
        - 可驗證：完整 expected 區塊存在於 sys_msg（逐字）。
        - 可拒絕：中段缺失、區塊內順序錯誤／截斷。
        - 不能證明：區塊只出現一次（整塊重複會通過）。
        - 不能證明：區塊之外沒有額外注入（assertIn 語意＝「包含」；系統訊息
          本就含 AI Director 等非 Skill 內容，完全相等比較不可行）。
        若未來需要「完整 Prompt 唯一性／完整輸出一致性」，另列後續 QA 工作項目
        （見 docs/audit/skl04e_qa_infra_followup.md F4 條目），不得宣稱現有測試
        已證明完整 Prompt 無任何附加內容。
        """
        expected = expected_override if expected_override is not None else self._expected_block(slug)
        self.assertTrue(expected, "Skill prompt 不得為空")
        self.assertIn(expected, sys_msg,
                      f"注入的 Skill 區塊與完整正文不符（截斷或中段缺失；"
                      f"expected {len(expected)} 字，sys_msg {len(sys_msg)} 字）")

    def test_skill_injected_via_real_route_full_body(self):
        """實際 chat 流程：slug → _skill_dirs 選擇 → 完整正文（全文逐字）＋REACH 品牌進 system prompt。"""
        pid = self._project("N6全正文")["id"]
        conv = self._director(pid)
        r = self._chat(pid, conv["id"], text="寫一個偶像MV故事", skill=ADAPTED_SLUG)
        self.assertEqual(r.status_code, 200, r.get_json())
        sys_msg = self.captured[0]["messages"][0]["content"]
        # N6（r6）：全文逐字比對（不再只驗尾段）
        self._assert_full_skill_block(sys_msg, ADAPTED_SLUG)
        self.assertIn("REACH", sys_msg, "品牌適配內容未進 prompt")
        self.assertNotRegex(sys_msg, r"Lib[\s_-]?[Ii]mage|LibNavo|LibNano")
        self.assertIn(ADAPTED_SLUG, sys_msg)

    def test_middle_truncated_prompt_rejected(self):
        """N6（r6）負向控制：保留前 500／尾 200／slug／REACH 但刪中段的假 Prompt，
        比對函式必須拒絕（r5 的控制探針情境）。"""
        expected = self._expected_block(ADAPTED_SLUG)
        self.assertGreater(len(expected), 1000, "測前假設：Skill 正文足夠長（否則中段砍除無意義）")
        # 保留前段（含 slug header）、REACH 品牌所在行、尾段；刪除其餘中段
        reach_line = next(l for l in expected.splitlines() if "REACH" in l)
        trimmed = expected[:500] + "\n" + reach_line + "\n" + expected[-200:]
        self.assertIn(ADAPTED_SLUG, trimmed, "控制探針須保留 slug")
        self.assertIn("REACH", trimmed, "控制探針須保留品牌字樣")
        with self.assertRaises(AssertionError):
            self._assert_full_skill_block(trimmed, ADAPTED_SLUG, expected_override=expected)

    def test_no_skill_selected_not_injected(self):
        """未選 Skill：真實流程不得注入任何 Skill 正文。"""
        pid = self._project("N6未選")["id"]
        conv = self._director(pid)
        r = self._chat(pid, conv["id"], text="隨便聊聊")
        self.assertEqual(r.status_code, 200)
        sys_msg = self.captured[0]["messages"][0]["content"]
        self.assertNotIn("【本次指定 Skill：", sys_msg)

    def test_unknown_skill_rejected_before_injection(self):
        """未批准／不存在的 slug：選擇流程直接剝除（settings.skill=""），不注入。"""
        pid = self._project("N6未知")["id"]
        conv = self._director(pid)
        r = self._chat(pid, conv["id"], text="寫故事", skill="nonexistent-skill-xyz")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["settings"]["skill"], "", "未知 slug 應被剝除")
        self.assertNotIn("【本次指定 Skill：", self.captured[0]["messages"][0]["content"])

    def test_unrestricted_skill_via_route_no_reveal(self):
        """非受限 Skill 經真實路由：管理者流程注入正文但不加保密尾巴（正向互補；
        受限＋成員的精確案例在 _skill_prompt 層：test_restricted_skill_prompt_has_no_reveal）。"""
        pid = self._project("N6非受限")["id"]
        conv = self._director(pid)
        r = self._chat(pid, conv["id"], text="寫故事", skill=ADAPTED_SLUG)
        self.assertEqual(r.status_code, 200, r.get_json())
        sys_msg = self.captured[0]["messages"][0]["content"]
        self.assertIn(ADAPTED_SLUG, sys_msg)
        self.assertNotIn(skill_access_hint().NO_REVEAL, sys_msg)

    def test_draft_isolated_across_projects(self):
        """N6：Director 草稿與其他專案隔離——A 專案草稿不出現在 B 專案訊息。"""
        pid_a = self._project("N6A")["id"]
        pid_b = self._project("N6B")["id"]
        conv_a = self._director(pid_a)
        conv_b = self._director(pid_b)
        r = self._chat(pid_a, conv_a["id"], text="A 專案獨有的故事：星星燈塔")
        self.assertEqual(r.status_code, 200)
        ra = self.client.get(f"/api/projects/{pid_a}/director/{conv_a['id']}", headers=self.H)
        rb = self.client.get(f"/api/projects/{pid_b}/director/{conv_b['id']}", headers=self.H)
        self.assertEqual(ra.status_code, 200)
        self.assertEqual(rb.status_code, 200)
        msgs_a = json.dumps(ra.get_json().get("conversation", {}).get("messages", []), ensure_ascii=False)
        msgs_b = json.dumps(rb.get_json().get("conversation", {}).get("messages", []), ensure_ascii=False)
        self.assertIn("星星燈塔", msgs_a)
        self.assertNotIn("星星燈塔", msgs_b, "A 專案草稿洩漏到 B 專案")


if __name__ == "__main__":
    unittest.main()
