"""畫布專案選單：來源判定與 API（REACH_DATA_DIR 暫存、Flask test_client subprocess）。

只驗證唯讀推斷與建立來源；不寫回舊專案檔，不連真實 Provider。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}


def run_app(script: str, data_dir: Path) -> dict:
    """以獨立 REACH_DATA_DIR 啟動 app 的 test_client，回傳腳本最後一行 JSON。"""
    env = {k: v for k, v in os.environ.items() if k not in ("REACH_DATA_DIR", "DATABASE_URL", "APP_ENV")}
    env.update({"REACH_DATA_DIR": str(data_dir), "DATABASE_URL": "", "APP_ENV": "development"})
    proc = subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr[-2000:] or proc.stdout[-2000:])
    return json.loads(proc.stdout.strip().splitlines()[-1])


class CreationSourceInferenceTest(unittest.TestCase):
    def test_explicit_source_wins(self):
        from reach_video.store import project_creation_source
        for src in ("studio", "workbench", "director", "canvas"):
            self.assertEqual(project_creation_source({"creation_source": src}), src)

    def test_legacy_signals_are_read_only(self):
        from reach_video.store import project_creation_source
        self.assertEqual(project_creation_source({"shots": [{"id": "S01"}]}), "studio")
        self.assertEqual(project_creation_source({"workbench": {"sessions": {"a": {"skill": "x"}}}}), "workbench")
        # 新版需求：自由創作的 session 可能 skill=""，存在 workbench session 即視為 workbench。
        self.assertEqual(project_creation_source({"workbench": {"sessions": {"a": {"skill": ""}}},
                                                  "shots": [{"id": "S01"}]}), "workbench")
        # script.source 是文件 §0.4 的相容訊號；§2 未重列（已回報文件缺口）。
        self.assertEqual(project_creation_source({"script": {"source": "workbench"}, "shots": [{"id": "S01"}]}), "workbench")
        self.assertEqual(project_creation_source({"director": {"conversations": {"c": {}}}}), "director")
        self.assertEqual(project_creation_source({}), "unknown")

    def test_canvas_has_content_d2(self):
        from reach_video.store import canvas_has_content
        self.assertFalse(canvas_has_content({}))
        self.assertFalse(canvas_has_content({"canvas": {"nodes": [{"id": "N1", "kind": "text", "prompt": ""}]}}))
        self.assertTrue(canvas_has_content({"canvas": {"nodes": [{"id": "N1", "prompt": "  x  "}]}}))
        self.assertTrue(canvas_has_content({"canvas": {"nodes": [{"id": "N1", "output": {"type": "image"}}]}}))


class CanvasProjectsApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach-canvas-projects-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_new_projects_carry_source(self):
        script = """
import json
import app
c = app.app.test_client()
H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}
def mk(**kw):
    r = c.post("/api/projects", json={"idea": "x", "title": "x", **kw}, headers=H)
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()["plan"]
s = mk()
w = mk(creation_source="workbench")
d = mk(creation_source="director")
cv = mk(creation_source="canvas")
bad = mk(creation_source="bogus")
ps = {p["id"]: p for p in c.get("/api/projects", headers=H).get_json()["projects"]}
print(json.dumps({
    "studio": ps[s["id"]]["creation_source"], "workbench": ps[w["id"]]["creation_source"],
    "director": ps[d["id"]]["creation_source"], "canvas": ps[cv["id"]]["creation_source"],
    "plan_studio": s.get("creation_source"), "plan_canvas": cv.get("creation_source"),
    "bad": ps[bad["id"]]["creation_source"], "plan_bad": bad.get("creation_source"),
}))
"""
        out = run_app(script, self.tmp)
        self.assertEqual(out, {"studio": "studio", "workbench": "workbench", "director": "director",
                               "canvas": "canvas", "plan_studio": "studio", "plan_canvas": "canvas",
                               "bad": "studio", "plan_bad": "studio"})
        self.assertTrue(any((self.tmp / "projects").glob("*.json")))

    def test_legacy_inference_does_not_rewrite_files(self):
        script = """
