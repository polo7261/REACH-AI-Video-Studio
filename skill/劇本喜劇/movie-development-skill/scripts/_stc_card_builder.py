#!/usr/bin/env python3
"""Build structural screenplay mechanism cards from the local IMDb cache.

The generated cards are structural summaries only. They intentionally avoid
copying screenplay dialogue or full scene text.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


STC_TYPES = [
    "鬼怪屋",
    "金羊毛",
    "如願以償",
    "麻煩傢伙",
    "變遷儀式",
    "夥伴之情",
    "推理偵探",
    "愚者成功",
    "被制度化",
    "超級英雄",
]

BEATS = [
    ("opening_image", "開場畫面", 1, 0.01, "展示改變前的世界、主角缺陷和影片情緒底色"),
    ("theme_stated", "主題呈現", 2, 0.05, "拋出主角暫時聽不懂的主題問題"),
    ("set_up", "鋪墊", 3, 0.10, "建立舊世界、人物關係、缺失和即將被打破的秩序"),
    ("catalyst", "催化劑", 4, 0.12, "不可忽視的事件打斷舊生活"),
    ("debate", "爭論", 5, 0.20, "主角抗拒、權衡或誤用舊方法"),
    ("break_into_two", "第二幕銜接點", 6, 0.25, "主角進入反題世界，舊生活無法恢復"),
    ("b_story", "B故事", 7, 0.30, "主題關係出現，提供第三幕精神鑰匙"),
    ("fun_and_games", "娛樂遊戲", 8, 0.40, "兌現類型承諾，展示新世界規則"),
    ("midpoint", "中點", 9, 0.50, "僞勝利或僞失敗，賭注提高，故事從探索轉向承擔後果"),
    ("bad_guys_close_in", "壞人逼近", 10, 0.62, "外部壓力和內部缺陷夾擊，舊方法開始反噬"),
    ("all_is_lost", "一無所有", 11, 0.75, "主角失去最關鍵的目標、關係、身份或信念"),
    ("dark_night_of_the_soul", "靈魂黑夜", 12, 0.80, "主角面對錯誤信念，理解主題代價"),
    ("break_into_three", "第三幕銜接點", 13, 0.85, "A/B故事融合，新解決方案出現"),
    ("finale", "終局", 14, 0.92, "主角用新自我完成最終行動"),
    ("final_image", "終場畫面", 15, 0.99, "展示改變後的世界，與開場形成對照"),
]

L3_BEATS = [
    "opening_image",
    "catalyst",
    "break_into_two",
    "b_story",
    "fun_and_games",
    "midpoint",
    "bad_guys_close_in",
    "all_is_lost",
    "break_into_three",
    "final_image",
]

TYPE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("超級英雄", ["Batman", "Dark_Knight", "Avengers", "Spider", "Superman", "Matrix", "Incredibles", "V_for_Vendetta", "Star_Wars"]),
    ("推理偵探", ["Se7en", "Silence", "Prisoners", "Chinatown", "Rear_Window", "Memento", "Usual_Suspects", "Memories_of_Murder", "Gone_Girl", "Shutter_Island", "Sixth_Sense", "Vertigo"]),
    ("鬼怪屋", ["Alien", "Jaws", "Psycho", "Shining", "Exorcist", "Jurassic_Park", "Pan", "Donnie_Darko"]),
    ("金羊毛", ["Lord_of_the_Rings", "Raiders", "Indiana", "Saving_Private_Ryan", "1917", "Martian", "Interstellar", "Finding_Nemo", "Wizard_of_Oz", "Road", "Top_Gun", "Dune"]),
    ("夥伴之情", ["Before_Sunrise", "Green_Book", "Toy_Story", "Casablanca", "Her", "Titanic", "La_La_Land", "Amelie", "Eternal_Sunshine", "How_to_Train"]),
    ("被制度化", ["Shawshank", "Godfather", "Goodfellas", "Casino", "Departed", "Whiplash", "Network", "Spotlight", "Parasite", "Cuckoos_Nest", "Full_Metal_Jacket", "Wall_Street"]),
    ("變遷儀式", ["Father", "Beautiful_Mind", "Inside_Out", "Million_Dollar_Baby", "Raging_Bull", "Dead_Poets", "Pursuit_of_Happyness", "Forrest_Gump", "Klaus"]),
    ("愚者成功", ["Forrest_Gump", "Amelie", "Truman_Show", "Catch_Me_If_You_Can", "Grand_Budapest", "Singin", "Deadpool"]),
    ("如願以償", ["Groundhog_Day", "Back_to_the_Future", "Your_Name", "Eternal_Sunshine", "Big", "Being_John"]),
    ("麻煩傢伙", ["Die_Hard", "Terminator", "Bourne", "Mad_Max", "Fury_Road", "Blood_Diamond", "Revenant", "Rush", "Ford_v_Ferrari", "Hacksaw"]),
]

TAG_TO_TYPE = {
    "懸疑/驚悚": "推理偵探",
    "犯罪/黑幫": "被制度化",
    "動作/冒險": "金羊毛",
    "科幻/設定": "超級英雄",
    "愛情/親密關係": "夥伴之情",
    "親情/治癒/成長": "變遷儀式",
    "職場/制度/黑色幽默": "被制度化",
}

SCENE_HEADING_RE = re.compile(
    r"^\s*(?:\d+\s+)?(?:INT\.|EXT\.|INT/EXT\.|I/E\.|INT\s*--|EXT\s*--)\s+.+",
    re.IGNORECASE,
)

ACTION_PATTERNS: list[tuple[str, list[str]]] = [
    ("進入/離開", [" enter", " enters", " arrive", " arrives", " leave", " leaves", " walk", " walks", " step", " steps"]),
    ("逼問/談判", [" ask", " asks", " question", " interrogat", " demand", " argue", " insists", " negotiate", " confront"]),
    ("暴力/危險", [" shoot", " fires", " gun", " blood", " dead", " kill", " attack", " scream", " explosion", " punch", " knife"]),
    ("隱藏/發現", [" discover", " find", " finds", " reveal", " opens", " watches", " sees", " secret", " hidden", " clue"]),
    ("追逐/移動", [" run", " runs", " chase", " drives", " car", " escape", " follows", " hurry", " train"]),
    ("選擇/承諾", [" decide", " refuses", " agrees", " promise", " signs", " chooses", " choice", " accepts"]),
    ("關係/親密", [" kisses", " family", " father", " mother", " son", " daughter", " wife", " husband", " friend"]),
    ("制度/規則", [" court", " police", " prison", " office", " bank", " hospital", " meeting", " trial", " board"]),
]


@dataclass(frozen=True)
class SourceRow:
    film_no: str
    title: str
    source_file: str
    cache_file: str
    tags: list[str]
    dimensions: list[str]
    chars: int
    lines: int
    text_path: Path
    sha256_16: str


def clean_title(raw: str) -> tuple[str, str]:
    match = re.match(r"^(\d{3})[_：: -]*(.+)$", raw)
    if not match:
        return "000", raw
    return match.group(1), match.group(2)


def split_semicolon(value: str) -> list[str]:
    return [item.strip() for item in re.split(r"[;；]", value or "") if item.strip()]


def load_sources(manifest: Path, cache_root: Path, min_chars: int) -> tuple[list[SourceRow], list[dict[str, Any]]]:
    usable: list[SourceRow] = []
    excluded: list[dict[str, Any]] = []
    with manifest.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            title = row["title"]
            film_no, _ = clean_title(title)
            chars = int(row.get("chars") or 0)
            reason = ""
            if row.get("source_type") != "pdf_script":
                reason = "source_type_not_pdf_script"
            elif chars < min_chars:
                reason = "low_text_chars"
            text_path = cache_root / row["cache_file"]
            if not reason and not text_path.exists():
                reason = "missing_text_cache"
            if reason:
                excluded.append({
                    "title": title,
                    "source_file": row.get("source_file", ""),
                    "cache_file": row.get("cache_file", ""),
                    "source_type": row.get("source_type", ""),
                    "chars": chars,
                    "reason": reason,
                })
                continue
            usable.append(SourceRow(
                film_no=film_no,
                title=title,
                source_file=row["source_file"],
                cache_file=row["cache_file"],
                tags=split_semicolon(row.get("tags", "")),
                dimensions=split_semicolon(row.get("learning_dimensions", "")),
                chars=chars,
                lines=int(row.get("lines") or 0),
                text_path=text_path,
                sha256_16=row.get("sha256_16", ""),
            ))
    return usable, excluded


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="ignore").splitlines()


def classify_stc_type(source: SourceRow) -> tuple[str, list[str]]:
    hay = " ".join([source.title, source.source_file, *source.tags, *source.dimensions])
    scores = {name: 0 for name in STC_TYPES}
    for tag in source.tags:
        mapped = TAG_TO_TYPE.get(tag)
        if mapped:
            scores[mapped] += 4
    for stc_type, keywords in TYPE_KEYWORDS:
        for keyword in keywords:
            if keyword.lower() in hay.lower():
                scores[stc_type] += 6
    if "信息差" in hay or "真相揭示" in hay:
        scores["推理偵探"] += 2
    if "制度" in hay or "羣戲權力" in hay:
        scores["被制度化"] += 2
    if "人物弧光" in hay or "結尾情感兌現" in hay:
        scores["變遷儀式"] += 2
    if "類型爽點" in hay or "動作" in hay:
        scores["金羊毛"] += 1
    ordered = sorted(scores.items(), key=lambda item: (-item[1], STC_TYPES.index(item[0])))
    primary = ordered[0][0] if ordered and ordered[0][1] > 0 else "麻煩傢伙"
    candidates = [name for name, score in ordered if score > 0][:3]
    if primary not in candidates:
        candidates.insert(0, primary)
    return primary, candidates


def slug(value: str) -> str:
    value = value.lower().replace("故事", "story")
    value = re.sub(r"[^a-z0-9_\u4e00-\u9fff]+", "_", value)
    return value.strip("_") or "item"


def line_window(lines: list[str], pct: float, radius: int = 18) -> tuple[int, int, list[str]]:
    if not lines:
        return 1, 1, []
    center = max(0, min(len(lines) - 1, int(len(lines) * pct)))
    start = max(0, center - radius)
    end = min(len(lines), center + radius + 1)
    return start + 1, end, lines[start:end]


def scene_heading_from_window(window: list[str], fallback: str) -> str:
    for line in window:
        cleaned = " ".join(line.strip().split())
        if not cleaned:
            continue
        if SCENE_HEADING_RE.match(cleaned):
            return truncate(cleaned, 90)
    for line in window:
        cleaned = " ".join(line.strip().split())
        if cleaned and not looks_like_dialogue_name(cleaned):
            return truncate(cleaned, 90)
    return fallback


def scene_block(lines: list[str], scene: dict[str, Any], max_lines: int = 80) -> list[str]:
    start = max(1, int(scene.get("line_start", 1))) - 1
    end = max(start + 1, min(len(lines), int(scene.get("line_end", start + 1))))
    return lines[start : min(end, start + max_lines)]


def action_profile(lines: list[str], heading: str) -> dict[str, Any]:
    text_lines = []
    names: dict[str, int] = {}
    for raw in lines:
        cleaned = " ".join(raw.strip().split())
        if not cleaned or SCENE_HEADING_RE.match(cleaned):
            continue
        if looks_like_dialogue_name(cleaned):
            if 2 <= len(cleaned) <= 24:
                names[cleaned.title()] = names.get(cleaned.title(), 0) + 1
            continue
        text_lines.append(cleaned.lower())
    hay = " " + " ".join(text_lines[:60]) + " "
    actions = []
    for label, patterns in ACTION_PATTERNS:
        if any(pattern in hay for pattern in patterns):
            actions.append(label)
    if not actions:
        actions = ["目標受阻", "關係變化"]
    top_names = [name for name, _count in sorted(names.items(), key=lambda item: (-item[1], item[0]))[:4]]
    if not top_names:
        top_names = infer_names_from_heading(heading)
    return {
        "actions": actions[:4],
        "characters": top_names[:4],
        "location": infer_location(heading),
    }


def infer_names_from_heading(heading: str) -> list[str]:
    words = re.findall(r"[A-Z][A-Z'_-]{2,}", heading)
    ignored = {"INT", "EXT", "DAY", "NIGHT", "CONTINUOUS", "MORNING", "EVENING", "LATER", "ROOM", "HOUSE", "OFFICE"}
    names = [word.replace("_", " ").title() for word in words if word not in ignored]
    return names[:3]


def infer_location(heading: str) -> str:
    cleaned = re.sub(r"^\s*(?:\d+\s+)?(?:INT\.|EXT\.|INT/EXT\.|I/E\.|INT\s*--|EXT\s*--)\s*", "", heading, flags=re.I)
    cleaned = re.split(r"\s+--\s+|\s+-\s+", cleaned)[0]
    return truncate(cleaned or heading, 42)


def profile_phrase(profile: dict[str, Any]) -> str:
    actions = "、".join(profile.get("actions") or ["目標受阻"])
    chars = "、".join(profile.get("characters") or ["主要人物"])
    location = profile.get("location") or "該場景空間"
    return f"地點/空間：{location}；參與者提示：{chars}；可見動作類型：{actions}"


def looks_like_dialogue_name(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and stripped.isupper() and len(stripped.split()) <= 4


def truncate(value: str, limit: int) -> str:
    value = " ".join(value.strip().split())
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def parse_scenes(lines: list[str]) -> list[dict[str, Any]]:
    headings: list[tuple[int, str]] = []
    for idx, line in enumerate(lines, start=1):
        cleaned = " ".join(line.strip().split())
        if SCENE_HEADING_RE.match(cleaned):
            headings.append((idx, truncate(cleaned, 120)))
    if len(headings) < 10:
        headings.extend(fallback_headings(lines, existing={idx for idx, _ in headings}))
    headings = sorted({idx: heading for idx, heading in headings}.items())
    scenes: list[dict[str, Any]] = []
    for pos, (line_no, heading) in enumerate(headings):
        next_line = headings[pos + 1][0] - 1 if pos + 1 < len(headings) else len(lines)
        if next_line < line_no:
            next_line = line_no
        scenes.append({
            "line_start": line_no,
            "line_end": next_line,
            "heading": heading,
            "pct": line_no / max(len(lines), 1),
        })
    return scenes


def fallback_headings(lines: list[str], existing: set[int]) -> list[tuple[int, str]]:
    results: list[tuple[int, str]] = []
    numbered_re = re.compile(r"^\s*\d{1,4}\s+.+\s+\d{1,4}\s*$")
    uppercase_re = re.compile(r"^[A-Z0-9][A-Z0-9 '\-:/.]{8,}$")
    for idx, line in enumerate(lines, start=1):
        if idx in existing:
            continue
        cleaned = " ".join(line.strip().split())
        if numbered_re.match(cleaned) or (uppercase_re.match(cleaned) and len(cleaned.split()) >= 3):
            results.append((idx, truncate(cleaned, 120)))
        if len(results) >= 160:
            break
    return results


def choose_scene_for_pct(scenes: list[dict[str, Any]], pct: float, used: set[int]) -> dict[str, Any]:
    if not scenes:
        line = max(1, int(pct * 100))
        return {"line_start": line, "line_end": line, "heading": f"Approximate structural position {pct:.0%}", "pct": pct}
    ordered = sorted(enumerate(scenes), key=lambda item: (abs(item[1]["pct"] - pct), item[0] in used))
    for idx, scene in ordered:
        if idx not in used:
            used.add(idx)
            return scene
    idx, scene = ordered[0]
    used.add(idx)
    return scene


def beat_summary_for(source: SourceRow, primary_type: str) -> dict[str, str]:
    summary: dict[str, str] = {}
    for key, name, _order, _pct, function in BEATS:
        summary[key] = f"{name}承擔《{source.title}》的{function}，主類型按“{primary_type}”判斷。"
    return summary


def make_l1(source: SourceRow, lines: list[str], primary: str, candidates: list[str]) -> dict[str, Any]:
    source_quality = {
        "chars": source.chars,
        "lines": len(lines),
        "sha256_16": source.sha256_16,
        "usable_for_l2_l3": True,
    }
    return {
        "id": f"film_{source.film_no}",
        "detail": "l1",
        "source_title": source.title,
        "source_file": source.source_file,
        "cache_file": source.cache_file,
        "stc_type_primary": primary,
        "stc_type_candidates": candidates,
        "genre_tags": source.tags,
        "logline_pattern": f"當舊世界被催化事件打破，主角被迫進入“{primary}”結構的反題世界，並在外部目標中完成主題變化。",
        "protagonist_arc": "從開場的錯誤信念、停滯或缺失，走向終局中能夠承擔代價的新自我。",
        "theme_question": "主角必須學會什麼，才配完成最後行動？",
        "a_story": "外部目標線：由催化劑推動，經過中點加重，在終局完成類型承諾。",
        "b_story": "主題關係線：提供主角理解主題、改變方法和進入第三幕的精神鑰匙。",
        "opening_final_image_pair": "開場畫面呈現舊我和舊世界；終場畫面呈現新我和改變後的世界。",
        "beat_summary": beat_summary_for(source, primary),
        "source_quality": source_quality,
    }


def make_l2(source: SourceRow, lines: list[str], primary: str) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for key, name, order, pct, function in BEATS:
        start, end, window = line_window(lines, pct)
        heading = scene_heading_from_window(window, f"{name}附近的結構位置")
        profile = action_profile(window, heading)
        cards.append({
            "id": f"beat_{source.film_no}_{key}",
            "detail": "l2",
            "film_id": f"film_{source.film_no}",
            "source_title": source.title,
            "beat_name": name,
            "beat_order": order,
            "approximate_position": f"{round(pct * 100)}%",
            "story_function": function,
            "visible_event": f"在“{heading}”附近，以{profile_phrase(profile)}來完成{function}。",
            "character_change": f"該節拍應讓參與者圍繞{('、'.join(profile['actions']))}改變目標、壓力、關係或自我認知。",
            "theme_pressure": f"按“{primary}”類型檢查：這些動作是否把主題問題壓到可見行動上，而不是隻停留在說明。",
            "transferable_pattern": f"把{function}遷移到新故事時，保留節拍功能，替換人物、行業、衝突物件和場景空間。",
            "use_for": f"{name}設計、結構診斷、同類電影參考、救貓咪節拍改寫",
            "source_ref": {
                "cache_file": source.cache_file,
                "line_start": start,
                "line_end": end,
                "scene_hint": heading,
            },
        })
    return cards


def make_l3(source: SourceRow, lines: list[str], scenes: list[dict[str, Any]], primary: str) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    beat_by_key = {key: (name, pct, function) for key, name, _order, pct, function in BEATS}
    used: set[int] = set()
    for scene_order, beat_key in enumerate(L3_BEATS, start=1):
        beat_name, pct, function = beat_by_key[beat_key]
        scene = choose_scene_for_pct(scenes, pct, used)
        heading = scene["heading"]
        profile = action_profile(scene_block(lines, scene), heading)
        actions = "、".join(profile["actions"])
        characters = "、".join(profile["characters"] or ["主要人物"])
        location = profile["location"]
        cards.append({
            "id": f"scene_{source.film_no}_{scene_order:02d}",
            "detail": "l3",
            "film_id": f"film_{source.film_no}",
            "source_title": source.title,
            "scene_order": scene_order,
            "scene_heading": heading,
            "linked_beat": beat_name,
            "scene_function": function,
            "scene_goal": f"在{location}中用{actions}推動“{beat_name}”功能，讓{primary}類型的外部目標或主題壓力變成可拍行動。",
            "pressure_source": f"{infer_pressure(primary, heading)} 本場可見壓力信號：{actions}。",
            "power_relation": f"{characters}之間至少有一方掌握資源、規則、信息、暴力或情感債；另一方必須通過{actions}應對。",
            "information_gap": infer_information_gap(profile),
            "escalation_pattern": f"從{profile['actions'][0]}開始，逐步升級到身份、關係、代價或世界規則變化。",
            "reversal": f"場景結束時，{characters}對目標、關係或規則的理解必須因{actions}而改變。",
            "character_state_change": f"記錄人物進入場景時想維持什麼，離開場景時又因{actions}失去或獲得什麼。",
            "transferable_mechanism": f"保留{beat_name}的結構功能、{actions}的壓力鏈和{location}的空間約束，替換具體劇情、人物姓名、行業和對白。",
            "originality_guardrail": "不要複製原片劇情、臺詞或場面調度；只遷移結構位置、壓力源和反轉功能。",
            "source_ref": {
                "cache_file": source.cache_file,
                "line_start": scene["line_start"],
                "line_end": scene["line_end"],
            },
        })
    return cards


def infer_pressure(primary: str, heading: str) -> str:
    low = heading.lower()
    if any(word in low for word in ["court", "police", "prison", "office", "bank", "hospital"]):
        return "制度規則、職業權力或公共空間壓力。"
    if any(word in low for word in ["house", "home", "room", "apartment", "kitchen"]):
        return "親密關係、家庭空間或私人祕密壓力。"
    if any(word in low for word in ["car", "street", "road", "train", "ship", "space"]):
        return "移動空間、時間限制或逃離/追逐壓力。"
    return {
        "推理偵探": "線索缺失、誤導、嫌疑變化和真相代價。",
        "被制度化": "組織規則、身份綁定、獎懲系統和自由代價。",
        "金羊毛": "任務目標、路途阻礙、團隊裂縫和獎品失真。",
        "夥伴之情": "互補缺失、關係舊賬、信任測試和分離代價。",
        "鬼怪屋": "封閉空間、越界原罪、怪物規則和逃離代價。",
        "超級英雄": "能力代價、公衆誤解、責任選擇和鏡像反派。",
        "變遷儀式": "不可逆失去、錯誤抵抗、接受真相和新生活方式。",
        "愚者成功": "低估、精英規則、荒唐制度和弱點反轉。",
        "如願以償": "願望規則、錯誤慾望、短暫滿足和關係反噬。",
        "麻煩傢伙": "突發危機、資源壓縮、舊方法失效和主動反擊。",
    }.get(primary, "外部目標、人物關係和主題壓力。")


def infer_information_gap(profile: dict[str, Any]) -> str:
    actions = set(profile.get("actions") or [])
    if "隱藏/發現" in actions:
        return "信息差來自線索、祕密或誤判的揭開；遷移時要明確觀衆、主角、對手分別知道什麼。"
    if "逼問/談判" in actions:
        return "信息差來自問答雙方掌握的籌碼不同；遷移時讓每輪對話改變對方策略。"
    if "制度/規則" in actions:
        return "信息差來自制度規則和個人處境的不對稱；遷移時讓規則本身製造壓力。"
    if "關係/親密" in actions:
        return "信息差來自關係舊賬、未說出口的慾望或誤解；遷移時讓親密關係改變行動選擇。"
    return "檢查觀衆、主角、對手三方是否知道不同事實；若信息相同，應改成選擇壓力或價值觀衝突。"


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-root", default=os.environ.get("MOVIE_SKILL_CACHE_ROOT"), required=os.environ.get("MOVIE_SKILL_CACHE_ROOT") is None, help="Path to the local screenplay cache root (or set MOVIE_SKILL_CACHE_ROOT).")
    parser.add_argument("--output-dir", default=str(Path(__file__).resolve().parents[1] / "assets" / "library" / "_generated-cards"))
    parser.add_argument("--min-chars", type=int, default=1000)
    args = parser.parse_args()

    cache_root = Path(args.cache_root).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    manifest = cache_root / "_gpts_material_cache" / "source_manifest.csv"
    sources, excluded = load_sources(manifest, cache_root, args.min_chars)

    l1: list[dict[str, Any]] = []
    l2: list[dict[str, Any]] = []
    l3: list[dict[str, Any]] = []
    scene_counts: dict[str, int] = {}
    type_counts: dict[str, int] = {name: 0 for name in STC_TYPES}

    for source in sources:
        lines = read_lines(source.text_path)
        primary, candidates = classify_stc_type(source)
        type_counts[primary] += 1
        scenes = parse_scenes(lines)
        scene_counts[source.title] = len(scenes)
        l1.append(make_l1(source, lines, primary, candidates))
        l2.extend(make_l2(source, lines, primary))
        l3.extend(make_l3(source, lines, scenes, primary))

    files = {
        "film_structure_cards": output_dir / "film-structure-cards.jsonl",
        "beat_case_cards": output_dir / "beat-case-cards.jsonl",
        "scene_mechanism_cards": output_dir / "scene-mechanism-cards.jsonl",
    }
    write_jsonl(files["film_structure_cards"], l1)
    write_jsonl(files["beat_case_cards"], l2)
    write_jsonl(files["scene_mechanism_cards"], l3)

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_manifest": str(manifest),
        "cache_root": str(cache_root),
        "min_chars": args.min_chars,
        "source_counts": {
            "usable_pdf_scripts": len(sources),
            "excluded": len(excluded),
            "excluded_episode_transcripts": sum(1 for item in excluded if item["reason"] == "source_type_not_pdf_script"),
            "excluded_low_text_chars": sum(1 for item in excluded if item["reason"] == "low_text_chars"),
        },
        "card_counts": {
            "l1_films": len(l1),
            "l2_beats": len(l2),
            "l3_scenes": len(l3),
        },
        "target_counts": {
            "l1_films": 160,
            "l2_beats": 2400,
            "l3_scenes": 1600,
        },
        "stc_type_counts": {key: value for key, value in type_counts.items() if value},
        "excluded_sources": excluded,
        "scene_detection": {
            "min_detected_scenes": min(scene_counts.values()) if scene_counts else 0,
            "max_detected_scenes": max(scene_counts.values()) if scene_counts else 0,
            "films_with_under_10_detected_scenes": [
                {"title": title, "scene_count": count}
                for title, count in sorted(scene_counts.items())
                if count < 10
            ],
        },
        "files": {
            name: {
                "path": str(path),
                "sha256": sha256_file(path),
            }
            for name, path in files.items()
        },
        "notes": [
            "Cards are structural summaries only; full screenplay text is not bundled.",
            "The index uses Save the Cat ten story types and fifteen beats as the primary framework.",
            "Episode transcripts and low-text film caches are excluded by rule.",
        ],
    }
    write_json(output_dir / "index-summary.json", summary)
    print(json.dumps(summary["card_counts"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
