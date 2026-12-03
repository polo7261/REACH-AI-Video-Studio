"""SKL-01：S3 分鏡 → M3 proposal 轉換器與匯入（走既有 apply 流程）驗收。

- 逐鏡塊＋分鏡表（markdown 表）雙格式解析；解析失敗 422
- 【資產】@人物/@場景 → characters/scenes 實體（名稱去重、跨鏡共用同 id）
- LOCK 標記保留（camera.locked＋描述前綴）
- 時長 → 有理數字串 duration_estimate（如 "7/2"）
- 匯入走 apply 原語：schema 驗證 422、expected_revision 409 衝突零寫入、
  覆寫歷史快照（可 restore）、provenance.origin=chaoge_storyboard
- REST 路由：dp_id=new 建新導演專案（dev 匿名）；政策 director:write
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reach_video import store
from reach_video.services import authz, director, schema
from reach_video.services.director import DirectorError
from reach_video.services import storyboard_import

BLOCK = """\
【鏡頭 1-01｜3.5s｜近景｜平視·緩慢推進】
【場景】廢棄碼頭 - 深夜暴雨
【畫面】沈戟單膝跪在積水裡，右手攥緊斷裂軍牌。
【表演】下頜繃緊，呼吸壓抑。
【台詞/VO】沈戟（VO）：老鄭，這筆帳今晚就清。
【聲音】暴雨、鐵皮悶響。
【銜接】動作匹配切至軍牌特寫。
【資產】@沈戟 @廢棄碼頭

