"""M1-6／M1-7：Director REST 路由與媒體路由（隔離、冪等、dry_run、revision/409、allowlist 列表）。"""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from reach_video import store
from reach_video.services import authz, director, idempotency

H = {"Content-Type": "application/json"}


class RestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1rest_"))
        for d in ("director", "projects", "jobs", "media", "idempotency"):
            (self.tmp / d).mkdir(parents=True, exist_ok=True)
        self.p_store = mock.patch.multiple(
            store, DIRECTOR=self.tmp / "director", PROJECTS=self.tmp / "projects",
            JOBS=self.tmp / "jobs", MEDIA=self.tmp / "media")
        self.p_store.start()
        self.addCleanup(self.p_store.stop)
        self.p_idem = mock.patch.object(idempotency, "IDEM_ROOT", self.tmp / "idempotency")
        self.p_idem.start()
        self.addCleanup(self.p_idem.stop)
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        import app as appmod
        self.appmod = appmod
        self.c = appmod.app.test_client()

    def _mk(self, title="測試導演"):
        r = self.c.post("/api/director/projects", json={"title": title}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["project"]


class DirectorRestTest(RestBase):
    def test_projects_lists_are_isolated(self):
        self._mk("導演專案")
        self.c.post("/api/projects", json={"idea": "普通", "title": "普通專案"}, headers=H)
        regular = [p["id"] for p in self.c.get("/api/projects").get_json()["projects"]]
        director_list = [p["id"] for p in self.c.get("/api/director/projects").get_json()["projects"]]
        # 普通專案不該進 director 列表、director 專案不該進普通列表
        self.assertEqual(len(regular), 1, regular)
        self.assertEqual(len(director_list), 1, director_list)
        self.assertNotEqual(regular[0], director_list[0])

    def test_patch_revision_409(self):
        dp = self._mk()
        r = self.c.patch(f"/api/director/projects/{dp['id']}",
                         json={"title": "改", "expected_revision": 999}, headers=H)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.get_json()["current_revision"], dp["rev"])

    def test_import_new_project_with_idempotency_key(self):
        pkg = {"manifest": {"schema_version": "1.0.0", "title": "匯入", "created_at": "2026-12-01T00:00:00Z"},
               "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}
        hdr = {**H, "Idempotency-Key": "ik-1"}
        r1 = self.c.post("/api/director/projects/new/import", json={"package": pkg}, headers=hdr)
        self.assertEqual(r1.status_code, 200, r1.get_json())
        pid1 = r1.get_json()["project_id"]
        r2 = self.c.post("/api/director/projects/new/import", json={"package": pkg}, headers=hdr)
        self.assertEqual(r2.status_code, 200, r2.get_json())
        self.assertEqual(r2.get_json()["status"], "done")
        self.assertEqual(r2.get_json()["result"]["project_id"], pid1)
        self.assertEqual(len(list((self.tmp / "director").glob("*.json"))), 1)

    def test_import_dry_run_no_persist(self):
        pkg = {"manifest": {"schema_version": "1.0.0", "title": "預覽", "created_at": "2026-12-01T00:00:00Z"},
               "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}
        r = self.c.post("/api/director/projects/new/import",
                        json={"package": pkg, "dry_run": True}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertIn("created", r.get_json())
        self.assertEqual(list((self.tmp / "director").glob("*.json")), [])

    def test_entity_upsert_and_list(self):
        dp = self._mk()
        r = self.c.put(f"/api/director/projects/{dp['id']}/entities/shots/sh_aaaaaaaaaaaa",
                       json={"title": "鏡X"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self.c.get(f"/api/director/projects/{dp['id']}/entities/shots", headers=H)
        self.assertEqual([s["title"] for s in r.get_json()["entities"]], ["鏡X"])


class ZipImportRestTest(RestBase):
    def _zip_pkg(self, members: dict[str, bytes]) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in members.items():
                z.writestr(name, data)
        return buf.getvalue()

    def _base_pkg(self):
        return {"manifest": {"schema_version": "1.0.0", "title": "zip", "created_at": "2026-12-01T00:00:00Z"},
                "shots": [{"shot_id": "sh_0123456789ab", "title": "z"}]}

    def test_import_zip_multipart_success(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        pkg = self._base_pkg()
        pkg["assets"] = [{"asset_ref": "a1", "kind": "image", "path": "assets/logo.png"}]
        z = self._zip_pkg({"package.json": json.dumps(pkg, ensure_ascii=False).encode(),
                           "assets/logo.png": png})
        r = self.c.post("/api/director/projects/new/import",
                        data={"package": (io.BytesIO(z), "pkg.zip")},
                        content_type="multipart/form-data",
                        headers={"Idempotency-Key": "ik-zip"})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()["status"], "imported")
        self.assertEqual(len(list((self.tmp / "director").glob("*.json"))), 1)

    def test_import_zip_slip_rejected_422(self):
        z = self._zip_pkg({"package.json": json.dumps(self._base_pkg()).encode(),
                           "../evil.txt": b"x"})
        r = self.c.post("/api/director/projects/new/import",
                        data={"package": (io.BytesIO(z), "pkg.zip")},
                        content_type="multipart/form-data")
        self.assertEqual(r.status_code, 422)

    def test_import_zip_bomb_rejected_422(self):
        z = self._zip_pkg({"package.json": json.dumps(self._base_pkg()).encode(),
                           "bomb.bin": b"\x00" * 500_000})
        r = self.c.post("/api/director/projects/new/import",
                        data={"package": (io.BytesIO(z), "pkg.zip")},
                        content_type="multipart/form-data")
        self.assertEqual(r.status_code, 422)


class MediaDirectorTest(RestBase):
    def test_media_served_and_traversal_rejected(self):
        dp = self._mk()
        d = store.MEDIA / "director" / dp["id"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "fx.png").write_bytes(b"\x89PNG\r\n")
        r = self.c.get(f"/media/director/{dp['id']}/fx.png")
        self.assertEqual(r.status_code, 200)
        r.close()
        self.assertEqual(self.c.get(f"/media/director/{dp['id']}/../evil").status_code, 404)


class AllowlistListTest(RestBase):
    def test_list_excludes_workspaces_not_in_allowlist(self):
        """§5.1：清單型 API 以 allowlist ∩ 成員資格過濾（mock，不需 DB）。"""
        from reach_video import workspace
        store.save_document("director", "dp_aaaaaaaaaaaa",
                            {"id": "dp_aaaaaaaaaaaa", "workspace_id": "w_aaaaaaaaaa",
                             "rev": 0, "title": "A", "shots": []}, create=True)
        store.save_document("director", "dp_bbbbbbbbbbbb",
                            {"id": "dp_bbbbbbbbbbbb", "workspace_id": "w_bbbbbbbbbb",
                             "rev": 0, "title": "B", "shots": []}, create=True)
        with mock.patch.object(director, "_dev_anonymous", return_value=False), \
                mock.patch.object(workspace, "_roles_of",
                                  return_value={"w_aaaaaaaaaa": "owner", "w_bbbbbbbbbb": "owner"}):
            p = authz.Principal(user_id=1, workspace_allowlist=frozenset({"w_aaaaaaaaaa"}))
            ids = [x["id"] for x in director.list_projects(p)]
        self.assertEqual(ids, ["dp_aaaaaaaaaaaa"])


if __name__ == "__main__":
    unittest.main()


class F05RestSourceImmutableTest(RestBase):
    """F-05（REST）：source_documents upsert 禁止修改內容，僅允許 metadata。"""

    def test_upsert_source_content_change_422(self):
        dp = self._mk()
        body = {"package": {"manifest": {"schema_version": "1.0.0", "title": "R",
                                         "created_at": "2026-12-01T00:00:00Z"},
                            "source_documents": [{"source_id": "s1", "filename": "a.txt",
                                                  "content": "原始內容"}]}}
        r = self.c.post(f"/api/director/projects/{dp['id']}/import",
                        json={**body, "expected_revision": dp["rev"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        d = self.c.get(f"/api/director/projects/{dp['id']}").get_json()["project"]
        self.assertEqual(len(d["source_documents"]), 1)
        # 同 source_id 改 content → 422
        r2 = self.c.put(f"/api/director/projects/{dp['id']}/entities/source_documents/s1",
                        json={"source_id": "s1", "filename": "a.txt", "content": "改過的內容"},
                        headers=H)
        self.assertEqual(r2.status_code, 422, r2.get_json())
        self.assertEqual(r2.get_json()["error"], "source_immutable")
        # 內容相同僅改 metadata → 200 且內容不變（r2-high：需 expected_revision）
        ents = self.c.get(f"/api/director/projects/{dp['id']}/entities/source_documents").get_json()["entities"]
        r3 = self.c.put(f"/api/director/projects/{dp['id']}/entities/source_documents/s1",
                        json={"source_id": "s1", "filename": "a.txt", "content": "原始內容",
                              "classification": "public", "expected_revision": ents[0]["revision"]},
                        headers=H)
        self.assertEqual(r3.status_code, 200, r3.get_json())
        doc = r3.get_json()["entity"]
        self.assertEqual(doc["classification"], "public")
        self.assertEqual(doc["content"], "原始內容")


class R2High1SourceUpsertRevisionTest(RestBase):
    """r2-high：source_documents metadata 更新同樣是寫入——需 expected_revision 並遞增 revision。"""

    def test_source_metadata_update_revision_contract(self):
        dp = self._mk()
        body = {"package": {"manifest": {"schema_version": "1.0.0", "title": "R",
                                         "created_at": "2026-12-01T00:00:00Z"},
                            "source_documents": [{"source_id": "s1", "filename": "a.txt",
                                                  "content": "原始內容"}]}}
        r = self.c.post(f"/api/director/projects/{dp['id']}/import",
                        json={**body, "expected_revision": dp["rev"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        url = f"/api/director/projects/{dp['id']}/entities/source_documents/s1"
        ents = self.c.get(f"/api/director/projects/{dp['id']}/entities/source_documents").get_json()["entities"]
        rev = ents[0]["revision"]
        # 缺 expected_revision → 400（既有 missing_expected_revision 慣例）
        r1 = self.c.put(url, json={"source_id": "s1", "filename": "a.txt", "content": "原始內容",
                                   "classification": "public"}, headers=H)
        self.assertEqual(r1.status_code, 400, r1.get_json())
        # 舊 revision → 409
        r2 = self.c.put(url, json={"source_id": "s1", "filename": "a.txt", "content": "原始內容",
                                   "classification": "public", "expected_revision": rev - 1}, headers=H)
        self.assertEqual(r2.status_code, 409, r2.get_json())
        # 現值 → 200 且 revision +1
        r3 = self.c.put(url, json={"source_id": "s1", "filename": "a.txt", "content": "原始內容",
                                   "classification": "public", "expected_revision": rev}, headers=H)
        self.assertEqual(r3.status_code, 200, r3.get_json())
        self.assertEqual(r3.get_json()["entity"]["revision"], rev + 1)
        self.assertEqual(r3.get_json()["entity"]["classification"], "public")


class R2Medium3RevisionTypeTest(RestBase):
    """r2-medium-3：expected_revision 非整數 → 422 invalid_expected_revision（非 500）。"""

    def test_delete_non_integer_expected_revision_422(self):
        dp = self._mk()
        body = {"package": {"manifest": {"schema_version": "1.0.0", "title": "R3",
                                         "created_at": "2026-12-01T00:00:00Z"},
                            "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}}
        r = self.c.post(f"/api/director/projects/{dp['id']}/import",
                        json={**body, "expected_revision": dp["rev"]}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        r2 = self.c.delete(f"/api/director/projects/{dp['id']}/entities/shots/sh_0123456789ab"
                           "?expected_revision=abc", headers=H)
        self.assertEqual(r2.status_code, 422, r2.get_json())
        self.assertEqual(r2.get_json()["error"], "invalid_expected_revision")
        # upsert 同樣集中防護
        r3 = self.c.put(f"/api/director/projects/{dp['id']}/entities/shots/sh_0123456789ab",
                        json={"shot_id": "sh_0123456789ab", "title": "改",
                              "expected_revision": "abc"}, headers=H)
        self.assertEqual(r3.status_code, 422, r3.get_json())

    def test_delete_missing_expected_revision_still_422(self):
        dp = self._mk()
        body = {"package": {"manifest": {"schema_version": "1.0.0", "title": "R3b",
                                         "created_at": "2026-12-01T00:00:00Z"},
                            "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}}
        r = self.c.post(f"/api/director/projects/{dp['id']}/import",
                        json={**body, "expected_revision": dp["rev"]}, headers=H)
        r2 = self.c.delete(f"/api/director/projects/{dp['id']}/entities/shots/sh_0123456789ab",
                           headers=H)
        self.assertEqual(r2.status_code, 422, r2.get_json())
