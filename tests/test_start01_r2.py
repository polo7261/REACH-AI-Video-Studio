"""START-01 R2：S5（金鑰無效訊息通用規則＋「前往模型設定」連結）＋S6（頁尾/localNote 依實際服務位址）。

S5 規則：invalid api-key／invalid_api_key／incorrect api key／unauthorized／401（不分大小寫），
圖片／影片／劇本 job 共用同一條（explain_failure 為唯一轉換點）；轉換冪等。
S6：base.html 頁尾與 shell.js 三語系 reach.localNote 依 REACH_PORT／REACH_HOST 顯示。

全部 Mock／暫存，不連網、不計費、不寫正式 data/。
"""
import os
import pathlib
import unittest
from unittest import mock

APP_DIR = pathlib.Path(__file__).resolve().parent.parent


class _AppBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls._env.start()
        import app as appmod
        cls.appmod = appmod

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()


class S5ExplainFailureTest(_AppBase):
    """§S5：金鑰無效規則——三家原文各一、不分大小寫、冪等、其他規則不受影響。"""

    def setUp(self):
        self.ex = self.appmod.explain_failure

    def test_aliyun_invalid_key(self):
        out = self.ex("[aliyun] Invalid API-key provided. For details, see: "
                      "https://www.alibabacloud.com/help/en/model-studio/error-code#apikey-error", "aliyun")
        self.assertIn("aliyun API Key 無效或未授權", out)
        self.assertIn("『API 與網址』（/api-page）", out)
        self.assertIn("原始訊息：[aliyun] Invalid API-key provided", out)

    def test_minimax_unauthorized(self):
        out = self.ex("[minimax] Unauthorized", "minimax")
        self.assertIn("minimax API Key 無效或未授權", out)
        self.assertIn("原始訊息：[minimax] Unauthorized", out)

    def test_volcano_invalid_api_key(self):
        out = self.ex('[volcano] {"error":{"code":"InvalidAccessKey","message":"invalid_api_key"}}', "volcano")
        self.assertIn("volcano API Key 無效或未授權", out)

    def test_case_insensitive_and_bare_401(self):
        self.assertIn("incorrect api key", self.ex("Incorrect API key provided", "aliyun").lower())
        self.assertIn("服務 API Key 無效或未授權", self.ex("HTTP 401", ""))  # 沒帶 provider → 「服務」

    def test_idempotent_on_converted_message(self):
        once = self.ex("[aliyun] Invalid API-key provided", "aliyun")
        self.assertEqual(self.ex(once, "aliyun"), once)

    def test_script_expand_error_prefix_stripped(self):
        # 劇本流程的例外先包過「LLM 產生劇本失敗：…」——轉換後原始訊息不應再含這層
        out = self.ex("LLM 產生劇本失敗：[aliyun] Invalid API-key provided. For details, see: "
                      "https://www.alibabacloud.com/help/en/model-studio/error-code#apikey-error", "aliyun")
        self.assertIn("aliyun API Key 無效或未授權", out)
        self.assertIn("原始訊息：[aliyun] Invalid API-key provided", out)
        self.assertNotIn("原始訊息：LLM 產生劇本失敗", out)

    def test_unmatched_script_error_keeps_prefix(self):
        # 非金鑰錯誤維持既有顯示格式（LLM 產生劇本失敗：…原樣保留）
        out = self.ex("LLM 產生劇本失敗：Expecting value: line 1 column 1 (char 0)", "aliyun")
        self.assertEqual(out, "LLM 產生劇本失敗：Expecting value: line 1 column 1 (char 0)")

    def test_rule_is_generic_for_video_jobs(self):
        # 影片 job 的失敗原文（同一函式被 _shot_job_failed 使用）
        out = self.ex("[minimax] video task failed: 401 Unauthorized", "minimax")
        self.assertIn("API Key 無效或未授權", out)

    def test_other_rules_unchanged(self):
        self.assertIn("逾時", self.ex("[local-h3] 連線失敗：ReadTimeout", "local-h3"))
        self.assertIn("連不上", self.ex("[minimax] ConnectionError", "minimax"))
        self.assertIn("拒絕存取（403）", self.ex("403 Forbidden", "aliyun"))


class S5FailureUiLinkTest(_AppBase):
    """§S5：失敗 UI 含「前往模型設定」連結——home.js 彈窗與 studio.js 橫幅（原始碼斷言）。"""

    def test_home_js_appends_link(self):
        js = (APP_DIR / "static" / "home.js").read_text(encoding="utf-8")
        self.assertIn('link.href = "/api-page"', js)
        self.assertIn('t("home.openModelSettings")', js)

    def test_studio_banner_has_link(self):
        js = (APP_DIR / "static" / "studio.js").read_text(encoding="utf-8")
        self.assertIn('<a class="ghost small" href="/api-page">前往模型設定</a>', js)

    def test_i18n_key_three_locales(self):
        js = (APP_DIR / "static" / "shell.js").read_text(encoding="utf-8")
        self.assertEqual(js.count('"home.openModelSettings"'), 3)


class S6ServiceAddrTest(_AppBase):
    """§S6：服務位址依 REACH_PORT／REACH_HOST；頁尾由後端注入；localNote 用 {addr} 佔位。"""

    def test_env_reading(self):
        f = self.appmod.service_addr_from_env
        self.assertEqual(f({}), "127.0.0.1:35350")
        self.assertEqual(f({"REACH_PORT": "35381"}), "127.0.0.1:35381")
        self.assertEqual(f({"REACH_PORT": "35381", "REACH_HOST": "0.0.0.0"}), "127.0.0.1:35381")
        self.assertEqual(f({"REACH_PORT": "35381", "REACH_HOST": "192.168.1.5"}), "192.168.1.5:35381")

    def test_footer_renders_service_addr(self):
        with mock.patch.object(self.appmod, "SERVICE_ADDR", "127.0.0.1:35381"):
            r = self.appmod.app.test_client().get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("v0.4 · 127.0.0.1:35381", r.get_data(as_text=True))
        self.assertNotIn("127.0.0.1:35350", r.get_data(as_text=True))

    def test_base_html_no_hardcoded_port(self):
        html = (APP_DIR / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertNotIn("35350", html)

    def test_plugin_page_fallback_uses_service_addr(self):
        with mock.patch.object(self.appmod, "SERVICE_ADDR", "127.0.0.1:35381"):
            r = self.appmod.app.test_client().get("/plugin")
        self.assertEqual(r.status_code, 200)
        self.assertIn("127.0.0.1:35381", r.get_data(as_text=True))

    def test_shell_js_localnote_uses_placeholder(self):
        js = (APP_DIR / "static" / "shell.js").read_text(encoding="utf-8")
        notes = [ln for ln in js.splitlines() if '"reach.localNote"' in ln]
        self.assertEqual(len(notes), 3)  # 三個語系
        for ln in notes:
            self.assertIn("{addr}", ln)
            self.assertNotIn("35350", ln)
        self.assertIn('split("·")[1]', js)  # applyLang 以頁尾實際位址替換


if __name__ == "__main__":
    unittest.main()
