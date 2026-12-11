"""LLM-JSON-TOLERANT：_llm_json 共用解析（自言自語前綴／圍籬容錯）。

背景：custom-2d4f146d（REACH-AI86／JEV-27B-VL）實測會在 JSON 前輸出推理文字，
json.loads 直接炸「Expecting value: line 1 column 1 (char 0)」。
"""
import json

import pytest

from app import _llm_json


class TestLlmJsonTolerant:
    def test_plain_json(self):
        assert _llm_json('{"shots": [1, 2]}') == {"shots": [1, 2]}

    def test_fenced_json(self):
        assert _llm_json('```json\n{"a": 1}\n```') == {"a": 1}

    def test_selftalk_prefix(self):
        # JEV-27B-VL 實測型態：推理文字在前，JSON 在後
        text = '好的，我來分析這個需求。首先考慮場景氛圍……\n{"title": "雨夜", "shots": []}'
        assert _llm_json(text) == {"title": "雨夜", "shots": []}

    def test_selftalk_prefix_array(self):
        assert _llm_json('先給三個選項：\n[{"S01": "a"}, {"S02": "b"}, {"S03": "c"}]') == [
            {"S01": "a"}, {"S02": "b"}, {"S03": "c"}]

    def test_fenced_plus_selftalk(self):
        text = '思考中……\n```json\n{"ok": true}\n```'
        assert _llm_json(text) == {"ok": True}

    def test_garbage_raises_with_snippet(self):
        with pytest.raises(ValueError) as ei:
            _llm_json('這完全不是 JSON，沒有任何結構可言，真的。')
        assert "前 80 字" in str(ei.value)

    def test_empty_raises(self):
        with pytest.raises(ValueError) as ei:
            _llm_json('')
        assert "空回應" in str(ei.value)

    def test_nested_braces_in_prefix_not_confused(self):
        # 前綴文字裡有 { 符號（不是 JSON 開頭）也要能解析（抓最先出現的開頭往後試）
        text = '格式 {like this} 不對時仍應嘗試：{"valid": 1}'
        assert _llm_json(text) == {"valid": 1}
