"""tools/repair_skill_escapes.py 單元測試（unittest.TestCase，python -m unittest 可收）。

涵蓋：圍欄保護、行內程式碼保護、LaTeX 保留、行尾反斜線、轉義標點、
fm 併行殘骸拆解，以及 fm 後降級舊鍵殘骸移除（r1 P2）。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from repair_skill_escapes import (  # noqa: E402
    drop_demoted_frontmatter,
    drop_demoted_old_keys,
    fix_merged_frontmatter,
    repair_text,
    transform,
    transform_segment,
    unescape_line,
)


class TestFenceProtection(unittest.TestCase):
    def test_fence_content_untouched(self):
        t = "外\\[a\\]\n```\n內\\[b\\] 尾\\\n```\n外\\#\n"
        self.assertEqual(transform(t), "外[a]\n```\n內\\[b\\] 尾\\\n```\n外#\n")

    def test_many_fences_regression(self):
        # v1 舊演算法在 >4 個圍欄時會吃掉 fence；本例 7 個
        t = "".join(f"外{i}\\\n```\n內{i}\\[\n```\n" for i in range(7))
        t2 = transform(t)
        self.assertEqual(t2.count("```"), 14)
        for i in range(7):
            self.assertIn(f"內{i}\\[", t2)
            self.assertNotIn(f"外{i}\\", t2)

    def test_fence_with_language_tag(self):
        t = "```text\n\\[keep\\]\n```\n\\[fix\\]\n"
        self.assertEqual(transform(t), "```text\n\\[keep\\]\n```\n[fix]\n")


class TestInlineCodeProtection(unittest.TestCase):
    def test_inline_span_untouched(self):
        self.assertEqual(transform_segment(r"前 `a\[b\] c:\\d` 後\[x\]"), r"前 `a\[b\] c:\\d` 後[x]")

    def test_inline_at_line_end(self):
        # 行尾反斜線剥除不得吃進 span
        self.assertEqual(transform_segment(r"文 `code\`"), r"文 `code\`")

    def test_two_spans_on_line(self):
        self.assertEqual(transform_segment(r"`a\#` 和 `b\*`"), r"`a\#` 和 `b\*`")

    def test_escaped_backtick_not_in_set(self):
        # \` 不在轉義標點集（corpus 無此殘骸）→ 原樣保留；span 外標點照常清理
        self.assertEqual(transform_segment(r"\`不是 span\` 外\*"), r"\`不是 span\` 外*")


class TestLatexPreserved(unittest.TestCase):
    def test_arrow_command_kept(self):
        self.assertEqual(transform_segment(r"高潮 $\rightarrow$ 收束\*"), r"高潮 $\rightarrow$ 收束*")

    def test_backslash_letter_untouched(self):
        self.assertEqual(transform_segment(r"\foo \bar"), r"\foo \bar")


class TestEolBackslash(unittest.TestCase):
    def test_single(self):
        self.assertEqual(unescape_line("line\\"), "line")

    def test_double(self):
        self.assertEqual(unescape_line("line\\\\"), "line")

    def test_escaped_punct_at_eol(self):
        # 行尾是 \* ：EOL 先剥單一 \，再由 UNESC 還原 *
        self.assertEqual(unescape_line("text\\*\\"), "text*")

    def test_normal_line_untouched(self):
        self.assertEqual(unescape_line("path C:\\dir"), "path C:\\dir")


class TestEscapedPunctuation(unittest.TestCase):
    def test_full_set(self):
        # 行尾的 \\ 由 EOL 剥除是既定語意，故 \\ 置於行中驗證
        self.assertEqual(transform_segment(r"\# \* \_ \[ \] \~ \" \. \\ 尾"), '# * _ [ ] ~ " . \\ 尾')

    def test_multiline(self):
        self.assertEqual(transform_segment("強調\\\n註\\[1\\]\n"), "強調\n註[1]\n")


class TestDemotedFrontmatter(unittest.TestCase):
    def test_orphan_opening_dropped(self):
        t = "---\nname: x\n---\n\n---\nname: y\nnamespace: z\n---\n\nbody\n"
        t2 = drop_demoted_frontmatter(t)
        self.assertEqual(t2, "---\nname: x\n---\nname: y\nnamespace: z\n---\n\nbody\n")

    def test_no_fm_unchanged(self):
        self.assertEqual(drop_demoted_frontmatter("# 無 fm\n---\n"), "# 無 fm\n---\n")

    def test_clean_fm_unchanged(self):
        t = "---\nname: x\ndescription: \"d\"\n---\nbody\n"
        self.assertEqual(drop_demoted_frontmatter(t), t)


class TestDemotedOldKeys(unittest.TestCase):
    """r1 P2：fm 閉欄後的降級舊鍵殘骸（## name:／namespace:／…）移除。"""

    def test_hash_prefixed_name_and_plain_keys(self):
        t = ('---\nname: step-by-step\n'
             'description: "外層"\n---\n'
             '## name: ugc-tutorial-flow\n\nnamespace: industry\n'
             'title: "UGC 教程影片"\ndescription: "內層"\nversion: 3\n\n'
             '# ugc-tutorial-flow\n\n正文\n')
        t2 = drop_demoted_old_keys(t)
        self.assertEqual(t2,
                         '---\nname: step-by-step\n'
                         'description: "外層"\n---\n\n'
                         '# ugc-tutorial-flow\n\n正文\n')

    def test_plain_name_key(self):
        t = '---\nname: x\n---\nname: y\nnamespace: z\nversion: 4\n\nbody\n'
        self.assertEqual(drop_demoted_old_keys(t), '---\nname: x\n---\n\nbody\n')

    def test_body_key_lines_untouched(self):
        # 正文深處的同形行（首個內容行之後）不得刪
        t = '---\nname: x\n---\n\n# 標題\n\ntitle: "正文說明"\n'
        self.assertEqual(drop_demoted_old_keys(t), t)

    def test_no_debris_unchanged(self):
        t = '---\nname: x\n---\n\n# 標題\n'
        self.assertEqual(drop_demoted_old_keys(t), t)

    def test_no_fm_unchanged(self):
        t = '# 無 fm\ntitle: "x"\n'
        self.assertEqual(drop_demoted_old_keys(t), t)

    def test_repair_text_idempotent(self):
        t = ('---\nname: s\\\\\ndescription: "外"\\ version: 3"\n---\n'
             '## name: inner\n\nnamespace: industry\nversion: 3\n\n---\n\n'
             '正文\\[a\\]\n')
        t2 = repair_text(t)
        self.assertEqual(repair_text(t2), t2)
        self.assertNotIn('## name:', t2)
        self.assertNotIn('namespace:', t2)


class TestMergedFrontmatterLines(unittest.TestCase):
    def test_merged_key_split(self):
        t = '---\nname: x\ndescription: "UGC 影片——收於 pose。"\\ version: 3"\n---\n\nbody\n'
        t2 = fix_merged_frontmatter(t)
        self.assertIn('description: "UGC 影片——收於 pose。"\nversion: 3\n---', t2)

    def test_folded_scalar_prefix(self):
        t = '---\nname: x\ndescription: "&gt;\\ 創作劇情化 TVC。"\n---\n\nbody\n'
        self.assertIn('description: "創作劇情化 TVC。"', fix_merged_frontmatter(t))

    def test_body_description_line_untouched(self):
        t = "---\nname: x\n---\n\ndescription: \"&gt;\\ 正文裡的同形行\\\"\n"
        self.assertEqual(fix_merged_frontmatter(t), t)


if __name__ == "__main__":
    unittest.main()
