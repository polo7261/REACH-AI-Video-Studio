"""M1-3：Director 儲存（data/director 命名空間、dp_ id、實體 CRUD、revision/409、列表隔離）。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reach_video import store, workspace
from reach_video.services import authz, director, idempotency

DP = "dp_0123456789ab"


def _patch(tmp: Path):
    (tmp / "director").mkdir(parents=True, exist_ok=True)
    (tmp / "projects").mkdir(parents=True, exist_ok=True)
    (tmp / "jobs").mkdir(parents=True, exist_ok=True)
    (tmp / "media").mkdir(parents=True, exist_ok=True)
    return mock.patch.multiple(store, DIRECTOR=tmp / "director", PROJECTS=tmp / "projects",
                               JOBS=tmp / "jobs", MEDIA=tmp / "media")


class DirectorStorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1dir_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)
        # dev 匿名（無 DB）→ 授權略過
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.principal = authz.Principal(user_id=None)

    def _create(self, title="測試導演") -> dict:
        return director.create_project(self.principal, title=title)

    def test_create_stores_in_director_namespace(self):
        dp = self._create()
        self.assertRegex(dp["id"], r"^dp_[a-f0-9]{12}$")
        self.assertTrue((self.tmp / "director" / f"{dp['id']}.json").is_file())
        self.assertEqual(dp["rev"], 1)  # save_document create 後 rev=1

    def test_project_update_revision_and_409(self):
        dp = self._create()
        upd = director.update_project(self.principal, dp["id"], {"title": "改"}, dp["rev"])
        self.assertEqual(upd["title"], "改")
        self.assertEqual(upd["rev"], 2)
        # 用舊 rev → 409 並附目前值
        with self.assertRaises(director.RevisionConflict) as cm:
            director.update_project(self.principal, dp["id"], {"title": "又改"}, dp["rev"])
        self.assertEqual(cm.exception.current_revision, 2)
        self.assertEqual(director.get_project(self.principal, dp["id"])["title"], "改")

    def test_entity_upsert_create_and_update_revision(self):
        dp = self._create()
        e = director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_0123456789ab", "title": "鏡1"})
        self.assertEqual(e["revision"], 0)
        # 更新需 expected_revision=0
        e2 = director.upsert_entity(self.principal, dp["id"], "shots",
                                    {"shot_id": "sh_0123456789ab", "title": "鏡1改",
                                     "revision": e["revision"]},
                                    expected_revision=0)
        self.assertEqual(e2["revision"], 1)
        self.assertEqual(e2["title"], "鏡1改")
        shots = director.get_entities(self.principal, dp["id"], "shots")
        self.assertEqual([s["title"] for s in shots], ["鏡1改"])

    def test_entity_update_conflict_409(self):
        dp = self._create()
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "鏡1"})
        with self.assertRaises(director.RevisionConflict) as cm:
            director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_0123456789ab", "title": "x"},
                                   expected_revision=5)
        self.assertEqual(cm.exception.current_revision, 0)

    def test_entity_delete(self):
        dp = self._create()
        e = director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_0123456789ab", "title": "鏡1"})
        director.delete_entity(self.principal, dp["id"], "shots", "sh_0123456789ab",
                               expected_revision=e["revision"])  # F-10：需 expected_revision
        self.assertEqual(director.get_entities(self.principal, dp["id"], "shots"), [])

    def test_list_projects_excludes_regular_projects(self):
        dp = self._create("導演")
        # 一個普通專案（data/projects）不得出現在 director 列表
        store.save_project({"id": "aaaaaaaaaa", "rev": 0, "title": "普通", "shots": []},
                           create=True)
        ids = [p["id"] for p in director.list_projects(self.principal)]
        self.assertIn(dp["id"], ids)
        self.assertNotIn("aaaaaaaaaa", ids)

    def test_character_and_visual_bible_fields(self):
        """Character/VisualBible 依 CHARACTER_VISUAL_BIBLE.md：欄位完整、revision 遞增。"""
        dp = self._create()
        ch = director.upsert_entity(self.principal, dp["id"], "characters", {
            "character_id": "chr_1a2b3c4d5e6f", "name": "林主持",
            "appearance": {"age_range": "30-35"}, "costume": [],
            "consistency_constraints": {"prompt_anchor": "Asian woman"},
            "provenance": {"kind": "creative", "source_refs": []},
        })
        self.assertEqual(ch["revision"], 0)
        self.assertEqual(ch["provenance"]["kind"], "creative")

    def test_invalid_dp_id_is_404(self):
        from reach_video import workspace
        with self.assertRaises(workspace.AuthzError):
            director.get_project(self.principal, "aaaaaaaaaa")  # pid 格式，非 dp_

    def test_non_dev_anonymous_list_empty_and_create_rejected(self):
        from reach_video import workspace
        store.save_document("director", "dp_aaaaaaaaaaaa",
                            {"id": "dp_aaaaaaaaaaaa", "workspace_id": None, "rev": 0,
                             "title": "A", "shots": []}, create=True)
        p = authz.Principal(user_id=None)
        with mock.patch.object(director, "_dev_anonymous", return_value=False):
            self.assertEqual(director.list_projects(p), [])
            with self.assertRaises(workspace.AuthzError) as cm:
                director.create_project(p, title="x")
            self.assertEqual(cm.exception.status, 404)


if __name__ == "__main__":
    unittest.main()


class F06PersonalAuthorizeTest(unittest.TestCase):
    """F-06：personal workspace 建立分支不得繞過 authz.authorize 交集。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1f06_"))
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
        self.p_prod = mock.patch.object(director, "_dev_anonymous", return_value=False)
        self.p_prod.start()
        self.addCleanup(self.p_prod.stop)

    def test_create_personal_rejected_when_allowlist_excludes_it(self):
        from reach_video import workspace
        p = authz.Principal(user_id=1, workspace_allowlist=frozenset({"w_team"}))
        with mock.patch.object(workspace, "personal_workspace", return_value={"id": "w_personal"}):
            with self.assertRaises(workspace.AuthzError) as cm:
                director.create_project(p, title="偷渡")
        self.assertEqual(cm.exception.status, 404)

    def test_import_new_personal_rejected_when_allowlist_excludes_it(self):
        from reach_video import workspace
        from reach_video.services import package
        p = authz.Principal(user_id=1, workspace_allowlist=frozenset({"w_team"}))
        pkg = {"manifest": {"schema_version": "1.0.0", "title": "F06", "created_at": "2026-12-01T00:00:00Z"},
               "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}
        with mock.patch.object(workspace, "personal_workspace", return_value={"id": "w_personal"}):
            with self.assertRaises(workspace.AuthzError) as cm:
                package.import_package(p, pkg)
        self.assertEqual(cm.exception.status, 404)
        self.assertEqual(list((self.tmp / "director").glob("*.json")), [])


class F07EarlyReturnReauthzTest(unittest.TestCase):
    """F-07：DONE／TAKEOVER receipt 命中的提前返回，須先讀「receipt 目標現值」重新授權。

    場景：step-2 只驗請求者的 personal（allowlist 含 w_personal），但冪等紀錄指向的
    receipt 目標專案在 w_other（allowlist 排除）——未修前提前返回會漏驗。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1f07_"))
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
        self.p_prod = mock.patch.object(director, "_dev_anonymous", return_value=False)
        self.p_prod.start()
        self.addCleanup(self.p_prod.stop)
        from reach_video import workspace
        self.workspace = workspace
        self.p_ws = mock.patch.multiple(
            workspace, personal_workspace=lambda uid: {"id": "w_personal"},
            authorize=lambda action, wid, user_id=None: None)
        self.p_ws.start()
        self.addCleanup(self.p_ws.stop)
        from reach_video.services import package as _pkgmod
        self.pkgmod = _pkgmod
        self.principal = authz.Principal(user_id=1, workspace_allowlist=frozenset({"w_personal"}))
        self.pkg = {"manifest": {"schema_version": "1.0.0", "title": "F07",
                                 "created_at": "2026-12-01T00:00:00Z"},
                    "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}
        # receipt 目標專案：w_other（allowlist 排除）
        self.dp_id = director.new_id("dp")
        self.import_id = director.new_id("imp")
        dp = director._empty_document(self.dp_id, "T", "w_other", 1, None)
        self.receipt = {"import_id": self.import_id, "project_id": self.dp_id, "media": []}
        dp["import_receipts"] = {self.import_id: self.receipt}
        store.save_document(director.NS, self.dp_id, dp, create=True)
        self.pkey = _pkgmod._principal_key(self.principal)

    def test_done_replay_rejected_when_receipt_target_not_authorized(self):
        # 種子：已完成（DONE）的冪等紀錄，result 指向 w_other 的專案（sha 須與重送 envelope 一致）
        idempotency.claim(self.pkey, self.pkgmod.OPERATION, "k1",
                          self.pkgmod.request_hash(self.pkg, None, "w_personal", None, []),
                          {"project_id": self.dp_id, "import_id": self.import_id})
        idempotency.complete(self.pkey, self.pkgmod.OPERATION, "k1", self.receipt)
        with self.assertRaises(self.workspace.AuthzError) as cm:
            self.pkgmod.import_package(self.principal, self.pkg, idempotency_key="k1")
        self.assertEqual(cm.exception.status, 404)

    def test_takeover_receipt_hit_rejected_when_receipt_target_not_authorized(self):
        # 種子：pending 逾時（fail）→ takeover；JSON 已提交（receipt 存在於 w_other 專案）
        idempotency.claim(self.pkey, self.pkgmod.OPERATION, "k1",
                          self.pkgmod.request_hash(self.pkg, None, "w_personal", None, []),
                          {"project_id": self.dp_id, "import_id": self.import_id})
        idempotency.fail(self.pkey, self.pkgmod.OPERATION, "k1")
        with self.assertRaises(self.workspace.AuthzError) as cm:
            self.pkgmod.import_package(self.principal, self.pkg, idempotency_key="k1")
        self.assertEqual(cm.exception.status, 404)


class F03RevisionFromExistingTest(unittest.TestCase):
    """F-03：實體 revision 一律「鎖內既有版本 + 1」，忽略輸入 revision。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1f03_"))
        for d in ("director", "projects", "jobs", "media", "idempotency"):
            (self.tmp / d).mkdir(parents=True, exist_ok=True)
        _start(self, self.tmp)

    def test_entity_revision_ignores_input_and_bumps_from_existing(self):
        dp = director.create_project(authz.Principal(user_id=None), title="F03")
        shot = {"shot_id": DP, "title": "v1"} if False else {"shot_id": "sh_0123456789ab", "title": "v1"}
        e0 = director.upsert_entity(authz.Principal(user_id=None), dp["id"], "shots", dict(shot))
        self.assertEqual(e0["revision"], 0)
        # 輸入 payload 帶 revision=999 → 應忽略，用既有 0+1
        up1 = dict(shot, title="v2", revision=999)
        e1 = director.upsert_entity(authz.Principal(user_id=None), dp["id"], "shots", up1,
                                    expected_revision=0)
        self.assertEqual(e1["revision"], 1, e1)
        up2 = dict(shot, title="v3", revision=1)  # 舊值重放也應推進
        e2 = director.upsert_entity(authz.Principal(user_id=None), dp["id"], "shots", up2,
                                    expected_revision=1)
        self.assertEqual(e2["revision"], 2, e2)
        # 舊 expected_revision=1 → 409，實體不變
        with self.assertRaises(director.RevisionConflict):
            director.upsert_entity(authz.Principal(user_id=None), dp["id"], "shots",
                                   dict(shot, title="v4"), expected_revision=1)
        cur = director.get_entity(authz.Principal(user_id=None), dp["id"], "shots", shot["shot_id"])
        self.assertEqual(cur["title"], "v3")

    def test_merge_revision_from_existing(self):
        """export 回流：payload 帶舊 revision → 仍以鎖內既有版本 +1（涵蓋清單/單例/storyboard）。"""
        from reach_video.services import package as pkgmod
        dp = director._empty_document("dp_0123456789ab", "T", None, None, None)
        dp["shots"] = [{"shot_id": "sh_0123456789ab", "title": "v1", "revision": 3}]
        dp["script"] = {"format": "markdown", "body": "v1", "revision": 5}
        dp["storyboards"] = [{"storyboard_id": "sb_0123456789ab", "revision": 2}]
        pkg = {"shots": [{"shot_id": "sh_0123456789ab", "title": "v2", "revision": 1}],
               "script": {"format": "markdown", "body": "v2", "revision": 1},
               "storyboard": {"storyboard_id": "sb_0123456789ab", "revision": 1}}
        pkgmod._apply_merge(dp, pkg, [], {})
        self.assertEqual(dp["shots"][0]["revision"], 4, dp["shots"][0])   # 既有 3+1，非輸入 1+1
        self.assertEqual(dp["script"]["revision"], 6, dp["script"])       # 既有 5+1
        self.assertEqual(dp["storyboards"][0]["revision"], 3, dp["storyboards"][0])


def _start(self, tmp):
    import contextlib
    ps = [
        mock.patch.multiple(store, DIRECTOR=tmp / "director", PROJECTS=tmp / "projects",
                            JOBS=tmp / "jobs", MEDIA=tmp / "media"),
        mock.patch.object(idempotency, "IDEM_ROOT", tmp / "idempotency"),
        mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"}),
    ]
    for p in ps:
        p.start()
        self.addCleanup(p.stop)


class F10DeleteExpectedRevisionTest(unittest.TestCase):
    """F-10：實體 DELETE 必須帶 expected_revision，鎖內比對；不符 409、缺少 422。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1f10_"))
        for d in ("director", "projects", "jobs", "media", "idempotency"):
            (self.tmp / d).mkdir(parents=True, exist_ok=True)
        _start(self, self.tmp)
        p = authz.Principal(user_id=None)
        self.p = p
        self.dp = director.create_project(p, title="F10")
        self.e = director.upsert_entity(p, self.dp["id"], "shots",
                                        {"shot_id": "sh_0123456789ab", "title": "鏡1"})

    def test_delete_missing_expected_revision_422(self):
        with self.assertRaises(director.DirectorError) as cm:
            director.delete_entity(self.p, self.dp["id"], "shots", "sh_0123456789ab")
        self.assertEqual(cm.exception.status, 422)
        self.assertIsNotNone(director.get_entity(self.p, self.dp["id"], "shots", "sh_0123456789ab"))

    def test_delete_stale_revision_409_entity_kept(self):
        with self.assertRaises(director.RevisionConflict):
            director.delete_entity(self.p, self.dp["id"], "shots", "sh_0123456789ab",
                                   expected_revision=self.e["revision"] + 5)
        self.assertIsNotNone(director.get_entity(self.p, self.dp["id"], "shots", "sh_0123456789ab"))

    def test_delete_with_current_revision_ok(self):
        director.delete_entity(self.p, self.dp["id"], "shots", "sh_0123456789ab",
                               expected_revision=self.e["revision"])
        with self.assertRaises(workspace.not_found().__class__):
            director.get_entity(self.p, self.dp["id"], "shots", "sh_0123456789ab")


class R2High2LockReauthzImportTest(unittest.TestCase):
    """r2-high：新建匯入鎖內須重用 step-2 解析的 workspace 並重新授權（撤權 → 404、零落盤）。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m1r2h2_"))
        for d in ("director", "projects", "jobs", "media", "idempotency"):
            (self.tmp / d).mkdir(parents=True, exist_ok=True)
        _start(self, self.tmp)
        self.p_prod = mock.patch.object(director, "_dev_anonymous", return_value=False)
        self.p_prod.start()
        self.addCleanup(self.p_prod.stop)
        from reach_video import workspace
        self.workspace = workspace

    def test_revoked_between_step2_and_lock_rejected(self):
        from reach_video.services import package as pkgmod
        calls = {"n": 0}

        def flaky_authorize(action, wid, user_id=None):
            calls["n"] += 1
            if calls["n"] >= 2:  # step-2 通過；鎖內重新授權 → 撤權
                raise self.workspace.forbidden()

        with mock.patch.multiple(self.workspace,
                                 personal_workspace=lambda uid: {"id": "w_personal"},
                                 authorize=flaky_authorize):
            p = authz.Principal(user_id=1)
            pkg = {"manifest": {"schema_version": "1.0.0", "title": "H2",
                                "created_at": "2026-12-01T00:00:00Z"},
                   "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}
            with self.assertRaises(self.workspace.AuthzError) as cm:
                pkgmod.import_package(p, pkg)
            self.assertIn(cm.exception.status, (403, 404))  # 撤權（角色不足 403／非成員 404）皆拒
        self.assertEqual(list((self.tmp / "director").glob("*.json")), [])
        staging_root = self.tmp / "media" / "director" / ".staging"
        self.assertFalse(any(staging_root.rglob("*")) if staging_root.exists() else False)

    def test_lock_uses_same_workspace_as_request_hash(self):
        from reach_video.services import package as pkgmod
        seen = []
        real_authz = authz.authorize

        def spy(action, wid, *a, **kw):
            seen.append((action, wid))
            return real_authz(action, wid, *a, **kw) if False else None

        with mock.patch.multiple(self.workspace,
                                 personal_workspace=lambda uid: {"id": "w_personal"},
                                 authorize=lambda action, wid, user_id=None: seen.append((action, wid))):
            p = authz.Principal(user_id=1, workspace_allowlist=frozenset({"w_personal"}))
            pkg = {"manifest": {"schema_version": "1.0.0", "title": "H2b",
                                "created_at": "2026-12-01T00:00:00Z"},
                   "shots": [{"shot_id": "sh_0123456789ab", "title": "鏡1"}]}
            r = pkgmod.import_package(p, pkg)
            self.assertEqual(r["status"], "imported")
        d = json.loads((self.tmp / "director" / f"{r['result']['project_id']}.json").read_text())
        self.assertEqual(d["workspace_id"], "w_personal")
        # step-2 與鎖內都對 w_personal 授權
        self.assertTrue(all(w == "w_personal" for _, w in seen), seen)


class RecoverStaleTurnsTest(unittest.TestCase):
    """M3-10：turn worker 是 daemon thread——服務重啟即消失，running turn 永遠 running、
    前端無限輪詢。啟動掃描（recover_stale_turns）＋thread 起不來當場標 failed。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m3p10_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.principal = authz.Principal(user_id=None)
        self.dp = director.create_project(self.principal, title="回收測試")
        self.conv = director.create_conversation(self.principal, self.dp["id"], title="c")

    def _inject_turns(self, turns: dict) -> None:
        with store.document_lock(director.NS, self.dp["id"]):
            doc = store.load_document(director.NS, self.dp["id"])
            doc["conversations"][self.conv["id"]]["turns"] = turns
            store.save_document(director.NS, self.dp["id"], doc)

    def _turns(self) -> dict:
        doc = store.load_document(director.NS, self.dp["id"])
        return doc["conversations"][self.conv["id"]]["turns"]

    def test_only_running_turns_marked_failed(self):
        now = director._now()
        self._inject_turns({
            "turn_running": {"id": "turn_running", "status": "running", "started_at": now},
            "turn_done": {"id": "turn_done", "status": "done", "started_at": now},
            "turn_failed": {"id": "turn_failed", "status": "failed", "error": "x", "started_at": now},
        })
        self.assertEqual(director.recover_stale_turns(), 1)
        turns = self._turns()
        self.assertEqual(turns["turn_running"]["status"], "failed")
        self.assertEqual(turns["turn_running"]["error"], director.STALE_TURN_MESSAGE)
        self.assertIn("finished_at", turns["turn_running"])
        self.assertEqual(turns["turn_done"]["status"], "done")  # 終態不動
        self.assertEqual(turns["turn_failed"]["error"], "x")    # 既有失敗訊息不覆寫

    def test_recover_is_idempotent_and_zero_when_clean(self):
        self.assertEqual(director.recover_stale_turns(), 0)
        self.assertEqual(director.recover_stale_turns(), 0)
        self._inject_turns({"turn_x": {"id": "turn_x", "status": "running",
                                       "started_at": director._now()}})
        self.assertEqual(director.recover_stale_turns(), 1)
        self.assertEqual(director.recover_stale_turns(), 0)  # 第二輪不再處理

    def test_broken_document_skipped(self):
        (self.tmp / "director" / "broken.json").write_text("{", encoding="utf-8")
        self.assertEqual(director.recover_stale_turns(), 0)  # 壞檔不擋掃描、不拋錯

    def test_start_turn_thread_failure_marks_failed_immediately(self):
        class BoomThread:
            def __init__(self, *a, **k):
                pass

            def start(self):
                raise RuntimeError("can't start new thread")

        with mock.patch.object(director.threading, "Thread", BoomThread):
            with self.assertRaises(RuntimeError):
                director.start_turn(self.principal, self.dp["id"], self.conv["id"], text="你好")
        (turn,) = self._turns().values()
        self.assertEqual(turn["status"], "failed")
        self.assertEqual(turn["error"], "can't start new thread")