import json
from pathlib import Path
from reach_video.config import PROJECTS
import app

shots = [{"id": "S01", "positive_prompt": "x"}]
plans = {
    "aaaaaaaaaa": {"id": "aaaaaaaaaa", "title": "studio", "shots": shots,
                   "workbench": {"sessions": {}}, "director": {"conversations": {}}},
    "bbbbbbbbbb": {"id": "bbbbbbbbbb", "title": "skill", "shots": [],
                   "workbench": {"sessions": {"s1": {"skill": "x"}}},
                   "director": {"conversations": {}}},
    "cccccccccc": {"id": "cccccccccc", "title": "script", "shots": shots,
                   "script": {"source": "workbench"},
                   "workbench": {"sessions": {}}, "director": {"conversations": {}}},
    "dddddddddd": {"id": "dddddddddd", "title": "director", "shots": [],
                   "workbench": {"sessions": {}},
                   "director": {"conversations": {"c1": {}}}},
    "eeeeeeeeee": {"id": "eeeeeeeeee", "title": "unknown", "shots": [],
                   "workbench": {"sessions": {}}, "director": {"conversations": {}}},
    "ffffffffff": {"id": "ffffffffff", "title": "free", "shots": shots,
                   "workbench": {"sessions": {"s1": {"skill": ""}}},
                   "director": {"conversations": {}}},
}
paths = {}
for pid, plan in plans.items():
    p = PROJECTS / f"{pid}.json"
    p.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    paths[pid] = p.read_bytes()

r = app.app.test_client().get("/api/projects", headers={"X-Requested-With": "fetch"})
ps = {p["id"]: p for p in r.get_json()["projects"]}
same = all((PROJECTS / f"{pid}.json").read_bytes() == raw for pid, raw in paths.items())
print(json.dumps({"sources": {pid: ps[pid]["creation_source"] for pid in plans}, "same": same}))
"""
        out = run_app(script, self.tmp)
        self.assertEqual(out["sources"], {
            "aaaaaaaaaa": "studio", "bbbbbbbbbb": "workbench", "cccccccccc": "workbench",
            "dddddddddd": "director", "eeeeeeeeee": "unknown", "ffffffffff": "workbench",
        })
        self.assertTrue(out["same"], "GET /api/projects 不得改寫專案檔")

    def test_workbench_to_project_marks_workbench(self):
        script = """
import json
import app
c = app.app.test_client()
H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}
p = c.post("/api/projects", json={"idea": "src", "title": "Src"}, headers=H).get_json()["plan"]
sid = c.post(f"/api/projects/{p['id']}/workbench", json={"title": "自由創作"}, headers=H).get_json()["session"]["id"]
r = c.put(f"/api/projects/{p['id']}/workbench/{sid}",
          json={"shots": [{"title": "鏡1", "desc": "描述", "seconds": 5}], "rev": 0}, headers=H)
assert r.status_code == 200, r.get_data(as_text=True)
r = c.post(f"/api/projects/{p['id']}/workbench/{sid}/to-project",
           json={"mode": "new", "title": "WB New"}, headers=H)
assert r.status_code == 200, r.get_data(as_text=True)
newid = r.get_json()["pid"]
ps = {x["id"]: x for x in c.get("/api/projects", headers=H).get_json()["projects"]}
print(json.dumps({"pid": newid, "source": ps[newid]["creation_source"],
                  "content": ps[newid]["canvas_has_content"]}))
"""
        out = run_app(script, self.tmp)
        self.assertEqual(out["source"], "workbench")
        self.assertTrue(out["content"], "to-project 應建立實質畫布節點")
        self.assertRegex(out["pid"], r"^[a-f0-9]{10}$")


if __name__ == "__main__":
    unittest.main()
