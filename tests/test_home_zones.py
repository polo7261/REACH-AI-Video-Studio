"""F1-a 首頁分區＋卡片導向＋跨來源統計（docs/design/smart-project-router.md）。

- 分區：creation_source=studio →「專案」；workbench/canvas/director →「自由創作」（unknown 標「未開始」）。
- 導向：後端 _routing 決策表 → workspace/restore_sid/restore_conv（純讀）。
- 統計：跨來源檔名去重；「大阪行」型（工作台有分鏡圖＋影片、頂層無 shots）統計不為 0、封面有圖。
- R8：list_projects / GET /api/projects 前後專案檔逐位元組相同。
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reach_video import store


def _plan(pid: str, **extra) -> dict:
    plan = {
        "id": pid, "title": f"專案{pid}", "idea": "夜市", "style": "cinematic",
        "ratio": "16:9", "duration_seconds": 24, "created_at": "2026-11-30 00:00:00",
        "stage": "storyboard", "shots": [], "workbench": {"sessions": {}},
        "director": {"conversations": {}},
    }
    plan.update(extra)
    return plan


class HomeZonesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach-f1a-"))
        self.patcher = mock.patch.object(store, "PROJECTS", self.tmp)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def _seed(self, pid: str, **extra) -> Path:
        path = self.tmp / f"{pid}.json"
        path.write_text(json.dumps(_plan(pid, **extra), ensure_ascii=False, indent=1), encoding="utf-8")
        return path

    def _projects(self) -> list[dict]:
        return {p["id"]: p for p in store.list_projects()}

    # ---------------------------------------------------------------- 分區
    def test_zone_classification(self):
        """各來源落正確區塊：studio→專案；workbench/canvas/director/unknown→自由創作。"""
        self._seed("ssssssssss", creation_source="studio", shots=[{"image": "a.png"}])
        self._seed("wwwwwwwwww", workbench={"sessions": {"s1": {"sid": "s1", "updated": "t", "shots": [{"image": "w.png"}]}}})
        self._seed("cccccccccc", creation_source="canvas")
        self._seed("dddddddddd", creation_source="director",
                   director={"conversations": {"cv1": {"id": "cv1"}}, "active_conversation_id": "cv1"})
        self._seed("uuuuuuuuuu")  # 全空 → unknown
        ps = self._projects()
        zones = {pid: "projects" if p["creation_source"] == "studio" else "free" for pid, p in ps.items()}
        self.assertEqual(zones["ssssssssss"], "projects")
        self.assertEqual(zones["wwwwwwwwww"], "free")
        self.assertEqual(zones["cccccccccc"], "free")
        self.assertEqual(zones["dddddddddd"], "free")
        self.assertEqual(zones["uuuuuuuuuu"], "free")
        self.assertEqual(ps["uuuuuuuuuu"]["creation_source"], "unknown")

    # ---------------------------------------------------------------- 導向
    def test_routing_links(self):
        """決策表（fix/workbench-route）：studio→studio；workbench 不論畫布有無內容
        →一律 workbench＋最新 session；director→director＋conv；unknown→studio（前端顯示選擇工作區）。"""
        self._seed("ssssssssss", creation_source="studio", shots=[{"image": "a.png"}])
        self._seed("nnnnnnnnnn", workbench={"sessions": {"s1": {"sid": "s1", "updated": "a", "shots": [{"image": "1.png"}]},
                                                          "s2": {"sid": "s2", "updated": "b", "shots": [{"image": "2.png"}]}}})
        self._seed("cccccccccc", workbench={"sessions": {"s1": {"sid": "s1", "updated": "a", "shots": [{"image": "1.png"}]}}},
                   canvas={"nodes": [{"id": "N1", "prompt": "夜市", "output": {"type": "image", "file": "c.png"}}]})
        self._seed("dddddddddd", creation_source="director",
                   director={"conversations": {"cv1": {"id": "cv1", "updated_at": "a"},
                                               "cv2": {"id": "cv2", "updated_at": "b"}}})
        self._seed("uuuuuuuuuu")
        ps = self._projects()
        self.assertEqual(ps["ssssssssss"]["workspace"], "studio")
        self.assertEqual((ps["nnnnnnnnnn"]["workspace"], ps["nnnnnnnnnn"]["restore_sid"]), ("workbench", "s2"))
        # D 社長裁定：workbench 來源畫布有內容也回工作台——進畫布由工作台「下一步」按鈕
        self.assertEqual(ps["cccccccccc"]["workspace"], "workbench")
        self.assertEqual(ps["cccccccccc"]["restore_sid"], "s1")
        self.assertEqual((ps["dddddddddd"]["workspace"], ps["dddddddddd"]["restore_conv"]), ("director", "cv2"))
        self.assertEqual(ps["uuuuuuuuuu"]["workspace"], "unknown")  # rule 7：前端顯示選擇工作區

    def test_workbench_last_workspace_never_routes_to_canvas(self):
        """D 社長裁定：workbench 來源專案 last_workspace=canvas/studio 都不得跳走——
        一律回 Skill 工作台；last_session_id 仍在就還原它。"""
        self._seed("cccccccccc", last_workspace="canvas", last_session_id="s1",
                   workbench={"sessions": {"s1": {"sid": "s1", "updated": "a", "shots": [{"image": "1.png"}]}}},
                   canvas={"nodes": [{"id": "N1", "prompt": "夜市", "output": {"type": "image", "file": "c.png"}}]})
        self._seed("llllllllll", last_workspace="studio", last_session_id="s0",
                   workbench={"sessions": {"s0": {"sid": "s0", "updated": "a", "shots": [{"image": "0.png"}]}}})
        ps = self._projects()
        self.assertEqual((ps["cccccccccc"]["workspace"], ps["cccccccccc"]["restore_sid"]), ("workbench", "s1"))
        self.assertEqual((ps["llllllllll"]["workspace"], ps["llllllllll"]["restore_sid"]), ("workbench", "s0"))

    def test_studio_source_with_workbench_last_workspace_keeps_branch(self):
        """codex r1 P2-1 回歸：來源=studio/director/canvas 但 last_workspace=workbench 且
        session 仍在 → 回工作台＋還原 sid（原通用分支保留，「其他來源行為不變」）。"""
        self._seed("ssssssssss", creation_source="studio", last_workspace="workbench", last_session_id="s1",
                   shots=[{"image": "a.png"}],
                   workbench={"sessions": {"s1": {"sid": "s1", "updated": "b", "shots": [{"image": "1.png"}]}}})
        self._seed("dddddddddd", creation_source="director", last_workspace="workbench", last_session_id="s2",
                   director={"conversations": {"cv1": {"id": "cv1", "updated_at": "a"}}},
                   workbench={"sessions": {"s2": {"sid": "s2", "updated": "c", "shots": [{"image": "2.png"}]}}})
        self._seed("vvvvvvvvvv", creation_source="canvas", last_workspace="workbench", last_session_id="s3",
                   workbench={"sessions": {"s3": {"sid": "s3", "updated": "d", "shots": [{"image": "3.png"}]}}})
        ps = self._projects()
        self.assertEqual((ps["ssssssssss"]["workspace"], ps["ssssssssss"]["restore_sid"]), ("workbench", "s1"))
        self.assertEqual((ps["dddddddddd"]["workspace"], ps["dddddddddd"]["restore_sid"]), ("workbench", "s2"))
        self.assertEqual((ps["vvvvvvvvvv"]["workspace"], ps["vvvvvvvvvv"]["restore_sid"]), ("workbench", "s3"))

    def test_workbench_cover_video_only_project(self):
        """只有影片、沒有圖片的專案 → 封面走 cover_video（方案 A：前端 <video>）。"""
        self._seed("oooooooooo", workbench={"sessions": {"s1": {"sid": "s1", "updated": "t", "shots": [{"video": "v.mp4"}]}}})
        p = self._projects()["oooooooooo"]
        self.assertEqual(p["creation_source"], "workbench")
        self.assertIsNone(p["cover"])
        self.assertEqual(p["cover_video"], "v.mp4")
        self.assertEqual(p["workspace"], "workbench")

    def test_routing_active_conversation_preferred(self):
        """director 有 active_conversation_id → 採納該 conv。"""
        self._seed("dddddddddd", creation_source="director",
                   director={"conversations": {"cv1": {"id": "cv1", "updated_at": "a"},
                                               "cv2": {"id": "cv2", "updated_at": "b"}},
                             "active_conversation_id": "cv1"})
        self.assertEqual(self._projects()["dddddddddd"]["restore_conv"], "cv1")

    def test_routing_last_workspace_invalid_falls_through(self):
        """last_workspace=workbench 但 session 已刪 → 失效，回退推斷（§2 last_ws 有效前提）。"""
        self._seed("vvvvvvvvvv", last_workspace="workbench", last_session_id="gone",
                   shots=[{"image": "a.png"}], creation_source="studio")
        self.assertEqual(self._projects()["vvvvvvvvvv"]["workspace"], "studio")

    # ---------------------------------------------------------------- 統計與封面
    def test_osaka_style_stats_and_cover(self):
        """「大阪行」型：工作台有分鏡圖與影片、頂層無 shots → 統計不為 0、封面有圖、鏡數取 session。"""
        self._seed("bbbbbbbbbb", workbench={"sessions": {"s1": {
            "sid": "s1", "updated": "2026-11-30 01:00:00", "skill": "travel",
            "shots": [{"image": "w1.png"}, {"image": "w2.png"}, {"video": "w1.mp4"}]}}})
        p = self._projects()["bbbbbbbbbb"]
        self.assertEqual(p["creation_source"], "workbench")
        self.assertEqual(p["shots"], 3)
        self.assertEqual(p["images"], 2)
        self.assertEqual(p["videos"], 1)
        self.assertEqual(p["cover"], "w1.png")  # 無 canvas → 工作台分鏡圖優先
        self.assertEqual(p["cover_video"], "w1.mp4")

    def test_cover_priority_canvas_latest(self):
        """封面優先序：Canvas 最新輸出 → 工作台分鏡圖 → 頂層 shot → cast sheet。"""
        self._seed("pppppppppp",
                   shots=[{"image": "top.png"}],
                   workbench={"sessions": {"s1": {"sid": "s1", "updated": "t", "shots": [{"image": "wb.png"}]}}},
                   canvas={"nodes": [
                       {"id": "N1", "prompt": "", "output": None},  # 佔位不算
                       {"id": "N2", "prompt": "夜市", "output": {"type": "image", "file": "old.png"}},
                       {"id": "N3", "prompt": "夜市", "output": {"type": "image", "file": "new.png"}},
                       {"id": "N4", "prompt": "夜市", "output": {"type": "video", "file": "clip.mp4"}},
                   ]})
        p = self._projects()["pppppppppp"]
        self.assertEqual(p["cover"], "new.png")  # Canvas 最後一個影像輸出
        self.assertEqual(p["cover_video"], "clip.mp4")

    def test_cover_fallback_cast_sheet(self):
        """全來源皆無圖 → cast sheet。"""
        self._seed("qqqqqqqqqq", cast=[{"name": "主角", "sheet": "sheet.png"}])
        self.assertEqual(self._projects()["qqqqqqqqqq"]["cover"], "sheet.png")

    def test_cross_source_dedup(self):
        """同檔名跨來源只計一次。"""
        self._seed("rrrrrrrrrr",
                   shots=[{"image": "dup.png"}, {"video": "dup.mp4"}],
                   workbench={"sessions": {"s1": {"sid": "s1", "updated": "t", "shots": [{"image": "dup.png"}]}}},
                   canvas={"nodes": [{"id": "N2", "prompt": "夜市", "output": {"type": "image", "file": "dup.png"}},
                                     {"id": "N3", "prompt": "夜市", "output": {"type": "video", "file": "dup.mp4"}}]})
        p = self._projects()["rrrrrrrrrr"]
        self.assertEqual((p["images"], p["videos"]), (1, 1))

    def test_routing_primary_workspace_does_not_override_explicit_studio(self):
        """r1 finding：primary_workspace=canvas 不得覆蓋明確 creation_source=studio。"""
        self._seed("wwwwwwwwww", creation_source="studio", primary_workspace="canvas", shots=[{"image": "a.png"}])
        self.assertEqual(self._projects()["wwwwwwwwww"]["workspace"], "studio")

    def test_legacy_sessions_list_does_not_crash(self):
        """r1 finding（high）：舊專案 sessions 為 list → list_projects 不得整份失敗。"""
        self._seed("wwwwwwwwww", workbench={"sessions": [{"sid": "s1", "updated": "t", "shots": [{"image": "w.png"}]}]},
                   shots=[{"image": "a.png"}])
        ps = self._projects()
        self.assertEqual(ps["wwwwwwwwww"]["creation_source"], "workbench")
        self.assertEqual(ps["wwwwwwwwww"]["shots"], 1)  # session 內分鏡

    def test_audio_output_not_counted_as_image(self):
        """r1 finding：Canvas 音訊輸出不得計入圖數、不得選為封面。"""
        self._seed("aaaaaaaaaa", canvas={"nodes": [
            {"id": "N2", "prompt": "夜市", "output": {"type": "audio", "file": "v.mp3"}},
            {"id": "N3", "prompt": "夜市", "output": {"type": "image", "file": "i.png"}},
        ]})
        p = self._projects()["aaaaaaaaaa"]
        self.assertEqual((p["images"], p["videos"]), (1, 0))
        self.assertEqual(p["cover"], "i.png")

    def test_cover_latest_by_ran_at(self):
        """r1 finding：封面取 ran.at 最新輸出，非陣列順序。"""
        self._seed("bbbbbbbbbb", canvas={"nodes": [
            {"id": "N2", "prompt": "舊", "output": {"type": "image", "file": "old.png"},
             "ran": {"at": "2026-11-30 08:00:00"}},
            {"id": "N3", "prompt": "新", "output": {"type": "image", "file": "new.png"},
             "ran": {"at": "2026-11-30 09:00:00"}},
        ]})
        self.assertEqual(self._projects()["bbbbbbbbbb"]["cover"], "new.png")

    def test_cover_missing_ran_at_falls_to_later_index(self):
        """r2 finding：前節點有 ran.at、後節點缺 → 後節點依陣列順序勝出；wb 欄位防禦非 dict sessions。"""
        self._seed("cccccccccc", canvas={"nodes": [
            {"id": "N2", "prompt": "舊", "output": {"type": "image", "file": "old.png"},
             "ran": {"at": "2026-11-30 09:00:00"}},
            {"id": "N3", "prompt": "新", "output": {"type": "image", "file": "new.png"}},
        ]}, workbench={"sessions": 42})
        p = self._projects()["cccccccccc"]
        self.assertEqual(p["cover"], "new.png")
        self.assertEqual(p["wb"], 0)  # 非 dict/list → 0，不拋錯

    # ---------------------------------------------------------------- 純讀（R8）
    def test_list_projects_read_only_bytes(self):
        """list_projects 前後專案檔逐位元組相同。"""
        path = self._seed("ssssssssss", creation_source="studio", shots=[{"image": "a.png"}])
        before = path.read_bytes()
        store.list_projects()
        self.assertEqual(path.read_bytes(), before)

    def test_get_api_projects_read_only_bytes(self):
        """GET /api/projects 前後專案檔逐位元組相同（R8 契約，延伸自 test_router_contract）。"""
        import app as appmod

        path = self._seed("ssssssssss", shots=[{"image": "a.png"}],
                          workbench={"sessions": {"s1": {"sid": "s1", "updated": "t", "shots": [{"image": "w.png"}]}}},
                          canvas={"nodes": [{"id": "N2", "prompt": "夜市", "output": {"type": "image", "file": "c.png"}}]})
        before = path.read_bytes()
        with mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"}):
            r = appmod.app.test_client().get("/api/projects")
        self.assertEqual(r.status_code, 200)
        p = next(x for x in r.get_json()["projects"] if x["id"] == "ssssssssss")
        # D 社長裁定：有 workbench session（推斷 workbench 來源）→ 一律回工作台（舊案導 canvas 已改）
        self.assertEqual(p["workspace"], "workbench")
        self.assertEqual(p["restore_sid"], "s1")
        self.assertEqual((p["shots"], p["images"], p["videos"]), (1, 3, 0))  # a.png/w.png/c.png 相異各計一次
        self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
