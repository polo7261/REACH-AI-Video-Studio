"""Canvas 成果採用回寫（adopt）與版本管理回歸（B1＋C1a 驗收 §9）。

資料落 tmp、Provider 一律 mock（驗收 #5：採用不付費、不呼叫 Provider）。對應測試項：
  #1/#2  分歧欄位保護（重送不覆寫 Canvas 端 prompt/model）
  #3     Canvas I2V 影片 job 記錄上游候選圖 generation_id
  #4     Workbench I2V（api_shot_video）記錄正式圖 asset_version_id
  #5     採用不觸發 Provider
  #6     採用歷史版不建重複版、active 切回
  #7     同檔不同 generation_id → 兩筆版本
  #10    同 rev 兩次 adopt → 其一 409
  #11    跨專案 asset 引用 → 400
  #12    自訂節點（shot_id=null）不被同步破壞
  #13    版本紀錄持久化於 project JSON（重啟後仍在）
  #14    source_updated 推導：來源圖重新一致 → true→false
"""
import os
import tempfile
import unittest
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}


class AdoptTest(unittest.TestCase):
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
        self.tmp = tempfile.mkdtemp(prefix="reach_adopt_")
        self.patch = mock.patch.multiple(self.store,
                                         PROJECTS=self.store.Path(self.tmp, "projects"),
                                         MEDIA=self.store.Path(self.tmp, "media"),
                                         JOBS=self.store.Path(self.tmp, "jobs"))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    # ---- helpers ----
    def _project(self):
        r = self.client.post("/api/projects", json={"idea": "測試", "title": "採用回寫"}, headers=H)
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

    def _to_project(self, pid, sid):
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                             json={"mode": "current"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()

    def _canvas(self, pid):
        return self.client.get(f"/api/projects/{pid}/canvas", headers=H).get_json()["canvas"]

    def _setup(self, kind="image"):
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "p1")])
        self._to_project(pid, sid)
        plan = self.store.load_project(pid)
        shot = plan["workbench"]["sessions"][sid]["shots"][0]
        nid = next(n["id"] for n in plan["canvas"]["nodes"] if n["kind"] == kind)
        return pid, sid, shot, nid

    def _gen(self, pid, nid, kind, file, gid):
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        node["output"] = {"type": kind, "file": file, "url": f"/media/{pid}/{file}", "generation_id": gid}
        node["ran"] = {"provider": "volcano", "model": "m", "generation_id": gid}
        node["status"] = "done"
        self.store.save_project(plan, create=True)
        (self.store.media_dir(pid) / file).write_bytes(b"\x89PNG-fake")  # F07：媒體需實體存在

    def _rev(self, pid):
        return self.store.load_project(pid)["rev"]

    def _shot_by_id(self, pid, shot_id):
        return self.appmod._find_shot(self.store.load_project(pid), shot_id)

    def _adopt(self, pid, nid, kind, shot_id, rev):
        return self.client.post(f"/api/projects/{pid}/canvas/{nid}/adopt",
                                json={"kind": kind, "shot_id": shot_id, "rev": rev}, headers=H)

    # ---- tests ----
    def test_diverged_fields_preserved_on_resync(self):
        """#1/#2 分歧欄位不被重送覆寫；未分歧欄位仍同步。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "wb-prompt")])
        self._to_project(pid, sid)

        plan = self.store.load_project(pid)
        img = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "image")
        img["prompt"] = "canvas-edited-prompt"
        img["model"] = "volcano|doubao"
        img["_diverged_fields"] = ["prompt", "model"]
        self.store.save_project(plan, create=True)

        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"]
        shots[0]["prompt"] = "wb-prompt-v2"
        shots[0]["motion"] = "運鏡-v2"
        self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                        json={"shots": shots, "rev": ss["rev"]}, headers=H)
        r = self._to_project(pid, sid)
        self.assertTrue(r.get("updated"), r)

        nodes = self._canvas(pid)["nodes"]
        img2 = next(n for n in nodes if n["kind"] == "image")
        vid2 = next(n for n in nodes if n["kind"] == "video")
        self.assertEqual(img2["prompt"], "canvas-edited-prompt")   # 分歧 → 保留
        self.assertEqual(img2["model"], "volcano|doubao")
        self.assertIn("運鏡-v2", vid2["prompt"])                   # 未分歧 → 同步
        self.assertIn("wb-prompt-v2", vid2["prompt"])

    def test_adopt_idempotent_no_duplicate(self):
        """#5(冪等) 同 generation 再採用不新增版本。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "x.png", "g1")
        r1 = self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        self.assertEqual(r1.status_code, 200, r1.get_json())
        r2 = self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        self.assertEqual(r2.status_code, 200, r2.get_json())
        shot = self._shot_by_id(pid, shot_id)
        self.assertEqual(len(shot["image_versions"]), 1)
        self.assertEqual(shot["image"], "x.png")
        self.assertIsNotNone(shot["image_versions"][0]["adopted_at"])

    def test_adopt_history_version_no_duplicate(self):
        """#6 對既有 asset_version_id 再 adopt → 版本數不增、active 切回。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "a.png", "gA")
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        self._gen(pid, nid, "image", "b.png", "gB")
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        shot = self._shot_by_id(pid, shot_id)
        self.assertEqual(len(shot["image_versions"]), 2)
        self.assertEqual(shot["image"], "b.png")

        # 節點輸出切回 a.png/gA，再採用 → 不新增、active 切回 a
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        node["output"] = {"type": "image", "file": "a.png", "url": f"/media/{pid}/a.png"}
        node["ran"] = {"generation_id": "gA"}
        self.store.save_project(plan, create=True)
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        shot = self._shot_by_id(pid, shot_id)
        self.assertEqual(len(shot["image_versions"]), 2, "再採用歷史版不應新增版本")
        self.assertEqual(shot["image"], "a.png")

    def test_restore_history_version_by_id(self):
        """F12 明確 asset_version_id 可還原歷史版（不需竄改節點生成紀錄）。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "a.png", "gA")
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        self._gen(pid, nid, "image", "b.png", "gB")
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        shot = self._shot_by_id(pid, shot_id)
        self.assertEqual(shot["image"], "b.png")
        av_a = next(v["asset_version_id"] for v in shot["image_versions"] if v["file"] == "a.png")

        # 節點 output 仍是 b.png；帶 asset_version_id 還原 a，不需改節點
        r = self.client.post(f"/api/projects/{pid}/canvas/{nid}/adopt",
                             json={"kind": "image", "shot_id": shot_id,
                                   "asset_version_id": av_a, "rev": self._rev(pid)}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        shot = self._shot_by_id(pid, shot_id)
        self.assertEqual(shot["image"], "a.png")
        self.assertEqual(shot["active_image_version_id"], av_a)
        self.assertEqual(len(shot["image_versions"]), 2, "還原不新增版本")

    def test_restore_unknown_version_rejected(self):
        """F12 未知 asset_version_id → 400。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        r = self.client.post(f"/api/projects/{pid}/canvas/{nid}/adopt",
                             json={"kind": "image", "shot_id": shot_id,
                                   "asset_version_id": "av_nope", "rev": self._rev(pid)}, headers=H)
        self.assertEqual(r.status_code, 400)
        self.assertIn("找不到目標版本", r.get_json()["error"])

    def test_same_file_different_generation_two_versions(self):
        """#7 同 file、不同 generation_id → 兩筆不同版本。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "same.png", "g1")
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        self._gen(pid, nid, "image", "same.png", "g2")
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        shot = self._shot_by_id(pid, shot_id)
        self.assertEqual(len(shot["image_versions"]), 2)
        self.assertEqual({v["file"] for v in shot["image_versions"]}, {"same.png"})
        self.assertEqual({v["generation_id"] for v in shot["image_versions"]}, {"g1", "g2"})

    def test_adopt_no_provider_call(self):
        """#5 採用不呼叫任何 Provider。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "x.png", "g1")
        with mock.patch.object(self.appmod.providers, "image", return_value={}) as pi, \
             mock.patch.object(self.appmod.providers, "video_create", return_value={"task_id": "t"}) as pv, \
             mock.patch.object(self.appmod.providers, "tts", return_value=b"") as pt, \
             mock.patch.object(self.appmod.providers, "chat", return_value="") as pc:
            r = self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        self.assertEqual(r.status_code, 200, r.get_json())
        pi.assert_not_called()
        pv.assert_not_called()
        pt.assert_not_called()
        pc.assert_not_called()

    def test_concurrent_adopt_409(self):
        """#10 同 rev 兩次 adopt → 其一 409。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "x.png", "g1")
        rev = self._rev(pid)
        r1 = self._adopt(pid, nid, "image", shot_id, rev)
        self.assertEqual(r1.status_code, 200, r1.get_json())
        r2 = self._adopt(pid, nid, "image", shot_id, rev)
        self.assertEqual(r2.status_code, 409, r2.get_json())

    def test_cross_project_asset_rejected(self):
        """#11 output.url 指到別的專案 → 400。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        node["output"] = {"type": "image", "file": "x.png", "url": "/media/aaaaaaaaaa/x.png"}
        node["ran"] = {"generation_id": "g1"}
        node["status"] = "done"
        self.store.save_project(plan, create=True)
        r = self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        self.assertEqual(r.status_code, 400)
        self.assertIn("不屬於", r.get_json()["error"])

    def test_self_defined_node_untouched(self):
        """#12 自訂節點（shot_id=null）不被重送同步破壞，座標/內容不變。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "p1")])
        self._to_project(pid, sid)

        plan = self.store.load_project(pid)
        custom = {"id": "N99", "kind": "image", "title": "自訂節點", "x": 999, "y": 999,
                  "shot_id": None, "prompt": "custom", "model": "", "mode": "t2i",
                  "params": {}, "output": None, "status": "idle"}
        plan["canvas"]["nodes"].append(custom)
        before_nodes = len(plan["canvas"]["nodes"])
        self.store.save_project(plan, create=True)

        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"]
        shots[0]["camera"] = "c2"
        self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                        json={"shots": shots, "rev": ss["rev"]}, headers=H)
        self._to_project(pid, sid)

        plan = self.store.load_project(pid)
        custom2 = next(n for n in plan["canvas"]["nodes"] if n["id"] == "N99")
        self.assertIsNone(custom2["shot_id"])
        self.assertEqual(custom2["prompt"], "custom")
        self.assertEqual(custom2["x"], 999)
        self.assertEqual(custom2["y"], 999)
        self.assertEqual(len(plan["canvas"]["nodes"]), before_nodes, "不新增節點")

    def test_version_history_persists(self):
        """#13 版本紀錄持久化於 project JSON（重新 load 仍在）。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "x.png", "g1")
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        shot2 = self._shot_by_id(pid, shot_id)
        self.assertEqual(len(shot2["image_versions"]), 1)
        self.assertEqual(shot2["image"], "x.png")
        self.assertIsNotNone(shot2["image_versions"][0]["adopted_at"])

    def test_canvas_i2v_job_records_upstream_candidate_generation(self):
        """#3 Canvas I2V 影片 job 記錄上游候選圖 generation_id（未採用候選圖亦可）。"""
        pid, sid, shot, _ = self._setup("image")
        plan = self.store.load_project(pid)
        img = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "image")
        img["output"] = {"type": "image", "file": "up.png", "url": f"/media/{pid}/up.png",
                         "generation_id": "g-upstream"}
        img["ran"] = {"generation_id": "g-upstream", "provider": "volcano", "model": "m"}
        img["status"] = "done"
        vid = next(n for n in plan["canvas"]["nodes"] if n["kind"] == "video")
        vid["mode"] = "i2v"
        vid["model"] = "minimax|MiniMax-H3"
        vid["prompt"] = "影片提示"
        self.store.save_project(plan, create=True)
        (self.store.media_dir(pid) / "up.png").write_bytes(b"\x89PNG-fake")

        with mock.patch.object(self.appmod.providers, "video_create", return_value={"task_id": "t1"}) as vc:
            r = self.client.post(f"/api/projects/{pid}/canvas/run", json={"node_id": vid["id"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["job"]["source_asset_version_ids"], ["g-upstream"])
        vc.assert_called_once()

    def test_shot_video_records_active_image_version(self):
        """#4 api_shot_video job 記錄正式圖 asset_version_id。"""
        pid = self._project()
        plan = self.store.load_project(pid)
        plan["shots"] = [{
            "id": "S01", "title": "鏡1", "duration_seconds": 5,
            "positive_prompt": "cinematic", "camera": "locked",
            "image": "active.png",
            "image_versions": [
                {"asset_version_id": "av_old", "file": "old.png"},
                {"asset_version_id": "av_active", "file": "active.png"},
            ],
        }]
        self.store.save_project(plan, create=True)

        with mock.patch.object(self.appmod.providers, "video_create", return_value={"task_id": "t1"}) as vc:
            r = self.client.post(f"/api/projects/{pid}/shots/S01/video", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["job"]["source_asset_version_ids"], ["av_active"])
        vc.assert_called_once()

    def test_source_updated_derivation_recovers(self):
        """#14 來源圖重新一致時 source_updated 由 true → false（推導、不落 flag）。"""
        shot = {
            "image": "b.png",
            "image_versions": [
                {"file": "a.png", "asset_version_id": "av_a", "generation_id": "g_a"},
                {"file": "b.png", "asset_version_id": "av_b", "generation_id": "g_b"},
            ],
        }
        video_using_a = {"source_asset_version_ids": ["g_a"]}
        # 正式圖是 b，影片來源是 a → 已更新
        self.assertTrue(self.appmod._video_source_updated(shot, video_using_a))
        # 正式圖切回 a → 一致
        shot["image"] = "a.png"
        self.assertFalse(self.appmod._video_source_updated(shot, video_using_a))
        # asset_version_id 路徑（Workbench I2V）亦一致
        self.assertFalse(self.appmod._video_source_updated(shot, {"source_asset_version_ids": ["av_a"]}))
        # 無來源紀錄 → 保守 false
        self.assertFalse(self.appmod._video_source_updated(shot, {"source_asset_version_ids": []}))

    def test_video_source_updated_uses_active_pointer(self):
        """#9(F09) 同檔兩代時以 active_*_version_id 唯一指認，而非 file 全比對。"""
        shot = {
            "image": "same.png",
            "active_image_version_id": "av_g2",
            "image_versions": [
                {"file": "same.png", "asset_version_id": "av_g1", "generation_id": "g1"},
                {"file": "same.png", "asset_version_id": "av_g2", "generation_id": "g2"},
            ],
        }
        # 來源是 g1，但 active 是 g2 → 已偏離
        self.assertTrue(self.appmod._video_source_updated(shot, {"source_asset_version_ids": ["g1"]}))
        # 來源是 g2（active）→ 一致
        self.assertFalse(self.appmod._video_source_updated(shot, {"source_asset_version_ids": ["g2"]}))
        self.assertFalse(self.appmod._video_source_updated(shot, {"source_asset_version_ids": ["av_g2"]}))

    def test_adopt_sets_active_pointer(self):
        """adopt 同時寫入 active_{kind}_version_id（唯一指標）。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "x.png", "g1")
        r = self._adopt(pid, nid, "image", shot_id, self._rev(pid))
        self.assertEqual(r.status_code, 200, r.get_json())
        shot = self._shot_by_id(pid, shot_id)
        self.assertEqual(shot["active_image_version_id"], shot["image_versions"][0]["asset_version_id"])

    def test_wb_put_reorder_keeps_identity(self):
        """分鏡重排後仍以 shot_id 對應（不靠陣列位置）。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "p1"), self._shot(2, "p2")])
        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        a, b = ss["shots"]
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"shots": [b, a], "rev": ss["rev"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        shots = self.store.load_project(pid)["workbench"]["sessions"][sid]["shots"]
        self.assertEqual(shots[0]["shot_id"], b["shot_id"])
        self.assertEqual(shots[0]["title"], b["title"])
        self.assertEqual(shots[1]["shot_id"], a["shot_id"])
        self.assertEqual(shots[1]["title"], a["title"])

    def test_wb_put_new_shot_gets_fresh_id(self):
        """新增分鏡（無 shot_id）→ server 建新 ID，且不與既有重複。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "p1")])
        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"] + [self._shot(2, "p2")]
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"shots": shots, "rev": ss["rev"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        shots2 = self.store.load_project(pid)["workbench"]["sessions"][sid]["shots"]
        self.assertEqual(len(shots2), 2)
        self.assertTrue(str(shots2[1]["shot_id"]).startswith("sh_"))
        self.assertNotEqual(shots2[0]["shot_id"], shots2[1]["shot_id"])

    def test_wb_put_duplicate_shot_id_rejected(self):
        """同批次重複 shot_id → 400。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "p1")])
        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        sid_val = ss["shots"][0]["shot_id"]
        dup = [dict(self._shot(1, "p1"), shot_id=sid_val),
               dict(self._shot(2, "p2"), shot_id=sid_val)]
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"shots": dup, "rev": ss["rev"]}, headers=H)
        self.assertEqual(r.status_code, 400, r.get_json())

    def test_wb_put_forged_shot_id_rejected(self):
        """不存在的 shot_id（合法格式）→ 400；非法格式 → 400。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "p1")])
        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        unknown = [dict(self._shot(1, "p1"), shot_id="sh_" + "f" * 12)]
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"shots": unknown, "rev": ss["rev"]}, headers=H)
        self.assertEqual(r.status_code, 400, r.get_json())
        bad = [dict(self._shot(1, "p1"), shot_id="forged")]
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"shots": bad, "rev": ss["rev"]}, headers=H)
        self.assertEqual(r.status_code, 400, r.get_json())

    def test_wb_put_cannot_forge_managed_fields(self):
        """F03 WB PUT 忽略 client 送來的 managed 欄位（image/video/*_versions/active_*）。"""
        pid, sid, shot, nid = self._setup("image")
        shot_id = shot["shot_id"]
        self._gen(pid, nid, "image", "x.png", "g1")
        self._adopt(pid, nid, "image", shot_id, self._rev(pid))

        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        shots = ss["shots"]
        shots[0]["image"] = "forged.png"
        shots[0]["video"] = "forged.mp4"
        shots[0]["image_versions"] = []
        shots[0]["video_versions"] = [{"asset_version_id": "av_forged", "file": "f.mp4"}]
        shots[0]["active_image_version_id"] = None
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}",
                            json={"shots": shots, "rev": ss["rev"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        shot2 = self._shot_by_id(pid, shot_id)
        self.assertEqual(shot2["image"], "x.png")                        # 保留正式素材
        self.assertIsNone(shot2.get("video"))                            # 無法偽造影片
        self.assertEqual(len(shot2["image_versions"]), 1)                # 無法清空版本
        self.assertEqual(shot2["image_versions"][0]["file"], "x.png")
        self.assertEqual(shot2["active_image_version_id"], shot2["image_versions"][0]["asset_version_id"])
        self.assertEqual(shot2["video_versions"], [])

    def test_stale_job_completion_does_not_overwrite(self):
        """F06 舊 job 完成回呼（job_id 不符）不覆蓋已接手的新 job。"""
        pid, sid, shot, nid = self._setup("video")
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        node["job_id"] = "job_new"
        node["ran"] = {"generation_id": "g_new"}
        node["status"] = "running"
        self.store.save_project(plan, create=True)
        self.appmod._canvas_job_finish({
            "id": "job_old", "project_id": pid, "node_id": nid,
            "generation_id": "g_old", "state": "succeeded",
            "video": "stale.mp4", "video_url": f"/media/{pid}/stale.mp4",
        })
        node2 = next(n for n in self.store.load_project(pid)["canvas"]["nodes"] if n["id"] == nid)
        self.assertEqual(node2["job_id"], "job_new")
        self.assertEqual(node2["status"], "running")
        self.assertIsNone(node2.get("output"))

    def test_stale_job_completion_generation_mismatch(self):
        """F06 舊 job 完成回呼（generation_id 不符）不覆蓋。"""
        pid, sid, shot, nid = self._setup("video")
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        node["job_id"] = "job_x"
        node["ran"] = {"generation_id": "g_new"}
        node["status"] = "running"
        self.store.save_project(plan, create=True)
        self.appmod._canvas_job_finish({
            "id": "job_x", "project_id": pid, "node_id": nid,
            "generation_id": "g_old", "state": "succeeded",
            "video": "stale.mp4", "video_url": f"/media/{pid}/stale.mp4",
        })
        node2 = next(n for n in self.store.load_project(pid)["canvas"]["nodes"] if n["id"] == nid)
        self.assertEqual(node2["status"], "running")
        self.assertIsNone(node2.get("output"))

    def test_job_finish_writes_matching_job(self):
        """F06 對應的 job 完成仍正常寫回成果。"""
        pid, sid, shot, nid = self._setup("video")
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        node["job_id"] = "job_x"
        node["ran"] = {"generation_id": "g_x"}
        node["status"] = "running"
        self.store.save_project(plan, create=True)
        self.appmod._canvas_job_finish({
            "id": "job_x", "project_id": pid, "node_id": nid,
            "generation_id": "g_x", "state": "succeeded",
            "video": "ok.mp4", "video_url": f"/media/{pid}/ok.mp4",
            "provider": "volcano", "model": "m",
        })
        node2 = next(n for n in self.store.load_project(pid)["canvas"]["nodes"] if n["id"] == nid)
        self.assertEqual(node2["status"], "done")
        self.assertEqual(node2["output"]["file"], "ok.mp4")
        self.assertIsNone(node2["job_id"])

    def test_job_finish_writes_generation_snapshot(self):
        """F05 影片 job 的 generation 快照在完成時寫回 output。"""
        pid, sid, shot, nid = self._setup("video")
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        node["job_id"] = "job_x"
        node["ran"] = {"generation_id": "g_x"}
        node["status"] = "running"
        self.store.save_project(plan, create=True)
        gen = {"provider": "minimax", "model": "h3", "prompt": "vid-prompt", "negative": "",
               "params": {}, "source_asset_version_ids": ["g_first"], "source_job_id": "job_x"}
        self.appmod._canvas_job_finish({
            "id": "job_x", "project_id": pid, "node_id": nid,
            "generation_id": "g_x", "state": "succeeded",
            "video": "ok.mp4", "video_url": f"/media/{pid}/ok.mp4",
            "provider": "minimax", "model": "h3", "generation": gen,
        })
        node2 = next(n for n in self.store.load_project(pid)["canvas"]["nodes"] if n["id"] == nid)
        self.assertEqual(node2["output"]["generation"], gen)

    def test_adopt_uses_generation_snapshot_not_current_node(self):
        """F05 採用 metadata 來自生成快照，不取可變的 node.prompt/model/negative/params。"""
        pid = self._project()
        sid = self._session(pid, [self._shot(1, "p1")])
        self._to_project(pid, sid)
        plan = self.store.load_project(pid)
        shot = plan["workbench"]["sessions"][sid]["shots"][0]
        nid = next(n["id"] for n in plan["canvas"]["nodes"] if n["kind"] == "image")
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        (self.store.media_dir(pid) / "snap.png").write_bytes(b"\x89PNG-fake")
        node["status"] = "done"
        node["prompt"] = "current-prompt"        # 可變欄位，應被忽略
        node["model"] = "current|model"
        node["negative"] = "current-negative"
        node["params"] = {"ratio": "1:1"}
        node["output"] = {
            "type": "image", "file": "snap.png", "url": f"/media/{pid}/snap.png",
            "generation_id": "g1",
            "generation": {"provider": "volcano", "model": "snap-model", "prompt": "snap-prompt",
                           "negative": "", "params": {"ratio": "16:9"}, "source_asset_version_ids": [],
                           "source_job_id": None},
        }
        node["ran"] = {"provider": "volcano", "model": "m", "generation_id": "g1"}
        self.store.save_project(plan, create=True)
        r = self._adopt(pid, nid, "image", shot["shot_id"], self._rev(pid))
        self.assertEqual(r.status_code, 200, r.get_json())
        v = self._shot_by_id(pid, shot["shot_id"])["image_versions"][0]
        self.assertEqual(v["prompt"], "snap-prompt")
        self.assertEqual(v["model"], "snap-model")
        self.assertEqual(v["negative"], "")
        self.assertEqual(v["params"], {"ratio": "16:9"})

    def test_adopt_rejects_non_success_node(self):
        """F07 節點非 done（error）不可採用。"""
        pid, sid, shot, nid = self._setup("image")
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        (self.store.media_dir(pid) / "x.png").write_bytes(b"\x89PNG-fake")
        node["output"] = {"type": "image", "file": "x.png", "url": f"/media/{pid}/x.png"}
        node["ran"] = {"generation_id": "g1"}
        node["status"] = "error"
        self.store.save_project(plan, create=True)
        r = self._adopt(pid, nid, "image", shot["shot_id"], self._rev(pid))
        self.assertEqual(r.status_code, 400)
        self.assertIn("尚未成功", r.get_json()["error"])

    def test_adopt_rejects_missing_generation(self):
        """F07 缺 generation_id（無生成來源）不可採用，不隨機捏造。"""
        pid, sid, shot, nid = self._setup("image")
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        (self.store.media_dir(pid) / "x.png").write_bytes(b"\x89PNG-fake")
        node["output"] = {"type": "image", "file": "x.png", "url": f"/media/{pid}/x.png"}
        node["ran"] = {"provider": "volcano", "model": "m"}  # 無 generation_id
        node["status"] = "done"
        self.store.save_project(plan, create=True)
        r = self._adopt(pid, nid, "image", shot["shot_id"], self._rev(pid))
        self.assertEqual(r.status_code, 400)
        self.assertIn("生成來源", r.get_json()["error"])

    def test_adopt_rejects_missing_media_file(self):
        """F07 輸出檔不存在於本專案媒體根不可採用。"""
        pid, sid, shot, nid = self._setup("image")
        plan = self.store.load_project(pid)
        node = next(n for n in plan["canvas"]["nodes"] if n["id"] == nid)
        node["output"] = {"type": "image", "file": "ghost.png", "url": f"/media/{pid}/ghost.png"}
        node["ran"] = {"generation_id": "g1"}
        node["status"] = "done"
        self.store.save_project(plan, create=True)  # 不寫檔案
        r = self._adopt(pid, nid, "image", shot["shot_id"], self._rev(pid))
        self.assertEqual(r.status_code, 400)
        self.assertIn("素材不屬於", r.get_json()["error"])

    def test_video_sources_only_used(self):
        """F10 影片來源只記實際使用的圖片（i2v 首幀一張；t2v 空）。"""
        canvas = {
            "nodes": [
                {"id": "N1", "output": {"type": "image", "file": "a.png", "generation_id": "g1"},
                 "ran": {"generation_id": "g1"}},
                {"id": "N2", "output": {"type": "image", "file": "b.png", "generation_id": "g2"},
                 "ran": {"generation_id": "g2"}},
                {"id": "N3", "kind": "video"},
            ],
            "edges": [{"from": "N1", "to": "N3"}, {"from": "N2", "to": "N3"}],
        }
        self.assertEqual(self.appmod._canvas_video_sources(canvas, "N3", "i2v"), ["g1"])
        self.assertEqual(self.appmod._canvas_video_sources(canvas, "N3", "t2v"), [])


if __name__ == "__main__":
    unittest.main()
