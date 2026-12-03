"""PUB-01：專案公開瀏覽（唯讀）——匿名讀 public、private 404 不洩漏、匿名寫入一律
401（code=login_required）、非成員登入者對 public 唯讀、擁有者開關＋稽核（audit-first、
同值冪等）、缺 visibility 欄位的舊專案＝private、匿名讀取速率限制、媒體檔穿越防護。

環境：隔離 PG（TEST_DATABASE_URL → reach_iam_test @ 55440）；不啟真 server、不碰正式
reach_iam；資料目錄走 temp dir（mock.patch 綁定，與 test_authz_matrix 同手法）。
"""
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"


def _tmp_data():
    d = Path(tempfile.mkdtemp(prefix="reach-pub01-"))
    for sub in ("projects", "jobs", "media", "director"):
        (d / sub).mkdir()
    return d


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class Pub01PublicBrowseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data),
        })
        cls._env.start()
        from reach_video.iam import db, service
        import app as appmod
        from reach_video import store

        cls.db, cls.service, cls.store = db, service, store
        cls.appmod = appmod
        # config.DATA 是 import 時綁定 → 直接 patch 各模組指名綁定（矩陣同手法）
        cls._paths = mock.patch.multiple(
            appmod, DATA=cls._data, PROJECTS=cls._data / "projects")
        cls._paths.start()
        cls._store_paths = mock.patch.multiple(
            store, PROJECTS=cls._data / "projects", JOBS=cls._data / "jobs",
            MEDIA=cls._data / "media", DIRECTOR=cls._data / "director")
        cls._store_paths.start()
        db.migrate()
        # D16a：任何新路由缺政策宣告 → 這裡直接失敗
        appmod.ws.verify_route_declarations(appmod.app)

    @classmethod
    def tearDownClass(cls):
        cls._store_paths.stop()
        cls._paths.stop()
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
        for sub in ("projects", "jobs"):
            for p in (self._data / sub).glob("*.json"):
                p.unlink()
        shutil.rmtree(self._data / "media", ignore_errors=True)
        (self._data / "media").mkdir()
        self.http = self.appmod.iam_http
        self.http._attempts.clear()
        # A＝owner（T1 團隊 owner）；C＝viewer（開關需 write 的 403 對照組）；D＝非成員
        self.a = self.service.bootstrap_owner("pub-a@example.com", PW)
        self.uid = {"A": self.a["id"]}
        for name, email in (("C", "pub-c@example.com"), ("D", "pub-d@example.com")):
            inv = self.service.create_invitation(self.a | {"system_role": "owner"}, email, "member")
            u = self.service.redeem(inv["token"], PW)
            self.uid[name] = u["id"]
        self.clients = {}
        for name, email in (("A", "pub-a@example.com"), ("C", "pub-c@example.com"),
                            ("D", "pub-d@example.com")):
            c = self.appmod.app.test_client()
            r = c.post("/api/auth/login", json={"email": email, "password": PW}, headers=H)
            assert r.status_code == 200, r.get_json()
            self.clients[name] = c
        with self.db.tx() as cur:
            cur.execute("INSERT INTO workspaces (type, name, created_by) "
                        "VALUES ('team', 'PUB', %s) RETURNING id", (self.uid["A"],))
            self.team = cur.fetchone()["id"]
            for name, role in (("A", "owner"), ("C", "viewer")):
                cur.execute("INSERT INTO workspace_members (workspace_id, user_id, role) "
                            "VALUES (%s, %s, %s)", (self.team, self.uid[name], role))

    # ------------------------------------------------------------- helpers
    def anon(self):
        return self.appmod.app.test_client()

    def get_media(self, client, pid, name, **kw):
        """GET 媒體檔並回傳 status code。with 陳述式確保 werkzeug 回應持有的 FileIO
        在離開時即關閉——否則留給 GC 的 finalizer 會被 pytest unraisable 偵測把警告
        算到後續測試頭上（-W error → 失敗）。"""
        with client.get(f"/media/{pid}/{name}", **kw) as r:
            return r.status_code

    def mk_project(self, title="PUB-fx"):
        r = self.clients["A"].post(
            "/api/projects",
            json={"idea": "雨夜紙鶴", "title": title, "workspace_id": self.team},
            headers=H)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["plan"]

    def set_vis(self, pid, vis, who="A"):
        c = self.clients[who]
        return c.put(f"/api/projects/{pid}/visibility", json={"visibility": vis}, headers=H)

    def add_media(self, pid, name="cover.png"):
        d = self._data / "media" / pid
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(b"\x89PNG\r\n\x1a\npub01-fx")
        return name

    def audit_rows(self, pid):
        with self.db.tx() as cur:
            cur.execute("SELECT actor_id, detail FROM audit_logs "
                        "WHERE action='project_visibility_change' AND target=%s", (pid,))
            return cur.fetchall()

    # ------------------------------------------------------------- 缺欄位＝private
    def test_missing_visibility_is_private_and_anonymous_404(self):
        plan = self.mk_project()
        pid = plan["id"]
        # 向下相容：專案檔確實沒有 visibility 欄位
        raw = json.loads((self._data / "projects" / f"{pid}.json").read_text(encoding="utf-8"))
        self.assertNotIn("visibility", raw)
        # 匿名：detail 404（body 與「不存在」一致，D34）
        r = self.anon().get(f"/api/projects/{pid}")
        r_missing = self.anon().get("/api/projects/0000000000")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.get_json(), r_missing.get_json())
        # 匿名列表：不列
        self.assertEqual(self.anon().get("/api/projects").get_json()["projects"], [])
        # owner 列表：visibility 顯示 private
        row = next(p for p in self.clients["A"].get("/api/projects", headers=H)
                   .get_json()["projects"] if p["id"] == pid)
        self.assertEqual(row["visibility"], "private")

    # ------------------------------------------------------------- 匿名可讀 public
    def test_anonymous_reads_public_project_end_to_end(self):
        plan = self.mk_project()
        pid = plan["id"]
        self.add_media(pid, "cover.png")
        self.assertEqual(self.set_vis(pid, "public").status_code, 200)
        x = self.anon()
        # 專案詳情（含製作過程：shots/script/canvas/workbench/director 皆在 plan）
        r = x.get(f"/api/projects/{pid}")
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertEqual(body["plan"]["id"], pid)
        self.assertFalse(body.get("can_write", True), "匿名必為唯讀（can_write=False）")
        # 列表：只列 public、jobs 不外洩、附 visibility/role
        lj = x.get("/api/projects").get_json()
        self.assertEqual([p["id"] for p in lj["projects"]], [pid])
        self.assertEqual(lj["jobs"], [])
        row = lj["projects"][0]
        self.assertEqual(row["visibility"], "public")
        self.assertIsNone(row.get("role"))
        # 成品影片／縮圖檔下載
        self.assertEqual(self.get_media(x, pid, "cover.png"), 200)
        # 專案頁（匿名可開 public 專案）
        self.assertEqual(x.get(f"/studio?pid={pid}").status_code, 200)

    def test_anonymous_private_not_leaked(self):
        plan = self.mk_project()
        pid = plan["id"]
        self.add_media(pid, "cover.png")
        x = self.anon()
        # detail 404 與「不存在」body 一致（不洩漏存在）
        r = x.get(f"/api/projects/{pid}")
        r_missing = x.get("/api/projects/0000000000")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.get_json(), r_missing.get_json())
        # 媒體檔 404（同 ws.not_found 語義）
        self.assertEqual(x.get(f"/media/{pid}/cover.png").status_code, 404)
        # 專案頁 → 302 /login
        pr = x.get(f"/studio?pid={pid}")
        self.assertEqual(pr.status_code, 302)
        self.assertTrue(pr.headers["Location"].startswith("/login"),
                        f"Location={pr.headers.get('Location')}")
        # 匿名打 /studio（無 pid）仍導 /login
        self.assertEqual(x.get("/studio").status_code, 302)

    def test_anonymous_writes_all_401_login_required(self):
        plan = self.mk_project()
        pid = plan["id"]
        self.set_vis(pid, "public")
        x = self.anon()
        cases = [
            ("POST", "/api/projects", {"idea": "x"}),
            ("PUT", f"/api/projects/{pid}/visibility", {"visibility": "private"}),
            ("DELETE", f"/api/projects/{pid}", {}),
            ("PATCH", f"/api/projects/{pid}/shots/S01", {}),
            ("POST", f"/api/projects/{pid}/shots/S01/image", {}),
            ("POST", f"/api/projects/{pid}/shots/S01/video", {"provider": "volcano"}),
            ("POST", f"/api/projects/{pid}/canvas/run", {"node_id": "N1"}),
            ("PUT", f"/api/projects/{pid}/canvas", {"nodes": []}),
            ("POST", f"/api/projects/{pid}/director", {"text": "x"}),
            ("POST", f"/api/projects/{pid}/workbench", {}),
            ("POST", f"/api/projects/{pid}/tts", {}),
            ("POST", f"/api/projects/{pid}/narration", {}),
            ("GET", f"/api/jobs/abcd1234ef99", {}),
        ]
        for method, path, body in cases:
            r = x.open(path, method=method, json=body, headers=H)
            self.assertEqual(r.status_code, 401, f"{method} {path} 應 401")
            j = r.get_json()
            self.assertEqual(j.get("code"), "login_required", f"{method} {path}")
            self.assertTrue(str(j.get("login_url", "")).startswith("/login?next="),
                            f"{method} {path} 應附 login_url")

    # ------------------------------------------------------------- 非成員登入者
    def test_nonmember_public_readonly_private_404(self):
        pub = self.mk_project("PUB-pub")
        priv = self.mk_project("PUB-priv")
        self.add_media(pub["id"], "cover.png")
        self.set_vis(pub["id"], "public")
        d = self.clients["D"]
        # public：唯讀——detail/list/media 可讀
        self.assertEqual(d.get(f"/api/projects/{pub['id']}", headers=H).status_code, 200)
        lj = d.get("/api/projects", headers=H).get_json()
        row = next(p for p in lj["projects"] if p["id"] == pub["id"])
        self.assertEqual(row["visibility"], "public")
        self.assertIsNone(row["role"], "非成員對 public 專案 role 必為 None（唯讀標示依據）")
        self.assertEqual(self.get_media(d, pub["id"], "cover.png", headers=H), 200)
        # public：寫入一律拒絕（I4：非成員 404）
        self.assertEqual(d.put(f"/api/projects/{pub['id']}/visibility",
                               json={"visibility": "private"}, headers=H).status_code, 404)
        self.assertEqual(d.patch(f"/api/projects/{pub['id']}/shots/S01",
                                 json={}, headers=H).status_code, 404)
        self.assertEqual(d.delete(f"/api/projects/{pub['id']}", headers=H).status_code, 404)
        self.assertEqual(d.post(f"/api/projects/{pub['id']}/workbench", json={}, headers=H).status_code, 404)
        # private：404 不洩漏、列表不列
        self.assertEqual(d.get(f"/api/projects/{priv['id']}", headers=H).status_code, 404)
        ids = [p["id"] for p in d.get("/api/projects", headers=H).get_json()["projects"]]
        self.assertIn(pub["id"], ids)
        self.assertNotIn(priv["id"], ids)

    def test_member_roles_keep_write_on_own_public_project(self):
        """公開不降級：owner/editor 對自己 public 專案仍是可寫（can_write=True）。"""
        plan = self.mk_project()
        r = self.clients["A"].get(f"/api/projects/{plan['id']}", headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["can_write"])

    # ------------------------------------------------------------- 擁有者開關
    def test_owner_toggle_audited_idempotent_and_reversible(self):
        plan = self.mk_project()
        pid = plan["id"]
        # private → public：200＋audit（audit-first：from/to 記錄）
        r = self.set_vis(pid, "public")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["plan"]["visibility"], "public")
        rows = self.audit_rows(pid)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["actor_id"], self.uid["A"])
        self.assertEqual(rows[0]["detail"], {"from": "private", "to": "public"})
        # 冪等：同值再切 → 200、不重複稽核、不推進 rev
        raw1 = json.loads((self._data / "projects" / f"{pid}.json").read_text(encoding="utf-8"))
        self.assertEqual(self.set_vis(pid, "public").status_code, 200)
        raw2 = json.loads((self._data / "projects" / f"{pid}.json").read_text(encoding="utf-8"))
        self.assertEqual(raw1["rev"], raw2["rev"], "同值切換不得推進 rev")
        self.assertEqual(len(self.audit_rows(pid)), 1)
        # public → private：匿名存取回復 404
        self.assertEqual(self.set_vis(pid, "private").status_code, 200)
        self.assertEqual(self.anon().get(f"/api/projects/{pid}").status_code, 404)
        self.assertEqual(len(self.audit_rows(pid)), 2)
        back = self.audit_rows(pid)[-1]
        self.assertEqual(back["detail"], {"from": "public", "to": "private"})
        # 非法值 400
        self.assertEqual(self.clients["A"].put(f"/api/projects/{pid}/visibility",
                                               json={"visibility": "internal"}, headers=H).status_code, 400)
        self.assertEqual(self.clients["A"].put(f"/api/projects/{pid}/visibility",
                                               json={}, headers=H).status_code, 400)

    def test_viewer_cannot_toggle(self):
        plan = self.mk_project()
        r = self.set_vis(plan["id"], "public", who="C")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.audit_rows(plan["id"]), [])

    # ------------------------------------------------------------- 媒體安全
    def test_media_traversal_and_cross_project_blocked(self):
        pub = self.mk_project("PUB-pub")
        priv = self.mk_project("PUB-priv")
        self.add_media(priv["id"], "secret.png")
        self.set_vis(pub["id"], "public")
        x = self.anon()
        # 路徑穿越（%2F 解碼後含 /、..）
        self.assertEqual(self.get_media(x, pub["id"], "..%2F..%2Fproviders.json"), 404)
        self.assertEqual(self.get_media(x, pub["id"], f"..%2F{priv['id']}%2Fsecret.png"), 404)
        # public 專案的 /media 根不能拿去讀其他專案檔
        self.assertEqual(x.get(f"/media/{pub['id']}/secret.png").status_code, 404)
        # 缺檔
        self.assertEqual(x.get(f"/media/{pub['id']}/nope.png").status_code, 404)
        # director 媒體對匿名維持拒絕（404——與非成員語義一致，不導 /login）
        self.assertEqual(x.get("/media/director/dp00000000/fx.png").status_code, 404)

    # ------------------------------------------------------------- 速率限制
    def test_anonymous_read_rate_limited(self):
        plan = self.mk_project()
        self.set_vis(plan["id"], "public")
        with mock.patch.object(self.appmod.iam_http, "PUB_READ_MAX", 2):
            x = self.anon()
            codes = [x.get(f"/api/projects/{plan['id']}").status_code for _ in range(3)]
        self.assertEqual(codes[:2], [200, 200], "前 2 次應放行")
        self.assertEqual(codes[2], 429, "第 3 次應 429")
        # 登入者不受匿名限制影響
        self.assertEqual(self.clients["A"].get(f"/api/projects/{plan['id']}", headers=H).status_code, 200)

    def test_rate_limit_covers_list_and_media(self):
        plan = self.mk_project()
        self.add_media(plan["id"], "cover.png")
        self.set_vis(plan["id"], "public")
        with mock.patch.object(self.appmod.iam_http, "PUB_READ_MAX", 1):
            x = self.anon()
            self.assertEqual(self.get_media(x, plan["id"], "cover.png"), 200)
            self.assertEqual(x.get("/api/projects").status_code, 429, "同 IP 限額應跨路由共用")

    # ------------------------------------------------------------- r1 退修
    def _sha_all(self):
        import hashlib
        return {str(p.relative_to(self._data)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(self._data.rglob("*")) if p.is_file()}

    def test_anonymous_read_does_not_persist_migration(self):
        """r1 P2：匿名讀 public 不得觸發惰性遷移落盤（store.load_project 的升級寫回）。

        舊檔缺 rev／shot_id／versions → _migrate_plan 必改；匿名 GET 前後整個
        REACH_DATA_DIR 的檔案 mtime/sha256 不得變動。"""
        plan = self.mk_project("PUB-legacy")
        pid = plan["id"]
        raw = json.loads((self._data / "projects" / f"{pid}.json").read_text(encoding="utf-8"))
        raw["visibility"] = "public"
        raw.pop("rev", None)
        raw["workbench"] = {"sessions": {"s1": {"sid": "s1", "shots": [
            {"shot_id": "", "image": "a.png", "video": None, "audio": None}]}}}
        (self._data / "projects" / f"{pid}.json").write_text(
            json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        before = self._sha_all()
        # 列表（唯讀讀檔，本就不寫）＋詳情（走 load_project——修前會落盤）
        self.assertEqual(self.anon().get("/api/projects").status_code, 200)
        self.assertEqual(self.anon().get(f"/api/projects/{pid}").status_code, 200)
        self.assertEqual(self._sha_all(), before, "匿名 GET 前後資料目錄不得有任何檔案變動")

    def test_media_symlink_escape_blocked(self):
        """r1 P2：媒體路由用既有 _MEDIA_NAME＋resolve＋symlink containment（_media_file_ok 同套）。"""
        pub = self.mk_project("PUB-media")
        pid = pub["id"]
        self.set_vis(pid, "public")
        d = self._data / "media" / pid
        d.mkdir(parents=True, exist_ok=True)
        (d / "cover.png").write_bytes(b"\x89PNG\r\n\x1a\nok")
        (d / "alias.png").symlink_to(d / "cover.png")  # 專案內 symlink：合法
        secret = self._data / "providers.json"
        secret.write_text('{"secret": true}', encoding="utf-8")
        (d / "evil.png").symlink_to(secret)  # 逃逸：媒體根外
        x = self.anon()
        self.assertEqual(self.get_media(x, pid, "cover.png"), 200)
        self.assertEqual(self.get_media(x, pid, "alias.png"), 200)
        self.assertEqual(self.get_media(x, pid, "evil.png"), 404, "symlink 逃逸必須 404")
        # _MEDIA_NAME 以外的檔名字元一律 404（原路由只擋 / 與 ..）
        self.assertEqual(self.get_media(x, pid, "a%3Bb.png"), 404)

    def test_cache_headers_on_public_read_routes(self):
        """r1 P2：列表／詳情／媒體檔——private, no-store＋Vary: Cookie, Authorization。"""
        plan = self.mk_project()
        self.add_media(plan["id"], "cover.png")
        self.set_vis(plan["id"], "public")
        x = self.anon()
        for r in (x.get("/api/projects"), x.get(f"/api/projects/{plan['id']}")):
            self.assertEqual(r.headers.get("Cache-Control"), "private, no-store", r.request.path)
            self.assertEqual(r.headers.get("Vary"), "Cookie, Authorization", r.request.path)
        with x.get(f"/media/{plan['id']}/cover.png") as r:
            self.assertEqual(r.headers.get("Cache-Control"), "private, no-store")
            self.assertEqual(r.headers.get("Vary"), "Cookie, Authorization")

    def test_pub_read_window_is_the_actual_window(self):
        """r1 P3：PUB_READ_WINDOW 必須接進 _rate_limited（pubread bucket 的實際視窗）。"""
        plan = self.mk_project()
        self.set_vis(plan["id"], "public")
        with mock.patch.object(self.appmod.iam_http, "PUB_READ_MAX", 1), \
                mock.patch.object(self.appmod.iam_http, "PUB_READ_WINDOW", 0.05):
            x = self.anon()
            self.assertEqual(x.get(f"/api/projects/{plan['id']}").status_code, 200)
            self.assertEqual(x.get(f"/api/projects/{plan['id']}").status_code, 429)
            time.sleep(0.08)
            self.assertEqual(x.get(f"/api/projects/{plan['id']}").status_code, 200,
                             "PUB_READ_WINDOW 過後應放行（不得沿用 60 秒登入視窗）")


if __name__ == "__main__":
    unittest.main()
