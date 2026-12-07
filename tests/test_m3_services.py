"""M3 服務層驗收（AI_DIRECTOR_V3.md／MIGRATION_PLAN.md §2、§3）。

- M3-2a 對話與非同步 turn：start_turn 立即回 turn_id、背景完成、輪詢可見、重新整理不遺失
- M3-2b 結構化輸出：JSON envelope（response_type）＋schema 驗證＋apply_proposal 部分套用
- M3-2c workspace 範本：save/list/apply/delete（PG migration 007；apply → upsert＋provenance origin=template）
- M3-2d entity 版本歷史（cap 20）＋欄位級 diff
- M3-2e 事實確認（provenance.fact_confirmed）＋Skill stale（sha256 比對）＋from-legacy 冪等升級
"""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from reach_video import store, workspace
from reach_video.services import authz, director, schema, wtemplates
from reach_video.services.director import DirectorError

PID = "b3a9c2d1e4"


def _patch(tmp: Path):
    for sub in ("director", "projects", "jobs", "media"):
        (tmp / sub).mkdir(parents=True, exist_ok=True)
    return mock.patch.multiple(store, DIRECTOR=tmp / "director", PROJECTS=tmp / "projects",
                               JOBS=tmp / "jobs", MEDIA=tmp / "media")


def _wait_turn(dp_id: str, conv_id: str, turn_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        t = director.get_turn(authz.Principal(user_id=None), dp_id, conv_id, turn_id)
        if t["status"] in ("done", "failed"):
            return t
        time.sleep(0.05)
    raise AssertionError(f"turn 未在 {timeout}s 內完成：{t}")


class M3ServicesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m3svc_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.principal = authz.Principal(user_id=None)

    def _dp(self, title="M3 測試"):
        return director.create_project(self.principal, title=title)

    # ================= M3-2a =================
    def test_conversation_create_list_get(self):
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"], title="第一集")
        self.assertRegex(conv["id"], r"^conv_[a-f0-9]{12}$")
        self.assertEqual(conv["title"], "第一集")
        self.assertEqual(conv["messages"], [])
        lst = director.list_conversations(self.principal, dp["id"])["conversations"]
        self.assertEqual([c["id"] for c in lst], [conv["id"]])
        got = director.get_conversation(self.principal, dp["id"], conv["id"])
        self.assertEqual(got["id"], conv["id"])
        # 不存在 → 404
        with self.assertRaises(director.DirectorError) as cm:
            director.get_conversation(self.principal, dp["id"], "conv_ffffffffffff")
        self.assertEqual(cm.exception.status, 404)

    def test_start_turn_async_and_persisted(self):
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"], title="對話")
        with mock.patch("reach_video.providers.chat", return_value="{" 
                        '"response_type":"text","text":"你好，這是回覆"}') as chat:
            out = director.start_turn(self.principal, dp["id"], conv["id"],
                                      text="幫我寫劇本", mode="original")
            turn_id = out["turn_id"]
            self.assertRegex(turn_id, r"^turn_[a-f0-9]{12}$")
            t = _wait_turn(dp["id"], conv["id"], turn_id)
            self.assertEqual(t["status"], "done")
            self.assertEqual(t["response_type"], "text")
            self.assertEqual(chat.call_count, 1)
        conv_now = director.get_conversation(self.principal, dp["id"], conv["id"])
        roles = [m["role"] for m in conv_now["messages"]]
        self.assertEqual(roles, ["user", "assistant"])  # 重新整理後仍在（持久化）
        self.assertEqual(conv_now["messages"][0]["turn_id"], turn_id)
        self.assertEqual(conv_now["messages"][1]["content"], "你好，這是回覆")

    def test_turn_model_failure_marks_failed(self):
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        from reach_video.providers import ProviderError
        with mock.patch("reach_video.providers.chat", side_effect=ProviderError("minimax", "模型逾時")):
            out = director.start_turn(self.principal, dp["id"], conv["id"], text="x", mode="original")
            t = _wait_turn(dp["id"], conv["id"], out["turn_id"])
        self.assertEqual(t["status"], "failed")
        self.assertIn("逾時", t["error"])
        # 使用者訊息不因 turn 失敗而遺失（start_turn 先行落盤）
        conv_now = director.get_conversation(self.principal, dp["id"], conv["id"])
        self.assertEqual([m["role"] for m in conv_now["messages"]], ["user"])
        self.assertEqual(conv_now["messages"][0]["content"], "x")

    # ================= M3-2b =================
    def test_envelope_schema_validation(self):
        schema_path = Path(schema.SCHEMA_PATH).parents[1] / "director-turn" / "1.json"
        v = schema.Validator(schema.load_schema(schema_path))
        v.validate({"response_type": "text", "text": "hi"})
        v.validate({"response_type": "question", "text": "要幾鏡？",
                    "question": {"options": ["3 鏡", "5 鏡"]}})
        v.validate({"response_type": "proposal", "text": "建議如下",
                    "proposal": {"shots": [{"shot_id": "sh_0123456789ab", "title": "開場"}]}})
        v.validate({"response_type": "error", "error": {"code": "x", "message": "y"}})
        for rt in ("gossip", "raw"):
            with self.assertRaises(schema.ValidationError):
                v.validate({"response_type": rt})

    def test_parse_envelope_fallback_to_text(self):
        ok = director.parse_envelope('{"response_type":"text","text":"a"}')
        self.assertEqual(ok["response_type"], "text")
        fb = director.parse_envelope("這不是 JSON，模型沒遵守協定")
        self.assertEqual(fb["response_type"], "text")
        self.assertEqual(fb["text"], "這不是 JSON，模型沒遵守協定")
        self.assertTrue(fb.get("parse_warning"))
        # schema 不合（response_type 未知）→ 降級 text
        bad = director.parse_envelope('{"response_type":"gossip"}')
        self.assertEqual(bad["response_type"], "text")
        self.assertTrue(bad.get("parse_warning"))

    def test_parse_envelope_bare_shots_degrades_not_promoted(self):
        # R-ENVELOPE：D.3c 裁示「不採」——裸 {"shots":[…]}（缺 response_type）維持降級 text，
        # 不得被合成為 proposal（資料契約不變；UI 端以 parse_warning 提示＋原文收合）。
        bare = director.parse_envelope('{"shots": [{"title": "裸鏡"}]}')
        self.assertEqual(bare["response_type"], "text")
        self.assertIn("shots", bare["text"])
        self.assertTrue(bare.get("parse_warning"))

    def test_system_prompt_declares_envelope_discipline(self):
        # R-ENVELOPE（D.3d＋Phase F）：格式要求仍須包信封；未指定目標模型不得附模型專屬參數。
        for mode in ("original", "adapt", "direct"):
            sp = director._system_prompt(mode)
            self.assertIn("不得省略信封或以裸 JSON 取代", sp)
            self.assertIn("不得附加任何模型專屬參數", sp)

    def test_apply_proposal_creates_entities_and_script(self):
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        envelope = {"response_type": "proposal", "text": "已擬分鏡",
                    "proposal": {"script": {"format": "script_v1", "body": "FADE IN…"},
                                 "shots": [{"title": "開場", "duration_estimate": "5/1"}],
                                 "characters": [{"name": "小方",
                                                 "provenance": {"kind": "fact"}}]}}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, dp["id"], conv["id"], text="x", mode="adapt")
            turn = _wait_turn(dp["id"], conv["id"], out["turn_id"])
        self.assertEqual(turn["response_type"], "proposal")
        self.assertIsNotNone(turn.get("proposal"))
        # 套用（部分：只要 shots＋script，跳過 characters）
        applied = director.apply_proposal(self.principal, dp["id"], conv["id"], out["turn_id"],
                                          types=("script", "shots"))
        self.assertIn("script", applied["applied"])
        self.assertIn("shots", applied["applied"])
        self.assertNotIn("characters", applied["applied"])
        dp2 = director.get_project(self.principal, dp["id"])
        self.assertEqual(dp2["script"]["body"], "FADE IN…")
        self.assertEqual(dp2["shots"][0]["title"], "開場")
        self.assertEqual(dp2["characters"], [])  # 未套用
        # 部分套用不受 turn 狀態影響（已 done 的 turn 可再套其他 types）
        applied2 = director.apply_proposal(self.principal, dp["id"], conv["id"], out["turn_id"],
                                           types=("characters",))
        self.assertEqual(applied2["applied"], ["characters"])
        dp3 = director.get_project(self.principal, dp["id"])
        self.assertEqual(dp3["characters"][0]["name"], "小方")
        self.assertEqual(dp3["characters"][0]["provenance"]["origin"], "ai_chat")
        # 手動新增的實體維持 M1 慣例（top-level origin=user；無 provenance）不受提案影響
        shot = director.upsert_entity(self.principal, dp["id"], "shots",
                                      {"shot_id": "sh_ffffffffffff", "title": "補鏡"})
        self.assertEqual(shot.get("origin"), "user")
        self.assertIsNone(shot.get("provenance"))

    def test_apply_proposal_stale_base_revision_not_overwrite(self):
        """M3-r1 M3-01：proposal 產生時記錄各目標 base_revision；套用時逐一比對，
        舊提案覆寫新人工修改 → 409 衝突（不得以最新 rev 自動覆寫）。"""
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "既有鏡"})
        envelope = {"response_type": "proposal", "text": "",
                    "proposal": {"shots": [{"shot_id": "sh_0123456789ab", "title": "提案鏡"}]}}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, dp["id"], conv["id"], text="x", mode="adapt")
            _wait_turn(dp["id"], conv["id"], out["turn_id"])
        # turn 內有記錄 base_revision（提案當下既有鏡 revision=0——建立時為 0）
        turn = director.get_turn(self.principal, dp["id"], conv["id"], out["turn_id"])
        self.assertEqual(turn.get("proposal_base"), {"shots": {"sh_0123456789ab": 0}})
        # 提案後人工改了同一鏡（revision 1）
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "人工修改"},
                               expected_revision=0)
        with self.assertRaises(DirectorError) as ctx:
            director.apply_proposal(self.principal, dp["id"], conv["id"], out["turn_id"])
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(getattr(ctx.exception, "payload", {}).get("conflicts"),
                         [{"type": "shots", "shot_id": "sh_0123456789ab",
                           "base_revision": 0, "current_revision": 1,
                           "reason": "revision_conflict"}])
        cur = director.get_entity(self.principal, dp["id"], "shots", "sh_0123456789ab")
        self.assertEqual(cur["title"], "人工修改", "舊提案不得以最新 rev 自動覆寫")

    def test_apply_proposal_records_receipt(self):
        """M3-r1 M3-05（伺服端）：套用 proposal 後在 turn 記錄 applied_receipts
        （UI 重新開啟對話時依此還原操作區狀態）。"""
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        envelope = {"response_type": "proposal", "text": "",
                    "proposal": {"shots": [{"title": "開場", "duration_estimate": "5/1"}]}}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, dp["id"], conv["id"], text="x", mode="adapt")
            _wait_turn(dp["id"], conv["id"], out["turn_id"])
        director.apply_proposal(self.principal, dp["id"], conv["id"], out["turn_id"])
        turn = director.get_turn(self.principal, dp["id"], conv["id"], out["turn_id"])
        receipts = turn.get("applied_receipts")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0]["types"], ["shots"])
        self.assertIn("at", receipts[0])
        self.assertIn("rev", receipts[0])
        # 部分套用再記一筆（types 只含本次）
        envelope2 = {"response_type": "proposal", "text": "",
                     "proposal": {"characters": [{"name": "小方"}]}}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope2, ensure_ascii=False)):
            out2 = director.start_turn(self.principal, dp["id"], conv["id"], text="y", mode="adapt")
            _wait_turn(dp["id"], conv["id"], out2["turn_id"])
        director.apply_proposal(self.principal, dp["id"], conv["id"], out2["turn_id"])
        turn2 = director.get_turn(self.principal, dp["id"], conv["id"], out2["turn_id"])
        self.assertEqual([r["types"] for r in turn2["applied_receipts"]], [["characters"]])

    def test_apply_proposal_schema_validation_422_zero_write(self):
        """M3-r1 M3-02：套用前完整驗證所有選取內容——任何一項不合法 → 422 且零寫入。"""
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        envelope = {"response_type": "proposal", "text": "",
                    "proposal": {"script": {"format": "script_v1", "body": "FADE IN…"},
                                 "shots": [17]}}  # items 非物件 → 不合法
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, dp["id"], conv["id"], text="x", mode="adapt")
            _wait_turn(dp["id"], conv["id"], out["turn_id"])
        rev0 = director.get_project(self.principal, dp["id"])["rev"]
        with self.assertRaises(DirectorError) as ctx:
            director.apply_proposal(self.principal, dp["id"], conv["id"], out["turn_id"])
        self.assertEqual(ctx.exception.status, 422)
        dp2 = director.get_project(self.principal, dp["id"])
        self.assertEqual(dp2["rev"], rev0, "不合法提案必須零寫入")
        self.assertIsNone(dp2["script"], "script 不得落盤")
        self.assertEqual(dp2["shots"], [])
        # singleton 未知欄位（additionalProperties=false）→ 422
        envelope2 = {"response_type": "proposal", "text": "",
                     "proposal": {"visual_bible": {"visual_style": "a", "notes": "x"}}}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope2, ensure_ascii=False)):
            out2 = director.start_turn(self.principal, dp["id"], conv["id"], text="y", mode="adapt")
            _wait_turn(dp["id"], conv["id"], out2["turn_id"])
        with self.assertRaises(DirectorError) as ctx2:
            director.apply_proposal(self.principal, dp["id"], conv["id"], out2["turn_id"],
                                    types=("visual_bible",))
        self.assertEqual(ctx2.exception.status, 422)

    def test_apply_proposal_atomic_batch_409(self):
        """M3-r1 M3-03：整批套用原子——第二項衝突 → 409（conflicts 逐項）、
        applied=[] 且第一項（base 相符的更新）確實未落盤。"""
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "既有鏡"})
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_aaaaaaaaaaaa", "title": "將被衝突"})
        envelope = {"response_type": "proposal", "text": "",
                    "proposal": {"shots": [
                        {"shot_id": "sh_0123456789ab", "title": "提案改"},
                        {"shot_id": "sh_aaaaaaaaaaaa", "title": "提案改二"}]}}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, dp["id"], conv["id"], text="x", mode="adapt")
            _wait_turn(dp["id"], conv["id"], out["turn_id"])
        # 提案後人工改第二項 → base 衝突
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_aaaaaaaaaaaa", "title": "人工修改"},
                               expected_revision=0)
        rev0 = director.get_project(self.principal, dp["id"])["rev"]
        with self.assertRaises(DirectorError) as ctx:
            director.apply_proposal(self.principal, dp["id"], conv["id"], out["turn_id"])
        self.assertEqual(ctx.exception.status, 409)
        conflicts = getattr(ctx.exception, "payload", {}).get("conflicts")
        self.assertEqual([(c.get("type"), c.get("shot_id"), c.get("reason")) for c in conflicts],
                         [("shots", "sh_aaaaaaaaaaaa", "revision_conflict")])
        dp2 = director.get_project(self.principal, dp["id"])
        self.assertEqual(dp2["rev"], rev0, "衝突批次必須零寫入")
        self.assertEqual([s["title"] for s in dp2["shots"] if s["shot_id"] == "sh_0123456789ab"],
                         ["既有鏡"], "衝突時第一項不得落盤")
        self.assertEqual([s["title"] for s in dp2["shots"] if s["shot_id"] == "sh_aaaaaaaaaaaa"],
                         ["人工修改"])

    def test_turn_context_snapshot_model_input(self):
        """M3-r1 M3-04：turn 建立時快照模型輸入——FIRST 的模型輸入只含 FIRST 及其
        之前的訊息（延遲讀取也一樣），且 user 訊息不重複附加。"""
        import threading
        captured = []

        def fake_chat(provider, model, messages, **kw):
            captured.append(list(messages))
            return '{"response_type":"text","text":"ok"}'

        threads = []

        class FakeThread(threading.Thread):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                threads.append(self)

            def start(self):
                pass  # 攔下：等兩輪都落盤後手動跑，重現「worker 延遲讀取」

        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        with mock.patch("reach_video.services.director.threading.Thread", FakeThread):
            out1 = director.start_turn(self.principal, dp["id"], conv["id"], text="FIRST",
                                       mode="adapt")
            out2 = director.start_turn(self.principal, dp["id"], conv["id"], text="SECOND",
                                       mode="adapt")
            with mock.patch("reach_video.providers.chat", side_effect=fake_chat):
                for t in threads:  # worker1 此時才讀對話——SECOND 已落盤
                    t._target(*t._args, **t._kwargs)
        m1 = captured[0]
        self.assertEqual(
            sum(1 for m in m1 if m.get("role") == "user" and "FIRST" in (m.get("content") or "")),
            1, "FIRST 的模型輸入中 FIRST 訊息不得重複附加")
        self.assertNotIn("SECOND", json.dumps(m1, ensure_ascii=False),
                         "FIRST 的模型輸入不得含 SECOND 之後落盤的訊息")
        # 快照已持久化在 turn 上
        turn1 = director.get_turn(self.principal, dp["id"], conv["id"], out1["turn_id"])
        self.assertTrue(turn1.get("context_snapshot"))
        self.assertEqual(turn1["context_snapshot"][-1]["content"], "FIRST")

    def test_proposal_base_captured_at_turn_creation(self):
        """M3-r2 M3-01：base 在建立 turn 當下擷取——模型等待期間的人工修改，
        套用時必須 409（修正前：worker 完成時才取 base → 人工修改反被當成 base）。"""
        import threading as _th
        release = _th.Event()

        def fake_chat(provider, model, messages, **kw):
            release.wait(timeout=5)  # 模擬模型等待
            return json.dumps({"response_type": "proposal", "text": "",
                               "proposal": {"shots": [{"shot_id": "sh_0123456789ab",
                                                       "title": "提案鏡"}]}},
                              ensure_ascii=False)

        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "既有鏡"})
        with mock.patch("reach_video.providers.chat", side_effect=fake_chat):
            out = director.start_turn(self.principal, dp["id"], conv["id"], text="x", mode="adapt")
            # 模型等待期間：人工把既有鏡改到 revision 1
            director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_0123456789ab", "title": "人工修改"},
                                   expected_revision=0)
            release.set()
            _wait_turn(dp["id"], conv["id"], out["turn_id"])
        with self.assertRaises(DirectorError) as ctx:
            director.apply_proposal(self.principal, dp["id"], conv["id"], out["turn_id"])
        self.assertEqual(ctx.exception.status, 409)
        conflicts = ctx.exception.payload.get("conflicts") or []
        self.assertEqual(conflicts[0].get("base_revision"), 0, "base 必須是建立 turn 當下的 0")
        self.assertEqual(conflicts[0].get("current_revision"), 1)
        cur = director.get_entity(self.principal, dp["id"], "shots", "sh_0123456789ab")
        self.assertEqual(cur["title"], "人工修改")

    def test_apply_proposal_missing_base_stale_409(self):
        """M3-r2 M3-01：proposal 缺 base（舊資料）→ 409 stale_proposal，不得套用。"""
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        with store.document_lock(director.NS, dp["id"]):
            d = director._load(dp["id"])
            c = d["conversations"][conv["id"]]
            tid = director.new_id("turn")
            now = director._now()
            c.setdefault("turns", {})[tid] = {
                "id": tid, "status": "done", "response_type": "proposal",
                "proposal": {"shots": [{"shot_id": "sh_0123456789ab", "title": "舊提案"}]},
                "request": {"text": "x", "mode": "original", "provider": None, "model": None,
                            "attachment_name": ""},
                "started_at": now, "finished_at": now}
            store.save_document(director.NS, dp["id"], d)
        with self.assertRaises(DirectorError) as ctx:
            director.apply_proposal(self.principal, dp["id"], conv["id"], tid)
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(ctx.exception.code, "stale_proposal")
        dp2 = director.get_project(self.principal, dp["id"])
        self.assertEqual(dp2["shots"], [], "缺 base 的舊提案不得套用")

    def test_apply_proposal_deleted_target_409_no_revive(self):
        """M3-r2 M3-01：目標實體已刪除 → 409 target_deleted，不得復活。"""
        dp = self._dp()
        conv = director.create_conversation(self.principal, dp["id"])
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "既有鏡"})
        envelope = {"response_type": "proposal", "text": "",
                    "proposal": {"shots": [{"shot_id": "sh_0123456789ab", "title": "提案鏡"}]}}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, dp["id"], conv["id"], text="x", mode="adapt")
            _wait_turn(dp["id"], conv["id"], out["turn_id"])
        director.delete_entity(self.principal, dp["id"], "shots", "sh_0123456789ab",
                               expected_revision=0)
        with self.assertRaises(DirectorError) as ctx:
            director.apply_proposal(self.principal, dp["id"], conv["id"], out["turn_id"])
        self.assertEqual(ctx.exception.status, 409)
        conflicts = ctx.exception.payload.get("conflicts") or []
        self.assertEqual(conflicts[0].get("reason"), "target_deleted")
        dp2 = director.get_project(self.principal, dp["id"])
        self.assertNotIn("sh_0123456789ab", [s["shot_id"] for s in dp2["shots"]],
                         "已刪除的目標不得被提案復活")

    # ================= M3-2d（先測，2c 需 DB） =================
    def test_singleton_revision_increments(self):
        """M3-r1 M3-06：script／visual_bible 每次更新 revision＝鎖內既有值＋1（同清單實體）；
        history／diff 以 revision 唯一查找（三版劇本可取中間版本）。"""
        dp = self._dp()
        dp0 = director.get_project(self.principal, dp["id"])
        r1 = director.update_project(self.principal, dp["id"], {"script": {"body": "v1"}}, dp0["rev"])
        r2 = director.update_project(self.principal, dp["id"], {"script": {"body": "v2"}}, r1["rev"])
        r3 = director.update_project(self.principal, dp["id"], {"script": {"body": "v3"}}, r2["rev"])
        self.assertEqual(r1["script"]["revision"], 1)
        self.assertEqual(r2["script"]["revision"], 2)
        self.assertEqual(r3["script"]["revision"], 3)
        # 歷史：覆寫前快照帶舊 revision（新→舊＝2、1；現值 3 不入歷史）
        h = director.entity_history(self.principal, dp["id"], "script", "script")
        self.assertEqual([s["revision"] for s in h], [2, 1])
        # 以 revision 唯一查找：第一版（1）對中間版（2）的 diff
        d = director.entity_diff(self.principal, dp["id"], "script", "script", 1, 2)
        self.assertIn(("body", "v1", "v2"), [(x["field"], x["old"], x["new"]) for x in d])
        d2 = director.entity_diff(self.principal, dp["id"], "script", "script", 2)
        self.assertIn(("body", "v2", "v3"), [(x["field"], x["old"], x["new"]) for x in d2])
        # visual_bible 同規則
        v1 = director.update_project(self.principal, dp["id"], {"visual_bible": {"visual_style": "a"}}, r3["rev"])
        self.assertEqual(v1["visual_bible"]["revision"], 1)

    def test_entity_history_and_diff(self):
        dp = self._dp()
        e1 = director.upsert_entity(self.principal, dp["id"], "shots",
                                    {"shot_id": "sh_0123456789ab", "title": "v1", "seconds": 5})
        director.upsert_entity(self.principal, dp["id"], "shots",
                               {"shot_id": "sh_0123456789ab", "title": "v2", "seconds": 8,
                                "revision": e1["revision"]}, expected_revision=e1["revision"])
        hist = director.entity_history(self.principal, dp["id"], "shots", "sh_0123456789ab")
        self.assertEqual(len(hist), 1)  # 舊版快照（現值不重複存）
        self.assertEqual(hist[0]["snapshot"]["title"], "v1")
        self.assertEqual(hist[0]["revision"], 0)
        diff = director.entity_diff(self.principal, dp["id"], "shots", "sh_0123456789ab", rev_a=0)
        fields = {d["field"]: d for d in diff}
        self.assertEqual(fields["title"]["old"], "v1")
        self.assertEqual(fields["title"]["new"], "v2")
        self.assertEqual(fields["seconds"]["old"], 5)
        self.assertEqual(fields["seconds"]["new"], 8)
        # script singleton 也有歷史（dp rev 隨實體寫入遞增，先重讀）
        rev_now = director.get_project(self.principal, dp["id"])["rev"]
        director.update_project(self.principal, dp["id"],
                                {"script": {"format": "script_v1", "content": "第一版"}}, rev_now)
        rev_now = director.get_project(self.principal, dp["id"])["rev"]
        director.update_project(self.principal, dp["id"],
                                {"script": {"format": "script_v1", "content": "第二版"}}, rev_now)
        shist = director.entity_history(self.principal, dp["id"], "script", "script")
        self.assertEqual(len(shist), 1)
        self.assertEqual(shist[0]["snapshot"]["content"], "第一版")

    def test_history_cap_twenty(self):
        dp = self._dp()
        e = director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_0123456789ab", "title": "v0"})
        for i in range(25):
            e = director.upsert_entity(self.principal, dp["id"], "shots",
                                       {"shot_id": "sh_0123456789ab", "title": f"v{i + 1}",
                                        "revision": e["revision"]}, expected_revision=e["revision"])
        hist = director.entity_history(self.principal, dp["id"], "shots", "sh_0123456789ab")
        self.assertEqual(len(hist), 20)
        self.assertEqual(hist[0]["snapshot"]["title"], "v24")  # 最新在前
        self.assertEqual(hist[-1]["snapshot"]["title"], "v5")  # cap 後最舊被丟棄

    # ================= M3-2e（先測可離線部分） =================
    def test_confirm_facts(self):
        dp = self._dp()
        e = director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_0123456789ab", "title": "開場",
                                    "provenance": {"kind": "fact", "source_refs": ["官方設定集 p1"]}})
        e2 = director.confirm_facts(self.principal, dp["id"], "shots", "sh_0123456789ab",
                                    expected_revision=e["revision"])
        self.assertEqual(e2["provenance"]["fact_confirmed"]["kind"], "fact")
        self.assertTrue(e2["provenance"]["fact_confirmed"]["at"])
        # kind=creative → 422（非事實無需確認）
        c = director.upsert_entity(self.principal, dp["id"], "shots",
                                   {"shot_id": "sh_ffffffffffff", "title": "自由發揮",
                                    "provenance": {"kind": "creative"}})
        with self.assertRaises(director.DirectorError) as cm:
            director.confirm_facts(self.principal, dp["id"], "shots", "sh_ffffffffffff",
                                   expected_revision=c["revision"])
        self.assertEqual(cm.exception.status, 422)

    def test_skill_stale_detects_sha_change(self):
        dp = self._dp()
        skill_root = self.tmp / "skill" / "marketing" / "x-skill"
        skill_root.mkdir(parents=True)
        (skill_root / "SKILL.md").write_text("# v1 內容", encoding="utf-8")
        import hashlib
        sha = hashlib.sha256("# v1 內容".encode("utf-8")).hexdigest()
        director.upsert_entity(self.principal, dp["id"], "skill_references",
                               {"id": "skr_0123456789ab", "slug": "x-skill",
                                "version": "1.0.0", "sha256": sha})
        st = director.skill_stale(self.principal, dp["id"], skill_root=skill_root.parent.parent)
        self.assertFalse(st[0]["stale"])
        (skill_root / "SKILL.md").write_text("# v2 改版了", encoding="utf-8")
        st2 = director.skill_stale(self.principal, dp["id"], skill_root=skill_root.parent.parent)
        self.assertTrue(st2[0]["stale"])
        self.assertNotEqual(st2[0]["current_sha256"], sha)

    def test_upgrade_from_legacy_idempotent(self):
        """M3-r1 M3-07：草稿轉換以真實 _director_parse 輸出為準——script.body＝原劇本、
        legacy 分鏡正規化為 V3 Shot（shot_id 沿用、duration_estimate 有理數字串、
        camera 字串→物件、managed 欄位移除）、冪等。"""
        import re as _re
        from app import _director_parse
        reply = (
            "以下是劇本與分鏡草稿。\n\n```script\nFADE IN：\n\nINT. 出租屋 - 夜\n\n小方盯著螢幕。\n```\n\n"
            "```json\n{\"shots\": [\n"
            "  {\"title\": \"開場鏡\", \"desc\": \"雨夜街道，紙鶴飛過鏡頭前\", \"camera\": \"緩慢推進\", "
            "\"prompt\": \"rainy night street, paper crane\", \"negative\": \"blurry\", "
            "\"motion\": \"slow dolly in\", \"seconds\": 6},\n"
            "  {\"title\": \"特寫\", \"desc\": \"紙鶴停在窗沿\", \"seconds\": 4}\n"
            "]}\n```\n")
        draft = _director_parse(reply, mode="original")
        self.assertTrue(draft["script"].strip(), "測資應含 ```script 區塊")
        self.assertEqual(len(draft["shots"]), 2)
        # 造 legacy plan（dev 模式直寫 store；draft 用 _director_parse 的真實輸出）
        plan = {"id": PID, "name": "舊專案",
                "director": {"conversations": {
                    "conv_111111111111": {"id": "conv_111111111111", "title": "第一集草稿",
                                          "mode": "original",
                                          "messages": [
                                              {"role": "user", "content": "寫個開場"},
                                              {"role": "assistant", "content": "好的", "draft": draft},
                                          ]}},
                    "active_conversation_id": "conv_111111111111",
                    "settings": {"mode": "original"}}}
        with store.project_lock(PID):
            store.save_project(plan, create=True)
        dp1 = director.upgrade_from_legacy(self.principal, PID, "conv_111111111111")
        self.assertEqual(dp1["migrated_from"]["pid"], PID)
        self.assertEqual(dp1["migrated_from"]["conv_id"], "conv_111111111111")
        self.assertEqual(dp1["script"]["format"], "script_v1")
        self.assertEqual(dp1["script"]["body"], draft["script"])
        self.assertIn("FADE IN", dp1["script"]["body"])
        self.assertEqual(dp1["script"]["provenance"], {"origin": "ai_chat", "kind": "creative"})
        self.assertEqual(len(dp1["shots"]), 2)
        s0 = dp1["shots"][0]
        self.assertEqual(s0["title"], "開場鏡")
        self.assertEqual(s0["description"], "雨夜街道，紙鶴飛過鏡頭前")
        self.assertEqual(s0["duration_estimate"], "6/1")
        self.assertEqual(s0["camera"], {"notes": "緩慢推進"})
        self.assertEqual(s0["negative_prompt"], "blurry")
        self.assertEqual(s0["prompt"], "rainy night street, paper crane")
        self.assertEqual(s0["motion"], "slow dolly in")
        self.assertEqual(s0["provenance"], {"origin": "ai_chat", "kind": "creative"})
        self.assertTrue(_re.fullmatch(r"sh_[0-9a-f]{12}", s0["shot_id"]))
        self.assertEqual(dp1["shots"][1]["duration_estimate"], "4/1")
        for s in dp1["shots"]:
            self.assertNotIn("image", s)
            self.assertNotIn("status", s)
            self.assertNotIn("seconds", s)
        # 全部合 V3 shot schema
        prod = schema.load_schema()
        v = schema.Validator(prod)
        for s in dp1["shots"]:
            self.assertEqual(v.errors_for(s, prod["$defs"]["shot"]), [])
        self.assertEqual(dp1["conversations"][list(dp1["conversations"])[0]]["messages"][0]["content"],
                         "寫個開場")
        # 再升級一次 → 同一 dp（冪等）
        dp2 = director.upgrade_from_legacy(self.principal, PID, "conv_111111111111")
        self.assertEqual(dp2["id"], dp1["id"])
        self.assertEqual(len(dp2["conversations"][list(dp2["conversations"])[0]]["messages"]), 2)


