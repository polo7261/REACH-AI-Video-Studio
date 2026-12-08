"""M4 預授權 P1a（M4_PREAUTH_SPEC.md §2–§3、§6）。

資料模型（013/014/015）＋出口閘門（shadow 預設／enforce 拒絕／bypass 記錄）
＋啟動檢查。全部離線：Provider 走 REACH_MOCK_CHAT；HTTP 層以 m4_preauth_mock.HttpCounter
計數——「未授權生成 0 Provider 呼叫」。
環境：TEST_DATABASE_URL 指向隔離 PG；不啟 server、不碰 35350。
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m4_preauth_mock import HttpCounter  # noqa: E402

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
PW = "correct-horse-battery"

CANNED = "mock 回覆"


def _env(**extra):
    base = {
        "REACH_DATA_DIR": tempfile.mkdtemp(prefix="reach_m4p_"),
        "REACH_MOCK_CHAT": CANNED,
        "APP_ENV": "test",
        "GEN_PREAUTH_MODE": "shadow",
        "PREAUTH_BYPASS": "",
    }
    base.update(extra)
    return base


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class PreauthP1aTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = Path(tempfile.mkdtemp(prefix="reach_m4p_data_"))
        cls._env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_URL, "APP_ENV": "production",
                                                "REACH_DATA_DIR": str(cls._data)})
        cls._env.start()
        from reach_video.iam import db, service

        cls.db = db
        cls.service = service
        db.migrate()

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens, refresh_tokens, "
                        "oauth_clients, oauth_codes, oauth_pending, oauth_grants, user_identities, "
                        "workspaces, generation_allowances, generation_requests, approval_grants, plan_budgets "
                        "RESTART IDENTITY CASCADE")
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        self._envp = mock.patch.dict(os.environ, _env())
        self._envp.start()
        self.addCleanup(self._envp.stop)
        from reach_video.services import preauth

        preauth.current_grant.set(None)
        with self.db.tx() as cur:
            cur.execute("SELECT id FROM workspaces WHERE created_by=%s AND type='personal' LIMIT 1", (self.a["id"],))
            self.ws_id = cur.fetchone()["id"]
            cur.execute("INSERT INTO access_tokens (token_hash, kind, user_id, audience, scopes) "
                        "VALUES ('tokhash1', 'pat', %s, 'reach:mcp', '{generate:text}') RETURNING id",
                        (self.a["id"],))
            self.token_id = cur.fetchone()["id"]

    def _allowance(self, kind="text", limit_jobs=5, gpu=0):
        with self.db.tx() as cur:
            cur.execute("INSERT INTO generation_allowances (token_id, workspace_id, kind, limit_jobs, "
                        "limit_gpu_seconds, created_by) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                        (self.token_id, self.ws_id, kind, limit_jobs, gpu, self.a["id"]))
            return cur.fetchone()["id"]

    # ---- §2.3 遷移 ----
    def test_01_migration_shape(self):
        with self.db.tx() as cur:
            for t in ("generation_allowances", "plan_budgets", "generation_requests", "approval_grants"):
                cur.execute("SELECT to_regclass(%s) AS ok", (t,))
                self.assertTrue(cur.fetchone()["ok"], t)
            cur.execute("SELECT indexdef FROM pg_indexes WHERE indexname='plan_budgets_active_uq'")
            self.assertIn("WHERE", cur.fetchone()["indexdef"].upper())

    # ---- §3.2 出口閘門：shadow 預設（只記錄不擋） ----
    def test_10_shadow_records_and_passes(self):
        from reach_video import providers

        with HttpCounter() as counter:
            out = providers.chat("minimax", "abab6.5s-chat", [{"role": "user", "content": "hi"}])
        self.assertEqual(out, CANNED)
        with self.db.tx() as cur:
            cur.execute("SELECT status, error_code, authorized_by, kind, provider, model, principal "
                        "FROM generation_requests ORDER BY id DESC LIMIT 1")
            row = cur.fetchone()
        self.assertEqual(row["status"], "succeeded")
        self.assertEqual(row["error_code"], "preauth_shadow")
        self.assertIsNone(row["authorized_by"])
        self.assertEqual(row["kind"], "text")
        counter.assert_zero(self)  # mock 路徑不打 HTTP

    # ---- §3.2 enforce：無票即拒且 0 Provider 呼叫（規格 §6.3） ----
    def test_20_enforce_no_grant_blocks(self):
        from reach_video import providers
        from reach_video.services import preauth

        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with HttpCounter() as counter:
                with self.assertRaises(providers.ProviderError) as ctx:
                    providers.chat("minimax", "abab6.5s-chat", [{"role": "user", "content": "hi"}])
            self.assertEqual(ctx.exception.code, "preauth_required")
            counter.assert_zero(self)
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM generation_requests")
            self.assertEqual(cur.fetchone()["n"], 0)
        preauth.current_grant.set(None)

    def test_21_enforce_kind_mismatch_blocks(self):
        """text 票不得出 video 門（§3.2：grant 不匹配 → 拒）。"""
        from reach_video import providers
        from reach_video.services import preauth

        self._allowance(kind="text", limit_jobs=3)   # 讓 text 授權成立
        self._allowance(kind="video", limit_jobs=3)  # video 額度存在，但票種不符仍拒
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            grant = preauth.authorize_generation(
                "text", "minimax", "abab6.5s-chat", token_id=self.token_id,
                workspace_id=self.ws_id, user_id=self.a["id"], principal=f"user:{self.a['id']}")
            self.assertIsNotNone(grant)
            with HttpCounter() as counter:
                with self.assertRaises(providers.ProviderError) as ctx:
                    providers.video_create("minimax", "video-01", "p")
            self.assertEqual(ctx.exception.code, "preauth_required")
            counter.assert_zero(self)
        preauth.current_grant.set(None)

    def test_22_enforce_with_allowance_passes_and_debits(self):
        from reach_video import providers
        from reach_video.services import preauth

        aid = self._allowance(kind="text", limit_jobs=3)
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with HttpCounter() as counter:
                grant = preauth.authorize_generation(
                    "text", "minimax", "abab6.5s-chat", token_id=self.token_id,
                    workspace_id=self.ws_id, user_id=self.a["id"], principal=f"user:{self.a['id']}")
                self.assertIsNotNone(grant)
                self.assertEqual(grant.authorized_by, f"token_allowance:{aid}")
                out = providers.chat("minimax", "abab6.5s-chat", [{"role": "user", "content": "hi"}])
            self.assertEqual(out, CANNED)
            counter.assert_zero(self)
        with self.db.tx() as cur:
            cur.execute("SELECT status, job_id IS NULL AS no_job FROM generation_requests ORDER BY id DESC LIMIT 1")
            self.assertEqual(cur.fetchone()["status"], "succeeded")
            cur.execute("SELECT used_jobs, used_gpu_seconds FROM generation_allowances WHERE id=%s", (aid,))
            row = cur.fetchone()
        self.assertEqual((row["used_jobs"], row["used_gpu_seconds"]), (1, 0))
        preauth.current_grant.set(None)

    def test_23_enforce_insufficient_quota(self):
        """limit_jobs=0 → authorize 即 QuotaExceeded（429 語義；規格 §3.2）。"""
        from reach_video.services import preauth

        self._allowance(kind="text", limit_jobs=0)
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with self.assertRaises(preauth.QuotaExceeded):
                preauth.authorize_generation(
                    "text", "minimax", "m", token_id=self.token_id, workspace_id=self.ws_id,
                    user_id=self.a["id"])

    def test_24_enforce_no_allowance_fails_closed(self):
        """enforce＋DB 可用但未頒 allowance → 拒（fail-closed；approval 流程 P1b）。"""
        from reach_video.services import preauth

        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with self.assertRaises(preauth.QuotaExceeded):
                preauth.authorize_generation(
                    "text", "minimax", "m", token_id=self.token_id, workspace_id=self.ws_id,
                    user_id=self.a["id"])

    # ---- §2.5 bypass：僅非 prod，每次記錄 ----
    def test_30_bypass_records_and_warns(self):
        from reach_video import providers

        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce", "PREAUTH_BYPASS": "1",
                                          "REACH_ENV": "test"}):
            with HttpCounter() as counter:
                out = providers.chat("minimax", "abab6.5s-chat", [{"role": "user", "content": "hi"}])
            self.assertEqual(out, CANNED)
            counter.assert_zero(self)
        with self.db.tx() as cur:
            cur.execute("SELECT authorized_by, error_code, status FROM generation_requests ORDER BY id DESC LIMIT 1")
            row = cur.fetchone()
        self.assertEqual(row["authorized_by"], "bypass")
        self.assertEqual(row["error_code"], "preauth_bypass")

    def test_31_bypass_off_mode_skips(self):
        """mode=off（非 prod）：完全略過、不記錄。"""
        from reach_video import providers

        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "off", "REACH_ENV": "test"}):
            out = providers.chat("minimax", "abab6.5s-chat", [{"role": "user", "content": "hi"}])
        self.assertEqual(out, CANNED)
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM generation_requests")
            self.assertEqual(cur.fetchone()["n"], 0)

    # ---- §2.5 prod 啟動檢查 ----
    def test_40_prod_startup_rejects_off_and_bypass(self):
        from reach_video.services import preauth

        with mock.patch.dict(os.environ, {"REACH_ENV": "prod", "GEN_PREAUTH_MODE": "off", "PREAUTH_BYPASS": ""}):
            with self.assertRaises(RuntimeError):
                preauth.verify_startup()
        with mock.patch.dict(os.environ, {"REACH_ENV": "prod", "GEN_PREAUTH_MODE": "shadow",
                                          "PREAUTH_BYPASS": "1"}):
            with self.assertRaises(RuntimeError):
                preauth.verify_startup()
        with mock.patch.dict(os.environ, {"REACH_ENV": "prod", "GEN_PREAUTH_MODE": "shadow",
                                          "PREAUTH_BYPASS": ""}):
            preauth.verify_startup()  # 不 raise

    def test_40b_prod_shadow_startup_ok_emergency_off_procedure(self):
        """社長裁示（2026-12-09）：prod 本來就允許 shadow；緊急停止阻擋＝
        GEN_PREAUTH_MODE 改回 shadow 重啟（立即停止 enforce，仍保留 shadow 記錄）。
        啟動檢查必須放行：prod＋shadow（明設與未設＝預設態皆可）。"""
        from reach_video.services import flags
        from reach_video.services import preauth

        with mock.patch.dict(os.environ, {"REACH_ENV": "prod", "GEN_PREAUTH_MODE": "shadow",
                                          "PREAUTH_BYPASS": ""}):
            preauth.verify_startup()  # 緊急程序：enforce → shadow，prod 啟動 OK
            self.assertEqual(flags.gen_preauth_mode(), "shadow")
        with mock.patch.dict(os.environ, {"REACH_ENV": "prod", "GEN_PREAUTH_MODE": "",
                                          "PREAUTH_BYPASS": ""}):
            preauth.verify_startup()  # 未設＝預設 shadow，prod 啟動 OK
            self.assertEqual(flags.gen_preauth_mode(), "shadow")

    def test_41_reach_env_production_alias(self):
        from reach_video.services import flags

        with mock.patch.dict(os.environ, {"REACH_ENV": "", "APP_ENV": "production"}):
            self.assertEqual(flags.reach_env(), "prod")
        with mock.patch.dict(os.environ, {"REACH_ENV": "", "APP_ENV": ""}):
            self.assertEqual(flags.reach_env(), "prod")  # fail-closed

    # ---- §3.3 啟動反射檢查 ----
    def test_50_verify_provider_gates(self):
        from reach_video import providers

        providers.verify_provider_gates()  # 不 raise

    # ---- §1.4/Q6 voices.clone 計 audio 額度 ----
    def test_60_voice_clone_gated(self):
        from reach_video import voices

        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with HttpCounter() as counter:
                with self.assertRaises(voices.VoiceError) as ctx:
                    voices.clone(b"x" * 16, "v.mp3", "abcd1234ef")
            self.assertEqual(ctx.exception.code, "preauth_required")
            counter.assert_zero(self)

    # ---- Q5 更正（2026-12-09）：reach_mcp.py legacy 生成工具——閘門涵蓋＋deprecated 標記 ----
    def test_70_legacy_mcp_tools_gated_and_deprecated(self):
        # 根目錄 reach_mcp.py（legacy stdio server）與 reach_mcp/ 套件同名——以檔案路徑載入
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "reach_mcp_legacy", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reach_mcp.py"))
        reach_mcp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reach_mcp)
        descs = {t["name"]: t.get("description", "") for t in reach_mcp.TOOLS}
        self.assertEqual(len(reach_mcp.TOOLS), 6, "legacy stdio 維持 6 支工具（移除另案）")
        for name in reach_mcp.DEPRECATED_TOOLS:
            self.assertIn("deprecated", descs[name], name)
        from reach_video import providers
        from reach_video.config import PROVIDERS

        def _pick(kind):
            pid = next(p for p, c in PROVIDERS.items() if any(m.get("kind") == kind for m in c.get("models") or []))
            mid = next(m["id"] for m in PROVIDERS[pid]["models"] if m.get("kind") == kind)
            return pid, mid

        img_pid, img_mid = _pick("image")
        vid_pid, vid_mid = _pick("video")
        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "enforce"}):
            with HttpCounter() as counter:
                for name, args in (("generate_image", {"prompt": "fx", "provider": img_pid, "model": img_mid}),
                                   ("generate_video", {"prompt": "fx", "provider": vid_pid, "model": vid_mid})):
                    r = reach_mcp._handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                           "params": {"name": name, "arguments": args}})
                    body = r["result"]["content"][0]["text"]
                    self.assertIn("preauth_required", body, f"{name}: {body[:120]}")
            counter.assert_zero(self)  # stdio 無身分 → enforce 一定被擋且 0 Provider 呼叫

    def test_71_shadow_free_exits_not_recorded(self):
        """free 出口（poll）在 shadow 不記錄——輪詢不洗版（上線資料量控制）。"""
        from reach_video import providers

        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "shadow"}):
            with mock.patch.object(providers, "_get_url", side_effect=providers.ProviderError("minimax", "fx-stop")):
                with self.assertRaises(providers.ProviderError):
                    providers.video_poll("minimax", "task-fx", model=None)
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM generation_requests")
            self.assertEqual(cur.fetchone()["n"], 0)  # poll 經過閘門但不留列

    def test_72_shadow_no_allowance_visible_to_would_deny_query(self):
        """2026-12-09 裁示：沒有額度時的 shadow 紀錄必須能被 runbook 的 would-deny
        查詢（status='rejected' AND error_code='quota_exceeded'）查到。
        路徑：authorize_generation（shadow）＋token/workspace 查無 allowance → would-deny 列。
        （出口 gate 的 preauth_shadow 列＝「路由未接線」計數，不代表 would-deny——runbook 已註明）"""
        from reach_video.services import preauth

        with mock.patch.dict(os.environ, {"GEN_PREAUTH_MODE": "shadow"}):
            with self.db.tx() as cur:
                cur.execute(
                    "INSERT INTO access_tokens (user_id, name, token_hash) "
                    "VALUES (%s, %s, %s) RETURNING id",
                    (self.a["id"], "wd", "sha:woulddeny"))
                token_id = cur.fetchone()["id"]
            grant = preauth.authorize_generation(
                "image", "volcano", "doubao-seedream-5-5-261028",
                principal="u_test", token_id=token_id, workspace_id="w_woulddeny",
                endpoint="test", node_kind="test")
            self.assertIsNone(grant.authorized_by, "無 allowance → would-deny")
        # 與 runbook §4 相同的查詢條件
        with self.db.tx() as cur:
            cur.execute("""SELECT count(*) AS n FROM generation_requests
                           WHERE status = 'rejected' AND error_code = 'quota_exceeded'""")
            self.assertEqual(cur.fetchone()["n"], 1, "would-deny 查詢必須命中該列")


if __name__ == "__main__":
    unittest.main()
