"""shot_id 回填 / 遷移 / 穩定性（B1 驗收 #8、#9）。資料落 tmp、不連 Provider。

對應 docs/audit/canvas_adopt_writeback.md §9：
  #8  舊專案缺 shot_id/video/audio/version arrays → load_project 惰性回填、欄位齊備
  #9  多次 load_project 得同一 shot_id（不漂移）
"""
import json
import os
import tempfile
import unittest
from unittest import mock


class ShotIdentityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        from reach_video import store
        cls.store = store

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_shotid_")
        self.patch = mock.patch.multiple(self.store,
                                         PROJECTS=self.store.Path(self.tmp, "projects"),
                                         MEDIA=self.store.Path(self.tmp, "media"),
                                         JOBS=self.store.Path(self.tmp, "jobs"))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def _write_plan(self, plan):
        path = self.store.PROJECTS / f"{plan['id']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")

    def _loaded_shot(self, plan):
        return plan["workbench"]["sessions"]["aaaaaaaa"]["shots"][0]

    def test_migration_backfills_shot_identity(self):
        """#8 舊專案缺 shot_id/video/audio/*_versions → load_project 惰性回填且欄位齊備。"""
        plan = {
            "id": "a" * 10, "title": "舊專案",
            "workbench": {"sessions": {
                "aaaaaaaa": {"shots": [
                    {"title": "鏡1", "seconds": 5, "prompt": "p", "image": "old.png"}
                ]}
            }},
        }
        self._write_plan(plan)
        loaded = self.store.load_project("a" * 10)
        shot = self._loaded_shot(loaded)
        self.assertTrue(str(shot.get("shot_id", "")).startswith("sh_"))
        self.assertIn("video", shot)
        self.assertIn("audio", shot)
        self.assertIsNone(shot["video"])
        self.assertIsNone(shot["audio"])
        # F13：既有 active 素材建立穩定 legacy 版本（不捏造 generation metadata）
        self.assertEqual(len(shot["image_versions"]), 1)
        legacy = shot["image_versions"][0]
        self.assertEqual(legacy["asset_version_id"], f"av_legacy_{shot['shot_id']}")
        self.assertEqual(legacy["generation_id"], "")
        self.assertEqual(legacy["file"], "old.png")
        self.assertEqual(shot["active_image_version_id"], legacy["asset_version_id"])
        self.assertEqual(shot["video_versions"], [])
        self.assertEqual(shot["audio_versions"], [])
        # 既有 image 字串保留（file 作為相容 alias）
        self.assertEqual(shot["image"], "old.png")
        self.assertIsInstance(loaded.get("rev"), int)

    def test_shot_id_stable_across_loads(self):
        """#9 多次 load_project 得同一 shot_id（不漂移）。"""
        plan = {"id": "b" * 10,
                "workbench": {"sessions": {"bbbbbbbb": {"shots": [{"title": "鏡1"}]}}}}
        self._write_plan(plan)
        first = self.store.load_project("b" * 10)["workbench"]["sessions"]["bbbbbbbb"]["shots"][0]["shot_id"]
        second = self.store.load_project("b" * 10)["workbench"]["sessions"]["bbbbbbbb"]["shots"][0]["shot_id"]
        self.assertEqual(first, second)

    def test_migration_preserves_existing_shot_id(self):
        """已有 shot_id 的專案再 load 不應重編 shot_id（已落盤不漂移）。"""
        plan = {"id": "c" * 10, "rev": 3,
                "workbench": {"sessions": {"cccccccc": {"shots": [
                    {"shot_id": "sh_fixed", "title": "鏡1", "video": None, "audio": None,
                     "image_versions": [], "video_versions": [], "audio_versions": []}
                ]}}}}
        self._write_plan(plan)
        loaded = self.store.load_project("c" * 10)
        shot = loaded["workbench"]["sessions"]["cccccccc"]["shots"][0]
        self.assertEqual(shot["shot_id"], "sh_fixed")

    def test_migration_idempotent_no_duplicate_legacy(self):
        """legacy 版本回填冪等：多次 load 不重複建版本、active 指標不漂移。"""
        plan = {"id": "d" * 10,
                "workbench": {"sessions": {"aaaaaaaa": {"shots": [
                    {"title": "鏡1", "prompt": "p", "image": "old.png"}
                ]}}}}
        self._write_plan(plan)
        first = self._loaded_shot(self.store.load_project("d" * 10))
        second = self._loaded_shot(self.store.load_project("d" * 10))
        self.assertEqual(len(first["image_versions"]), 1)
        self.assertEqual(len(second["image_versions"]), 1)
        self.assertEqual(first["active_image_version_id"], second["active_image_version_id"])
        self.assertEqual(first["image_versions"][0]["asset_version_id"],
                         second["image_versions"][0]["asset_version_id"])

    def test_migration_derives_active_from_file(self):
        """有版本但缺 active 指標 → 由 file 對應（取最後一筆）補 active，不改版本數。"""
        plan = {"id": "e" * 10,
                "workbench": {"sessions": {"aaaaaaaa": {"shots": [
                    {"shot_id": "sh_" + "e" * 12, "title": "鏡1", "prompt": "p",
                     "image": "b.png",
                     "image_versions": [
                         {"asset_version_id": "av_old", "file": "a.png"},
                         {"asset_version_id": "av_active", "file": "b.png"},
                     ],
                     "video_versions": [], "audio_versions": []}
                ]}}}}
        self._write_plan(plan)
        shot = self._loaded_shot(self.store.load_project("e" * 10))
        self.assertEqual(len(shot["image_versions"]), 2)
        self.assertEqual(shot["active_image_version_id"], "av_active")


if __name__ == "__main__":
    unittest.main()
