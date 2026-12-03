"""SKL-01：chaoge-storyboard S3 分鏡 → M3 directorv3 proposal 轉換器（純函式、無 I/O）。

輸入兩種格式（可混用，逐鏡塊優先）：
- 逐鏡塊：【鏡頭 1-01｜3.5s｜近景｜平視·緩慢推進】＋【場景】【畫面】【表演】【台詞/VO】
  【聲音】【銜接】【資產】欄位行；簡體欄位名（镜头/场景/…）同樣接受。行尾或獨立
  ``LOCK`` 標記 → camera.locked=True＋描述前綴【LOCK】。
- 分鏡表：markdown 表（表頭含 镜号/鏡號＋时长/時長 等欄）。

輸出 proposal：{"shots":[...], "characters":[...], "scenes":[...]}
- id 預簽（sh_/chr_/scn_ + 12hex，符合 production-package pattern）；跨鏡同名資產共用同 id
- @資產標記只解析已登記實體：@場景 來自【場景】欄；@人物 來自人物清單（【人物：…】）
  或臺詞說話人；不在登記中的標記（道具殘骸等）記入回傳 ``warnings``、不建實體（r1 P1）
- duration_estimate → 有理數字串（"7/2"）
- 內容簡→繁（OpenCC s2twp；未安裝時原樣保留，不視為錯誤）
- provenance.origin="chaoge_storyboard"、kind="derived"
- 場景「地點 - 時段」拆 location/time_of_day；無結構可解析 → StoryboardParseError
"""
from __future__ import annotations

import re
import uuid
from fractions import Fraction

_PROVENANCE = {"kind": "derived", "origin": "chaoge_storyboard"}

# 欄位名 → 標準鍵（簡繁同收）
_FIELD_ALIASES = {
    "場景": "scene", "场景": "scene",
    "畫面": "visual", "画面": "visual",
    "表演": "acting",
    "台詞/VO": "dialogue", "台词/VO": "dialogue", "台詞": "dialogue", "台词": "dialogue",
    "聲音": "sound", "声音": "sound",
    "銜接": "transition", "衔接": "transition",
    "資產": "assets", "资产": "assets",
}


class StoryboardParseError(ValueError):
    """輸入不含任何可解析的分鏡結構。"""


_CC = None
_CC_TRIED = False


def _tc(s: str) -> str:
    """簡→繁（台灣用語）；OpenCC 不可用時原樣返回。"""
    global _CC, _CC_TRIED
    if not _CC_TRIED:
        _CC_TRIED = True
        try:
            from opencc import OpenCC
            _CC = OpenCC("s2twp")
        except Exception:  # noqa: BLE001——無 opencc 時降級為原樣
            _CC = None
    return _CC.convert(s) if _CC is not None else s


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def _duration_estimate(raw: str) -> str | None:
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", _norm(raw))
    if not m:
        return None
    frac = Fraction(float(m.group(1))).limit_denominator(10)
    return f"{frac.numerator}/{frac.denominator}"


def _split_asset_tags(raw: str) -> list[str]:
    return [t for t in re.findall(r"@([^@\s，,。；;、【】]+)", raw or "") if t]


def _split_scene(raw: str) -> tuple[str, str | None]:
    """「地點 - 時段」→ (name=地點, time_of_day=時段)；無分隔 → (整串, None)。"""
    parts = re.split(r"\s+[-－–—]\s*", (raw or "").strip())
    if len(parts) >= 2 and parts[0]:
        return parts[0].strip(), " - ".join(p.strip() for p in parts[1:])
    return (raw or "").strip(), None


def _camera_parts(raw: str) -> tuple[str | None, str | None]:
    """「平視·緩慢推進」→ (angle, movement)；「固定」→ (None, "固定")。"""
    bits = [b for b in re.split(r"[·・/]", raw or "") if b.strip()]
    if len(bits) >= 2:
        return bits[0].strip(), "·".join(b.strip() for b in bits[1:])
    if bits and bits[0].strip() in ("固定", "static", "Static"):
        return None, "固定"
    return (None, bits[0].strip()) if bits else (None, None)


def _register_scene(scenes: dict, name: str, tod: str | None) -> str:
    ent = scenes.get(name)
    if ent is None:
        ent = scenes[name] = {"scene_id": _new_id("scn"), "name": name,
                              "provenance": dict(_PROVENANCE)}
        if tod:
            ent["location"] = name
            ent["time_of_day"] = tod
    return ent["scene_id"]


def _register_char(characters: dict, name: str) -> str:
    ent = characters.get(name)
    if ent is None:
        ent = characters[name] = {"character_id": _new_id("chr"), "name": name,
                                  "provenance": dict(_PROVENANCE)}
    return ent["character_id"]


