"""Smart Project Router（docs/design/smart-project-router.md）契約測試。

現行可驗證行為直接跑：R8 純讀（GET /api/projects 前後專案檔逐位元組相同）、
D2 前提（_default_canvas 佔位 N1 為空 prompt、無 output）。
S2 未實作部分（R3 last_workspace、R3 失效回退）以 skip 標記為 TDD 前置契約，
不阻止 S1 複審放行判斷；S2 實作後移除 skip。
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class RouterContractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach-router-"))

    def _seed_project(self, pid="aaaaaaaaaa", **extra):
        plan = {
            "id": pid, "title": "測試專案", "idea": "夜市", "style": "cinematic",
            "ratio": "16:9", "duration_seconds": 24, "created_at": "2026-11-30 00:00:00",
            "stage": "storyboard", "shots": [], "workbench": {"sessions": {}},
            "director": {"conversations": {}},
        }
        plan.update(extra)
        (self.tmp / f"{pid}.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        return plan

    def test_get_api_projects_is_read_only(self):
        """R8：呼叫 GET /api/projects 前後，專案檔逐位元組相同（純讀、無 mutate）。"""
        from reach_video import store
        import app as appmod

        self._seed_project()
        before = (self.tmp / "aaaaaaaaaa.json").read_bytes()
        with mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"}), \
                mock.patch.object(store, "PROJECTS", self.tmp):
            r = appmod.app.test_client().get("/api/projects")
        self.assertEqual(r.status_code, 200)
        projects = r.get_json()["projects"]
        self.assertEqual([p["id"] for p in projects], ["aaaaaaaaaa"])
        self.assertEqual((self.tmp / "aaaaaaaaaa.json").read_bytes(), before, "GET 不得改動專案檔（逐位元組）")

    def test_default_canvas_placeholder_n1_is_not_in_production(self):
        """D2 前提鎖定：_default_canvas 的佔位 N1 為空 prompt 且無 output——S2 的製作判定不得把它算進「製作中」。"""
        from app import _default_canvas

        n1 = _default_canvas()["nodes"][0]
        self.assertEqual(n1["id"], "N1")
        self.assertFalse(str(n1.get("prompt") or "").strip())
        self.assertFalse(n1.get("output"))

    @unittest.skip("R3 last_workspace 寫入未實作（S2）；契約先行：值相同時重複開啟同一工作區 → 專案檔 mtime 不變")
    def test_repeated_open_same_workspace_keeps_mtime(self):
        raise NotImplementedError

    @unittest.skip("R3 路由未實作（S2）；契約先行：last_workspace=canvas 但 canvas 內容已刪 → 判定失效 → 下探 R4/R5")
    def test_last_workspace_canvas_deleted_falls_through(self):
        raise NotImplementedError
