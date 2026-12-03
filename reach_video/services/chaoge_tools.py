"""SKL-01：chaoge-storyboard 兩支 scripts 的後端模組化（邏輯原樣保留、純計算、無 I/O）。

- ``analyze`` / ``classify`` ← scripts/analyze_source.py（五級門禁）
- ``estimate`` / ``estimate_shot`` ← scripts/estimate_timeline.py
  （單鏈時長 = max(對白,動作,下限) + 轉場，0.1s 進位；加法擴充：>8s 拆鏡告警）
"""
from __future__ import annotations

import math
import re
from fractions import Fraction
from typing import Any

# ---------------------------------------------------------------- analyze_source
EFFECTIVE_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fffA-Za-z0-9]")
CHAPTER_RE = re.compile(
    r"(?m)^\s*(?:第\s*[0-9一二三四五六七八九十百千万零〇两]+\s*[章节回集卷幕]|chapter\s+\d+)\b",
    re.IGNORECASE,
)


def classify(effective_chars: int, chapters: int) -> dict[str, object]:
    if effective_chars > 50_000 or chapters >= 50:
        return {
            "level": "project_map_required",
            "message": "先建立项目总纲、人物关系、事件时间线和剧集地图，再分批详细改编",
            "recommended_batch_chars": "8000-12000",
            "recommended_chapters_per_batch": "2-5",
        }
    if effective_chars > 20_000:
        return {
            "level": "episode_map_first",
            "message": "先做全局诊断、故事总纲和剧集地图，再分批详细改编",
            "recommended_batch_chars": "8000-12000",
            "recommended_chapters_per_batch": "2-5",
        }
    if effective_chars > 12_000:
        return {
            "level": "split_recommended",
            "message": "可以处理，但应先确认制式和集长，并优先按戏剧节点拆分",
            "recommended_batch_chars": "不超过20000",
            "recommended_chapters_per_batch": "按完整戏剧节点",
        }
    if effective_chars >= 3_000:
        return {
            "level": "ideal_detail_range",
            "message": "适合单批详细改编",
            "recommended_batch_chars": "3000-12000",
            "recommended_chapters_per_batch": "按完整戏剧节点",
        }
    return {
        "level": "short_source",
        "message": "可直接进入单集或单段详细改编",
        "recommended_batch_chars": "当前全文",
        "recommended_chapters_per_batch": "当前全文",
    }


def analyze(text: str) -> dict[str, object]:
    effective_chars = len(EFFECTIVE_RE.findall(text or ""))
    chapters = len(CHAPTER_RE.findall(text or ""))
    result: dict[str, object] = {
        "effective_characters": effective_chars,
        "source_characters": len(text or ""),
        "detected_chapters": chapters,
    }
    result.update(classify(effective_chars, chapters))
    return result


# -------------------------------------------------------------- estimate_timeline
ACTION_DEFAULTS = {
    "none": 0.0,
    "simple": 2.5,
    "medium": 4.0,
    "complex": 6.5,
    "establishing": 3.0,
    "reaction": 3.0,
}

SHOT_MINIMUMS = {
    "default": 2.0,
    "dialogue": 2.0,
    "action": 2.0,
    "establishing": 2.0,
    "reaction": 3.0,
    "emotional_closeup": 4.0,
}

SPLIT_OVER_SECONDS = 8.0  # 分鏡規範：一般鏡頭超過 8 秒應檢查拆鏡（SKL-01 加法告警）


def effective_character_count(text: str) -> int:
    """Count CJK characters plus letters and digits; ignore punctuation/space."""
    return len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fffA-Za-z0-9]", text or ""))


def ceil_tenth(value: float) -> float:
    return math.ceil(value * 10 - 1e-9) / 10


def number(value: Any, *, default: float = 0.0, field: str = "value") -> float:
    if value is None:
        return default
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if result < 0:
        raise ValueError(f"{field} cannot be negative")
    return result


def estimate_shot(shot: dict[str, Any], chars_per_second: float) -> dict[str, Any]:
    shot_id = str(shot.get("id") or "").strip()
    if not shot_id:
        raise ValueError("every shot requires a non-empty 'id'")
    dialogue = str(shot.get("dialogue") or "")
    char_count = effective_character_count(dialogue)
    dialogue_seconds = char_count / chars_per_second if char_count else 0.0
    breath_default = 0.5 if char_count else 0.0
    breath_seconds = number(
        shot.get("breath_seconds"), default=breath_default, field="breath_seconds"
    )
    if dialogue_seconds:
        dialogue_seconds += breath_seconds

    action_class = str(shot.get("action_class") or "none")
    if action_class not in ACTION_DEFAULTS:
        allowed = ", ".join(ACTION_DEFAULTS)
        raise ValueError(f"unknown action_class '{action_class}'; use one of: {allowed}")
    action_seconds = number(
        shot.get("action_seconds"),
        default=ACTION_DEFAULTS[action_class],
        field="action_seconds",
    )

    shot_type = str(shot.get("shot_type") or "default")
    if shot_type not in SHOT_MINIMUMS:
        allowed = ", ".join(SHOT_MINIMUMS)
        raise ValueError(f"unknown shot_type '{shot_type}'; use one of: {allowed}")
    minimum_seconds = number(
        shot.get("minimum_seconds"),
        default=SHOT_MINIMUMS[shot_type],
        field="minimum_seconds",
    )
    transition_seconds = number(
        shot.get("transition_seconds"), default=0.0, field="transition_seconds"
    )

    base_seconds = max(dialogue_seconds, action_seconds, minimum_seconds)
    duration_seconds = ceil_tenth(base_seconds + transition_seconds)
    return {
        "id": shot_id,
        "characters": char_count,
        "dialogue_seconds": ceil_tenth(dialogue_seconds),
        "action_seconds": ceil_tenth(action_seconds),
        "minimum_seconds": ceil_tenth(minimum_seconds),
        "transition_seconds": ceil_tenth(transition_seconds),
        "duration_seconds": duration_seconds,
        "should_split": duration_seconds > SPLIT_OVER_SECONDS,
    }


def estimate(payload: dict[str, Any] | list[Any], chars_per_second: float = 4.0,
             target_episode_seconds: float = 90.0) -> dict[str, Any]:
    """相容兩種輸入：原 scripts 的 ``{"shots": [...]}`` payload，或直接給 list。"""
    shots = payload.get("shots") if isinstance(payload, dict) else payload
    if not isinstance(shots, list) or not shots:
        raise ValueError("input must contain a non-empty 'shots' array")
    results = [estimate_shot(shot, chars_per_second) for shot in shots]
    total = ceil_tenth(sum(item["duration_seconds"] for item in results))
    long_shots = [item["id"] for item in results if item["should_split"]]
    warnings: list[str] = []
    if long_shots:
        warnings.append(
            "超過 8 秒的鏡頭請檢查是否應拆鏡：" + "、".join(long_shots))
    return {
        "shots": results,
        "summary": {
            "shot_count": len(results),
            "total_seconds": total,
            "total_minutes": round(total / 60, 2),
            "target_episode_seconds": target_episode_seconds,
            "recommended_episodes": max(1, math.ceil(total / target_episode_seconds)),
            "chars_per_second": chars_per_second,
            "long_shots": long_shots,
            "warnings": warnings,
        },
    }


def rational_duration(seconds: float) -> str:
    """秒數 → 有理數字串（production-package duration_estimate 慣例，如 3.5 → "7/2"）。"""
    frac = Fraction(seconds).limit_denominator(10)
    return f"{frac.numerator}/{frac.denominator}"
