"""SKL-04E r3 守衛（GUARD-02-01／02-02）：span 重放＋完整性。

正面：從 Approved Patch Manifest 對基準 08bdb6f 重放，與 Target 逐位元組相等；
     全庫路徑集合一致；meta.json／SOURCE.md／LICENSE 不變。
負面：裁決列舉的 14 類未批准修改必須全部被拒（含「位置不在白名單的
     相同品牌文字替換」）。負向案例以注入篡改資料驗證 verify_bytes，
     不改動工作樹。

Artifact 缺失一律 fail（不得 SkipTest）——見 skl04e_guard_lib.assert_artifacts。
"""
import json
import unittest

from tests.skl04e_guard_lib import (
    BASE_COMMIT,
    verify_bytes,
    verify_full_tree,
)

# 基準檔案片段（取自 08bdb6f 實際內容，用於負向案例）
BASE_SNIPPET = "用 `Lib Image` 生成草圖，再以 `LibNavo Pro` 建角色卡。"


def _spans(base: bytes) -> list[dict]:
    """把 snippet 中兩個品牌 token 依 manifest 條目格式轉成 span。"""
    import re
    rules = [
        (re.compile(rb"lib[\s_-]?image", re.I), "REACH Image"),
        (re.compile(rb"libnavo[\s_-]?pro|lib[\s_-]?navo[\s_-]?pro", re.I), "REACH Navo Pro"),
    ]
    spans = []
    for pat, repl in rules:
        for m in pat.finditer(base):
            spans.append({"byte_offset": m.start(), "byte_length": m.end() - m.start(),
                          "original": m.group(0).decode(), "replacement": repl})
    return sorted(spans, key=lambda s: s["byte_offset"])


BASE_B = BASE_SNIPPET.encode()


class FullTreeGuardTest(unittest.TestCase):
    """GUARD-02-01/02 正面：完整樹驗證必須通過。"""

    def test_full_tree_verified(self):
        errs = verify_full_tree()
        self.assertEqual(errs, [], "\n".join(errs[:10]))

    def test_patch_manifest_shape(self):
        from tests.skl04e_guard_lib import load_patch_manifest
        p = load_patch_manifest()
        self.assertEqual(p["base_commit"], BASE_COMMIT)
        self.assertEqual(p["file_count"], len(p["files"]))
        self.assertEqual(p["replacement_token_count"],
                         sum(len(f["spans"]) for f in p["files"]))
        self.assertGreater(p["replacement_token_count"], 0)
        # 每個 span 欄位齊全
        for f in p["files"]:
            for s in f["spans"]:
                for key in ("byte_offset", "byte_length", "original", "replacement",
                            "finding_id", "modification_type", "approved_by"):
                    self.assertIn(key, s, f"{f['path']} span 缺 {key}")


