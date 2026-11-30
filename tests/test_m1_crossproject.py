"""M1：跨專案素材授權（existing_asset_version_id 需 read 授權，否則 404）。DB-gated。"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
PW = "correct-horse-battery"


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class CrossProjectAssetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = Path(tempfile.mkdtemp(prefix="reach-xpasset-"))
        for d in ("projects", "jobs", "media", "director", "idempotency"):
            (cls._data / d).mkdir(parents=True, exist_ok=True)
        cls.env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data)})
        cls.env.start()
        from reach_video.iam import db
        cls.db = db
        db.migrate()
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        from reach_video import store
        cls._store_patch = mock.patch.multiple(
            store, PROJECTS=cls._data / "projects", JOBS=cls._data / "jobs",
            MEDIA=cls._data / "media", DIRECTOR=cls._data / "director")
        cls._store_patch.start()
        from reach_video.services import idempotency
        cls._idem_patch = mock.patch.object(idempotency, "IDEM_ROOT", cls._data / "idempotency")
        cls._idem_patch.start()
        from reach_video.services import authz, director, package
        cls.authz, cls.director, cls.package = authz, director, package

    @classmethod
    def tearDownClass(cls):
        cls._idem_patch.stop()
        cls._store_patch.stop()
        cls.env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
        for p in (self._data / "projects").glob("*.json"):
            p.unlink()
        for p in (self._data / "director").glob("*.json"):
            p.unlink()
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "b@example.com", "member")
        self.b = self.service.redeem(inv["token"], PW)
        with self.db.tx() as cur:
            cur.execute("SELECT id FROM workspaces WHERE created_by=%s AND type='personal'",
                        (self.a["id"],))
            self.ws_a = cur.fetchone()["id"]

    def _seed_project(self, av_id):
        from reach_video import store
        store.save_project({"id": "aaaaaaaaaa", "rev": 0, "workspace_id": self.ws_a,
                            "shots": [{"shot_id": "S1",
                                       "image_versions": [{"asset_version_id": av_id}]}]},
                           create=True)

    def _pkg(self, av_id):
        return {"manifest": {"schema_version": "1.0.0", "title": "X",
                             "created_at": "2026-12-01T00:00:00Z"},
                "assets": [{"asset_ref": "a1", "existing_asset_version_id": av_id}]}

    def test_cross_project_asset_rejected_for_non_member(self):
        self._seed_project("av_cross")
        from reach_video import workspace
        p = self.authz.Principal(user_id=self.b["id"])  # B 非 ws_a 成員
        with self.assertRaises(workspace.AuthzError) as cm:
            self.package.import_package(p, self._pkg("av_cross"), idempotency_key="k1")
        self.assertEqual(cm.exception.status, 404)

    def test_same_workspace_asset_accepted(self):
        self._seed_project("av_own")
        p = self.authz.Principal(user_id=self.a["id"])  # A 是 ws_a owner
        r = self.package.import_package(p, self._pkg("av_own"), idempotency_key="k1")
        self.assertEqual(r["status"], "imported")


if __name__ == "__main__":
    unittest.main()