【鏡頭 1-02｜4s｜特寫｜固定】LOCK
【場景】廢棄碼頭 - 深夜暴雨
【畫面】軍牌上模糊的姓名。
【資產】@廢棄碼頭
"""

TABLE = """\
| 镜号 | 时长 | 场景 | 景别 | 机位/运镜 | 画面与动作 | 表演/微表情 | 台词/VO | 声音 | 衔接/连续性 | 人物/场景资产 |
|---|---:|---|---|---|---|---|---|---|---|---|
| 2-01 | 3.5s | 废弃码头 - 深夜暴雨 | 近景 | 平视·缓慢推进 | 沈戟跪在积水里攥紧军牌 | 下颌绷紧 | 沈戟（VO）：这笔账今晚就清 | 暴雨 | 接军牌特写 | @沈戟 @废弃码头 |
| 2-02 | 4s | 废弃码头 - 深夜暴雨 | 特写 | 固定 | 军牌上模糊的姓名 | | | 雨声 | | @废弃码头 |
"""


def _patch(tmp: Path):
    for sub in ("director", "projects", "jobs", "media"):
        (tmp / sub).mkdir(parents=True, exist_ok=True)
    return mock.patch.multiple(store, DIRECTOR=tmp / "director", PROJECTS=tmp / "projects",
                               JOBS=tmp / "jobs", MEDIA=tmp / "media")


class ParseTest(unittest.TestCase):
    def test_block_mode_parses_shots_fields(self):
        p = storyboard_import.parse_storyboard(BLOCK)
        self.assertEqual(len(p["shots"]), 2)
        s1 = p["shots"][0]
        self.assertEqual(s1["title"], "鏡頭 1-01")
        self.assertEqual(s1["duration_estimate"], "7/2")
        self.assertEqual(s1["camera"]["shot_size"], "近景")
        self.assertEqual(s1["camera"]["angle"], "平視")
        self.assertEqual(s1["camera"]["movement"], "緩慢推進")
        self.assertIn("沈戟單膝跪在積水裡", s1["prompt"])
        self.assertIn("下頜繃緊", s1["description"])
        self.assertIn("暴雨", s1["description"])
        self.assertNotIn("LOCK", s1["title"])

    def test_lock_marker_preserved(self):
        p = storyboard_import.parse_storyboard(BLOCK)
        s2 = p["shots"][1]
        self.assertTrue(s2["camera"]["locked"])
        self.assertTrue(s2["description"].startswith("【LOCK】"))

    def test_assets_map_to_characters_and_scenes(self):
        p = storyboard_import.parse_storyboard(BLOCK)
        cnames = {c["name"] for c in p["characters"]}
        snames = {s["name"] for s in p["scenes"]}
        self.assertEqual(cnames, {"沈戟"})
        self.assertEqual(snames, {"廢棄碼頭"})
        # 場景欄位拆解：地點 - 時段
        scn = p["scenes"][0]
        self.assertEqual(scn["location"], "廢棄碼頭")
        self.assertEqual(scn["time_of_day"], "深夜暴雨")
        # 跨鏡去重：同一場景實體共用同一 scene_id
        s1, s2 = p["shots"]
        self.assertEqual(s1["scene_id"], s2["scene_id"])
        self.assertEqual(len(p["scenes"]), 1)
        # 人物參照落到 shot.character_ids
        self.assertTrue(s1["character_ids"])
        self.assertFalse(s2.get("character_ids"))
        self.assertEqual(
            {c["character_id"] for c in p["characters"]},
            {sid for s in p["shots"] for sid in s.get("character_ids") or []})
        self.assertEqual(
            {s["scene_id"] for s in p["shots"]},
            {sc["scene_id"] for sc in p["scenes"]})

    def test_ids_match_schema_pattern(self):
        import re
        p = storyboard_import.parse_storyboard(BLOCK)
        for s in p["shots"]:
            self.assertRegex(s["shot_id"], r"^sh_[a-f0-9]{12}$")
        for c in p["characters"]:
            self.assertRegex(c["character_id"], r"^chr_[a-f0-9]{12}$")
        for sc in p["scenes"]:
            self.assertRegex(sc["scene_id"], r"^scn_[a-f0-9]{12}$")

    def test_table_mode_parses(self):
        p = storyboard_import.parse_storyboard(TABLE)
        self.assertEqual(len(p["shots"]), 2)
        s1 = p["shots"][0]
        self.assertEqual(s1["title"], "鏡頭 2-01")
        self.assertEqual(s1["duration_estimate"], "7/2")
        self.assertIn("沈戟跪在積水", s1["prompt"])  # 表內容已繁中化（简体照收）
        self.assertIn("軍牌", s1["prompt"])
        self.assertEqual({c["name"] for c in p["characters"]}, {"沈戟"})

    def test_garbage_raises(self):
        with self.assertRaises(storyboard_import.StoryboardParseError):
            storyboard_import.parse_storyboard("這裡沒有任何分鏡結構的文字。")

    def test_no_prop_entities_structurally(self):
        # 工單 SKL-01：不建立 @道具——proposal 實體只有 shots／characters／scenes
        # 三類＋warnings（r1 P1：未登記的 @ 標記記告警，不建實體）
        p = storyboard_import.parse_storyboard(BLOCK)
        self.assertEqual(set(p), {"shots", "characters", "scenes", "warnings"})
        self.assertEqual(p["warnings"], [])

    def test_unknown_asset_tag_warns_not_created(self):
        # r1 P1：@手機 不在人物／場景登記中 → 告警、不建實體（舊行為會建成角色）
        text = BLOCK.replace("【資產】@沈戟 @廢棄碼頭",
                             "【資產】@沈戟 @廢棄碼頭 @手機")
        p = storyboard_import.parse_storyboard(text)
        self.assertNotIn("手機", {c["name"] for c in p["characters"]})
        self.assertEqual(len(p["warnings"]), 1)
        self.assertIn("@手機", p["warnings"][0])

    def test_roster_line_registers_characters(self):
        # S3 人物清單行（【人物：…】，workflow 逐鏡塊規格）＝人物登記來源
        text = BLOCK.replace("【資產】@沈戟 @廢棄碼頭",
                             "【資產】@沈戟 @老鄭 @廢棄碼頭")
        text = text.replace("【場景】廢棄碼頭 - 深夜暴雨",
                            "【人物：沈戟，老鄭】\n【場景】廢棄碼頭 - 深夜暴雨", 1)
        p = storyboard_import.parse_storyboard(text)
        self.assertEqual({c["name"] for c in p["characters"]}, {"沈戟", "老鄭"})
        self.assertEqual(p["warnings"], [])

    def test_table_unknown_tag_warns(self):
        text = TABLE.replace("@沈戟 @废弃码头", "@沈戟 @废弃码头 @手机")
        p = storyboard_import.parse_storyboard(text)
        self.assertNotIn("手机", {c["name"] for c in p["characters"]})
        self.assertEqual(len(p["warnings"]), 1)
        self.assertIn("@手机", p["warnings"][0])

    def test_proposal_validates_against_package_schema(self):
        p = storyboard_import.parse_storyboard(BLOCK)
        prod = schema.load_schema()
        defs = prod["$defs"]
        v = schema.Validator(prod)
        for s in p["shots"]:
            self.assertEqual(v.errors_for(s, defs["shot"]), [])
        for c in p["characters"]:
            self.assertEqual(v.errors_for(c, defs["character"]), [])
        for sc in p["scenes"]:
            self.assertEqual(v.errors_for(sc, defs["scene"]), [])


class ImportServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_skl01_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)
        self.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.principal = authz.Principal(user_id=None)

    def test_import_into_new_project(self):
        out = director.import_storyboard(self.principal, "new", proposal_text=BLOCK,
                                         title="測試匯入")
        dp = director.get_project(self.principal, out["project_id"])
        self.assertIn("shots", out["applied"])
        self.assertEqual(len(dp["shots"]), 2)
        self.assertEqual(dp["title"], "測試匯入")
        # 跨參照成立：shot 的 scene_id 指到已建立的場景實體
        scene_ids = {s["scene_id"] for s in dp["scenes"]}
        self.assertTrue({s["scene_id"] for s in dp["shots"]} <= scene_ids)
        # provenance 來源標記
        self.assertEqual({s["provenance"]["origin"] for s in dp["shots"]},
                         {"chaoge_storyboard"})

    def test_import_into_existing_bumps_project_rev(self):
        dp0 = director.create_project(self.principal, title="既有")
        out = director.import_storyboard(self.principal, dp0["id"],
                                         proposal_text=BLOCK,
                                         expected_revision=dp0["rev"])
        self.assertIn("shots", out["applied"])

    def test_expected_revision_mismatch_409_zero_write(self):
        dp0 = director.create_project(self.principal, title="衝突")
        stale = dp0["rev"] - 1
        with self.assertRaises(DirectorError) as cm:
            director.import_storyboard(self.principal, dp0["id"],
                                       proposal_text=BLOCK, expected_revision=stale)
        self.assertEqual(cm.exception.status, 409)
        dp = director.get_project(self.principal, dp0["id"])
        self.assertEqual(dp["rev"], dp0["rev"])  # 零寫入
        self.assertEqual(dp.get("shots"), [])

    def test_entity_conflict_409_zero_write(self):
        dp0 = director.create_project(self.principal, title="實體衝突")
        pre = storyboard_import.parse_storyboard(BLOCK)
        # 先套一次；再帶「同一批 id＋舊 entity revision」再匯 → 模擬他端已改 → 409
        out1 = director.import_storyboard(self.principal, dp0["id"], proposal=pre,
                                          expected_revision=dp0["rev"])
        sid = pre["shots"][0]["shot_id"]
        # 他端改動：entity revision 0 → 1
        director.upsert_entity(self.principal, dp0["id"], "shots",
                               {"shot_id": sid, "title": "他端改過"}, expected_revision=0)
        dp2 = director.get_project(self.principal, dp0["id"])
        stale_proposal = {"shots": [dict(pre["shots"][0], revision=0)]}
        with self.assertRaises(DirectorError) as cm:
            director.import_storyboard(self.principal, dp0["id"],
                                       proposal=stale_proposal,
                                       expected_revision=dp2["rev"])
        self.assertEqual(cm.exception.status, 409)
        dp3 = director.get_project(self.principal, dp0["id"])
        self.assertEqual([s["title"] for s in dp3["shots"] if s["shot_id"] == sid],
                         ["他端改過"])  # 零寫入

    def test_overwrite_records_history_for_restore(self):
        dp0 = director.create_project(self.principal, title="歷史")
        pre = storyboard_import.parse_storyboard(BLOCK)
        out1 = director.import_storyboard(self.principal, dp0["id"], proposal=pre,
                                          expected_revision=dp0["rev"])
        sid = out1["proposal"]["shots"][0]["shot_id"]
        # 第二次匯入（同 id）→ 覆寫既有鏡頭 → 必須留下可還原快照
        director.import_storyboard(self.principal, dp0["id"],
                                   proposal={"shots": [dict(pre["shots"][0], title="改版")]},
                                   expected_revision=out1["rev"])
        hist = director.entity_history(self.principal, dp0["id"], "shots", sid)
        self.assertGreaterEqual(len(hist), 1)
        self.assertEqual(hist[-1]["snapshot"]["title"], "鏡頭 1-01")  # 覆寫前快照

    def test_dry_run_does_not_write(self):
        dp0 = director.create_project(self.principal, title="預覽")
        out = director.import_storyboard(self.principal, dp0["id"],
                                         proposal_text=BLOCK, dry_run=True,
                                         expected_revision=dp0["rev"])
        self.assertTrue(out["dry_run"])
        self.assertEqual(out["conflicts"], [])
        dp = director.get_project(self.principal, dp0["id"])
        self.assertEqual(dp.get("shots"), [])

    def test_invalid_text_422(self):
        with self.assertRaises(DirectorError) as cm:
            director.import_storyboard(self.principal, "new", proposal_text="沒有結構")
        self.assertEqual(cm.exception.status, 422)

    def test_non_member_404(self):
        from reach_video import workspace
        dp0 = director.create_project(authz.Principal(user_id="owner"), title="私密")
        other = authz.Principal(user_id="stranger")
        with mock.patch.object(director, "_dev_anonymous", return_value=False):
            with self.assertRaises(workspace.AuthzError) as cm:
                director.import_storyboard(other, dp0["id"], proposal_text=BLOCK)
        self.assertEqual(cm.exception.status, 404)  # 非成員 404（private 不存在語意）


class RestRouteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict("os.environ", {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        cls.appmod = appmod
        cls.client = appmod.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reach_skl01_api_"))
        self.p = _patch(self.tmp)
        self.p.start()
        self.addCleanup(self.p.stop)

    def test_route_imports_and_creates_project(self):
        r = self.client.post("/api/director/projects/new/storyboard-import",
                             json={"proposal_text": BLOCK, "title": "路由測試"},
                             headers={"X-Requested-With": "fetch",
                                      "Content-Type": "application/json"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        body = r.get_json()
        self.assertIn("shots", body["applied"])
        self.assertEqual(body["counts"]["shots"], 2)

    def test_route_rejects_garbage_422(self):
        r = self.client.post("/api/director/projects/new/storyboard-import",
                             json={"proposal_text": "沒有結構"},
                             headers={"X-Requested-With": "fetch",
                                      "Content-Type": "application/json"})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
