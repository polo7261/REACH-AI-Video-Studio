"""M1-4：PostgreSQL migration 005_director.sql（只新增表，不改既有表）。"""
import os
import unittest
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class DirectorMigrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_URL})
        cls.env.start()
        from reach_video.iam import db
        cls.db = db
        applied = db.migrate()
        cls.applied = applied

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def _exists(self, name):
        with self.db.tx() as cur:
            cur.execute(
                "SELECT EXISTS(SELECT 1 FROM information_schema.tables WHERE table_name=%s)",
                (name,))
            return cur.fetchone()["exists"]

    def test_tables_exist(self):
        for t in ("idempotency_keys", "import_records", "agent_runs",
                  "tool_calls", "export_records"):
            self.assertTrue(self._exists(t), f"缺表 {t}")

    def test_idempotency_unique_on_principal_operation_key(self):
        with self.db.tx() as cur:
            cur.execute("""
                SELECT pg_get_constraintdef(oid) AS def FROM pg_constraint
                WHERE conname = 'uq_idempotency'
            """)
            row = cur.fetchone()
        self.assertIsNotNone(row, "缺 uq_idempotency 唯一約束")
        self.assertIn("principal", row["def"])
        self.assertIn("operation", row["def"])
        self.assertIn("idempotency_key", row["def"])

    def test_migration_is_idempotent(self):
        # 已套用的 migration 不會重跑（db.migrate() 回傳清單不含 005）
        from reach_video.iam import db
        again = db.migrate()
        self.assertNotIn("005_director.sql", again)


if __name__ == "__main__":
    unittest.main()