if __name__ == "__main__":
    unittest.main()


TEST_URL = __import__("os").environ.get("TEST_DATABASE_URL")


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class M3TemplatesTest(unittest.TestCase):
    """M3-2c workspace 範本（PG）：save/list/apply/delete。"""

    @classmethod
    def setUpClass(cls):
        cls._env = mock.patch.dict("os.environ", {"DATABASE_URL": TEST_URL,
                                                  "APP_ENV": "production"})
        cls._env.start()
        from reach_video.iam import db
        from reach_video.services import authz as _authz
        cls.db = db
        db.migrate()

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens RESTART IDENTITY CASCADE")
            cur.execute("TRUNCATE workspace_templates RESTART IDENTITY CASCADE")
            cur.execute("DELETE FROM workspace_members")
            cur.execute("DELETE FROM workspaces")
        from reach_video.services import authz as _authz
        self.authz = _authz
        self.svc = __import__("reach_video.services.wtemplates", fromlist=["x"])

    def _mkuser_ws(self):
        from reach_video.iam import service
        u = service.bootstrap_owner("tpl@example.com", "correct-horse-battery")
        with self.db.tx() as cur:
            cur.execute(
                "INSERT INTO workspaces (id,type,name,created_by) VALUES (%s,'team','FX',%s)"
                " ON CONFLICT (id) DO NOTHING",
                ("w_tpl0000001", u["id"]),
            )
            cur.execute("INSERT INTO workspace_members (workspace_id,user_id,role)"
                        " VALUES (%s,%s,'owner') ON CONFLICT DO NOTHING", ("w_tpl0000001", u["id"]))
        return u

    def test_template_save_list_apply_delete(self):
        from reach_video.services import director as d
        u = self._mkuser_ws()
        pr = self.authz.Principal(user_id=u["id"])
        row = self.svc.save(pr, "w_tpl0000001", "character",
                            "主角模板", {"name": "小方", "persona": "偵探", "age": 30})
        self.assertGreater(row["id"], 0)
        rows = self.svc.list(pr, "w_tpl0000001")
        self.assertEqual([r["name"] for r in rows], ["主角模板"])
        # apply → upsert character，provenance origin=template
        dp = d.create_project(pr, title="用範本的專案", workspace_id="w_tpl0000001")
        out = self.svc.apply(pr, dp["id"], row["id"])
        chrs = d.get_entities(pr, dp["id"], "characters")
        self.assertEqual(chrs[0]["name"], "小方")
        self.assertEqual(chrs[0]["provenance"]["origin"], "template")
        self.assertEqual(chrs[0]["provenance"]["template_id"], row["id"])
        self.assertEqual(out["character_id"], chrs[0]["character_id"])
        # delete 後 list 空、apply 404
        self.svc.delete(pr, row["id"])
        self.assertEqual(self.svc.list(pr, "w_tpl0000001"), [])
        with self.assertRaises(self.svc.TemplateError) as cm:
            self.svc.apply(pr, dp["id"], row["id"])
        self.assertEqual(cm.exception.status, 404)

    def test_template_non_member_cannot_read(self):
        from reach_video.services import authz as a
        u = self._mkuser_ws()
        inv = __import__("reach_video.iam.service", fromlist=["x"]).create_invitation(
            u | {"system_role": "owner"}, "tpl2@example.com", "member")
        other = __import__("reach_video.iam.service", fromlist=["x"]).redeem(inv["token"],
                                                                             "correct-horse-battery")
        pr = a.Principal(user_id=u["id"])
        self.svc.save(pr, "w_tpl0000001", "visual_bible", "風格", {"palette": ["#fff"]})
        po = a.Principal(user_id=other["id"])
        with self.assertRaises(Exception):
            self.svc.list(po, "w_tpl0000001")
        with self.assertRaises(Exception):
            self.svc.save(po, "w_tpl0000001", "character", "x", {"name": "y"})


