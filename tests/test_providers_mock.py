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
