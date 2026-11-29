"""pipeline.timeline 回歸：工作台流程建立的專案沒有頂層 shots，GET 不應 500。"""
import unittest

from reach_video import pipeline


class TimelineTest(unittest.TestCase):
    def test_missing_shots_returns_empty(self):
        """缺 shots 的專案（新版工作台流程）→ 空 timeline，不拋 KeyError。"""
        self.assertEqual(pipeline.timeline({"id": "0355f16150", "title": "小芽與樹靈"}), [])

    def test_shots_built(self):
        plan = {"shots": [{"id": "s1", "start_seconds": 0, "duration_seconds": 5,
                           "camera_zh": "固定鏡頭", "status": "done"}]}
        self.assertEqual(pipeline.timeline(plan)[0]["shot_id"], "s1")


if __name__ == "__main__":
    unittest.main()
