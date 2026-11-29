"""Skill 工作台 API 測試：to-project 搬移／複製、重新命名、list 形狀（Flask test_client，資料落在 tmp）。"""
import json
import os
import tempfile
import unittest
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}
SHOTS = [
    {"title": "開場", "seconds": 5, "desc": "空拍城市", "camera": "航拍推進", "prompt": "aerial city, cinematic", "negative": "", "motion": "slow push in"},
    {"title": "主角", "seconds": 6, "desc": "主角回頭", "camera": "手持跟拍", "prompt": "close-up portrait", "negative": "blurry", "motion": "handheld"},
]


class WorkbenchApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import store
        cls.store = store
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_wb_test_")
        self.p = mock.patch.multiple(self.store, PROJECTS=self.store.Path(self.tmp, "projects"), MEDIA=self.store.Path(self.tmp, "media"))
        self.p.start()
        self.addCleanup(self.p.stop)

    def _project(self, title):
        r = self.client.post("/api/projects", json={"idea": "測試", "title": title}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["plan"]

    def _session(self, pid, title="自由創作"):
        r = self.client.post(f"/api/projects/{pid}/workbench", json={"title": title}, headers=H)
        self.assertEqual(r.status_code, 200)
        return r.get_json()["session"]

    def _with_shots(self, pid, sid):
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"shots": SHOTS, "script": "# 測試劇本\n開場白"}, headers=H)
        self.assertEqual(r.status_code, 200)
        return r.get_json()["session"]

    def test_move_to_project_explicit_move(self):
        src = self._project("來源專案")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "new", "title": "新專案A", "move": True}, headers=H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(body["created"])
        self.assertTrue(body["moved"])  # 明確 move=true → 搬移
        new = self.client.get(f"/api/projects/{body['pid']}", headers=H).get_json()["plan"]
        self.assertIn(sid, new["workbench"]["sessions"])  # 對話搬到新專案
        self.assertEqual(len(new["shots"]), 2)
        self.assertEqual(new["script"]["source"], "workbench")
        old = self.client.get(f"/api/projects/{pid}/workbench", headers=H).get_json()["sessions"]
        self.assertNotIn(sid, [s["id"] for s in old])  # 原專案 session 已消失

    def test_new_project_default_is_copy(self):
        src = self._project("來源專案N")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "new", "title": "新專案N"}, headers=H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(body["created"])
        self.assertFalse(body["moved"])  # 不帶 move/copy → 安全複製優先（新預設）
        new = self.client.get(f"/api/projects/{body['pid']}", headers=H).get_json()["plan"]
        self.assertEqual(len(new["shots"]), 2)
        old = self.client.get(f"/api/projects/{pid}/workbench", headers=H).get_json()["sessions"]
        self.assertIn(sid, [s["id"] for s in old])  # 原專案 session 保留

    def test_copy_to_project_keeps_source(self):
        src = self._project("來源專案B")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "new", "title": "新專案B", "copy": True}, headers=H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(body["created"])
        self.assertFalse(body["moved"])  # copy=true → 原專案保留
        new = self.client.get(f"/api/projects/{body['pid']}", headers=H).get_json()["plan"]
        self.assertEqual(len(new["shots"]), 2)
        old = self.client.get(f"/api/projects/{pid}/workbench", headers=H).get_json()["sessions"]
        self.assertIn(sid, [s["id"] for s in old])  # 原專案 session 仍在

    def test_document_registered_and_status_transitions(self):
        src = self._project("狀態S")
        pid, sid = src["id"], self._session(src["id"])["id"]
        # 建立即登錄文件：document_id/revision/status
        got = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        doc = got["document"]
        self.assertTrue(doc["document_id"])
        self.assertEqual(doc["revision"], 1)
        self.assertEqual(doc["status"], "DRAFT")
        self.assertEqual(doc["project_id"], pid)
        # 內容編輯不改變草稿狀態
        self._with_shots(pid, sid)
        got = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        self.assertEqual(got["document"]["status"], "DRAFT")
        # 核准 → revision 遞增並蓋核准戳記
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"status": "APPROVED"}, headers=H)
        self.assertEqual(r.status_code, 200)
        doc = r.get_json()["session"]["document"]
        self.assertEqual(doc["status"], "APPROVED")
        self.assertEqual(doc["revision"], 2)
        self.assertEqual(doc["approved_revision"], 2)
        self.assertTrue(doc.get("approved_at"))
        self.assertIn("approved_by", doc)
        # 核准後再編輯內容 → 退回草稿，revision 不變
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"script": "# 改動"}, headers=H)
        doc = r.get_json()["session"]["document"]
        self.assertEqual(doc["status"], "DRAFT")
        self.assertEqual(doc["revision"], 2)
        # 中間狀態不 bump revision
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"status": "IN_REVIEW"}, headers=H)
        doc = r.get_json()["session"]["document"]
        self.assertEqual(doc["status"], "IN_REVIEW")
        self.assertEqual(doc["revision"], 2)
        # SUPERSEDED 可直接設定
        r = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"status": "SUPERSEDED"}, headers=H)
        self.assertEqual(r.get_json()["session"]["document"]["status"], "SUPERSEDED")

    def test_current_mode_appends_and_is_idempotent(self):
        src = self._project("目前畫布C")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "current"}, headers=H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertFalse(body["created"])
        self.assertEqual(body["shots"], 2)
        self.assertEqual(len(body["node_ids"]), 4)  # 2 鏡 → 4 個「圖片/影片」節點
        plan = self.client.get(f"/api/projects/{pid}", headers=H).get_json()["plan"]
        self.assertEqual(len(plan["canvas"]["nodes"]), 5)  # 4 + 1 合成節點
        # 同一文件同一版本重送 → 略過
        r2 = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "current"}, headers=H)
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.get_json()["already"])
        self.assertEqual(r2.get_json()["shots"], 0)
        plan = self.client.get(f"/api/projects/{pid}", headers=H).get_json()["plan"]
        self.assertEqual(len(plan["canvas"]["nodes"]), 5)  # 無重複新增

    def test_other_mode_copies_cross_project_and_idempotent(self):
        src = self._project("來源跨專案O")
        tgt = self._project("目標跨專案O")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                             json={"mode": "other", "target_project_id": tgt["id"]}, headers=H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertFalse(body["created"])
        self.assertTrue(body["cross_project"])
        self.assertEqual(body["shots"], 2)
        # 來源畫布不被更動，目標畫布取得節點
        src_plan = self.client.get(f"/api/projects/{pid}", headers=H).get_json()["plan"]
        self.assertNotIn("canvas", src_plan)  # 來源未動
        tgt_plan = self.client.get(f"/api/projects/{tgt['id']}", headers=H).get_json()["plan"]
        self.assertEqual(len(tgt_plan["canvas"]["nodes"]), 5)
        # 來源 session 仍在原專案（永不搬移）
        old = self.client.get(f"/api/projects/{pid}/workbench", headers=H).get_json()["sessions"]
        self.assertIn(sid, [s["id"] for s in old])
        # 重送 → 略過
        r2 = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                              json={"mode": "other", "target_project_id": tgt["id"]}, headers=H)
        self.assertTrue(r2.get_json()["already"])

    def test_other_mode_old_schema_source_is_idempotent(self):
        """舊 schema 來源（session 無 document/rev）直接跨專案送入兩次，不得重複建立節點。"""
        src = self._project("來源舊schema")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        tgt = self._project("目標舊schema")
        # 模擬舊資料：把來源 session 的 document 與 rev 從磁碟移除
        path = self.store.PROJECTS / f"{pid}.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        plan["workbench"]["sessions"][sid].pop("document", None)
        plan["workbench"]["sessions"][sid].pop("rev", None)
        path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        # 第一次：建立節點並把來源 document 惰性落盤
        r1 = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                              json={"mode": "other", "target_project_id": tgt["id"]}, headers=H)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.get_json()["shots"], 2)
        tgt_plan = self.client.get(f"/api/projects/{tgt['id']}", headers=H).get_json()["plan"]
        n = len(tgt_plan["canvas"]["nodes"])
        self.assertEqual(n, 5)
        # 第二次：冪等略過（來源 document 已持久化，_ingested 命中）
        r2 = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project",
                              json={"mode": "other", "target_project_id": tgt["id"]}, headers=H)
        self.assertTrue(r2.get_json()["already"])
        self.assertEqual(r2.get_json()["shots"], 0)
        tgt_plan2 = self.client.get(f"/api/projects/{tgt['id']}", headers=H).get_json()["plan"]
        self.assertEqual(len(tgt_plan2["canvas"]["nodes"]), n)  # 無重複
        # 來源 session 仍在原專案（不搬移）
        old = self.client.get(f"/api/projects/{pid}/workbench", headers=H).get_json()["sessions"]
        self.assertIn(sid, [s["id"] for s in old])

    def test_to_project_preview_shape(self):
        src = self._project("預覽P")
        tgt = self._project("預覽目標P")
        pid, sid = src["id"], self._session(src["id"])["id"]
        self._with_shots(pid, sid)
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project/preview", json={"mode": "current"}, headers=H)
        self.assertEqual(r.status_code, 200)
        p = r.get_json()["preview"]
        self.assertEqual(p["source"]["revision"], 1)
        self.assertEqual(p["source"]["shot_count"], 2)
        self.assertEqual(p["source"]["session_id"], sid)
        self.assertEqual(p["target"]["project_title"], "預覽P")
        self.assertEqual(p["new_nodes"], 5)
        self.assertEqual(p["updated_nodes"], 0)
        self.assertEqual(p["conflicts"], [])
        self.assertFalse(p["cross_project"])
        self.assertEqual(p["cost"], "費用未知")
        # other → 跨專案
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project/preview",
                             json={"mode": "other", "target_project_id": tgt["id"]}, headers=H)
        self.assertEqual(r.status_code, 200)
        p = r.get_json()["preview"]
        self.assertTrue(p["cross_project"])
        self.assertEqual(p["target"]["project_title"], "預覽目標P")
        # new → 跨專案 + 名稱 fallback
        r = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project/preview",
                             json={"mode": "new", "title": "全新"}, headers=H)
        self.assertEqual(r.status_code, 200)
        p = r.get_json()["preview"]
        self.assertTrue(p["cross_project"])
        self.assertEqual(p["target"]["project_title"], "全新")

    def test_to_project_without_shots_rejected(self):
        src = self._project("來源專案C")
        sid = self._session(src["id"])["id"]
        r = self.client.post(f"/api/projects/{src['id']}/workbench/{sid}/to-project", json={"mode": "new"}, headers=H)
        self.assertEqual(r.status_code, 400)

    def test_rename_title(self):
        src = self._project("來源專案D")
        sid = self._session(src["id"], "舊名")["id"]
        r = self.client.put(f"/api/projects/{src['id']}/workbench/{sid}", json={"title": "新作品名"}, headers=H)
        self.assertEqual(r.get_json()["session"]["title"], "新作品名")
        listing = self.client.get(f"/api/projects/{src['id']}/workbench", headers=H).get_json()["sessions"]
        self.assertEqual(listing[0]["title"], "新作品名")
        # 空字串不會清掉標題
        r = self.client.put(f"/api/projects/{src['id']}/workbench/{sid}", json={"title": ""}, headers=H)
        self.assertEqual(r.get_json()["session"]["title"], "新作品名")

    def test_put_conflict_rejects_stale_rev(self):
        src = self._project("衝突F")
        pid, sid = src["id"], self._session(src["id"])["id"]
        # 分頁 A 基於 rev 0 寫入 → 成功，rev 遞增為 1
        r1 = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"script": "# 版本一", "rev": 0}, headers=H)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.get_json()["session"]["rev"], 1)
        # 分頁 B 仍持舊 rev 0 → 409，且不覆寫
        r2 = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"script": "# 版本二", "rev": 0}, headers=H)
        self.assertEqual(r2.status_code, 409)
        self.assertTrue(r2.get_json()["conflict"])
        got = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        self.assertEqual(got["script"], "# 版本一")
        self.assertEqual(got["rev"], 1)
        # 持最新 rev 再寫 → 成功
        r3 = self.client.put(f"/api/projects/{pid}/workbench/{sid}", json={"script": "# 版本三", "rev": 1}, headers=H)
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r3.get_json()["session"]["rev"], 2)

    def test_list_shape(self):
        src = self._project("來源專案E")
        s = self._session(src["id"], "形狀檢查")
        self._with_shots(src["id"], s["id"])
        listing = self.client.get(f"/api/projects/{src['id']}/workbench", headers=H).get_json()["sessions"]
        self.assertEqual(listing[0]["id"], s["id"])
        for key in ("title", "skill", "skill_name", "updated", "shots", "has_script"):
            self.assertIn(key, listing[0])
        self.assertTrue(listing[0]["has_script"])
        self.assertEqual(listing[0]["shots"], 2)


if __name__ == "__main__":
    unittest.main()
