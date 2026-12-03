"""SKL-01：chaoge-storyboard scripts 模組化驗收。

- analyze_source 五級門禁邊界值（原 scripts/analyze_source.py 邏輯原樣）
- estimate_timeline 取 max(對白,動作) 不相加、0.1s 進位、超 8 秒告警（規格新增，加法）
- 模組純計算（不 I/O）：輸入 str / list[dict]，輸出 dict
"""
import unittest

from reach_video.services import chaoge_tools


class AnalyzeGateTest(unittest.TestCase):
    def _level(self, chars: int, chapters: int = 0) -> str:
        return chaoge_tools.classify(chars, chapters)["level"]

    def test_five_levels_and_boundaries(self):
        self.assertEqual(self._level(2_999), "short_source")
        self.assertEqual(self._level(3_000), "ideal_detail_range")
        self.assertEqual(self._level(12_000), "ideal_detail_range")
        self.assertEqual(self._level(12_001), "split_recommended")
        self.assertEqual(self._level(20_000), "split_recommended")
        self.assertEqual(self._level(20_001), "episode_map_first")
        self.assertEqual(self._level(50_000), "episode_map_first")
        self.assertEqual(self._level(50_001), "project_map_required")

    def test_chapter_count_forces_project_map(self):
        self.assertEqual(self._level(100, chapters=50), "project_map_required")
        self.assertEqual(self._level(100, chapters=49), "short_source")

    def test_analyze_counts_effective_chars_and_chapters(self):
        text = "第一章\n他走了。\n第二章\n她來了。abc\n"  # 有效：第一章(3)+他走了(3)+第二章(3)+她來了(3)+abc(3) = 15
        out = chaoge_tools.analyze(text)
        self.assertEqual(out["effective_characters"], 15)
        self.assertEqual(out["detected_chapters"], 2)
        self.assertIn("level", out)

    def test_analyze_ignores_punctuation_and_space(self):
        out = chaoge_tools.analyze("　鏡頭 ， 。 ！ abc")
        self.assertEqual(out["effective_characters"], 5)  # 鏡頭 + abc


def _shot(sid="1-01", dialogue="", action_class="none", action_seconds=None,
          shot_type="default", minimum_seconds=None, transition_seconds=None):
    s = {"id": sid, "dialogue": dialogue, "action_class": action_class,
         "shot_type": shot_type}
    if action_seconds is not None:
        s["action_seconds"] = action_seconds
    if minimum_seconds is not None:
        s["minimum_seconds"] = minimum_seconds
    if transition_seconds is not None:
        s["transition_seconds"] = transition_seconds
    return s


class EstimateTimelineTest(unittest.TestCase):
    def test_max_not_sum(self):
        # 對白 10 字 → 10/4=2.5 + 0.5 停頓 = 3.0s；動作 4.0s → 取 4.0，不相加
        out = chaoge_tools.estimate([_shot(dialogue="一二三四五六七八九十",
                                           action_class="medium", action_seconds=4.0)])
        self.assertEqual(out["shots"][0]["duration_seconds"], 4.0)

    def test_dialogue_rate_and_breath(self):
        # 8 字 / 4字每秒 = 2.0 + 0.5 = 2.5s；動作 none=0 → max(2.5, 0, 2.0) = 2.5
        out = chaoge_tools.estimate([_shot(dialogue="一二三四五六七八")])
        self.assertEqual(out["shots"][0]["dialogue_seconds"], 2.5)
        self.assertEqual(out["shots"][0]["duration_seconds"], 2.5)

    def test_ceils_to_tenth(self):
        # 9 字 → 2.25 + 0.5 = 2.75 → max(2.75, 0, 2.0) = 2.75 → 進位 2.8
        out = chaoge_tools.estimate([_shot(dialogue="一二三四五六七八九")])
        self.assertEqual(out["shots"][0]["duration_seconds"], 2.8)

    def test_transition_added_on_top(self):
        out = chaoge_tools.estimate([_shot(action_class="simple", transition_seconds=0.5)])
        self.assertEqual(out["shots"][0]["duration_seconds"], 3.0)  # 2.5 + 0.5

    def test_summary_and_recommended_episodes(self):
        out = chaoge_tools.estimate(
            [_shot(str(i), action_class="simple") for i in range(4)],
            target_episode_seconds=10.0)
        self.assertEqual(out["summary"]["shot_count"], 4)
        self.assertEqual(out["summary"]["total_seconds"], 10.0)
        self.assertEqual(out["summary"]["recommended_episodes"], 1)

    def test_over_8s_warning(self):
        out = chaoge_tools.estimate([_shot("1-01", action_class="complex",
                                           action_seconds=9.5)])
        self.assertTrue(out["shots"][0]["should_split"])
        self.assertIn("1-01", out["summary"]["long_shots"])
        self.assertTrue(out["summary"]["warnings"])
        # 8 秒整不告警
        out2 = chaoge_tools.estimate([_shot("1-02", action_class="complex",
                                            action_seconds=8.0)])
        self.assertFalse(out2["shots"][0]["should_split"])

    def test_rejects_bad_action_class_and_negative(self):
        with self.assertRaises(ValueError):
            chaoge_tools.estimate([_shot(action_class="dance")])
        with self.assertRaises(ValueError):
            chaoge_tools.estimate([_shot(action_seconds=-1)])
        with self.assertRaises(ValueError):
            chaoge_tools.estimate([])

    def test_accepts_payload_dict_form(self):
        out = chaoge_tools.estimate({"shots": [_shot(dialogue="一二三四五六七八")]})
        self.assertEqual(out["summary"]["shot_count"], 1)


if __name__ == "__main__":
    unittest.main()