def _finish_shot(num: str, dur: str | None, size: str | None, cam: str | None,
                 fields: dict, locked: bool, scenes: dict, characters: dict,
                 roster: set[str], warnings: list[str]) -> dict:
    scene_id = None
    if fields.get("scene"):
        scene_name, tod = _split_scene(fields["scene"])
        if scene_name:
            scene_id = _register_scene(scenes, scene_name, tod)

    char_ids: list[str] = []
    scene_ids: list[str] = []
    scene_names = set(scenes)
    for tag in _split_asset_tags(fields.get("assets") or ""):
        if tag in scene_names:
            scene_ids.append(scenes[tag]["scene_id"])
        elif tag in roster or tag in characters:
            char_ids.append(_register_char(characters, tag))
        else:  # r1 P1：不在人物／場景登記中（如道具殘骸）→ 告警，不建立實體
            warnings.append(f"鏡頭 {num}：資產標記 @{tag} 不在人物／場景登記中，未建立實體")

    angle, movement = _camera_parts(cam)
    camera: dict = {}
    if size:
        camera["shot_size"] = size
    if angle:
        camera["angle"] = angle
    if movement:
        camera["movement"] = movement
    if locked:
        camera["locked"] = True

    desc_lines: list[str] = []
    if locked:
        desc_lines.append("【LOCK】")
    for label, key in (("場景", "scene"), ("畫面", "visual"), ("表演", "acting"),
                       ("台詞/VO", "dialogue"), ("聲音", "sound"), ("銜接", "transition")):
        if fields.get(key):
            desc_lines.append(f"【{label}】{fields[key]}")
    description = "\n".join(desc_lines)

    prompt = "；".join(x for x in (fields.get("visual"), fields.get("acting")) if x)

    shot: dict = {
        "shot_id": _new_id("sh"),
        "title": f"鏡頭 {num}",
        "provenance": dict(_PROVENANCE),
    }
    if dur:
        shot["duration_estimate"] = dur
    if description:
        shot["description"] = description
    if prompt:
        shot["prompt"] = prompt
    if camera:
        shot["camera"] = camera
    if movement:
        shot["motion"] = movement
    if char_ids:
        shot["character_ids"] = char_ids
    if scene_id:
        shot["scene_id"] = scene_id
    return shot


# ---------------------------------------------------------------- 人物登記
_ROSTER_RE = re.compile(r"【\s*人物\s*[:：]\s*([^】]+)】")          # workflow 逐鏡塊的人物清單行
_SPEAKER_RE = re.compile(r"([^（(：:，,。；@\s]{1,24})[（(][^）)]*[）)]\s*[:：]")  # 臺詞說話人


def _collect_roster(text: str, dialogue_values) -> set[str]:
    """人物登記（r1 P1）：S3 人物清單（【人物：…】行，簡繁同收）＋臺詞說話人
    （「名字（情緒/VO）：」模式）。全文先掃、後解析資產，鏡序無關。"""
    roster: set[str] = set()
    for m in _ROSTER_RE.finditer(text or ""):
        roster.update(p.strip() for p in re.split(r"[，,、;；]", m.group(1)) if p.strip())
    for d in dialogue_values:
        for m in _SPEAKER_RE.finditer(d or ""):
            roster.add(m.group(1))
    return roster


# ---------------------------------------------------------------- 逐鏡塊
def _parse_blocks(text: str, warnings: list[str]) -> tuple[list[dict], dict, dict] | None:
    pending: list[dict] = []
    scenes: dict[str, dict] = {}
    characters: dict[str, dict] = {}
    meta: dict | None = None
    cur_fields: dict = {}
    cur_locked = False

    def flush():
        if meta is not None:
            pending.append({"meta": meta, "fields": cur_fields, "locked": cur_locked})

    for line in (text or "").splitlines():
        m = _HEADER_RE.match(line)
        if m:
            flush()
            meta = {"num": m.group(1), "dur": _duration_estimate(m.group(2)),
                    "size": (m.group(3) or "").strip() or None,
                    "cam": (m.group(4) or "").strip() or None}
            cur_locked = bool(re.search(r"LOCK|🔒", m.group(5) or "", re.I))
            cur_fields = {}
            continue
        fm = re.match(r"^\s*【\s*([^】]+?)\s*】\s*(.*)$", line or "")
        if fm and meta is not None:
            key_raw, val = fm.group(1).strip(), fm.group(2).strip()
            if key_raw.upper() == "LOCK":
                cur_locked = True
                continue
            key = _FIELD_ALIASES.get(key_raw) or _FIELD_ALIASES.get(_norm(key_raw))
            if key:
                cur_fields[key] = val
    flush()
    if not pending:
        return None
    roster = _collect_roster(text, (p["fields"].get("dialogue") for p in pending))
    shots = [
        _finish_shot(p["meta"]["num"], p["meta"]["dur"], p["meta"]["size"],
                     p["meta"]["cam"], p["fields"], p["locked"],
                     scenes, characters, roster, warnings)
        for p in pending
    ]
    return shots, scenes, characters


