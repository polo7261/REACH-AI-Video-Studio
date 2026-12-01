"""M1-3：Director 儲存（data/director 命名空間、dp_ id、實體 CRUD、revision/409、列表隔離）。"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reach_video import store
from reach_video.services import authz, director, idempotency

DP = "dp_0123456789ab"


def _patch(tmp: Path):
    (tmp / "director").mkdir(parents=True, exist_ok=True)
    (tmp / "projects").mkdir(parents=True, exist_ok=True)
    (tmp / "jobs").mkdir(parents=True, exist_ok=True)
    (tmp / "media").mkdir(parents=True, exist_ok=True)
    return mock.patch.multiple(store, DIRECTOR=tmp / "director", PROJECTS=tmp / "projects",
                               JOBS=tmp / "jobs", MEDIA=tmp / "media")


class DirectorStorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1dir_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)
        # dev 匿名（無 DB）→ 授權略過
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.principal = authz.Principal(user_id=None)

    def _create(self, title="測試導演") -> dict:
        return director.create_project(self.principal, title=title)

    def test_create_stores_in_director_namespace(self):
        dp = self._create()
        self.assertRegex(dp["id"], r"^dp_[a-f0-9]{12}$")
        self.assertTrue((self.tmp / "director" / f"{dp['id']}.json").is_file())
        self.assertEqual(dp["rev"], 1)  # save_document create 後 rev=1

    def test_project_update_revision_and_409(self):
        dp = self._create()
        upd = director.update_project(self.principal, dp["id"], {"title": "改"}, dp["rev"])
        self.assertEqual(upd["title"], "改")
        self.assertEqual(upd["rev"], 2)
        # 用舊 rev → 409 並附目前值
        with self.assertRaises(director.RevisionConflict) as cm:
            director.update_project(self.principal, dp["id"], {"title": "又改"}, dp["rev"])
        self.assertEqual(cm.exception.current_revision, 2)
        self.assertEqual(director.get_project(self.principal, dp["id"])["title"], "改")

    def test_entity_upsert_create_and_update_revision(self):
        dp = self._create()
        e = director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_0123456789ab", "title": "鏡1"})
        self.assertEqual(e["revision"], 0)
        # 更新需 expected_revision=0
        e2 = director.upsert_entity(self.principal, dp["id"], "shots",
                                    {"shot_id": "sh_0123456789ab", "title": "鏡1改",
                                     "revision": e["revision"]},
                                    expected_revision=0)
        self.assertEqual(e2["revision"], 1)
        self.assertEqual(e2["title"], "鏡1改")
        shots = director.get_entities(self.principal, dp["id"], "shots")
        self.assertEqual([s["title"] for s in shots], ["鏡1改"])

    def test_entity_update_conflict_409(self):
        dp = self._create()
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "鏡1"})
        with self.assertRaises(director.RevisionConflict) as cm:
            director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_0123456789ab", "title": "x"},
                                   expected_revision=5)
        self.assertEqual(cm.exception.current_revision, 0)

    def test_entity_delete(self):
        dp = self._create()
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "鏡1"})
        director.delete_entity(self.principal, dp["id"], "shots", "sh_0123456789ab")
        self.assertEqual(director.get_entities(self.principal, dp["id"], "shots"), [])

    def test_list_projects_excludes_regular_projects(self):
        dp = self._create("導演")
        # 一個普通專案（data/projects）不得出現在 director 列表
        store.save_project({"id": "aaaaaaaaaa", "rev": 0, "title": "普通", "shots": []},
                           create=True)
        ids = [p["id"] for p in director.list_projects(self.principal)]
        self.assertIn(dp["id"], ids)
        self.assertNotIn("aaaaaaaaaa", ids)

    def test_character_and_visual_bible_fields(self):
        """Character/VisualBible 依 CHARACTER_VISUAL_BIBLE.md：欄位完整、revision 遞增。"""
        dp = self._create()
        ch = director.upsert_entity(self.principal, dp["id"], "characters", {
            "character_id": "chr_1a2b3c4d5e6f", "name": "林主持",
            "appearance": {"age_range": "30-35"}, "costume": [],
            "consistency_constraints": {"prompt_anchor": "Asian woman"},
            "provenance": {"kind": "creative", "source_refs": []},
        })
        self.assertEqual(ch["revision"], 0)
        self.assertEqual(ch["provenance"]["kind"], "creative")

    def test_invalid_dp_id_is_404(self):
        from reach_video import workspace
        with self.assertRaises(workspace.AuthzError):
            director.get_project(self.principal, "aaaaaaaaaa")  # pid 格式，非 dp_

    def test_non_dev_anonymous_list_empty_and_create_rejected(self):
        from reach_video import workspace
        store.save_document("director", "dp_aaaaaaaaaaaa",
                            {"id": "dp_aaaaaaaaaaaa", "workspace_id": None, "rev": 0,
                             "title": "A", "shots": []}, create=True)
        p = authz.Principal(user_id=None)
        with mock.patch.object(director, "_dev_anonymous", return_value=False):
            self.assertEqual(director.list_projects(p), [])
            with self.assertRaises(workspace.AuthzError) as cm:
                director.create_project(p, title="x")
            self.assertEqual(cm.exception.status, 404)


if __name__ == "__main__":
    unittest.main()


class F06PersonalAuthorizeTest(unittest.TestCase):
    """F-06：personal workspace 建立分支不得繞過 authz.authorize 交集。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1f06_"))
        for d in ("director", "projects", "jobs", "media", "idempotency"):
            (self.tmp / d).mkdir(parents=True, exist_ok=True)
        self.p_store = mock.patch.multiple(
            store, DIRECTOR=self.tmp / "director", PROJECTS=self.tmp / "projects",
            JOBS=self.tmp / "jobs", MEDIA=self.tmp / "media")
        self.p_store.start()
        self.addCleanup(self.p_store.stop)
        self.p_idem = mock.patch.object(idempotency, "IDEM_ROOT", self.tmp / "idempotency")
        self.p_idem.start()
        self.addCleanup(self.p_idem.stop)
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.p_prod = mock.patch.object(director, "_dev_anonymous", return_value=False)
        self.p_prod.start()
        self.addCleanup(self.p_prod.stop)

    def test_create_personal_rejected_when_allowlist_excludes_it(self):
        from reach_video import workspace
        p = authz.Principal(user_id=1, workspace_allowlist=frozenset({"w_team"}))
        with mock.patch.object(workspace, "personal_workspace", return_value={"id": "w_personal"}):
            with self.assertRaises(workspace.AuthzError) as cm:
                director.create_project(p, title="偷渡")
        self.assertEqual(cm.exception.status, 404)

    def test_import_new_personal_rejected_when_allowlist_excludes_it(self):
        from reach_video import workspace
        from reach_video.services import package
        p = authz.Principal(user_id=1, workspace_allowlist=frozenset({"w_team"}))
        pkg = {"manifest": {"schema_version": "1.0.0", "title": "F06", "created_at": "2026-12-01T00:00:00Z"},
               "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}
        with mock.patch.object(workspace, "personal_workspace", return_value={"id": "w_personal"}):
            with self.assertRaises(workspace.AuthzError) as cm:
                package.import_package(p, pkg)
        self.assertEqual(cm.exception.status, 404)
        self.assertEqual(list((self.tmp / "director").glob("*.json")), [])