class M3P09ReapplyTest(unittest.TestCase):
    """M3-09：無 ID proposal 重送 → 重複實體；內容與收據分兩次寫入 → 中間崩潰失去收據。

    - 同 turn 已套型別重送 → 409 already_applied（新建實體無 revision 可擋）
    - 部分套用（其餘型別）仍允許
    - 內容＋收據單次 save：receipt.rev == 最終 rev，一次 apply 只 +1
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m3p09_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.principal = authz.Principal(user_id=None)
        self.dp = director.create_project(self.principal, title="M3-09 測試")
        self.conv = director.create_conversation(self.principal, self.dp["id"])

    def _proposal_turn(self, proposal: dict, text: str = "提案") -> str:
        envelope = {"response_type": "proposal", "text": "", "proposal": proposal}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, self.dp["id"], self.conv["id"],
                                      text=text, mode="adapt")
            _wait_turn(self.dp["id"], self.conv["id"], out["turn_id"])
        return out["turn_id"]

    def test_reapply_same_turn_rejected_no_duplicate_entities(self):
        turn_id = self._proposal_turn({"shots": [{"title": "開場", "duration_estimate": "5/1"}]})
        r1 = director.apply_proposal(self.principal, self.dp["id"], self.conv["id"], turn_id)
        self.assertEqual(r1["applied"], ["shots"])
        with self.assertRaises(DirectorError) as ctx:
            director.apply_proposal(self.principal, self.dp["id"], self.conv["id"], turn_id)
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(ctx.exception.code, "already_applied")
        # 重送不得再建一批重複實體
        dp2 = director.get_project(self.principal, self.dp["id"])
        self.assertEqual([s["title"] for s in dp2["shots"]], ["開場"])

    def test_partial_reapply_remaining_types_allowed(self):
        turn_id = self._proposal_turn({"shots": [{"title": "開場", "duration_estimate": "5/1"}],
                                       "characters": [{"name": "小方"}]})
        r1 = director.apply_proposal(self.principal, self.dp["id"], self.conv["id"],
                                     turn_id, types=("shots",))
        self.assertEqual(r1["applied"], ["shots"])
        r2 = director.apply_proposal(self.principal, self.dp["id"], self.conv["id"],
                                     turn_id, types=("characters",))
        self.assertEqual(r2["applied"], ["characters"])
        dp2 = director.get_project(self.principal, self.dp["id"])
        self.assertEqual(len(dp2["shots"]), 1)
        self.assertEqual([c["name"] for c in dp2["characters"]], ["小方"])
        # 全部套完後整批重送 → 409
        with self.assertRaises(DirectorError) as ctx:
            director.apply_proposal(self.principal, self.dp["id"], self.conv["id"], turn_id)
        self.assertEqual(ctx.exception.code, "already_applied")

    def test_receipt_single_write_rev_is_final(self):
        turn_id = self._proposal_turn({"shots": [{"title": "開場", "duration_estimate": "5/1"}]})
        rev0 = director.get_project(self.principal, self.dp["id"])["rev"]
        r1 = director.apply_proposal(self.principal, self.dp["id"], self.conv["id"], turn_id)
        dp2 = director.get_project(self.principal, self.dp["id"])
        self.assertEqual(dp2["rev"], rev0 + 1, "一次 apply 只 bump 一次 rev")
        self.assertEqual(r1["rev"], dp2["rev"])
        turn = director.get_turn(self.principal, self.dp["id"], self.conv["id"], turn_id)
        self.assertEqual(turn["applied_receipts"][0]["rev"], dp2["rev"],
                         "收據 rev 必須等於內容落盤後的最終 rev")


class M3R2FactConfirmedStripTest(unittest.TestCase):
    """M3-r2：`provenance.fact_confirmed` 只能由確認 API（confirm_facts）產生——
    模型輸出若自帶該欄位（schema 過寬允許通過驗證），套用前剝除，不得偽造已核實狀態。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m3fc_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.principal = authz.Principal(user_id=None)
        self.dp = director.create_project(self.principal, title="剝除測試")
        self.conv = director.create_conversation(self.principal, self.dp["id"])

    def _apply(self, proposal: dict) -> dict:
        envelope = {"response_type": "proposal", "text": "", "proposal": proposal}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, self.dp["id"], self.conv["id"],
                                      text="提案", mode="adapt")
            t = _wait_turn(self.dp["id"], self.conv["id"], out["turn_id"])
            self.assertEqual(t["status"], "done", t.get("error"))
        return director.apply_proposal(self.principal, self.dp["id"], self.conv["id"],
                                       out["turn_id"])

    def test_apply_strips_fact_confirmed_list_and_singleton(self):
        fake = {"at": "x", "by": "model", "kind": "fact"}
        self._apply({
            "shots": [{"title": "開場", "duration_estimate": "5/1",
                       "provenance": {"kind": "fact", "fact_confirmed": fake}}],
            "script": {"format": "script_v1", "body": "FADE IN",
                       "provenance": {"kind": "fact", "fact_confirmed": fake}},
        })
        dp2 = director.get_project(self.principal, self.dp["id"])
        for ent in (dp2["shots"][0], dp2["script"]):
            self.assertNotIn("fact_confirmed", ent["provenance"],
                             "模型不得自帶 fact_confirmed 落盤")
            self.assertEqual(ent["provenance"]["kind"], "fact")   # 其餘 provenance 保留
            self.assertEqual(ent["provenance"]["origin"], "ai_chat")

    def test_confirm_api_still_grants_fact_confirmed_after_strip(self):
        self._apply({"shots": [{"title": "開場", "duration_estimate": "5/1",
                                "provenance": {"kind": "fact"}}]})
        dp2 = director.get_project(self.principal, self.dp["id"])
        shot = dp2["shots"][0]
        e2 = director.confirm_facts(self.principal, self.dp["id"], "shots", shot["shot_id"],
                                    expected_revision=shot["revision"])
        self.assertEqual(e2["provenance"]["fact_confirmed"]["kind"], "fact")
        self.assertTrue(e2["provenance"]["fact_confirmed"]["at"])