_HEADER_RE = re.compile(
    r"^\s*【\s*(?:鏡頭|镜头)\s*([0-9]+(?:-[0-9]+)?)\s*｜([^｜】]*)｜([^｜】]*)"
    r"(?:｜([^｜】]*))?\s*】\s*(.*)$")


# ---------------------------------------------------------------- 分鏡表
_TABLE_FRAGS = ("资产", "資產",  # 先於「场景」判定（「人物/场景资产」欄含「场景」字樣）
                "镜号", "镜號", "鏡號", "时长", "時長", "场景", "場景", "景别", "景別",
                "机位", "機位", "运镜", "運鏡", "画面", "畫面", "表演", "台词", "台詞",
                "声音", "聲音", "衔接", "銜接")
_TABLE_KEYS = {
    "镜号": "num", "镜號": "num", "鏡號": "num",
    "时长": "dur", "時長": "dur",
    "场景": "scene", "場景": "scene",
    "景别": "size", "景別": "size",
    "机位": "cam", "機位": "cam", "运镜": "cam", "運鏡": "cam",
    "画面": "visual", "畫面": "visual",
    "表演": "acting",
    "台词": "dialogue", "台詞": "dialogue",
    "声音": "sound", "聲音": "sound",
    "衔接": "transition", "銜接": "transition",
    "资产": "assets", "資產": "assets",
}
_SEP_CELL_RE = re.compile(r":?-{3,}:?")


def _parse_table(text: str, warnings: list[str]) -> tuple[list[dict], dict, dict] | None:
    lines = [ln for ln in (text or "").splitlines() if ln.strip().startswith("|")]
    if len(lines) < 2:
        return None
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines]
    header = rows[0]
    colmap: dict[int, str] = {}
    for i, cell in enumerate(header):
        n = _norm(cell)
        for frag in _TABLE_FRAGS:
            if frag in n:
                colmap[i] = _TABLE_KEYS[frag]
                break
    if "num" not in colmap.values() or "dur" not in colmap.values():
        return None
    if len(rows) > 1 and all(not _norm(c) or _SEP_CELL_RE.fullmatch(_norm(c))
                             for c in rows[1]):
        rows.pop(1)  # 分隔列 |---|---:|
    pending: list[dict] = []
    scenes: dict[str, dict] = {}
    characters: dict[str, dict] = {}
    for row in rows[1:]:
        def get(key, _row=row):
            return next((_row[i] for i, k in colmap.items() if k == key
                         and i < len(_row)), "")
        num_cell = get("num")
        num = re.sub(r"LOCK|🔒", "", num_cell, flags=re.I).strip()
        if not num:
            continue
        locked = bool(re.search(r"LOCK|🔒", num_cell, re.I))
        fields = {k: get(k) for k in ("scene", "visual", "acting", "dialogue",
                                      "sound", "transition", "assets")}
        pending.append({"num": num, "dur": _duration_estimate(get("dur")),
                        "size": get("size") or None, "cam": get("cam") or None,
                        "fields": fields, "locked": locked})
    if not pending:
        return None
    roster = _collect_roster(text, (p["fields"].get("dialogue") for p in pending))
    shots = [
        _finish_shot(p["num"], p["dur"], p["size"], p["cam"], p["fields"],
                     p["locked"], scenes, characters, roster, warnings)
        for p in pending
    ]
    return shots, scenes, characters


def parse_storyboard(text: str) -> dict:
    """S3 分鏡文字 → M3 proposal；無可解析結構 → StoryboardParseError。

    回傳多了 ``warnings``：不在人物／場景登記中的 @ 標記（道具殘骸等）記告警、
    不建立實體（r1 P1）。"""
    if not text or not text.strip():
        raise StoryboardParseError("輸入為空")
    warnings: list[str] = []
    parsed = _parse_blocks(text, warnings) or _parse_table(text, warnings)
    if not parsed:
        raise StoryboardParseError("找不到逐鏡塊（【鏡頭 …】）或分鏡表（markdown 表）結構")
    shots, scenes, characters = parsed
    for s in shots:  # 內容簡→繁（欄位名/正文/資產名）
        for key in ("title", "description", "prompt", "motion"):
            if s.get(key):
                s[key] = _tc(s[key])
        cam = s.get("camera")
        if cam:
            for key in ("shot_size", "angle", "movement"):
                if cam.get(key):
                    cam[key] = _tc(cam[key])
    for ent in (*scenes.values(), *characters.values()):
        for key in ("name", "location", "time_of_day"):
            if ent.get(key):
                ent[key] = _tc(ent[key])
    return {
        "shots": shots,
        "characters": list(characters.values()),
        "scenes": list(scenes.values()),
        "warnings": warnings,
    }
