"""AI Director 流程修正測試（Phase F，P0）：對話／作品歸屬、草稿→工作台、送入畫布冪等、
自動模式不付費生成、舊資料惰性升級、跨專案素材隔離（Flask test_client，資料落在 tmp）。"""
import json
import os
import tempfile
import unittest
from unittest import mock

H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}


class DirectorApiTest(unittest.TestCase):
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
        self.tmp = tempfile.mkdtemp(prefix="reach_dr_test_")
        self.p = mock.patch.multiple(self.store,
                                     PROJECTS=self.store.Path(self.tmp, "projects"),
                                     MEDIA=self.store.Path(self.tmp, "media"),
                                     JOBS=self.store.Path(self.tmp, "jobs"))
        self.p.start()
        self.addCleanup(self.p.stop)
        # 一律 mock 付費文字模型；回覆內容由各測試自行覆寫 return_value。
        self.chat_patch = mock.patch.object(self.appmod.providers, "chat", return_value=self._reply())
        self.chat = self.chat_patch.start()
        self.addCleanup(self.chat_patch.stop)

    # ---- helpers ----
    def _project(self, title):
        r = self.client.post("/api/projects", json={"idea": "測試", "title": title}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["plan"]

    def _session(self, pid, title="自由創作"):
        r = self.client.post(f"/api/projects/{pid}/workbench", json={"title": title}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["session"]

    def _director(self, pid, title=""):
        r = self.client.post(f"/api/projects/{pid}/director", json={"title": title}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["conversation"]

    def _shot(self, i, seconds=5):
        return {"title": f"鏡{i}", "seconds": seconds, "desc": f"畫面{i}", "camera": "固定",
                "prompt": f"cinematic shot {i}", "negative": "", "motion": "static"}

    def _reply(self, shots=None, script=None):
        shots = shots if shots is not None else [self._shot(i) for i in range(1, 3)]
        script = script if script is not None else "片名：森林的迴響\n\n一句話梗概：森林裡的回音。"
        return (f"```script\n{script}\n```\n"
                f"```shots\n{json.dumps({'shots': shots}, ensure_ascii=False)}\n```")

    # ---- P0-1：1 Project → 多作品 → 多對話，各自隔離 ----
    def test_two_works_isolate_conversations(self):
        pid = self._project("隔離")["id"]
        w1 = self._session(pid, "作品A")["id"]
        w2 = self._session(pid, "作品B")["id"]
        c1 = self._director(pid)["id"]
        c2 = self._director(pid)["id"]
        self.client.patch(f"/api/projects/{pid}/director/{c1}", json={"work_id": w1}, headers=H)
        self.client.patch(f"/api/projects/{pid}/director/{c2}", json={"work_id": w2}, headers=H)
        self.chat.return_value = self._reply(script="片名：故事A")
        self.client.post(f"/api/projects/{pid}/director/{c1}/chat", json={"text": "寫故事A"}, headers=H)
        self.chat.return_value = self._reply(script="片名：故事B")
        self.client.post(f"/api/projects/{pid}/director/{c2}/chat", json={"text": "寫故事B"}, headers=H)

        g1 = self.client.get(f"/api/projects/{pid}/director/{c1}", headers=H).get_json()["conversation"]
        g2 = self.client.get(f"/api/projects/{pid}/director/{c2}", headers=H).get_json()["conversation"]
        c1txt = " ".join(m.get("content", "") for m in g1["messages"])
        c2txt = " ".join(m.get("content", "") for m in g2["messages"])
        self.assertIn("故事A", c1txt)
        self.assertIn("故事B", c2txt)
        self.assertNotIn("故事B", c1txt)
        self.assertNotIn("故事A", c2txt)
        self.assertEqual(g1["work_id"], w1)
        self.assertEqual(g2["work_id"], w2)

    def test_multiple_conversations_per_work_recoverable(self):
        pid = self._project("多對話")["id"]
        w = self._session(pid, "作品")["id"]
        c1 = self._director(pid)["id"]
        c2 = self._director(pid)["id"]
        for c in (c1, c2):
            self.client.patch(f"/api/projects/{pid}/director/{c}", json={"work_id": w}, headers=H)
        self.chat.return_value = self._reply()
        self.client.post(f"/api/projects/{pid}/director/{c1}/chat", json={"text": "版本一"}, headers=H)
        self.client.post(f"/api/projects/{pid}/director/{c2}/chat", json={"text": "版本二"}, headers=H)

        listing = self.client.get(f"/api/projects/{pid}/director", headers=H).get_json()["conversations"]
        self.assertEqual({x["id"] for x in listing}, {c1, c2})
        for c in (c1, c2):
            conv = self.client.get(f"/api/projects/{pid}/director/{c}", headers=H).get_json()["conversation"]
            self.assertEqual(conv["work_id"], w)
            self.assertGreaterEqual(len(conv["messages"]), 2)

    # ---- P0-5：新對話不刪舊資料 ----
    def test_new_conversation_does_not_delete_old(self):
        pid = self._project("新對話")["id"]
        c1 = self._director(pid)["id"]
        self.chat.return_value = self._reply()
        self.client.post(f"/api/projects/{pid}/director/{c1}/chat", json={"text": "第一則"}, headers=H)
        c2 = self._director(pid)["id"]
        self.assertNotEqual(c1, c2)
        listing = self.client.get(f"/api/projects/{pid}/director", headers=H).get_json()["conversations"]
        self.assertEqual({x["id"] for x in listing}, {c1, c2})
        g1 = self.client.get(f"/api/projects/{pid}/director/{c1}", headers=H).get_json()["conversation"]
        self.assertEqual(len(g1["messages"]), 2)

    # ---- P0-3：鏡數不一致要診斷，不靜默以少代多 ----
    def test_requested_shots_mismatch_warns(self):
        pid = self._project("鏡數")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = self._reply(shots=[self._shot(i) for i in range(1, 8)])  # 只產 7 鏡
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "請做 8 鏡"}, headers=H)
        draft = r.get_json()["draft"]
        self.assertEqual(draft["shot_count"], 7)
        self.assertTrue(any("8 鏡" in w and "7 鏡" in w for w in draft["warnings"]))

    def test_truncated_shots_json_errors(self):
        pid = self._project("截斷")["id"]
        c = self._director(pid)["id"]
        # 分鏡 JSON 被截斷（無收尾括號）：必須診斷為 0 鏡，而非靜默通過
        self.chat.return_value = "```script\n片名\n```\n```shots\n{\"shots\":[{\"title\":\"鏡1\",\"seconds\":5,\"prompt\":\"x\"\n```"
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "8 鏡"}, headers=H)
        draft = r.get_json()["draft"]
        self.assertEqual(draft["shot_count"], 0)
        self.assertTrue(any("8 鏡" in w and "0 鏡" in w for w in draft["warnings"]))

    # ---- D6：各模式實際輸出格式都要解析得到（2026-12-01 0 鏡 bug 回歸） ----
    def test_direct_mode_json_block_parsed(self):
        pid = self._project("json 分鏡")["id"]
        c = self._director(pid)["id"]
        shots = [self._shot(i) for i in range(1, 4)]
        self.chat.return_value = ("### 分鏡拍攝指南\n鏡頭 1 …\n\n```json\n"
                                  + json.dumps({"shots": shots}, ensure_ascii=False) + "\n```\n導演，以上 3 鏡。")
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat",
                             json={"text": "請做 3 鏡", "mode": "direct"}, headers=H)
        draft = r.get_json()["draft"]
        self.assertEqual(draft["shot_count"], 3)
        self.assertEqual(draft["warnings"], [])
        r = self.client.post(f"/api/projects/{pid}/director/{c}/to-workbench", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(len(r.get_json()["session"]["shots"]), 3)

    def test_original_mode_script_block_becomes_script(self):
        pid = self._project("markdown 劇本")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = ("好的，以下是劇本。\n```script\n# 雨夜紙鶴\n\n## 一句話梗概\n少女追逐紙鶴。"
                                  "\n\n## 角色表\n- 小雨\n\n## 第一場\n內景，夜。\n```")
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat",
                             json={"text": "寫個短劇", "mode": "original"}, headers=H)
        draft = r.get_json()["draft"]
        self.assertIn("雨夜紙鶴", draft["script"])
        self.assertEqual(draft["shot_count"], 0)
        r = self.client.post(f"/api/projects/{pid}/director/{c}/to-workbench", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())

    def test_direct_mode_plain_text_not_promoted_to_script(self):
        pid = self._project("純文字")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = "請問片長大約幾秒？"
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat",
                             json={"text": "幫我拆鏡", "mode": "direct"}, headers=H)
        draft = r.get_json()["draft"]
        self.assertEqual((draft["script"], draft["shot_count"]), ("", 0))

    def test_clarifying_question_does_not_overwrite_script(self):
        # 審查 P1-4 重現：已有劇本 → 模型回澄清問題 → 存入工作台，不得以問題取代劇本
        pid = self._project("澄清")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = "```script\n# 雨夜紙鶴\n\n## 一句話梗概\n少女追逐紙鶴。\n\n## 角色表\n- 小雨\n```"
        self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "寫劇本", "mode": "original"}, headers=H)
        # 審查 r2 重現：多標題＋劇本關鍵字的純提問
        self.chat.return_value = "## 角色設定\n請問主角年齡與職業？\n\n## 劇本方向\n希望喜劇還是懸疑？"
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "再調整", "mode": "original"}, headers=H)
        self.assertEqual(r.get_json()["draft"]["script"], "")
        r = self.client.post(f"/api/projects/{pid}/director/{c}/to-workbench", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertIn("雨夜紙鶴", r.get_json()["session"]["script"])
        self.assertNotIn("片長大約", r.get_json()["session"]["script"])

    def test_question_only_conversation_cannot_export(self):
        pid = self._project("只有問題")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = "請問要拍幾秒？"
        self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "x", "mode": "original"}, headers=H)
        r = self.client.post(f"/api/projects/{pid}/director/{c}/to-workbench", json={}, headers=H)
        self.assertEqual(r.status_code, 400)

    def test_shots_found_after_other_json_blocks(self):
        # 審查 P2-8 重現：先角色 JSON、最後才是合法 shots JSON
        pid = self._project("多 json")["id"]
        c = self._director(pid)["id"]
        shots = [self._shot(i) for i in range(1, 3)]
        self.chat.return_value = ('```json\n{"characters":[{"name":"A"}]}\n```\n說明\n```json\n'
                                  + json.dumps({"shots": shots}, ensure_ascii=False) + "\n```")
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "x", "mode": "direct"}, headers=H)
        d = r.get_json()["draft"]
        self.assertEqual((d["shot_count"], d["warnings"]), (2, []))

    def test_multiple_shots_blocks_warns_and_uses_last(self):
        pid = self._project("兩份分鏡")["id"]
        c = self._director(pid)["id"]
        a = json.dumps({"shots": [self._shot(1)]}, ensure_ascii=False)
        b = json.dumps({"shots": [self._shot(i) for i in range(1, 4)]}, ensure_ascii=False)
        self.chat.return_value = f"```json\n{a}\n```\n修正版：\n```json\n{b}\n```"
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "x", "mode": "direct"}, headers=H)
        d = r.get_json()["draft"]
        self.assertEqual(d["shot_count"], 3)
        self.assertTrue(any("2 份分鏡" in w for w in d["warnings"]))

    def test_unmarked_script_not_adopted_but_warned(self):
        # 審查 r2 新 P2：粗體章名的完整改編成果未包 ```script → 不採用，但必須警示（不靜默）
        pid = self._project("未標記")["id"]
        c = self._director(pid)["id"]
        body = ("**改編策略**\n保留主線、合併兩名配角，刪去倒敘段落以符合短劇節奏。\n\n"
                "**角色表**\n- 林雨：二十歲學生\n- 阿哲：書店老闆\n\n"
                "**分場大綱**\n1. 雨夜書店相遇\n2. 紙鶴飛走\n3. 天台重逢")
        self.chat.return_value = body
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "改編", "mode": "adapt"}, headers=H)
        d = r.get_json()["draft"]
        self.assertEqual(d["script"], "")
        self.assertTrue(any("```script" in w for w in d["warnings"]))

    def test_unmarked_script_with_shots_warns_and_keeps_workbench_script(self):
        # 審查 r3 重現：未標記劇本＋合法分鏡 JSON → 必須警示；存入既有工作台不得清空原劇本
        pid = self._project("混合")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = "```script\n# 原劇本\n\n## 梗概\n原本的故事。\n```"
        self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "寫", "mode": "original"}, headers=H)
        r = self.client.post(f"/api/projects/{pid}/director/{c}/to-workbench", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        shots = json.dumps({"shots": [self._shot(1), self._shot(2)]}, ensure_ascii=False)
        self.chat.return_value = ("**改編策略**\n保留主線、合併兩名配角，刪去倒敘段落以符合短劇節奏。\n\n"
                                  "**角色表**\n- 林雨：二十歲學生\n- 阿哲：書店老闆\n\n"
                                  f"**分場大綱**\n1. 雨夜相遇\n2. 天台重逢\n\n```json\n{shots}\n```")
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "改", "mode": "original"}, headers=H)
        d = r.get_json()["draft"]
        self.assertEqual((d["script"], d["shot_count"]), ("", 2))
        self.assertTrue(any("```script" in w for w in d["warnings"]))
        r = self.client.post(f"/api/projects/{pid}/director/{c}/to-workbench", json={}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        ss = r.get_json()["session"]
        self.assertIn("原劇本", ss["script"])
        self.assertEqual(len(ss["shots"]), 2)

    def test_adapt_bold_headings_inside_block_adopted(self):
        pid = self._project("粗體改編")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = "```script\n**改編策略**\n保留主線。\n\n**角色表**\n- 林雨\n```"
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "改編", "mode": "adapt"}, headers=H)
        self.assertIn("改編策略", r.get_json()["draft"]["script"])

    def test_mode_prompts_declare_script_protocol(self):
        for mode in ("original", "adapt"):
            self.assertIn("```script", self.appmod.DIRECTOR_MODES[mode])

    def test_json_block_without_shots_key_ignored(self):
        pid = self._project("非分鏡 json")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = '```json\n{"note": "x"}\n```'
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat",
                             json={"text": "x", "mode": "direct"}, headers=H)
        self.assertEqual(r.get_json()["draft"]["shot_count"], 0)

    # ---- P0-4：草稿經共享文件服務寫入 Workbench，內容一致 ----
    def test_draft_to_workbench_content_identical(self):
        pid = self._project("同步")["id"]
        c = self._director(pid)["id"]
        script = "片名：森林的迴響\n\n角色：旅人"
        shots = [self._shot(i) for i in range(1, 3)]
        self.chat.return_value = self._reply(shots=shots, script=script)
        r = self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "請做 2 鏡"}, headers=H)
        draft = r.get_json()["draft"]

        r2 = self.client.post(f"/api/projects/{pid}/director/{c}/to-workbench", json={}, headers=H)
        self.assertEqual(r2.status_code, 200)
        sid = r2.get_json()["session_id"]
        ss = self.client.get(f"/api/projects/{pid}/workbench/{sid}", headers=H).get_json()["session"]
        self.assertEqual(ss["script"], draft["script"])
        # shot_id 為工作台載入時由伺服器指派（B1 遷移），草稿端為 None；內容本身須一致。
        self.assertEqual(
            [{k: v for k, v in s.items() if k != "shot_id"} for s in ss["shots"]],
            [{k: v for k, v in s.items() if k != "shot_id"} for s in draft["shots"]],
        )
        conv = self.client.get(f"/api/projects/{pid}/director/{c}", headers=H).get_json()["conversation"]
        self.assertEqual(conv["work_id"], sid)

    # ---- P0-4：送入畫布冪等（不建立重複節點） ----
    def test_send_to_canvas_idempotent(self):
        pid = self._project("畫布冪等")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = self._reply(shots=[self._shot(1), self._shot(2)])
        self.client.post(f"/api/projects/{pid}/director/{c}/chat", json={"text": "請做 2 鏡"}, headers=H)
        sid = self.client.post(f"/api/projects/{pid}/director/{c}/to-workbench", json={}, headers=H).get_json()["session_id"]

        r1 = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "current"}, headers=H)
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.get_json()["shots"], 2)
        plan = self.client.get(f"/api/projects/{pid}", headers=H).get_json()["plan"]
        self.assertEqual(len(plan["canvas"]["nodes"]), 5)  # 2 鏡 → 4 節點 + 1 合成

        r2 = self.client.post(f"/api/projects/{pid}/workbench/{sid}/to-project", json={"mode": "current"}, headers=H)
        self.assertTrue(r2.get_json()["already"])
        self.assertEqual(r2.get_json()["shots"], 0)
        plan = self.client.get(f"/api/projects/{pid}", headers=H).get_json()["plan"]
        self.assertEqual(len(plan["canvas"]["nodes"]), 5)  # 無重複

    # ---- P0-4：自動模式不執行付費生圖／生片 ----
    def test_auto_mode_does_not_execute_paid_generation(self):
        pid = self._project("自動模式")["id"]
        c = self._director(pid)["id"]
        self.chat.return_value = self._reply()
        with mock.patch.object(self.appmod.providers, "image") as m_img, \
             mock.patch.object(self.appmod.providers, "video_create") as m_vid, \
             mock.patch.object(self.appmod.providers, "video_poll") as m_poll, \
             mock.patch.object(self.appmod.providers, "tts") as m_tts:
            r = self.client.post(f"/api/projects/{pid}/director/{c}/chat",
                                 json={"text": "直接做完整 2 鏡", "gen_mode": "auto"}, headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.chat.call_count, 1)
        m_img.assert_not_called()
        m_vid.assert_not_called()
        m_poll.assert_not_called()
        m_tts.assert_not_called()
        plan = self.client.get(f"/api/projects/{pid}", headers=H).get_json()["plan"]
        self.assertEqual(len((plan.get("canvas") or {}).get("nodes") or []), 0)
        media = list(self.store.MEDIA.iterdir()) if self.store.MEDIA.is_dir() else []
        self.assertEqual(media, [])

    # ---- P0-1：舊版 director.messages 惰性升級，資料不遺失、id 穩定 ----
    def test_legacy_director_messages_lazy_upgrade(self):
        pid = self._project("舊資料")["id"]
        path = self.store.PROJECTS / f"{pid}.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        plan["director"] = {"messages": [
            {"role": "user", "content": "你好", "display": "你好", "at": "2026-01-01 00:00:00"},
            {"role": "assistant", "content": "嗨", "display": "嗨", "at": "2026-01-01 00:00:01"},
        ]}
        path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

        g1 = self.client.get(f"/api/projects/{pid}/director", headers=H).get_json()
        g2 = self.client.get(f"/api/projects/{pid}/director", headers=H).get_json()
        self.assertEqual(len(g1["conversations"]), 1)
        self.assertEqual(g1["conversations"][0]["id"], "legacy0001")
        self.assertEqual(g1["conversations"][0]["id"], g2["conversations"][0]["id"])  # id 穩定
        self.assertEqual(g1["conversations"][0]["message_count"], 2)
        conv = self.client.get(f"/api/projects/{pid}/director/legacy0001", headers=H).get_json()["conversation"]
        self.assertEqual(len(conv["messages"]), 2)
        self.assertEqual(conv["messages"][0]["content"], "你好")

    # ---- 跨專案素材隔離：Director 感知畫布只讀目前專案的節點 ----
    def test_canvas_brief_not_mixed_across_projects(self):
        a = self._project("素材A")["id"]
        b = self._project("素材B")["id"]
        self.client.put(f"/api/projects/{a}/canvas", json={
            "nodes": [{"id": "N1", "kind": "image", "title": "節點A", "prompt": "pA"}], "edges": []}, headers=H)
        self.client.put(f"/api/projects/{b}/canvas", json={
            "nodes": [{"id": "N1", "kind": "image", "title": "節點B", "prompt": "pB"}], "edges": []}, headers=H)

        c = self._director(b)["id"]
        self.chat.return_value = self._reply()
        self.client.post(f"/api/projects/{b}/director/{c}/chat", json={"text": "延續素材", "use_canvas": True}, headers=H)
        system = self.chat.call_args[0][2][0]["content"]
        self.assertIn("節點B", system)
        self.assertNotIn("節點A", system)


if __name__ == "__main__":
    unittest.main()
