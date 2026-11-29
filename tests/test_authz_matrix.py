"""D16c：S2 授權矩陣測試（設計 docs/design/s2-workspace-ownership.md §7c/§11）。

四帳號：A=owner（T1 團隊）、B=editor、C=viewer、D=非成員；A/B 各有 personal。
涵蓋：嚴格 404（D34：狀態碼＋body 一致）、角色分流 403、建立者維度（job cancel／
voice 使用）、hard delete、to-project 目標授權、reset-notice ack（self、版本 CAS）。
環境：隔離 PG（TEST_DATABASE_URL）；不啟真 server、不碰 35350。
"""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"


def _tmp_data():
    import tempfile

    d = Path(tempfile.mkdtemp(prefix="reach-matrix-"))
    (d / "projects").mkdir()
    (d / "jobs").mkdir()
    (d / "media").mkdir()
    return d


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class AuthzMatrixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data),
        })
        cls._env.start()
        from reach_video.iam import db
        import app as appmod
        from reach_video import config, store, voices

        cls.db = db
        cls.appmod = appmod
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        cls.wsmod = __import__("reach_video.workspace", fromlist=["x"])
        # config.DATA 是 import 時綁定；discover 中 app 可能先被其他模組以預設 data/ import
        # → 直接 patch 各模組的指名綁定（與 test_adopt 的 store patch 同手法）
        cls._paths = mock.patch.multiple(
            appmod, DATA=cls._data, PROJECTS=cls._data / "projects")
        cls._paths.start()
        cls._store_paths = mock.patch.multiple(
            store, PROJECTS=cls._data / "projects",
            JOBS=cls._data / "jobs", MEDIA=cls._data / "media")
        cls._store_paths.start()
        cls._voice_paths = mock.patch.object(voices, "DATA", cls._data)
        cls._voice_paths.start()
        db.migrate()
        # 缺政策宣告 → 直接失敗（D16a）
        appmod.ws.verify_route_declarations(appmod.app)
        # D16a：每條非白名單路由都必須有政策（verify 已驗）；統計未覆蓋工廠的路由
        cls.declared = dict(appmod.ws.POLICIES)

    @classmethod
    def tearDownClass(cls):
        cls._voice_paths.stop()
        cls._store_paths.stop()
        cls._paths.stop()
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
        for p in (self._data / "projects").glob("*.json"):
            p.unlink()
        for p in (self._data / "jobs").glob("*.json"):
            p.unlink()
        self.http = self.appmod.iam_http
        self.http._attempts.clear()
        self.c = self.appmod.app.test_client()
        # A：owner（有 T1 團隊）；B：editor；C：viewer；D：非成員（僅 personal）
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        self.uid = {"A": self.a["id"]}
        self.personal = {}
        for name, email in (("B", "b@example.com"), ("C", "c@example.com"), ("D", "d@example.com")):
            inv = self.service.create_invitation(self.a | {"system_role": "owner"}, email, "member")
            u = self.service.redeem(inv["token"], PW)
            self.uid[name] = u["id"]
        # 登入（同時確保 personal workspace）
        self.clients = {}
        for name, email in (("A", "a@example.com"), ("B", "b@example.com"),
                            ("C", "c@example.com"), ("D", "d@example.com")):
            c = self.appmod.app.test_client()
            r = c.post("/api/auth/login", json={"email": email, "password": PW}, headers=H)
            assert r.status_code == 200, r.get_json()
            self.clients[name] = c
            with self.db.tx() as cur:
                cur.execute(
                    "SELECT w.id FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id "
                    "WHERE m.user_id=%s AND w.type='personal'", (self.uid[name],))
                row = cur.fetchone()
                self.personal[name] = row["id"]
        # T1 團隊：A=owner、B=editor、C=viewer、D 非成員（S2b 前先以 fixture 直接建）
        with self.db.tx() as cur:
            cur.execute(
                "INSERT INTO workspaces (type, name, created_by) VALUES ('team', 'T1', %s) RETURNING id",
                (self.uid["A"],))
            self.team = cur.fetchone()["id"]
            for name, role in (("A", "owner"), ("B", "editor"), ("C", "viewer")):
                cur.execute(
                    "INSERT INTO workspace_members (workspace_id, user_id, role) VALUES (%s, %s, %s)",
                    (self.team, self.uid[name], role))

    # ------------------------------------------------------------- helpers
    def login_as(self, name):
        c = self.clients[name]
        return c

    def mk_project(self, name, wid=None):
        c = self.clients[name]
        body = {"idea": "雨夜紙鶴", "title": f"P-{name}"}
        if wid:
            body["workspace_id"] = wid
        r = c.post("/api/projects", json=body, headers=H)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["plan"]

    def team_project(self):
        """A 建立 team 專案（直接寫檔指 workspace，模擬 S2b 後的狀態）。"""
        c = self.clients["A"]
        r = c.post("/api/projects", json={"idea": "團隊專案", "workspace_id": self.team}, headers=H)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["plan"]

    # ------------------------------------------------------------- personal 隔離
    def test_personal_isolation_between_users(self):
        pa = self.mk_project("A")  # A personal
        for name in ("B", "C", "D"):
            r = self.clients[name].get(f"/api/projects/{pa['id']}", headers=H)
            self.assertEqual(r.status_code, 404, name)
            body = r.get_json()
            self.assertEqual(body, {"error": "找不到專案"}, f"404 body 須一致（{name}）")
        lists = {n: self.clients[n].get("/api/projects", headers=H).get_json()["projects"]
                 for n in ("A", "B")}
        self.assertEqual([p["id"] for p in lists["A"]], [pa["id"]])
        self.assertEqual(lists["B"], [], "B 不可見 A 的 personal 專案")

    def test_not_found_body_matches_missing_resource(self):
        """D34：非成員 404 與「資源不存在」的狀態碼＋body 完全一致。"""
        mk = self.mk_project("A")
        r_member_denied = self.clients["B"].get(f"/api/projects/{mk['id']}", headers=H)
        r_missing = self.clients["B"].get("/api/projects/000000000000", headers=H)
        self.assertEqual(r_member_denied.status_code, r_missing.status_code)
        self.assertEqual(r_member_denied.get_json(), r_missing.get_json())

    # ------------------------------------------------------------- team 角色
    def test_team_roles_matrix(self):
        tp = self.team_project()
        pid = tp["id"]
        # D（非成員）→ 404；C（viewer）讀 ✓ 寫 403；B（editor）寫 ✓ 刪 403；A 全 ✓
        self.assertEqual(self.clients["D"].get(f"/api/projects/{pid}", headers=H).status_code, 404)
        self.assertEqual(self.clients["C"].get(f"/api/projects/{pid}", headers=H).status_code, 200)
        w = self.clients["C"].patch(f"/api/projects/{pid}/shots/S01",
                                    json={"desc": "x"}, headers=H)
        self.assertEqual(w.status_code, 403, "viewer 寫 → 403")
        w = self.clients["B"].patch(f"/api/projects/{pid}/shots/S01",
                                    json={"desc": "editor 改"}, headers=H)
        self.assertEqual(w.status_code, 200, "editor 寫 → ✓")
        d = self.clients["B"].delete(f"/api/projects/{pid}", headers=H)
        self.assertEqual(d.status_code, 403, "editor 刪 → 403")
        # 建立者維度（§7c）：job cancel——發起者本人 ✓、同 workspace 他人 403
        job = {"id": "abcd1234ef01", "kind": "video", "provider": "volcano",
               "project_id": pid, "shot_id": "S01", "task_id": "t-1",
               "state": "queued", "created_at": "2026-11-30 00:00:00",
               "created_by": self.uid["B"]}
        (self._data / "jobs" / f"{job['id']}.json").write_text(json.dumps(job), encoding="utf-8")
        cancel_by_a = self.clients["A"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
        self.assertEqual(cancel_by_a.status_code, 403, "owner 取消他人 job → 403")
        cancel_by_b = self.clients["B"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
        self.assertEqual(cancel_by_b.status_code, 200, "發起者取消 → ✓")
        self.assertEqual(cancel_by_b.get_json()["job"]["state"], "cancelled")
        cancel_by_d = self.clients["D"].post(f"/api/projects/{pid}/jobs/{job['id']}/cancel", headers=H)
        self.assertEqual(cancel_by_d.status_code, 404, "非成員 → 404")

    # ------------------------------------------------------------- hard delete
    def test_hard_delete_removes_project_jobs_media(self):
        tp = self.team_project()
        pid = tp["id"]
        job = {"id": "abcd1234ef02", "kind": "video", "provider": "volcano",
               "project_id": pid, "shot_id": "S01", "task_id": "t-2",
               "state": "queued", "created_at": "2026-11-30 00:00:00",
               "created_by": self.uid["A"]}
        (self._data / "jobs" / f"{job['id']}.json").write_text(json.dumps(job), encoding="utf-8")
        d = self.clients["B"].delete(f"/api/projects/{pid}", headers=H)
        self.assertEqual(d.status_code, 403, "editor 刪 → 403")
        d = self.clients["D"].delete(f"/api/projects/{pid}", headers=H)
        self.assertEqual(d.status_code, 404, "非成員刪 → 404")
        d = self.clients["A"].delete(f"/api/projects/{pid}", headers=H)
        self.assertEqual(d.status_code, 200, "owner 刪 → ✓")
        self.assertFalse((self._data / "projects" / f"{pid}.json").exists(), "專案檔已刪")
        self.assertFalse((self._data / "jobs" / f"{job['id']}.json").exists(), "job 檔一併刪")
        # 刪後 job 一併 404（含對原成員）
        self.assertEqual(self.clients["A"].get(f"/api/jobs/{job['id']}", headers=H).status_code, 404)

    # ------------------------------------------------------------- to-project 目標授權
    def test_to_project_target_authorization(self):
        src = self.team_project()  # 來源在 T1：C（viewer）可 read、D 不可
        sid = self.clients["A"].post(f"/api/projects/{src['id']}/workbench",
                                     json={"title": "s"}, headers=H).get_json()["session"]["id"]
        tp = self.team_project()
        # D（來源非成員）→ 404；C（來源 viewer 可讀、對目標僅 viewer）→ 403
        r = self.clients["D"].post(f"/api/projects/{src['id']}/workbench/{sid}/to-project/preview",
                                   json={"mode": "other", "target_project_id": tp["id"]}, headers=H)
        self.assertEqual(r.status_code, 404, "來源非成員 → 404")
        r = self.clients["C"].post(f"/api/projects/{src['id']}/workbench/{sid}/to-project/preview",
                                   json={"mode": "other", "target_project_id": tp["id"]}, headers=H)
        self.assertEqual(r.status_code, 403, "來源 read ✓＋目標 write ✗（viewer）→ 403")

    # ------------------------------------------------------------- D28 reset-notice
    def test_reset_notice_ack_self_and_version_cas(self):
        m = self.uid["B"]
        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "n1@example.com", "member")
        self.service.create_reset(self.a | {"system_role": "owner"}, m)
        # B 原本 session 已被撤銷 → 重新登入帶 reset_notice
        c = self.appmod.app.test_client()
        r = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        user = r.get_json()["user"]
        self.assertIn("reset_notice", user, "重設後登入必須帶提示")
        nid = user["reset_notice"]["id"]
        # 未 ack 前重複登入仍帶
        r2 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        self.assertIn("reset_notice", r2.get_json()["user"])
        # R2 reset 覆寫並撤銷 B 的全部 session（D28 b）→ B 須重新登入
        self.service.create_reset(self.a | {"system_role": "owner"}, m)
        c = self.appmod.app.test_client()
        r3 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        self.assertEqual(r3.status_code, 200)
        cur_notice = r3.get_json()["user"]["reset_notice"]
        # R1 的延遲 ack（用舊 id）→ 409、不清除 R2
        stale = c.post("/api/auth/reset-notice-ack", json={"id": nid}, headers=H)
        self.assertEqual(stale.status_code, 409, "舊版本 ack → 409 notice_superseded")
        # 他人（A，admin）不可替 B ack → 403；未登入 → 401
        ra = self.clients["A"].post("/api/auth/reset-notice-ack", json={"id": cur_notice["id"]}, headers=H)
        self.assertEqual(ra.status_code, 403, "ack 為 self 動作（D35）：非本人 → 403")
        # 本體 ack → 清除、且不再出現
        ok = c.post("/api/auth/reset-notice-ack", json={"id": cur_notice["id"]}, headers=H)
        self.assertEqual(ok.status_code, 200)
        r4 = c.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        self.assertNotIn("reset_notice", r4.get_json()["user"])

    # ------------------------------------------------------------- D16a 覆蓋統計
    def test_every_nonpublic_route_has_policy(self):
        """矩陣健全性：REQUIREMENTS 非空、白名單路由數符合 §13（95 條含 static）。"""
        app = self.appmod.app
        rules = list(app.url_map.iter_rules())
        self.assertEqual(len(rules), 98, "路由總數（95＋DELETE/cancel/reset-ack 3 條新契約）")
        policies = set(self.declared.values())
        for need in ("project:read", "project:write", "project:delete", "system:admin", "self"):
            self.assertIn(need, policies)


if __name__ == "__main__":
    unittest.main()
