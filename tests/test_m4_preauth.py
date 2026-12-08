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


if __name__ == "__main__":
    unittest.main()