class GuardNegativeTest(unittest.TestCase):
    """GUARD-02-01 負向案例：篡改必須被拒。"""

    def verify(self, base: bytes, target: bytes):
        return verify_bytes(base, _spans(base), target)

    def test_wrong_target_rejected(self):
        """Lib Image 錯改 REACH Nano2 → 拒。"""
        wrong = BASE_SNIPPET.replace("Lib Image", "REACH Nano2").encode()
        self.assertTrue(self.verify(BASE_B, wrong), "錯誤目標必須被拒")

    def test_cross_brand_rejected(self):
        """Navo Pro 錯改 REACH Image → 拒。"""
        wrong = BASE_SNIPPET.replace("LibNavo Pro", "REACH Image").encode()
        self.assertTrue(self.verify(BASE_B, wrong), "跨品牌替換必須被拒")

    def test_reverse_mapping_rejected(self):
        """未批准的 REACH／Lib 反向替換 → 拒。"""
        base = "用 REACH Image 生成。".encode()
        wrong = "用 Lib Image 生成。".encode()
        self.assertTrue(verify_bytes(base, [], wrong), "反向替換必須被拒")

    def test_param_value_rewritten_rejected(self):
        """--model libimage 被改寫（參數值跨品牌）→ 拒。"""
        base = "--model libimage --quality high".encode()
        # N7：以實際原始 bytes 定位，不用固定 offset
        off = base.index(b"libimage")
        spans = [{"byte_offset": off, "byte_length": len(b"libimage"),
                  "original": "libimage", "replacement": "REACH Image"}]
        wrong = "--model REACH Nano2 --quality high".encode()
        self.assertTrue(verify_bytes(base, spans, wrong), "參數值跨品牌必須被拒")

    def test_provider_id_rewritten_rejected(self):
        """Provider ID 被改寫（不在白名單的位置）→ 拒。"""
        base = '"provider": "libtv", "model": "x"'.encode()
        wrong = '"provider": "volcano", "model": "x"'.encode()
        self.assertTrue(verify_bytes(base, [], wrong), "Provider ID 改寫必須被拒")

    def test_model_id_rewritten_rejected(self):
        """Model ID 被改寫 → 拒。"""
        base = '"model": "seedream-5.0-pro"'.encode()
        wrong = '"model": "image-01"'.encode()
        self.assertTrue(verify_bytes(base, [], wrong), "Model ID 改寫必須被拒")

    def test_endpoint_url_rewritten_rejected(self):
        """API Endpoint／URL 被改寫 → 拒。"""
        base = "https://api.livtv.example/v1".encode()
        wrong = "https://api.volc.example/v1".encode()
        self.assertTrue(verify_bytes(base, [], wrong), "Endpoint 改寫必須被拒")

    def test_copyright_rewritten_rejected(self):
        """Copyright 被改寫 → 拒。"""
        base = "Copyright (c) 2026 original-author".encode()
        wrong = "Copyright (c) 2026 someone-else".encode()
        self.assertTrue(verify_bytes(base, [], wrong), "Copyright 改寫必須被拒")

    def test_source_md_provenance_rejected(self):
        """SOURCE.md 來源被改寫 → 拒（來源檔不得出現在任何批准 span）。"""
        base = "Source: https://original.example/post/1".encode()
        wrong = "Source: https://mirror.example/post/1".encode()
        self.assertTrue(verify_bytes(base, [], wrong), "SOURCE 改寫必須被拒")

    def test_license_rewritten_rejected(self):
        """License 被改寫 → 拒。"""
        base = "License: MIT".encode()
        wrong = "License: Apache-2.0".encode()
        self.assertTrue(verify_bytes(base, [], wrong), "License 改寫必須被拒")

    def test_same_brand_text_wrong_location_rejected(self):
        """未批准位置的相同品牌文字被改寫 → 拒（白名單以外的位置）。

        基準含第三個 token（如行尾的 `Lib Image`），manifest 只批准前兩個 span；
        即使替換值完全符合品牌映射，位置不在白名單也必須拒。
        """
        base = (BASE_SNIPPET + " 備註：Lib Image 備用。").encode()
        # _spans 會抓到三個 token；模擬 manifest 只批准前兩個
        spans = _spans(base)[:2]
        target = (BASE_SNIPPET.replace("Lib Image", "REACH Image")
                  .replace("LibNavo Pro", "REACH Navo Pro")
                  + " 備註：REACH Image 備用。").encode()
        errs = verify_bytes(base, spans, target)
        self.assertTrue(errs, "白名單外位置的相同替換必須被拒")

    def test_provenance_renamed_rejected(self):
        """LibTV（provenance）被改寫 → 拒。"""
        base = "【Libtv系统教程】剧本到成片全流程".encode()
        wrong = "【REACH系统教程】剧本到成片全流程".encode()
        self.assertTrue(verify_bytes(base, [], wrong), "provenance 改寫必須被拒")

    def test_no_space_variant_rejected(self):
        """`REACHImage`（漏空格）不是批准映射的輸出 → 拒。"""
        base = "透過 LibImage 生成".encode()
        wrong = "透過 REACHImage 生成".encode()
        off = base.index(b"LibImage")
        spans = [{"byte_offset": off, "byte_length": len(b"LibImage"),
                  "original": "LibImage", "replacement": "REACH Image"}]
        self.assertTrue(verify_bytes(base, spans, wrong), "漏空格變體必須被拒")

    def test_content_deletion_rejected(self):
        """正文刪行 → 拒。"""
        base = "第一行\n第二行\n第三行".encode()
        wrong = "第一行\n第三行".encode()
        self.assertTrue(verify_bytes(base, [], wrong), "刪行必須被拒")

    def test_frontmatter_unapproved_change_rejected(self):
        """frontmatter 未批准修改 → 拒。"""
        base = "---\nname: foo\n---\n用 Lib Image 生成。".encode()
        target = "---\nname: bar\n---\n用 REACH Image 生成。".encode()
        off = base.index(b"Lib Image")
        spans = [{"byte_offset": off, "byte_length": len(b"Lib Image"),
                  "original": "Lib Image", "replacement": "REACH Image"}]
        errs = verify_bytes(base, spans, target)
        self.assertTrue(errs, "frontmatter 未批准修改必須被拒")

    def test_translation_file_unapproved_change_rejected(self):
        """翻譯檔未批准修改 → 拒（非 span 位置）。"""
        base = "Generate with Lib Image (zh-Hans: 生成)".encode()
        target = "Generate with REACH Image (zh-Hans: 產生)".encode()
        off = base.index(b"Lib Image")
        spans = [{"byte_offset": off, "byte_length": len(b"Lib Image"),
                  "original": "Lib Image", "replacement": "REACH Image"}]
        self.assertTrue(verify_bytes(base, spans, target), "翻譯檔未批准修改必須被拒")


class N7PositiveControlTest(unittest.TestCase):
    """N7 正向控制：負向測試失敗的原因必須是待驗證缺陷，不是測試資料無效。

    - 正確 span ＋ 正確替換值 → 必須接受（errs == []）
    - 正確 span ＋ 漏空格替換值 → 必須拒
    - 錯誤 span（位置偏移）→ 必須拒
    """

    BASE = "用 `Lib Image` 生成草圖。".encode()

    def _span(self, base: bytes) -> dict:
        off = base.index(b"Lib Image")
        return {"byte_offset": off, "byte_length": len(b"Lib Image"),
                "original": "Lib Image", "replacement": "REACH Image"}

    def test_correct_span_correct_value_accepted(self):
        target = self.BASE.replace(b"Lib Image", b"REACH Image")
        self.assertEqual(verify_bytes(self.BASE, [self._span(self.BASE)], target), [])

    def test_correct_span_missing_space_rejected(self):
        target = self.BASE.replace(b"Lib Image", b"REACHImage")
        self.assertTrue(verify_bytes(self.BASE, [self._span(self.BASE)], target),
                        "漏空格替換必須被拒")

    def test_wrong_span_offset_rejected(self):
        target = self.BASE.replace(b"Lib Image", b"REACH Image")
        span = self._span(self.BASE)
        span["byte_offset"] += 1  # 錯誤 span（偏移 1 byte）
        self.assertTrue(verify_bytes(self.BASE, [span], target),
                        "錯誤 span 位置必須被拒")


if __name__ == "__main__":
    unittest.main()
