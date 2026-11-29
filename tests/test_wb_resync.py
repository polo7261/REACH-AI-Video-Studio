"""分鏡修改 → 重送 Canvas 的就地同步回歸（Flask test_client，資料落 tmp，不連 Provider）。

情境（社長實測）：「在工作台改了分鏡，產生的圖應該一起變更」——原行為是冪等判斷只看
document revision（核准才遞增），普通編輯不算新版本 → 重送被當成「已送過」靜默略過，
修改永遠進不了畫布。修正後以內容指紋辨識：內容變了 → 就地更新既有節點，不新增、不清空。
"""
import json
import os
import tempfile
import unittest
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}


class WbResyncTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        cls.appmod = appmod
        cls.store = store
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_resync_")
        self.patch = mock.patch.multiple(self.store,
                                         PROJECTS=self.store.Path(self.tmp, "projects"),
                                         MEDIA=self.store.Path(self.tmp, "media"),
                                         JOBS=self.store.Path(self.tmp, "jobs"))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    # ---- helpers ----
    def _project(self):
        r = self.client.post("/api/projects", json={"idea": "測試", "title": "重送同步"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["plan"]["id"]

    def _session(self, pid, shots):
        r = self.client.post(f"/api/projects/{pid}/workbench", json={"title": "作品"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        sid, rev = r.get_json()["session"]["id"], r.get_json()["session"]["rev"]
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"script": "# 測試\n", "shots": shots, "rev": rev}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return sid

    def _shot(self, i, prompt):
        return {"title": f"鏡{i}", "seconds": 5, "desc": f"畫面{i}", "camera": "固定",
                "prompt": prompt, "negative": "", "motion": f"運鏡{i}"}

    def _canvas(self, pid):
        return self.client.get(f"/api/projects/{pid}/canvas", headers=H).get_json()["canvas"]

    def _to_project(self, pid, sid):
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                             json={"mode": "current"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()

    # ---- tests ----
    def test_edit_shots_then_resend_updates_in_place(self):
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "old prompt 1"), self._shot(2, "old prompt 2")])

        r = self._to_project(pid, sid)
        self.assertEqual(r["shots"], 2)
        nodes = self._canvas(pid)["nodes"]
        self.assertEqual(len(nodes), 5)  # 2 鏡 × (畫面+影片) + 合成
        prompts = {n["title"]: n["prompt"] for n in nodes if n["kind"] == "image"}
        self.assertEqual(prompts["分鏡 1・畫面"], "old prompt 1")

        # 改分鏡（不核准；revision 不變）→ 重送（保留 shot_id，同真實 client 行為）
        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"]
        shots[0]["prompt"] = "NEW prompt 1"
        shots[1]["prompt"] = "NEW prompt 2"
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"shots": shots, "rev": ss["rev"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self._to_project(pid, sid)
        self.assertTrue(r.get("updated"), r)
        self.assertEqual(r["shots"], 2)

        nodes2 = self._canvas(pid)["nodes"]
        self.assertEqual(len(nodes2), 5, "就地同步不應新增節點")
        prompts2 = {n["title"]: n["prompt"] for n in nodes2 if n["kind"] == "image"}
        self.assertEqual(prompts2["分鏡 1・畫面"], "NEW prompt 1")
        self.assertEqual(prompts2["分鏡 2・畫面"], "NEW prompt 2")
        vids = {n["title"]: n["prompt"] for n in nodes2 if n["kind"] == "video"}
        self.assertIn("運鏡1", vids["分鏡 1・鏡1"])

        # 內容沒再變 → 第二次重送回到 already（冪等）
        r2 = self._to_project(pid, sid)
        self.assertTrue(r2.get("already"), r2)

    def test_resync_preserves_outputs_and_compose(self):
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "p1")])
        self._to_project(pid, sid)

        # 模擬已生成：直接寫入節點輸出（模擬使用者已按過生成）
        plan = self.store.load_project(pid)
        img = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "image")
        img.update(output={"type": "image", "file": "x.png", "url": "/media/x/x.png"},
                   status="done", ran={"provider": "t", "model": "m", "at": "now"})
        self.store.save_project(plan, create=True)

        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"]
        shots[0]["prompt"] = "p1-new"
        self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                        json={"shots": shots, "rev": ss["rev"]}, headers=H)
        r = self._to_project(pid, sid)
        self.assertTrue(r.get("updated"), r)

        nodes = self._canvas(pid)["nodes"]
        img2 = next(n for n in nodes if n["kind"] == "image")
        self.assertEqual(img2["prompt"], "p1-new")                 # prompt 已更新
        self.assertEqual(img2["output"]["file"], "x.png")          # 已生成素材保留
        self.assertEqual(img2["status"], "done")
        self.assertEqual(sum(1 for n in nodes if n["kind"] == "compose"), 1)  # 合成不重複

    def test_resync_targets_record_node_not_self_defined_copy(self):
        """F04 shot↔node 對應限於此次 record 節點，不把畫布上的自訂／實驗副本當 canonical。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "A prompt")])
        self._to_project(pid, sid)

        plan = self.store.load_project(pid)
        img = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "image")
        # 使用者在畫布上複製一個實驗副本，綁定同 shot，但不在 record node_ids 內
        copy = {**img, "id": "N50", "title": "分鏡 1・畫面（副本）", "prompt": "canvas-copy", "x": 999, "y": 999}
        plan["canvas"]["nodes"].append(copy)
        self.store.save_project(plan, create=True)

        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"]
        shots[0]["prompt"] = "A prompt v2"
        self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                        json={"shots": shots, "rev": ss["rev"]}, headers=H)
        r = self._to_project(pid, sid)
        self.assertTrue(r.get("updated"), r)

        plan2 = self.store.load_project(pid)
        canonical = next(n for n in plan2["canvas"]["nodes"] if n["id"] == img["id"])
        self.assertEqual(canonical["prompt"], "A prompt v2")       # canonical 被同步
        dup = next(n for n in plan2["canvas"]["nodes"] if n["id"] == "N50")
        self.assertEqual(dup["prompt"], "canvas-copy")             # 副本不受重送影響

    def test_insert_shot_does_not_rebind_neighbor_nodes(self):
        """F04 前面插入新 shot 重送時，不按位置覆寫已綁定到別鏡的節點。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "A prompt"), self._shot(2, "B prompt")])
        self._to_project(pid, sid)

        plan = self.store.load_project(pid)
        bound = {n["title"]: n.get("_source_shot_id")
                 for n in plan["canvas"]["nodes"] if n["kind"] == "image"}

        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        # 前端插入新 shot X（無 shot_id）；A/B 保留 shot_id
        x = {"title": "鏡0", "seconds": 5, "desc": "X", "camera": "固定",
             "prompt": "X prompt", "negative": "", "motion": ""}
        shots = [x] + ss["shots"]
        self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                        json={"shots": shots, "rev": ss["rev"]}, headers=H)
        self._to_project(pid, sid)

        plan2 = self.store.load_project(pid)
        by_sid = {n.get("_source_shot_id"): n for n in plan2["canvas"]["nodes"] if n["kind"] == "image"}
        # A/B 節點 prompt 不因插入 X 被覆寫（以穩定 _source_shot_id 對應，不靠順序/標題）
        shA, shB = bound["分鏡 1・畫面"], bound["分鏡 2・畫面"]
        self.assertEqual(by_sid[shA]["prompt"], "A prompt")
        self.assertEqual(by_sid[shB]["prompt"], "B prompt")
        # 新 shot X 未錯誤綁到 A/B 的既有節點（X 無對應節點，也不覆寫他人）
        self.assertNotIn("X prompt", [n["prompt"] for n in by_sid.values()])

    def test_diverged_config_group_not_mixed(self):
        """F11 相依群組任一分歧 → 整組保留 Canvas 端，來源新 model 不混入。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "wb-prompt")])
        plan = self.store.load_project(pid)
        plan["workbench"]["sessions"][sid]["models"] = {"image": "volcano|doubao", "video": "minimax|h3"}
        self.store.save_project(plan, create=True)
        self._to_project(pid, sid)

        plan = self.store.load_project(pid)
        img = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "image")
        self.assertEqual(img["model"], "volcano|doubao")
        img["prompt"] = "canvas-draft-prompt"
        img["_diverged_fields"] = ["prompt"]
        self.store.save_project(plan, create=True)

        # 來源改 model（同 shot 內容也改以觸發重送）
        plan = self.store.load_project(pid)
        plan["workbench"]["sessions"][sid]["models"]["image"] = "volcano|seedream"
        plan["workbench"]["sessions"][sid]["shots"][0]["motion"] = "運鏡改"
        self.store.save_project(plan, create=True)

        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        r = self._to_project(pid, sid)
        self.assertTrue(r.get("updated"), r)

        plan2 = self.store.load_project(pid)
        img2 = next(n for n in plan2["canvas"]["nodes"] if n["kind"] == "image")
        # 群組分歧：整組保留 Canvas 端，來源新 model 不混入
        self.assertEqual(img2["prompt"], "canvas-draft-prompt")
        self.assertEqual(img2["model"], "volcano|doubao")


if __name__ == "__main__":
    unittest.main()


class WorkbenchImageCarryTest(unittest.TestCase):
    """工作台「產圖」的分鏡縮圖要一起送入 Canvas（畫面節點帶 output），不新增節點。"""

    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        cls.appmod = appmod
        cls.store = store
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_imgcarry_")
        self.patch = mock.patch.multiple(self.store,
                                         PROJECTS=self.store.Path(self.tmp, "projects"),
                                         MEDIA=self.store.Path(self.tmp, "media"),
                                         JOBS=self.store.Path(self.tmp, "jobs"))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def _setup(self):
        r = self.client.post("/api/projects", json={"idea": "t", "title": "圖轉移"}, headers=H)
        pid = r.get_json()["plan"]["id"]
        r = self.client.post(f"/api/projects/{pid}/workbench", json={"title": "w"}, headers=H)
        sid, rev = r.get_json()["session"]["id"], r.get_json()["session"]["rev"]
        shots = [{"title": "鏡1", "seconds": 5, "desc": "d", "camera": "c",
                  "prompt": "p", "negative": "", "motion": "m"}]
        self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                        json={"script": "s", "shots": shots, "rev": rev}, headers=H)
        plan = self.store.load_project(pid)
        plan["workbench"]["sessions"][sid]["shots"][0]["image"] = "wb-x-0.png"
        self.store.save_project(plan, create=True)
        return pid, sid

    def test_ingest_carries_workbench_image(self):
        pid, sid = self._setup()
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                             json={"mode": "current"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        img = next(n for n in self.client.get(f"/api/projects/{pid}/canvas", headers=H)
                   .get_json()["canvas"]["nodes"] if n["kind"] == "image")
        self.assertEqual(img["output"]["file"], "wb-x-0.png")
        self.assertEqual(img["output"]["url"], f"/media/{pid}/wb-x-0.png")
        self.assertEqual(img["status"], "done")

    def test_resync_fills_empty_node_from_shot_image(self):
        """先送 Canvas（此時沒圖）→ 工坊產圖 → 再送：空節點補上縮圖。"""
        pid, sid = self._setup()
        plan = self.store.load_project(pid)
        plan["workbench"]["sessions"][sid]["shots"][0].pop("image")  # 先無圖
        self.store.save_project(plan, create=True)
        self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "current"}, headers=H)

        # 工坊產圖（模擬）
        plan = self.store.load_project(pid)
        plan["workbench"]["sessions"][sid]["shots"][0]["image"] = "wb-y-0.png"
        self.store.save_project(plan, create=True)
        # 觸發同步：改分鏡內容指紋（否則 already）
        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"]
        shots[0]["camera"] = "c2"
        self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                        json={"shots": shots, "rev": ss["rev"]}, headers=H)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                             json={"mode": "current"}, headers=H)
        self.assertTrue(r.get_json().get("updated"), r.get_json())
        img = next(n for n in self.client.get(f"/api/projects/{pid}/canvas", headers=H)
                   .get_json()["canvas"]["nodes"] if n["kind"] == "image")
        self.assertEqual(img["output"]["file"], "wb-y-0.png")

    def test_resync_keeps_canvas_output_over_shot_image(self):
        """畫布已生成更晚的圖 → 同步不應被工坊舊縮圖覆蓋。"""
        pid, sid = self._setup()
        self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "current"}, headers=H)
        plan = self.store.load_project(pid)
        img = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "image")
        img.update(output={"type": "image", "file": "canvas-new.png", "url": f"/media/{pid}/canvas-new.png"}, status="done")
        self.store.save_project(plan, create=True)
        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"]; shots[0]["camera"] = "c3"
        self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                        json={"shots": shots, "rev": ss["rev"]}, headers=H)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                             json={"mode": "current"}, headers=H)
        self.assertTrue(r.get_json().get("updated"), r.get_json())
        img2 = next(n for n in self.client.get(f"/api/projects/{pid}/canvas", headers=H)
                    .get_json()["canvas"]["nodes"] if n["kind"] == "image")
        self.assertEqual(img2["output"]["file"], "canvas-new.png")


class ContentHashManagedFieldsTest(unittest.TestCase):
    """_wb_content_hash 排除 managed 欄位（F03 一致性）：縮圖／版本指標變更不觸發重送。"""

    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        cls.appmod = appmod

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def _shot(self, **kw):
        base = {"title": "鏡1", "seconds": 5, "desc": "d", "camera": "c",
                "prompt": "p", "negative": "", "motion": "m",
                "shot_id": "sh_" + "a" * 12,
                "image": "a.png", "video": None, "audio": None,
                "image_versions": [], "video_versions": [], "audio_versions": [],
                "active_image_version_id": "av_1"}
        base.update(kw)
        return base

    def _h(self, shot):
        return self.appmod._wb_content_hash({"script": "s", "shots": [shot]})

    def test_thumbnail_change_does_not_change_hash(self):
        self.assertEqual(self._h(self._shot(image="a.png")),
                         self._h(self._shot(image="b.png")))

    def test_active_pointer_change_does_not_change_hash(self):
        self.assertEqual(self._h(self._shot(active_image_version_id="av_1")),
                         self._h(self._shot(active_image_version_id="av_2")))

    def test_creative_change_changes_hash(self):
        self.assertNotEqual(self._h(self._shot(prompt="p")),
                            self._h(self._shot(prompt="p2")))
