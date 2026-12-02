"""M3 REST 路由：對話／非同步 turn／proposal 套用／歷史 diff／事實確認／Skill stale／範本／from-legacy。

沿用 M1 REST 橋（/api/director/*）的授權（@ws.requires＋_director_principal）。
"""
import os
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"


def _tmp_data():
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="reach-m3-rest-"))
    for sub in ("projects", "jobs", "media", "director", "idempotency"):
        (d / sub).mkdir()
    return d


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class M3RestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data), "PAT_ENABLED": "true",
        })
        cls._env.start()
        from reach_video.iam import db
        cls.db = db
        cls.appmod = __import__("app", fromlist=["x"])
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        cls.svc = __import__("reach_video.services.director", fromlist=["x"])
        cls.wt = __import__("reach_video.services.wtemplates", fromlist=["x"])
        db.migrate()
        # M2C-02 後續：from-legacy 測試會直接 store.save_project——仿 test_m2c_oauth
        # 指名綁定隔離（config 在別的測試模組 import 時綁到 repo data/ 會吃到殘留檔）。
        from reach_video import store as _store
        cls._store_paths = mock.patch.multiple(
            _store, PROJECTS=cls._data / "projects", JOBS=cls._data / "jobs",
            MEDIA=cls._data / "media", DIRECTOR=cls._data / "director")
        cls._store_paths.start()
        import app as _appmod
        cls._app_paths = mock.patch.multiple(
            _appmod, DATA=cls._data, PROJECTS=cls._data / "projects")
        cls._app_paths.start()

    @classmethod
    def tearDownClass(cls):
        cls._app_paths.stop()
        cls._store_paths.stop()
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens RESTART IDENTITY CASCADE")
            cur.execute("TRUNCATE workspace_templates RESTART IDENTITY CASCADE")
            cur.execute("DELETE FROM workspace_members")
            cur.execute("DELETE FROM workspaces")
        for sub in ("projects", "director"):
            for p in (self._data / sub).rglob("*.json"):
                p.unlink()
        self.http = self.appmod.iam_http
        self.http._attempts.clear()  # 限流是模組級 60s 窗：前面的測試檔會吃滿 20/min
        self.c = self.appmod.app.test_client()
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        r = self.c.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()

    def _dp(self, title="M3 REST"):
        r = self.c.post("/api/director/projects", json={"title": title}, headers=H)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["project"]

    def test_conversation_and_turn_rest(self):
        dp = self._dp()
        r = self.c.post(f"/api/director/projects/{dp['id']}/conversations",
                        json={"title": "第一集"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        conv = r.get_json()["conversation"]
        self.assertEqual(conv["title"], "第一集")
        # 列表
        r = self.c.get(f"/api/director/projects/{dp['id']}/conversations", headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["active_conversation_id"], conv["id"])
        # start_turn（mock 模型）
        envelope = '{"response_type":"text","text":"REST 回覆"}'
        with mock.patch("reach_video.providers.chat", return_value=envelope):
            r = self.c.post(f"/api/director/projects/{dp['id']}/conversations/{conv['id']}/turns",
                            json={"text": "哈囉", "mode": "original"}, headers=H)
            self.assertEqual(r.status_code, 202, r.get_json())
            turn_id = r.get_json()["turn_id"]
            import time
            deadline = time.time() + 5
            status = None
            while time.time() < deadline:
                rr = self.c.get(f"/api/director/projects/{dp['id']}/conversations/{conv['id']}/turns/{turn_id}",
                                headers=H)
                status = rr.get_json()["turn"]["status"]
                if status in ("done", "failed"):
                    break
                time.sleep(0.05)
        self.assertEqual(status, "done")
        self.assertEqual(rr.get_json()["turn"]["response_type"], "text")
        # 訊息持久化
        r = self.c.get(f"/api/director/projects/{dp['id']}/conversations/{conv['id']}", headers=H)
        self.assertEqual([m["role"] for m in r.get_json()["conversation"]["messages"]],
                         ["user", "assistant"])
        # 不存在的 turn → 404
        r = self.c.get(f"/api/director/projects/{dp['id']}/conversations/{conv['id']}/turns/turn_ffffffffffff",
                       headers=H)
        self.assertEqual(r.status_code, 404)

    def test_history_diff_facts_skill_routes(self):
        dp = self._dp()
        r = self.c.put(f"/api/director/projects/{dp['id']}/entities/shots/sh_0123456789ab",
                       json={"title": "v1", "seconds": 5,
                             "provenance": {"kind": "fact", "source_refs": ["s1"]}}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self.c.put(f"/api/director/projects/{dp['id']}/entities/shots/sh_0123456789ab",
                       json={"title": "v2", "seconds": 8, "expected_revision": 0,
                             "provenance": {"kind": "fact", "source_refs": ["s1"]}}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        # 歷史
        r = self.c.get(f"/api/director/projects/{dp['id']}/history/shots/sh_0123456789ab", headers=H)
        self.assertEqual(r.status_code, 200)
        hist = r.get_json()["history"]
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0]["snapshot"]["title"], "v1")
        # diff（欄位級）
        r = self.c.get(f"/api/director/projects/{dp['id']}/diff/shots/sh_0123456789ab?rev_a=0",
                       headers=H)
        self.assertEqual(r.status_code, 200)
        diff = r.get_json()["diff"]
        fields = {d["field"]: d for d in diff}
        self.assertEqual(fields["title"]["old"], "v1")
        self.assertEqual(fields["title"]["new"], "v2")
        # 事實確認
        r = self.c.post(f"/api/director/projects/{dp['id']}/facts/shots/sh_0123456789ab/confirm",
                        json={"expected_revision": 1}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["entity"]["provenance"]["fact_confirmed"]["kind"], "fact")
        # skill stale
        r = self.c.get(f"/api/director/projects/{dp['id']}/skills/stale", headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["skill_refs"], [])

    def test_template_apply_character_create_update(self):
        """M3-r1 M3-08：範本套用角色——新增路徑移除來源 character_id/revision
        產生新 id（同範本連續套兩次 → 各一個角色）；更新路徑需 expected_revision（缺 → 422）。"""
        dp = self._dp()
        with self.db.tx() as cur:
            cur.execute("INSERT INTO workspaces (id,type,name,created_by) VALUES (%s,'team','FX2',%s)"
                        " ON CONFLICT (id) DO NOTHING", ("w_m3rest0002", self.a["id"]))
            cur.execute("INSERT INTO workspace_members (workspace_id,user_id,role)"
                        " VALUES (%s,%s,'owner') ON CONFLICT DO NOTHING",
                        ("w_m3rest0002", self.a["id"]))
        # 既有角色存成範本（帶 character_id/revision——模擬「以範本更新既有角色」的儲存）
        r = self.c.put(f"/api/director/projects/{dp['id']}/entities/characters/new",
                       json={"name": "小方", "description": "25 歲編劇"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        src = r.get_json()["entity"]
        r = self.c.post("/api/workspaces/w_m3rest0002/templates",
                        json={"kind": "character", "name": "主角範本",
                              "payload": {"name": "小方", "description": "25 歲編劇",
                                          "character_id": src["character_id"],
                                          "revision": src["revision"]}},
                        headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        tpl_id = r.get_json()["template"]["id"]
        # 新增路徑：同範本連續套用兩次 → 各新增一個角色（200、新 id）
        r1 = self.c.post(f"/api/templates/{tpl_id}/apply", json={"dp_id": dp["id"]}, headers=H)
        self.assertEqual(r1.status_code, 200, r1.get_json())
        r2 = self.c.post(f"/api/templates/{tpl_id}/apply", json={"dp_id": dp["id"]}, headers=H)
        self.assertEqual(r2.status_code, 200, r2.get_json())
        id1, id2 = r1.get_json()["character_id"], r2.get_json()["character_id"]
        self.assertNotEqual(id1, id2, "同範本重複套用必須各產生新角色")
        self.assertNotIn(id1, (src["character_id"],))
        self.assertNotIn(id2, (src["character_id"],))
        r = self.c.get(f"/api/director/projects/{dp['id']}/entities/characters", headers=H)
        ids = [e["character_id"] for e in r.get_json()["entities"]]
        self.assertEqual(len(ids), 3, "原角色＋兩個新角色")
        for e in r.get_json()["entities"]:
            if e["character_id"] in (id1, id2):
                self.assertEqual(e["provenance"]["origin"], "template")
        # 更新路徑：mode=update＋expected_revision → 更新來源角色（200）
        r3 = self.c.post(f"/api/templates/{tpl_id}/apply",
                         json={"dp_id": dp["id"], "mode": "update", "expected_revision": 0},
                         headers=H)
        self.assertEqual(r3.status_code, 200, r3.get_json())
        self.assertEqual(r3.get_json()["character_id"], src["character_id"])
        # 更新路徑缺 expected_revision → 422
        r4 = self.c.post(f"/api/templates/{tpl_id}/apply",
                         json={"dp_id": dp["id"], "mode": "update"}, headers=H)
        self.assertEqual(r4.status_code, 422, r4.get_json())

    def test_templates_routes_and_from_legacy(self):
        dp = self._dp()
        # workspace 憑證：先建 team workspace
        with self.db.tx() as cur:
            cur.execute("INSERT INTO workspaces (id,type,name,created_by) VALUES (%s,'team','FX',%s)"
                        " ON CONFLICT (id) DO NOTHING", ("w_m3rest0001", self.a["id"]))
            cur.execute("INSERT INTO workspace_members (workspace_id,user_id,role)"
                        " VALUES (%s,%s,'owner') ON CONFLICT DO NOTHING",
                        ("w_m3rest0001", self.a["id"]))
        r = self.c.post("/api/workspaces/w_m3rest0001/templates",
                        json={"kind": "character", "name": "主角", "payload": {"name": "小方"}},
                        headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        tpl_id = r.get_json()["template"]["id"]
        r = self.c.get("/api/workspaces/w_m3rest0001/templates", headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.get_json()["templates"]), 1)
        # apply
        r = self.c.post(f"/api/templates/{tpl_id}/apply", json={"dp_id": dp["id"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self.c.get(f"/api/director/projects/{dp['id']}/entities/characters", headers=H)
        self.assertEqual(r.get_json()["entities"][0]["provenance"]["origin"], "template")
        # delete
        r = self.c.delete(f"/api/templates/{tpl_id}", headers=H)
        self.assertEqual(r.status_code, 200)
        # from-legacy
        from reach_video import workspace as _ws
        pw_a = _ws.personal_workspace(self.a["id"])
        legacy = {"id": "c3a9c2d1e4", "name": "舊專案", "workspace_id": pw_a["id"],
                  "director": {"conversations": {
                      "conv_222222222222": {"id": "conv_222222222222", "title": "舊對話",
                                            "messages": [{"role": "user", "content": "hi"}]},
                  }, "active_conversation_id": "conv_222222222222",
                      "settings": {"mode": "original"}}}
        from reach_video import store
        with store.project_lock("c3a9c2d1e4"):
            store.save_project(legacy, create=True)
        r = self.c.post("/api/director/projects/from-legacy",
                        json={"pid": "c3a9c2d1e4", "conv_id": "conv_222222222222"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        dp_new = r.get_json()["project"]
        self.assertEqual(dp_new["migrated_from"]["pid"], "c3a9c2d1e4")
        # 冪等：再呼一次同一 dp
        r2 = self.c.post("/api/director/projects/from-legacy",
                         json={"pid": "c3a9c2d1e4", "conv_id": "conv_222222222222"}, headers=H)
        self.assertEqual(r2.get_json()["project"]["id"], dp_new["id"])

    def test_from_legacy_source_not_member_404_no_dp(self):
        """M2C-02 P1：來源 legacy 專案的 workspace 呼叫端不可 read → 404（不洩漏存在性），
        且不得建立任何 dp。"""
        from reach_video import store, workspace as _ws
        inv = self.service.create_invitation(self.a, "b@example.com", "member", ip="")
        b = self.service.redeem(inv["token"], PW, "B", ip="")
        pb = _ws.personal_workspace(b["id"])
        legacy = {"id": "c4a9c2d1e4", "name": "B 的舊專案", "workspace_id": pb["id"],
                  "director": {"conversations": {
                      "conv_333333333333": {"id": "conv_333333333333", "title": "B 的對話",
                                            "messages": [{"role": "user", "content": "hi"}]},
                  }, "active_conversation_id": "conv_333333333333",
                      "settings": {"mode": "original"}}}
        with store.project_lock("c4a9c2d1e4"):
            store.save_project(legacy, create=True)
        # A 未獲邀進 B 的個人工作區 → from-legacy 404
        r = self.c.post("/api/director/projects/from-legacy",
                        json={"pid": "c4a9c2d1e4", "conv_id": "conv_333333333333"}, headers=H)
        self.assertEqual(r.status_code, 404, r.get_json())
        # 未建立任何 dp（資料目錄內無任何 DirectorProject）
        self.assertEqual([p.name for p in (self._data / "director").glob("*.json")], [])

    def _login_as(self, email):
        c = self.appmod.app.test_client()
        r = c.post("/api/auth/login", json={"email": email, "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()
        return c

    def _legacy_fixture(self, pid, workspace_id, title="舊專案", conv_id="conv_444444444444"):
        """可觸發惰性遷移的 legacy 專案檔（缺 rev → load_project 會落盤）。"""
        import json as _json
        from reach_video import store
        legacy = {"id": pid, "name": title, "workspace_id": workspace_id,
                  "director": {"conversations": {
                      conv_id: {"id": conv_id, "title": "舊對話",
                                "messages": [{"role": "user", "content": "hi"}]},
                  }, "active_conversation_id": conv_id,
                      "settings": {"mode": "original"}}}
        with store.project_lock(pid):
            (store.PROJECTS / f"{store._safe(pid)}.json").write_text(
                _json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
        return conv_id

    def _file_state(self, pid):
        import hashlib
        from reach_video import store
        p = store.PROJECTS / f"{store._safe(pid)}.json"
        b = p.read_bytes()
        return p.stat().st_mtime_ns, hashlib.sha256(b).hexdigest()

    def test_from_legacy_auth_precedes_side_effects(self):
        """M3-r1 A：授權先於一切副作用——非成員 404 且來源檔零異動、未建立 dp；
        冪等重送在來源授權撤銷後也是 404。"""
        import json as _json
        from reach_video import store
        # team workspace T（A=owner）
        with self.db.tx() as cur:
            cur.execute("INSERT INTO workspaces (id,type,name,created_by) VALUES (%s,'team','T',%s)"
                        " ON CONFLICT (id) DO NOTHING", ("w_m3r1auth01", self.a["id"]))
            cur.execute("INSERT INTO workspace_members (workspace_id,user_id,role)"
                        " VALUES (%s,%s,'owner') ON CONFLICT DO NOTHING",
                        ("w_m3r1auth01", self.a["id"]))
        # 帳號 b（尚無 T 成員資格）＝非成員
        inv = self.service.create_invitation(self.a, "b@example.com", "member", ip="")
        self.service.redeem(inv["token"], PW, "B", ip="")
        # 可遷移 legacy 檔在 T
        conv_id = self._legacy_fixture("c5a9c2d1e4", "w_m3r1auth01")
        st0 = self._file_state("c5a9c2d1e4")
        # 非成員 b → 404，且來源檔 mtime／內容完全不變、未建立 dp
        cb = self._login_as("b@example.com")
        r = cb.post("/api/director/projects/from-legacy",
                    json={"pid": "c5a9c2d1e4", "conv_id": conv_id}, headers=H)
        self.assertEqual(r.status_code, 404, r.get_json())
        self.assertEqual(self._file_state("c5a9c2d1e4"), st0, "來源檔不得被惰性遷移落盤")
        self.assertEqual([p.name for p in (self._data / "director").glob("*.json")], [])
        # b 加入 T（editor）→ 升級成功（dp 建在 b 的個人工作區）
        with self.db.tx() as cur:
            cur.execute("INSERT INTO workspace_members (workspace_id,user_id,role)"
                        " VALUES (%s,(SELECT id FROM users WHERE email='b@example.com'),'editor')"
                        " ON CONFLICT DO NOTHING", ("w_m3r1auth01",))
        r = cb.post("/api/director/projects/from-legacy",
                    json={"pid": "c5a9c2d1e4", "conv_id": conv_id}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        dp_id = r.get_json()["project"]["id"]
        # 撤銷 b 的 T 成員資格 → 冪等重送（同 pid+conv_id）也必 404
        with self.db.tx() as cur:
            cur.execute("DELETE FROM workspace_members WHERE workspace_id=%s"
                        " AND user_id=(SELECT id FROM users WHERE email='b@example.com')",
                        ("w_m3r1auth01",))
        r = cb.post("/api/director/projects/from-legacy",
                    json={"pid": "c5a9c2d1e4", "conv_id": conv_id}, headers=H)
        self.assertEqual(r.status_code, 404, r.get_json())


if __name__ == "__main__":
    unittest.main()
