"""M1-1b：store 通用化（load_document/save_document）與 Director 命名空間隔離。

涵蓋：基本讀寫、rev+1／值未變不寫、create 語義、ProjectMissingError、id 格式驗證、
list_projects 不混入 Director 專案、多程序併發寫同一 dp 無遺失更新。
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]

WORKER = textwrap.dedent("""
    import sys
    from reach_video import store
    dp, n = sys.argv[1], int(sys.argv[2])
    for _ in range(n):
        with store.document_lock("director", dp):
            doc = store.load_document("director", dp)
            doc["counter"] = int(doc.get("counter") or 0) + 1
            store.save_document("director", dp, doc)
""")


def _patch_store(store, tmp: Path):
    tmp = Path(tmp)
    (tmp / "projects").mkdir(parents=True, exist_ok=True)
    (tmp / "jobs").mkdir(parents=True, exist_ok=True)
    (tmp / "media").mkdir(parents=True, exist_ok=True)
    (tmp / "director").mkdir(parents=True, exist_ok=True)
    return mock.patch.multiple(store, PROJECTS=tmp / "projects", JOBS=tmp / "jobs",
                               MEDIA=tmp / "media", DIRECTOR=tmp / "director")


class StoreDocumentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1store_"))
        self.dp = "dp_0123456789ab"

    def test_roundtrip_and_rev(self):
        from reach_video import store
        with _patch_store(store, self.tmp):
            store.save_document("director", self.dp, {"id": self.dp, "rev": 0, "title": "測試"},
                                create=True)
            doc = store.load_document("director", self.dp)
            self.assertEqual(doc["title"], "測試")
            self.assertEqual(doc["rev"], 1)

    def test_no_write_when_unchanged(self):
        from reach_video import store
        with _patch_store(store, self.tmp):
            store.save_document("director", self.dp, {"id": self.dp, "rev": 0}, create=True)
            same = store.load_document("director", self.dp)
            store.save_document("director", self.dp, same)
            self.assertEqual(store.load_document("director", self.dp)["rev"], 1)

    def test_missing_without_create_raises(self):
        from reach_video import store
        with _patch_store(store, self.tmp):
            with self.assertRaises(store.ProjectMissingError):
                store.save_document("director", self.dp, {"id": self.dp, "rev": 0})

    def test_invalid_id_and_namespace(self):
        from reach_video import store
        with _patch_store(store, self.tmp):
            with self.assertRaises(ValueError):
                store.save_document("director", "nope", {"id": "nope"}, create=True)
            with self.assertRaises(ValueError):
                store.load_document("director", "abcdef0123")  # pid 格式（10 hex）
            with self.assertRaises(ValueError):
                store.load_document("unknown", self.dp)

    def test_list_projects_ignores_director(self):
        from reach_video import store
        with _patch_store(store, self.tmp):
            store.save_document("director", self.dp, {"id": self.dp, "rev": 0, "title": "導演專案"},
                                create=True)
            store.save_project({"id": "aaaaaaaaaa", "rev": 0, "title": "普通", "shots": []},
                               create=True)
            ids = [p["id"] for p in store.list_projects()]
            self.assertNotIn(self.dp, ids)
            self.assertIn("aaaaaaaaaa", ids)


@unittest.skipIf(os.name != "posix", "fcntl 只在 POSIX")
class DirectorFileLockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_m1flock_")
        self.env = {**os.environ, "REACH_DATA_DIR": self.tmp, "PYTHONPATH": str(ROOT),
                    "PYTHONDONTWRITEBYTECODE": "1"}
        self.dp = "dp_fedcba987654"
        d = Path(self.tmp, "director")
        d.mkdir(parents=True)
        (d / f"{self.dp}.json").write_text(
            json.dumps({"id": self.dp, "counter": 0}), encoding="utf-8")

    def _counter(self):
        return json.loads(Path(self.tmp, "director", f"{self.dp}.json").read_text(encoding="utf-8"))["counter"]

    def test_multi_process_no_lost_update(self):
        procs, n = 4, 40
        ps = [subprocess.Popen([sys.executable, "-c", WORKER, self.dp, str(n)],
                               env=self.env, cwd=str(ROOT)) for _ in range(procs)]
        for p in ps:
            self.assertEqual(p.wait(timeout=120), 0)
        self.assertEqual(self._counter(), procs * n)


if __name__ == "__main__":
    unittest.main()
