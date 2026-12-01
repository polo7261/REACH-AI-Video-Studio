"""M1-5：Production Package——Schema、驗證器、ZIP 安全、provenance、冪等、提交順序、跨專案素材。"""
import io
import json
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from reach_video import store, workspace
from reach_video.services import authz, director, idempotency, package


def _pkg(**overrides):
    p = {
        "manifest": {"schema_version": "1.0.0", "title": "測試", "created_at": "2026-12-01T00:00:00Z"},
        "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}],
    }
    p.update(overrides)
    return p


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def _zip_unix(entries: dict[str, tuple[bytes, int]]) -> bytes:
    """以明確的 unix mode（external_attr = mode << 16）建立 ZIP。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, (data, mode) in entries.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3  # unix
            info.external_attr = mode << 16
            z.writestr(info, data)
    return buf.getvalue()


class PackageTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1pkg_"))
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
        self.principal = authz.Principal(user_id=None)

    def _dp_files(self):
        return sorted(p.name for p in (self.tmp / "director").glob("*.json"))


class SchemaTest(PackageTestBase):
    def test_valid_package_ok(self):
        package.validate_package(_pkg())

    def test_unknown_top_level_rejected(self):
        with self.assertRaises(director.DirectorError) as cm:
            package.validate_package(_pkg(bogus_field=1))
        self.assertEqual(cm.exception.status, 422)

    def test_bad_shot_id_rejected(self):
        with self.assertRaises(director.DirectorError):
            package.validate_package(_pkg(shots=[{"shot_id": "not-a-shot-id"}]))

    def test_content_sha256_mismatch_rejected(self):
        p = _pkg()
        p["manifest"]["content_sha256"] = "0" * 64
        with self.assertRaises(director.DirectorError):
            package.validate_package(p)


class ProvenanceTest(PackageTestBase):
    def test_fact_downgraded_to_derived_when_span_out_of_range(self):
        p = _pkg(source_documents=[{
            "source_id": "src_meeting", "filename": "m.md", "content": "a\nb\nc\n",
            "content_type": "text/markdown", "authority": "meeting_minutes"}])
        p["shots"][0]["provenance"] = {
            "kind": "fact",
            "source_refs": [{"source_id": "src_meeting", "span": {"start_line": 1, "end_line": 99}}],
        }
        warnings = package.normalize_provenance(p)
        self.assertEqual(p["shots"][0]["provenance"]["kind"], "derived")
        self.assertTrue(warnings)

    def test_fact_with_valid_span_kept(self):
        p = _pkg(source_documents=[{
            "source_id": "src_meeting", "filename": "m.md", "content": "a\nb\nc\nd\n",
            "content_type": "text/markdown", "authority": "meeting_minutes"}])
        p["shots"][0]["provenance"] = {
            "kind": "fact",
            "source_refs": [{"source_id": "src_meeting", "span": {"start_line": 1, "end_line": 3}}],
        }
        package.normalize_provenance(p)
        self.assertEqual(p["shots"][0]["provenance"]["kind"], "fact")

    def test_verified_by_cleared(self):
        p = _pkg()
        p["shots"][0]["provenance"] = {"kind": "creative", "verified_by": "someone"}
        package.normalize_provenance(p)
        self.assertIsNone(p["shots"][0]["provenance"]["verified_by"])


class ZipSafetyTest(PackageTestBase):
    def test_zip_slip_rejected(self):
        z = _zip({"../evil.txt": b"x"})
        with self.assertRaises(director.DirectorError):
            package.safe_extract(z)

    def test_absolute_path_rejected(self):
        z = _zip({"/etc/passwd": b"x"})
        with self.assertRaises(director.DirectorError):
            package.safe_extract(z)

    def test_backslash_rejected(self):
        z = _zip({"..\\evil.txt": b"x"})
        with self.assertRaises(director.DirectorError):
            package.safe_extract(z)

    def test_symlink_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            info = zipfile.ZipInfo("link")
            info.create_system = 3  # unix
            info.external_attr = (0o120777 << 16)  # S_IFLNK
            z.writestr(info, b"target")
        with self.assertRaises(director.DirectorError):
            package.safe_extract(buf.getvalue())

    def test_regular_file_with_unix_mode_accepted(self):
        z = _zip_unix({"package.json": (b"{}", 0o100644)})
        out = package.safe_extract(z)
        self.assertEqual(out["package.json"], b"{}")

    def test_directory_with_unix_mode_accepted(self):
        z = _zip_unix({"assets/": (b"", 0o040755)})
        self.assertEqual(package.safe_extract(z), {})

    def test_fifo_char_block_sock_rejected(self):
        for mode in (0o010777, 0o020777, 0o060777, 0o140777):  # FIFO/CHR/BLK/SOCK
            z = _zip_unix({f"dev_{mode:o}": (b"x", mode)})
            with self.assertRaises(director.DirectorError) as cm:
                package.safe_extract(z)
            self.assertIn("符號連結／裝置檔", str(cm.exception))

    def test_unix_mode_zip_imports_fully(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        z = _zip_unix({"assets/logo.png": (png, 0o100644)})
        p = _pkg(assets=[{"asset_ref": "a1", "kind": "image", "path": "assets/logo.png"}])
        r = package.import_package(self.principal, p, idempotency_key="k1", zip_bytes=z)
        self.assertEqual(r["status"], "imported")

    def test_lying_header_zip_bomb_rejected(self):
        # 假標頭：central directory 宣告 file_size 很小，實際壓縮資料解壓後遠大於宣告值。
        import struct, zlib
        real = b"\x00" * 500_000
        comp = zlib.compressobj(9, zlib.DEFLATED, -15)
        cdata = comp.compress(real) + comp.flush()
        crc = zlib.crc32(real) & 0xffffffff
        name = b"bomb.bin"
        lfh = struct.pack("<IHHHHHIIIHH", 0x04034b50, 20, 0, 8, 0, 0, crc,
                          len(cdata), len(real), len(name), 0) + name
        cd = struct.pack("<IHHHHHHIIIHHHHHII", 0x02014b50, 20, 20, 0, 8, 0, 0, crc,
                         len(cdata), 100, len(name), 0, 0, 0, 0, 0, 0) + name
        eocd = struct.pack("<IHHHHIIH", 0x06054b50, 0, 0, 1, 1, len(cd),
                           len(lfh) + len(cdata), 0)
        z = lfh + cdata + cd + eocd
        with self.assertRaises(director.DirectorError) as cm:
            package.safe_extract(z)
        self.assertEqual(cm.exception.status, 422)

    def test_zip_bomb_ratio_rejected(self):
        z = _zip({"bomb.png": b"\x00" * 500_000})
        with self.assertRaises(director.DirectorError) as cm:
            package.safe_extract(z)
        self.assertIn("壓縮比", str(cm.exception))

    def test_disguised_extension_rejected(self):
        with self.assertRaises(director.DirectorError):
            package.check_media(b"not a png at all", ".png", "image")


class IdempotencyTest(PackageTestBase):
    def test_same_key_same_content_returns_same_result(self):
        r1 = package.import_package(self.principal, _pkg(), idempotency_key="k1")
        self.assertEqual(r1["status"], "imported")
        r2 = package.import_package(self.principal, _pkg(), idempotency_key="k1")
        self.assertEqual(r2["status"], "done")
        self.assertEqual(r1["result"]["project_id"], r2["result"]["project_id"])
        self.assertEqual(len(self._dp_files()), 1)

    def test_same_key_different_content_409(self):
        package.import_package(self.principal, _pkg(), idempotency_key="k1")
        p2 = _pkg(shots=[{"shot_id": "sh_aaaaaaaaaaaa", "title": "不同"}])
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal, p2, idempotency_key="k1")
        self.assertEqual(cm.exception.status, 409)

    def test_retry_same_dict_returns_done(self):
        pkg = _pkg()
        r1 = package.import_package(self.principal, pkg, idempotency_key="k1")
        self.assertEqual(r1["status"], "imported")
        # 同一 dict 第二次（同鍵）→ done，不因 merge 改寫呼叫端物件而觸發 additionalProperties
        r2 = package.import_package(self.principal, pkg, idempotency_key="k1")
        self.assertEqual(r2["status"], "done")
        self.assertEqual(r2["result"], r1["result"])

    def test_concurrent_same_key_one_project(self):
        barrier = threading.Barrier(2)
        results = []

        def run():
            barrier.wait()
            try:
                r = package.import_package(self.principal, _pkg(), idempotency_key="k1")
                results.append(("ok", r))
            except director.DirectorError as e:
                results.append((e.status, e.code))

        ts = [threading.Thread(target=run) for _ in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(self._dp_files()), 1)
        self.assertEqual(len(results), 2)
        self.assertTrue(any(r[0] == "ok" for r in results), results)

    def test_failed_takeover_concurrent_one_project(self):
        principal_key = package._principal_key(self.principal)
        sha = package.request_hash(_pkg(), None, None, None, [])
        idempotency.claim(principal_key, package.OPERATION, "k1", sha,
                          {"project_id": director.new_id("dp"), "import_id": director.new_id("imp")})
        idempotency.fail(principal_key, package.OPERATION, "k1")
        barrier = threading.Barrier(2)
        results = []

        def run():
            barrier.wait()
            try:
                r = package.import_package(self.principal, _pkg(), idempotency_key="k1")
                results.append(("ok", r["result"]))
            except director.DirectorError as e:
                results.append((e.status, e.code))

        ts = [threading.Thread(target=run) for _ in range(2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(self._dp_files()), 1)
        oks = [r for st, r in results if st == "ok"]
        self.assertEqual(len(oks), 1, results)
        # 完成後 retry → done 回同一 receipt
        r = package.import_package(self.principal, _pkg(), idempotency_key="k1")
        self.assertEqual(r["status"], "done")
        self.assertEqual(r["result"], oks[0])


class CommitOrderTest(PackageTestBase):
    def _import_with_media(self, zip_bytes, asset_ref="a1", path="assets/logo.png"):
        p = _pkg(assets=[{"asset_ref": asset_ref, "kind": "image", "path": path}])
        return package.import_package(self.principal, p, idempotency_key="k1", zip_bytes=zip_bytes)

    def test_media_first_json_last_crash_leaves_orphan(self):
        dp = director.create_project(self.principal, title="既有")
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        z = _zip({"assets/logo.png": png})
        p = _pkg(assets=[{"asset_ref": "a1", "kind": "image", "path": "assets/logo.png"}])
        # 模擬 JSON 寫入前崩潰
        with mock.patch.object(store, "save_document", side_effect=RuntimeError("crash")):
            with self.assertRaises(RuntimeError):
                package.import_package(self.principal, p, project_id=dp["id"],
                                       expected_revision=dp["rev"],
                                       idempotency_key="k1", zip_bytes=z)
        # JSON 未提交：無失效引用（import_receipts 無該 import_id）
        fresh = director.get_project(self.principal, dp["id"])
        self.assertEqual(fresh["rev"], dp["rev"])
        self.assertEqual(fresh.get("import_receipts") or {}, {})
        # 殘留媒體可被清理函式辨識
        orphans = package.orphan_media(dp["id"])
        self.assertEqual(len(orphans), 1, orphans)

    def test_new_project_crash_leaves_no_json_and_orphan_media(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        z = _zip({"assets/logo.png": png})
        p = _pkg(assets=[{"asset_ref": "a1", "kind": "image", "path": "assets/logo.png"}])
        with mock.patch.object(store, "save_document", side_effect=RuntimeError("crash")):
            with self.assertRaises(RuntimeError):
                package.import_package(self.principal, p, idempotency_key="k1", zip_bytes=z)
        self.assertEqual(self._dp_files(), [])  # 無 JSON → 無失效引用
        # 媒體殘留於 media/director/<dp>/（.staging/ 為 staging 根，非專案目錄）
        media_dirs = [d.name for d in (self.tmp / "media" / "director").iterdir()
                      if d.is_dir() and d.name != ".staging"]
        self.assertEqual(len(media_dirs), 1, media_dirs)
        self.assertEqual(len(package.orphan_media(media_dirs[0])), 1)


class IdFormatTest(PackageTestBase):
    def _no_id_pkg(self):
        return {
            "manifest": {"schema_version": "1.0.0", "title": "id", "created_at": "2026-12-01T00:00:00Z"},
            "shots": [{"title": "s"}],
            "characters": [{"name": "c"}],
            "scenes": [{"name": "sc"}],
            "narration": [{"speaker": "n", "text": "t"}],
            "source_documents": [{"source_id": "src_meeting", "filename": "m.md",
                                  "content": "x", "content_type": "text/markdown"}],
            "skill_references": [{"slug": "my-skill", "version": "1.0.0"}],
        }

    def test_server_generated_ids_match_schema(self):
        r = package.import_package(self.principal, self._no_id_pkg(), idempotency_key="k1")
        dp = director.get_project(self.principal, r["project_id"])
        self.assertRegex(dp["shots"][0]["shot_id"], r"^sh_[a-f0-9]{12}$")
        self.assertRegex(dp["characters"][0]["character_id"], r"^chr_[a-f0-9]{12}$")
        self.assertRegex(dp["scenes"][0]["scene_id"], r"^scn_[a-f0-9]{12}$")
        self.assertRegex(dp["narration"][0]["narration_id"], r"^nar_[a-f0-9]{12}$")
        self.assertRegex(dp["source_documents"][0]["id"], r"^src_[a-f0-9]{12}$")
        self.assertRegex(dp["skill_references"][0]["id"], r"^skr_[a-f0-9]{12}$")

    def test_export_roundtrip_passes_schema(self):
        r = package.import_package(self.principal, self._no_id_pkg(), idempotency_key="k1")
        dp = director.get_project(self.principal, r["project_id"])
        pkg = {
            "manifest": {"schema_version": "1.0.0", "title": "rt", "created_at": "2026-12-01T00:00:00Z"},
            "shots": [{"shot_id": dp["shots"][0]["shot_id"], "title": "s2"}],
            "characters": [{"character_id": dp["characters"][0]["character_id"], "name": "c2"}],
            "scenes": [{"scene_id": dp["scenes"][0]["scene_id"], "name": "sc2"}],
        }
        package.validate_package(pkg)  # 不應 raise


class ReceiptTest(PackageTestBase):
    def test_id_map_populated(self):
        p = {
            "manifest": {"schema_version": "1.0.0", "title": "id", "created_at": "2026-12-01T00:00:00Z"},
            "source_documents": [{"source_id": "src_meeting", "filename": "m.md",
                                  "content": "x", "content_type": "text/markdown"}],
        }
        r = package.import_package(self.principal, p, idempotency_key="k1")
        id_map = r["result"]["id_map"]
        self.assertIn("src_meeting", id_map)
        self.assertRegex(id_map["src_meeting"], r"^src_[a-f0-9]{12}$")

    def test_receipt_matches_persisted(self):
        r = package.import_package(self.principal, _pkg(), idempotency_key="k1")
        disk = json.loads((self.tmp / "director" / self._dp_files()[0]).read_text(encoding="utf-8"))
        import_id = r["result"]["import_id"]
        self.assertEqual(disk["import_receipts"][import_id], r["result"])

    def test_crash_recovery_receipt_identical(self):
        p = _pkg()
        # JSON 已提交但 complete 前崩潰
        with mock.patch.object(idempotency, "complete", side_effect=RuntimeError("crash")):
            with self.assertRaises(RuntimeError):
                package.import_package(self.principal, p, idempotency_key="k1")
        disk = json.loads((self.tmp / "director" / self._dp_files()[0]).read_text(encoding="utf-8"))
        import_id = list(disk["import_receipts"])[0]
        committed = disk["import_receipts"][import_id]
        self.assertEqual(committed["revision_after"], disk["rev"])
        # 將 pending 紀錄改為逾時 → 接手回傳同一 receipt
        for rec in (self.tmp / "idempotency").glob("*.json"):
            obj = json.loads(rec.read_text(encoding="utf-8"))
            obj["expires_at"] = 0
            rec.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        r2 = package.import_package(self.principal, _pkg(), idempotency_key="k1")
        self.assertEqual(r2["status"], "done")
        self.assertEqual(r2["result"], committed)


class CrossProjectTest(PackageTestBase):
    def test_existing_asset_version_id_rejected_when_not_found(self):
        p = _pkg(assets=[{"asset_ref": "a1", "existing_asset_version_id": "av_unknown"}])
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal, p, idempotency_key="k1")
        self.assertEqual(cm.exception.status, 404)

    def test_non_dev_anonymous_import_rejected(self):
        from reach_video import workspace
        with mock.patch.object(director, "_dev_anonymous", return_value=False):
            with self.assertRaises(workspace.AuthzError) as cm:
                package.import_package(self.principal, _pkg(), idempotency_key="k1")
            self.assertEqual(cm.exception.status, 404)


if __name__ == "__main__":
    unittest.main()


class F11ZipStreamFirstTest(PackageTestBase):
    """F-11：REST 不得自行 zf.read("package.json")——safe_extract 先行、從已驗證成員取 JSON。"""

    def test_route_bounded_extract_rejects_bomb_before_read(self):
        import app as appmod
        # 宣告 600MB 的 package.json（壓縮後極小）：safe_extract 應在單檔上限即 422；
        # 若路由仍走 zf.read（無界）→ 此 mock 直接引爆（500），測試失敗。
        big = b"0" * 600_000_000
        z = _zip({"package.json": big})
        with mock.patch.object(zipfile.ZipFile, "read",
                               side_effect=AssertionError("route must not call zf.read")):
            r = self.c_post_zip(appmod, z)
        self.assertEqual(r.status_code, 422, r.get_data(as_text=True)[:200])

    def test_route_reuses_validated_members(self):
        import app as appmod
        pkg = {"manifest": {"schema_version": "1.0.0", "title": "F11", "created_at": "2026-12-01T00:00:00Z"},
               "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}
        z = _zip({"package.json": json.dumps(pkg).encode()})
        r = self.c_post_zip(appmod, z)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
        self.assertEqual(r.get_json()["status"], "imported")

    @staticmethod
    def c_post_zip(appmod, zip_bytes: bytes):
        c = appmod.app.test_client()
        return c.post("/api/director/projects/new/import",
                      data={"package": (io.BytesIO(zip_bytes), "pkg.zip")},
                      content_type="multipart/form-data")


class F02RequestEnvelopeHashTest(PackageTestBase):
    """F-02：request 雜湊須涵蓋 {operation, target_project_id, workspace_id,
    expected_revision, package(正規化), media:[{name, sha256(實際內容)}]}。"""

    def _full_pkg(self, with_sha=True, media=b"\x89PNG\r\n\x1a\n" + b"\x00" * 16):
        pkg = _pkg(assets=[{"asset_ref": "a1", "path": "shot1.png", "kind": "image"}])
        if with_sha:
            import hashlib
            pkg["assets"][0]["sha256"] = hashlib.sha256(media).hexdigest()
        return pkg

    def _first(self):
        dp = director.create_project(self.principal, title="F02")
        self.rev = dp["rev"]
        r = package.import_package(self.principal, self._full_pkg(),
                                   project_id=dp["id"], idempotency_key="K",
                                   expected_revision=self.rev,
                                   zip_bytes=_zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16}))
        self.assertEqual(r["status"], "imported", r)

    def _expect_409(self, **kw):
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal, kw.pop("pkg", self._full_pkg()),
                                   project_id=kw.pop("project_id", self.dp_id),
                                   idempotency_key="K", **kw)
        self.assertEqual(cm.exception.status, 409)

    def test_same_key_replays_done(self):
        self._first()
        self.dp_id = package.import_package(
            self.principal, self._full_pkg(), project_id=self._dp_files_key(),
            idempotency_key="K", expected_revision=self.rev,
            zip_bytes=_zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16}))["result"]["project_id"]
        self.assertEqual(self.dp_id, self._dp_files_key())

    def _dp_files_key(self):
        # 取第一次匯入建立的專案 id（DONE replay 需同鍵同內容）
        files = list((self.tmp / "director").glob("*.json"))
        self.assertEqual(len(files), 1)
        return json.loads(files[0].read_text())["id"]

    def test_hash_covers_target(self):
        self._first()
        other = director.create_project(self.principal, title="其他")
        self.dp_id = other["id"]
        self._expect_409(expected_revision=other["rev"],
                         zip_bytes=_zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16}))

    def test_hash_covers_expected_revision(self):
        self._first()
        self.dp_id = self._dp_files_key()
        self._expect_409(expected_revision=self.rev + 5,
                         zip_bytes=_zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16}))

    def test_hash_covers_media_bytes(self):
        self._first()
        self.dp_id = self._dp_files_key()
        # r2-low：expected_revision 與首次同值——409 只能來自媒體位元組摘要差異
        self._expect_409(expected_revision=self.rev,
                         zip_bytes=_zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x01" * 16}))

    def test_hash_covers_declared_sha256_absence(self):
        self._first()
        self.dp_id = self._dp_files_key()
        self._expect_409(pkg=self._full_pkg(with_sha=False), expected_revision=self.rev + 5,
                         zip_bytes=_zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16}))


class F08MediaAfterAuthzTest(PackageTestBase):
    """F-08：媒體落盤須在授權與 revision 檢查之後；失敗時正式媒體目錄零新檔、staging 清空。"""

    def _asset_pkg(self):
        return _pkg(assets=[{"asset_ref": "a1", "path": "shot1.png", "kind": "image"}])

    def test_stale_revision_leaves_no_media_files(self):
        dp = director.create_project(self.principal, title="F08")
        z = _zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16})
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal, self._asset_pkg(), project_id=dp["id"],
                                   expected_revision=dp["rev"] + 99, zip_bytes=z)
        self.assertEqual(cm.exception.status, 409)
        root = director.media_root(dp["id"])
        self.assertEqual([p.name for p in root.rglob("*") if p.is_file()], [])
        # staging 亦已清空
        staging = root.parent / ".staging"
        self.assertFalse(staging.exists() or any(staging.rglob("*")), list(staging.rglob("*")) if staging.exists() else [])

    def test_unauthorized_leaves_no_media_files(self):
        dp = director.create_project(self.principal, title="F08b")
        z = _zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16})
        with mock.patch.object(director, "_dev_anonymous", return_value=False), \
             mock.patch.object(workspace, "authorize",
                               side_effect=workspace.forbidden()):
            p = authz.Principal(user_id=1)
            with self.assertRaises(workspace.AuthzError):
                package.import_package(p, self._asset_pkg(), project_id=dp["id"],
                                       expected_revision=dp["rev"], zip_bytes=z)
        root = director.media_root(dp["id"])
        self.assertEqual([p2.name for p2 in root.rglob("*") if p2.is_file()], [])

    def test_media_not_published_when_lock_recheck_fails(self):
        """precheck 後、鎖內檢查前被併發寫入推進 rev → 鎖內 409，正式媒體目錄零新檔。"""
        import contextlib
        dp = director.create_project(self.principal, title="F08c")
        z = _zip({"shot1.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 16})
        orig_lock = store.document_lock

        @contextlib.contextmanager
        def bump_lock(ns, dp_id):
            with orig_lock(ns, dp_id):
                # 直接寫檔（不得走 store.save_document——其內部會再進 document_lock → 遞迴）
                f = store.DIRECTOR / f"{dp_id}.json"
                d = json.loads(f.read_text(encoding="utf-8"))
                d["title"] = "被併發改寫"
                d["rev"] = int(d.get("rev") or 0) + 1  # 併發寫入：rev +1
                f.write_text(json.dumps(d, ensure_ascii=False))
                yield

        with mock.patch.object(store, "document_lock", bump_lock):
            with self.assertRaises(director.DirectorError) as cm:
                package.import_package(self.principal, self._asset_pkg(), project_id=dp["id"],
                                       expected_revision=dp["rev"], zip_bytes=z)
        self.assertEqual(cm.exception.status, 409)
        root = director.media_root(dp["id"])
        self.assertEqual([p.name for p in root.iterdir() if p.is_file()], [])


class F01TruncatedMediaRepairTest(PackageTestBase):
    """F-01：中斷寫入的正式媒體殘檔，重試時以 staging 版本修復（sha256 與 receipt 一致）。"""

    def test_truncated_existing_media_repaired_on_retry(self):
        dp = director.create_project(self.principal, title="F01")
        data = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        import hashlib
        sha = hashlib.sha256(data).hexdigest()
        truncated_name = f"{sha[:16]}.png"
        root = director.media_root(dp["id"])
        (root / truncated_name).write_bytes(data[:5])  # 預置截斷殘檔（同名、內容不符）
        pkg = _pkg(assets=[{"asset_ref": "a1", "path": "shot1.png", "kind": "image"}])
        r = package.import_package(self.principal, pkg, project_id=dp["id"],
                                   expected_revision=dp["rev"],
                                   zip_bytes=_zip({"shot1.png": data}))
        self.assertEqual(r["status"], "imported", r)
        got = (root / truncated_name).read_bytes()
        self.assertEqual(hashlib.sha256(got).hexdigest(), sha)  # 修復為完整內容
        self.assertEqual(r["result"]["media"][0]["sha256"], sha)
        self.assertEqual(r["result"]["media"][0]["file"], truncated_name)


class F04DeletedRequiresIdTest(PackageTestBase):
    """F-04：deleted 項目必須有非空 id；刪除只用 id 精確比對（不得清空集合）。"""

    def test_deleted_without_id_rejected(self):
        dp = director.create_project(self.principal, title="F04")
        base = _pkg(shots=[{"shot_id": "sh_0123456789ab", "title": "鏡1"}])
        r = package.import_package(self.principal, base, project_id=dp["id"],
                                   expected_revision=dp["rev"])
        self.assertEqual(r["status"], "imported")
        d = director.get_project(self.principal, dp["id"])
        self.assertEqual(len(d["shots"]), 1)
        # schema 缺 id → 422；shots 不變
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal, _pkg(shots=[{"deleted": True}]),
                                   project_id=dp["id"], expected_revision=d["rev"])
        self.assertEqual(cm.exception.status, 422)
        d2 = director.get_project(self.principal, dp["id"])
        self.assertEqual(len(d2["shots"]), 1, d2["shots"])  # 未被清空

    def test_deleted_with_id_precise_match(self):
        dp = director.create_project(self.principal, title="F04b")
        base = _pkg(shots=[{"shot_id": "sh_0123456789ab", "title": "鏡1"},
                           {"shot_id": "sh_aaaaaaaaaaaa", "title": "鏡2"}])
        package.import_package(self.principal, base, project_id=dp["id"],
                               expected_revision=dp["rev"])
        d = director.get_project(self.principal, dp["id"])
        self.assertEqual(len(d["shots"]), 2)
        r = package.import_package(self.principal,
                                   _pkg(shots=[{"shot_id": "sh_aaaaaaaaaaaa", "deleted": True}]),
                                   project_id=dp["id"], expected_revision=d["rev"])
        self.assertEqual(r["result"]["deleted"], ["sh_aaaaaaaaaaaa"])
        d2 = director.get_project(self.principal, dp["id"])
        self.assertEqual([s["shot_id"] for s in d2["shots"]], ["sh_0123456789ab"])


class F05SourceDocumentImmutableTest(PackageTestBase):
    """F-05：SourceDocument 同 id 內容不可變；REST upsert 僅允許 metadata 修改。"""

    def _base(self):
        return _pkg(source_documents=[{"source_id": "s1", "filename": "a.txt",
                                       "content": "第一版內容", "classification": "internal"}])

    def test_import_same_id_different_content_422(self):
        dp = director.create_project(self.principal, title="F05")
        package.import_package(self.principal, self._base(), project_id=dp["id"],
                               expected_revision=dp["rev"])
        d = director.get_project(self.principal, dp["id"])
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal,
                                   _pkg(source_documents=[{"source_id": "s1", "filename": "a.txt",
                                                           "content": "改成不同的內容"}]),
                                   project_id=dp["id"], expected_revision=d["rev"])
        self.assertEqual((cm.exception.status, cm.exception.code), (422, "source_immutable"))
        d2 = director.get_project(self.principal, dp["id"])
        self.assertEqual(d2["source_documents"][0]["content"], "第一版內容")

    def test_import_same_content_resends_metadata_only(self):
        dp = director.create_project(self.principal, title="F05b")
        package.import_package(self.principal, self._base(), project_id=dp["id"],
                               expected_revision=dp["rev"])
        d = director.get_project(self.principal, dp["id"])
        r = package.import_package(self.principal,
                                   _pkg(source_documents=[{"source_id": "s1", "filename": "a.txt",
                                                           "content": "第一版內容",
                                                           "classification": "public"}]),
                                   project_id=dp["id"], expected_revision=d["rev"])
        d2 = director.get_project(self.principal, dp["id"])
        self.assertEqual(d2["source_documents"][0]["classification"], "public")  # metadata 可改
        self.assertEqual(d2["source_documents"][0]["content"], "第一版內容")  # 內容不變
        self.assertNotIn("s1", r["result"]["updated"] or [])  # 內容相同不算 updated


class F09AssetOwnerPreciseMatchTest(PackageTestBase):
    """F-09：素材歸屬只在正式 AssetVersion 容器精確比對 asset_version_id。"""

    def _pkg_with_av(self, av_id):
        return _pkg(assets=[{"asset_ref": "a1", "existing_asset_version_id": av_id}])

    def test_title_substring_is_not_owner(self):
        # 只有 title 內文含該字串的文件 → 不是擁有者 → 404
        doc_dir = self.tmp / "projects"
        (doc_dir / "bbbbbbbbbbbb.json").write_text(json.dumps(
            {"id": "bbbbbbbbbbbb", "title": "提到 av_fake_target 的專案", "rev": 0, "workspace_id": "w_fake"}), encoding="utf-8")
        (doc_dir / "cccccccccccc.json").write_text(json.dumps(
            {"id": "cccccccccccc", "description": "av_fake_target", "rev": 0, "workspace_id": "w_fake"}), encoding="utf-8")
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal, self._pkg_with_av("av_fake_target"))
        self.assertEqual((cm.exception.status, cm.exception.message[:20])[0], 404)
        self.assertIn("不存在", cm.exception.message)

    def test_versions_container_is_owner(self):
        # 正式容器（shots[*].image_versions[*].asset_version_id）→ 找到 owner
        doc_dir = self.tmp / "projects"
        (doc_dir / "dddddddddddd.json").write_text(json.dumps(
            {"id": "dddddddddddd", "title": "素材庫", "rev": 0, "workspace_id": "w_own",
             "shots": [{"shot_id": "S1", "image_versions": [{"asset_version_id": "av_real_target"}]}]}),
            encoding="utf-8")
        # dev anon：不做 read 授權 → 應視為找到 owner（不 404）
        r = package.import_package(self.principal, self._pkg_with_av("av_real_target"))
        self.assertEqual(r["status"], "imported")
        self.assertEqual(r["result"]["media"][0]["existing_asset_version_id"], "av_real_target")

    def test_matching_text_in_body_but_not_in_container_is_not_owner(self):
        # 文件 body 內有該 id 字串但無任何 *_versions 容器 → 不是 owner
        (self.tmp / "projects" / "eeeeeeeeeeee.json").write_text(json.dumps(
            {"id": "eeeeeeeeeeee", "rev": 0, "workspace_id": "w_fake",
             "script": {"format": "markdown", "body": "見 av_body_only 說明"}}), encoding="utf-8")
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal, self._pkg_with_av("av_body_only"))
        self.assertEqual(cm.exception.status, 404)


class R2MediumSourceKeyBypassTest(PackageTestBase):
    """r2-medium：不可變判定以實際 content 為準（保留舊 hash 換新內容 → 422）。"""

    def test_old_hash_with_new_content_rejected(self):
        dp = director.create_project(self.principal, title="R2M1")
        pkg1 = _pkg(source_documents=[{"source_id": "s1", "filename": "a.txt",
                                       "content": "只有一行", "content_hash": "whatever"}])
        r = package.import_package(self.principal, pkg1, project_id=dp["id"],
                                   expected_revision=dp["rev"])
        self.assertEqual(r["status"], "imported")
        d = director.get_project(self.principal, dp["id"])
        # 保留「同一個 content_hash 值」、換新內容 → 應 422（不可被宣告 hash 繞過）
        with self.assertRaises(director.DirectorError) as cm:
            package.import_package(self.principal,
                                   _pkg(source_documents=[{"source_id": "s1", "filename": "a.txt",
                                                           "content": "假內容第一行\n第二行\n第三行",
                                                           "content_hash": "whatever"}]),
                                   project_id=dp["id"], expected_revision=d["rev"])
        self.assertEqual((cm.exception.status, cm.exception.code), (422, "source_immutable"))


class R2MediumStagingCleanupTest(PackageTestBase):
    """r2-medium-2：_stage_media 失敗須清掉 staging 殘檔（反覆失敗不得占用磁碟）。"""

    def test_stage_failure_cleans_staging(self):
        dp = director.create_project(self.principal, title="R2M2")
        from reach_video.services import package as pkgmod

        def partial_stage(plan, zip_entries, dp_id, import_id):
            st = pkgmod.staging_root(dp_id) / import_id
            st.mkdir(parents=True, exist_ok=True)
            (st / "orphan.bin").write_bytes(b"partial")
            raise director.DirectorError(422, "validation_failed", "staging 驗證失敗")

        with mock.patch.object(pkgmod, "_stage_media", side_effect=partial_stage):
            with self.assertRaises(director.DirectorError) as cm:
                pkgmod.import_package(self.principal, _pkg(), project_id=dp["id"],
                                      expected_revision=dp["rev"])
        self.assertEqual(cm.exception.status, 422)
        # staging 根目錄不得殘留任何檔案（反覆失敗不得占用磁碟）
        root = pkgmod.staging_root(dp["id"])
        self.assertFalse(any(root.iterdir()), list(root.rglob("*")))
