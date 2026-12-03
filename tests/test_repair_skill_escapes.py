"""tools/repair_skill_escapes.py 單元測試。

涵蓋：圍欄保護、行內程式碼保護、LaTeX 保留、行尾反斜線、轉義標點，
以及 fm 併行殘骸拆解。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

from repair_skill_escapes import (  # noqa: E402
    drop_demoted_frontmatter,
    fix_merged_frontmatter,
    transform,
    transform_segment,
    unescape_line,
)


class TestFenceProtection:
    def test_fence_content_untouched(self):
        t = "外\\[a\\]\n```\n內\\[b\\] 尾\\\n```\n外\\#\n"
        assert transform(t) == "外[a]\n```\n內\\[b\\] 尾\\\n```\n外#\n"

    def test_many_fences_regression(self):
        # v1 舊演算法在 >4 個圍欄時會吃掉 fence；本例 7 個
        t = "".join(f"外{i}\\\n```\n內{i}\\[\n```\n" for i in range(7))
        t2 = transform(t)
        assert t2.count("```") == 14
        for i in range(7):
            assert f"內{i}\\[" in t2
            assert f"外{i}\\" not in t2

    def test_fence_with_language_tag(self):
        t = "```text\n\\[keep\\]\n```\n\\[fix\\]\n"
        assert transform(t) == "```text\n\\[keep\\]\n```\n[fix]\n"


class TestInlineCodeProtection:
    def test_inline_span_untouched(self):
        assert transform_segment(r"前 `a\[b\] c:\\d` 後\[x\]") == r"前 `a\[b\] c:\\d` 後[x]"

    def test_inline_at_line_end(self):
        # 行尾反斜線剥除不得吃進 span
        assert transform_segment(r"文 `code\`") == r"文 `code\`"

    def test_two_spans_on_line(self):
        assert transform_segment(r"`a\#` 和 `b\*`") == r"`a\#` 和 `b\*`"

    def test_escaped_backtick_not_in_set(self):
        # \` 不在轉義標點集（corpus 無此殘骸）→ 原樣保留；span 外標點照常清理
        assert transform_segment(r"\`不是 span\` 外\*") == r"\`不是 span\` 外*"


class TestLatexPreserved:
    def test_arrow_command_kept(self):
        assert transform_segment(r"高潮 $\rightarrow$ 收束\*") == r"高潮 $\rightarrow$ 收束*"

    def test_backslash_letter_untouched(self):
        assert transform_segment(r"\foo \bar") == r"\foo \bar"


class TestEolBackslash:
    def test_single(self):
        assert unescape_line("line\\") == "line"

    def test_double(self):
        assert unescape_line("line\\\\") == "line"

    def test_escaped_punct_at_eol(self):
        # 行尾是 \* ：EOL 先剥單一 \，再由 UNESC 還原 *
        assert unescape_line("text\\*\\") == "text*"

    def test_normal_line_untouched(self):
        assert unescape_line("path C:\\dir") == "path C:\\dir"


class TestEscapedPunctuation:
    def test_full_set(self):
        # 行尾的 \\ 由 EOL 剥除是既定語意，故 \\ 置於行中驗證
        assert transform_segment(r"\# \* \_ \[ \] \~ \" \. \\ 尾") == '# * _ [ ] ~ " . \\ 尾'

    def test_multiline(self):
        assert transform_segment("強調\\\n註\\[1\\]\n") == "強調\n註[1]\n"


class TestDemotedFrontmatter:
    def test_orphan_opening_dropped(self):
        t = "---\nname: x\n---\n\n---\nname: y\nnamespace: z\n---\n\nbody\n"
        t2 = drop_demoted_frontmatter(t)
        assert t2 == "---\nname: x\n---\nname: y\nnamespace: z\n---\n\nbody\n"

    def test_no_fm_unchanged(self):
        assert drop_demoted_frontmatter("# 無 fm\n---\n") == "# 無 fm\n---\n"

    def test_clean_fm_unchanged(self):
        t = "---\nname: x\ndescription: \"d\"\n---\nbody\n"
        assert drop_demoted_frontmatter(t) == t


class TestMergedFrontmatterLines:
    def test_merged_key_split(self):
        t = '---\nname: x\ndescription: "UGC 影片——收於 pose。"\\ version: 3"\n---\n\nbody\n'
        t2 = fix_merged_frontmatter(t)
        assert 'description: "UGC 影片——收於 pose。"\nversion: 3\n---' in t2

    def test_folded_scalar_prefix(self):
        t = '---\nname: x\ndescription: "&gt;\\ 創作劇情化 TVC。"\n---\n\nbody\n'
        assert 'description: "創作劇情化 TVC。"' in fix_merged_frontmatter(t)

    def test_body_description_line_untouched(self):
        t = "---\nname: x\n---\n\ndescription: \"&gt;\\ 正文裡的同形行\\\"\n"
        assert fix_merged_frontmatter(t) == t