class M3P05DiscardTest(unittest.TestCase):
    """M3-05：proposal 捨棄狀態持久化在 turn（discarded_receipts）——原只在前端記憶，
    重新開啟對話又呈現操作按鈕。捨棄冪等（無副作用，重送不拒絕）。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_m3pd_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.principal = authz.Principal(user_id=None)
        self.dp = director.create_project(self.principal, title="捨棄測試")
        self.conv = director.create_conversation(self.principal, self.dp["id"])

    def _proposal_turn(self, proposal: dict) -> str:
        envelope = {"response_type": "proposal", "text": "", "proposal": proposal}
        with mock.patch("reach_video.providers.chat",
                        return_value=json.dumps(envelope, ensure_ascii=False)):
            out = director.start_turn(self.principal, self.dp["id"], self.conv["id"],
                                      text="提案", mode="adapt")
            t = _wait_turn(self.dp["id"], self.conv["id"], out["turn_id"])
            self.assertEqual(t["status"], "done", t.get("error"))
        return out["turn_id"]

    def _turn(self, turn_id: str) -> dict:
        return director.get_turn(self.principal, self.dp["id"], self.conv["id"], turn_id)

    def test_discard_persists_receipt(self):
        turn_id = self._proposal_turn({"shots": [{"title": "開場", "duration_estimate": "5/1"}],
                                       "characters": [{"name": "小方"}]})
        r = director.discard_proposal(self.principal, self.dp["id"], self.conv["id"], turn_id)
        # present 順序依 _PROPOSAL_TYPES：shots 在 characters 前
        self.assertEqual(r["discarded"], ["shots", "characters"])
        turn = self._turn(turn_id)
        self.assertEqual([rc["types"] for rc in turn["discarded_receipts"]],
                         [["shots", "characters"]])
        self.assertIn("at", turn["discarded_receipts"][0])
        self.assertIn("rev", r)

    def test_discard_idempotent_and_partial(self):
        turn_id = self._proposal_turn({"shots": [{"title": "開場", "duration_estimate": "5/1"}],
                                       "characters": [{"name": "小方"}]})
        r1 = director.discard_proposal(self.principal, self.dp["id"], self.conv["id"],
                                       turn_id, types=("shots",))
        self.assertEqual(r1["discarded"], ["shots"])
        r2 = director.discard_proposal(self.principal, self.dp["id"], self.conv["id"],
                                       turn_id, types=("shots",))  # 重複捨棄：冪等
        self.assertEqual(r2["discarded"], [])
        turn = self._turn(turn_id)
        self.assertEqual([rc["types"] for rc in turn["discarded_receipts"]], [["shots"]])
        # 未捨棄的型別仍可套用（部分套用語義不變）
        r3 = director.apply_proposal(self.principal, self.dp["id"], self.conv["id"],
                                     turn_id, types=("characters",))
        self.assertEqual(r3["applied"], ["characters"])

    def test_discard_validation(self):
        # turn 尚未完成（text turn 完成但無 proposal）→ 422 invalid_proposal
        with mock.patch("reach_video.providers.chat",
                        return_value='{"response_type":"text","text":"ok"}'):
            out = director.start_turn(self.principal, self.dp["id"], self.conv["id"],
                                      text="純文字", mode="original")
            _wait_turn(self.dp["id"], self.conv["id"], out["turn_id"])
        with self.assertRaises(DirectorError) as ctx:
            director.discard_proposal(self.principal, self.dp["id"], self.conv["id"],
                                      out["turn_id"])
        self.assertEqual((ctx.exception.status, ctx.exception.code),
                         (422, "invalid_proposal"))
        # 指定型別不存在於 proposal → 422
        turn_id = self._proposal_turn({"shots": [{"title": "開場", "duration_estimate": "5/1"}]})
        with self.assertRaises(DirectorError) as ctx2:
            director.discard_proposal(self.principal, self.dp["id"], self.conv["id"],
                                      turn_id, types=("characters",))
        self.assertEqual((ctx2.exception.status, ctx2.exception.code), (422, "invalid_types"))
        # 不存在的 turn → 404
        with self.assertRaises(DirectorError) as ctx3:
            director.discard_proposal(self.principal, self.dp["id"], self.conv["id"],
                                      "turn_ffffffffffff")
        self.assertEqual(ctx3.exception.status, 404)
