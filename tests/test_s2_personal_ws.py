"""S2：personal workspace 交易式 get-or-create（設計 §2.1 r4 P1-1 修正）。

需要 Postgres（TEST_DATABASE_URL，預設指向隔離的 reach_iam_test @ 127.0.0.1:55440）。
驗收（設計 §11）：首次建立成功且帶 owner 成員列；兩連線併發 → 只 1 列、同一 workspace；
既有使用者重複呼叫冪等。
"""
import os
import threading
import unittest
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
PW = "correct-horse-battery"


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class PersonalWorkspaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_URL, "APP_ENV": "production"})
        cls.env.start()
        from reach_video.iam import db, service

        cls.db, cls.service = db, service
        db.migrate()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")

    def _make_user(self, email="ws@example.com"):
        with self.db.tx() as cur:
            return self.service._create_user(cur, email, PW, "member", "Ws User")

    def test_first_create_succeeds_with_owner_member(self):
        user = self._make_user()
        with self.db.tx() as cur:
            ws = self.service.ensure_personal_workspace(cur, user)
        self.assertEqual(ws["type"], "personal")
        self.assertIsNone(ws["archived_at"])
        with self.db.tx() as cur:
            cur.execute("SELECT * FROM workspaces WHERE id = %s", (ws["id"],))
            row = cur.fetchone()
            cur.execute(
                "SELECT * FROM workspace_members WHERE workspace_id = %s AND user_id = %s",
                (ws["id"], user["id"]),
            )
            member = cur.fetchone()
        self.assertEqual(row["created_by"], user["id"])
        self.assertEqual(member["role"], "owner")

    def _make_user_without_ws(self, email="ws-race@example.com"):
        """D46 P2-2（Codex r1）：建使用者但移除其 personal workspace——
        讓兩個 thread 真正競爭「首次建立」（_create_user 已含 workspace，會早退不測 INSERT 衝突）。"""
        with self.db.tx() as cur:
            user = self.service._create_user(cur, email, PW, "member", "Ws User")
            cur.execute("DELETE FROM workspace_members WHERE user_id = %s", (user["id"],))
            cur.execute("DELETE FROM workspaces WHERE created_by = %s AND type = 'personal'", (user["id"],))
        return user

    def test_concurrent_creates_make_single_row(self):
        """兩個連線同時「首次」get-or-create（Barrier 同起跑）→ 只 1 列、兩者取回同一 workspace_id。"""
        user = self._make_user_without_ws()
        results, errors = [], []
        barrier = threading.Barrier(2)  # D46 P2-2：兩邊同時起跑，實測 INSERT 衝突吸收

        def worker():
            try:
                barrier.wait()
                with self.db.tx() as cur:  # 每個執行緒自己的連線/交易
                    ws = self.service.ensure_personal_workspace(cur, user)
                results.append(ws["id"])
            except Exception as exc:  # pragma: no cover - 僅在失敗時觸發
                errors.append(repr(exc))

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2, "兩個併發呼叫都應成功返回")
        self.assertEqual(len(set(results)), 1, "兩者必須取得同一 workspace_id")
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM workspaces WHERE type = 'personal'")
            self.assertEqual(cur.fetchone()["n"], 1)

    def test_repeated_calls_idempotent(self):
        user = self._make_user()
        with self.db.tx() as cur:
            first = self.service.ensure_personal_workspace(cur, user)
        for _ in range(2):
            with self.db.tx() as cur:
                again = self.service.ensure_personal_workspace(cur, user)
            self.assertEqual(again["id"], first["id"])
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM workspaces WHERE type = 'personal'")
            self.assertEqual(cur.fetchone()["n"], 1)

    def test_login_creates_personal_workspace(self):
        """登入成功路徑會自動確保個人工作區存在（設計 §2.2 初建入口）。"""
        self._make_user("login-ws@example.com")
        with mock.patch.dict(os.environ, {"APP_ENV": "production"}):
            self.service.login("login-ws@example.com", PW)
        with self.db.tx() as cur:
            cur.execute(
                "SELECT w.id FROM workspaces w JOIN users u ON u.id = w.created_by "
                "WHERE u.email = %s AND w.type = 'personal'",
                ("login-ws@example.com",),
            )
            self.assertEqual(len(cur.fetchall()), 1)


if __name__ == "__main__":
    unittest.main()
