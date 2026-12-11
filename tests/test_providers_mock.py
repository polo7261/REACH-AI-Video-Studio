"""M3-r2：REACH_MOCK_CHAT 限定模式——只有 APP_ENV in ("development","test") 才生效；
其他環境忽略該變數並照常呼叫 Provider（記一次 warning）。"""
import os
import unittest
from unittest import mock


class MockChatGatingTest(unittest.TestCase):
    def _chat(self, provider="aliyun", model="m"):
        from reach_video import providers
        return providers.chat(provider, model, [{"role": "user", "content": "hi"}])

    def test_mock_chat_active_in_development(self):
        env = {"REACH_MOCK_CHAT": '{"response_type":"text","text":"canned"}',
               "APP_ENV": "development"}
        with mock.patch.dict(os.environ, env, clear=False):
            self.assertEqual(self._chat(), '{"response_type":"text","text":"canned"}')  # chat 回原始字串

    def test_mock_chat_active_in_test(self):
        env = {"REACH_MOCK_CHAT": '{"response_type":"text","text":"canned"}',
               "APP_ENV": "test"}
        with mock.patch.dict(os.environ, env, clear=False):
            self.assertEqual(self._chat(), '{"response_type":"text","text":"canned"}')  # chat 回原始字串

    def test_mock_chat_ignored_in_production(self):
        """APP_ENV=production：mock 變數被忽略，照常走 Provider（_post 恰好 1 次）。"""
        from reach_video import providers
        env = {"REACH_MOCK_CHAT": '{"response_type":"text","text":"canned"}',
               "APP_ENV": "production"}
        calls = []

        def fake_post(provider, path, payload, timeout=None):
            calls.append(1)
            return {"choices": [{"message": {"content": "provider-reply"}}]}

        with mock.patch.dict(os.environ, env, clear=False):
            with mock.patch.object(providers, "_post", side_effect=fake_post):
                self.assertEqual(self._chat(), "provider-reply")
        self.assertEqual(len(calls), 1, "production 不得吃 canned 回覆，必須打 Provider")


if __name__ == "__main__":
    unittest.main()


class VolcanoChatThinkingDisabledTest(unittest.TestCase):
    """VOLCANO-CHAT-TIMEOUT：火山系 chat 帶 thinking:disabled（實測 103.7s→36.2s）；
    其他 provider payload 不變。"""

    def _capture(self, provider):
        from reach_video import providers
        captured = {}

        def fake_post(p, path, payload, timeout=None):
            captured["provider"], captured["path"], captured["payload"] = p, path, payload
            return {"choices": [{"message": {"content": "ok"}}]}

        with mock.patch.object(providers, "_post", side_effect=fake_post):
            providers.chat(provider, "m", [{"role": "user", "content": "hi"}])
        return captured

    def test_volcano_plan_disables_thinking(self):
        c = self._capture("volcano-plan")
        self.assertEqual(c["payload"]["thinking"], {"type": "disabled"})

    def test_volcano_disables_thinking(self):
        c = self._capture("volcano")
        self.assertEqual(c["payload"]["thinking"], {"type": "disabled"})

    def test_aliyun_payload_unchanged(self):
        c = self._capture("aliyun")
        self.assertNotIn("thinking", c["payload"])

    def test_minimax_path_unchanged(self):
        c = self._capture("minimax")
        self.assertEqual(c["path"], "/text/chatcompletion_v2")
        self.assertNotIn("thinking", c["payload"])
