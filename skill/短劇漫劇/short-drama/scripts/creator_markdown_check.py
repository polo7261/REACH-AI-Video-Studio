#!/usr/bin/env python3
"""Validate the executable cross-document contract of one creator-first episode."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path, PurePosixPath
from collections.abc import Iterable
from typing import NamedTuple, Optional


MINIMUM_PYTHON = (3, 9)
if sys.version_info < MINIMUM_PYTHON:
    raise SystemExit(
        "creator_markdown_check.py requires Python {}.{}, running {}.{}".format(
            *MINIMUM_PYTHON, sys.version_info.major, sys.version_info.minor
        )
    )


REQUIRED_DOCUMENTS = (
    "劇本.md",
    "視覺設定.md",
    "圖片提示詞.md",
    "分鏡.md",
    "視頻提示詞.md",
)
SECTION_RE = re.compile(r"^## ((?:SHOT|MOTION)-[A-Z0-9-]+)\b", re.MULTILINE)
IMG_RE = re.compile(r"\b(IMG-[A-Z0-9-]+)《([^》]+)》（控制：([^）]+)）")
# 用途 is optional in the pattern on purpose: a declaration written before this
# field existed still parses, so the creator gets "REF 缺少用途" instead of the
# generic syntax error that gives no hint about what to add.
REF_RE = re.compile(
    r"(REF-[A-Z0-9-]+)（順序：([1-9]\d*)）· "
    r"([^；\n]+?\.(?:png|jpe?g|webp))《([^》\n]+)》"
    r"（(?:用途：([^；）\n]+)；)?控制：([^；）]+)；不得控制：([^）]+)）",
    re.IGNORECASE,
)
# The same slot grammar, but the locator is a document entry instead of a file.
# A creator who generates in an external tool never has the file inside the
# project, and the copyable body only ever needed 順序 and 用途 -- the path is a
# production input, not a prompt input. PLAN says "this picture does not exist
# here; attach it yourself in this order", which is a different claim from
# 「已有圖片」 and from 「待補」.
PLAN_RE = re.compile(
    r"(PLAN-[A-Z0-9-]+)（順序：([1-9]\d*)）· "
    r"((?:IMG|SHOT)-[A-Z0-9-]+)《([^》\n]+)》"
    r"（(?:用途：([^；）\n]+)；)?控制：([^；）]+)；不得控制：([^）]+)）",
    re.IGNORECASE,
)
# One picture answers one question. 「同一張圖承擔兩個作用時分開說明」 in
# references/reference-roles.md is what makes a slot translatable into a
# provider role, so the vocabulary is closed rather than free prose.
REF_PURPOSES = (
    "身份",
    "造型狀態",
    "地理",
    "構圖",
    "尺度",
    "效果",
    "起始幀",
    "結束幀",
    "風格",
)
# `EP001-SC001` is the documented shape, but a project that scopes ids by season
# writes `S01-EP001-SC001`. Both are one stable scene id, so the pattern takes
# any hyphenated prefix rather than exactly one segment.
SLOT_HEAD_RE = re.compile(
    r"(?:REF|PLAN)-[A-Za-z0-9][A-Za-z0-9-]*（順序：", re.IGNORECASE
)
SCENE_ID_PATTERN = r"(?:[A-Za-z0-9]+-)+SC[0-9]+"
SCENE_HEADING_RE = re.compile(
    r"^## (" + SCENE_ID_PATTERN + r")\b", re.MULTILINE
)
SCENE_ID_RE = re.compile(SCENE_ID_PATTERN)
# A scene the storyboard decided not to film. SHT-01 has always allowed the
# omission and always required a reason; without a place to write it the
# omission and an oversight look identical in the finished document.
UNFILMED_LINE_RE = re.compile(
    r"^[ \t\u3000]*[-*+][ \t\u3000]*未拍場次[：:](.*)$", re.MULTILINE
)
UNFILMED_ENTRY_RE = re.compile(
    r"(" + SCENE_ID_PATTERN + r")（理由：([^）\n]+)）"
)
# Dialogue reaches the model as a quoted run, either inside the H3 `<d>` tag or
# inside quotation marks. Runs shorter than four Han characters are in-frame
# labels and interjections far more often than they are lines, so the check
# stays off them rather than inventing an escape hatch for signage.
SPOKEN_SPAN_RE = re.compile(r"<d>([^<]*)</d>|[\"“]([^\"”]*)[\"”]|「([^」]*)」")
SPOKEN_RUN_RE = re.compile(r"[\u3400-\u9fff]{4,}")
EXPLICIT_TEXT_TO_VIDEO = "無（創作者已明確選擇文生視頻）"
PENDING_REFERENCE_SUFFIX_RE = re.compile(r"；待補參考圖：[^；。\n]+。?$")
VISUAL_CATEGORIES = ("人物", "造型", "地點", "道具")
# A malformed entry always tries to name something; a heading that is only the
# category word is a section divider ("## 人物"), and rejecting it left the
# document with no way to group entries at all.
VISUAL_SETTING_LINE_RE = re.compile(
    r"^#{2,4}[ \t　]*(?:"
    + "|".join(VISUAL_CATEGORIES)
    + r")(?![ \t　]*$)[^\n]*$",
    re.MULTILINE,
)
VISUAL_SETTING_HEADING_RE = re.compile(
    r"^## (" + "|".join(VISUAL_CATEGORIES) + r") · (.+?)[ \t　]*$", re.MULTILINE
)
# Any other `## <word> · <name>` heading, so a 視覺依據 entry that fails to
# resolve can say "the entry is there, the section word is not one of the four"
# instead of blaming the storyboard for a `視覺設定.md` problem.
OTHER_SETTING_HEADING_RE = re.compile(r"^## ([^\n·]+?) · (.+?)[ \t　]*$", re.MULTILINE)
# 畫面代稱 is the one field the coverage check depends on, so — like a
# continuity lock — anything that looks like it has to parse rather than
# silently drop out.
# Anchored at the start of the line so a sentence that merely mentions the
# field is prose, not a malformed declaration.
SCREEN_NAME_LINE_RE = re.compile(
    r"^[ \t　]*[-*+]?[ \t　]*畫面代稱[ \t　]*[：:][^\n]*$", re.MULTILINE
)
SCREEN_NAME_RE = re.compile(
    r"^[ \t　]*[-*+][ \t　]*畫面代稱[：:](.+)$", re.MULTILINE
)
VISUAL_BASIS_PREFIX = "《視覺設定.md》·"
VISUAL_BASIS_ENTRY_RE = re.compile(
    r"(" + "|".join(VISUAL_CATEGORIES) + r")「([^」\n]+)」（控制：([^）\n]+)）"
)
# A subject a keyframe names but does not show — an owner's abandoned bag, a
# name on a screen, a homonym of an entry name. SHT-22 excludes these from
# coverage, so the field needs a way to say so instead of forcing the creator
# to declare an absent subject as present.
OFFSCREEN_PREFIX = "；畫外："
OFFSCREEN_ENTRY_RE = re.compile(
    r"(" + "|".join(VISUAL_CATEGORIES) + r")「([^」\n]+)」"
)
# A declared lock must never become a no-op. Anything that *looks* like a lock
# line -- any list marker, any leading whitespace -- is captured here and then
# has to parse, so a creator who indents the bullet under 識別錨點 gets an error
# instead of silent non-enforcement.
LOCK_LINE_RE = re.compile(r"^[ \t\u3000]*[-*+][ \t\u3000]*連續性鎖[：:].*$", re.MULTILINE)
LOCK_RE = re.compile(
    r"^[ \t\u3000]*[-*+][ \t\u3000]*連續性鎖：(LOCK-[A-Z0-9-]+)《([^》\n]+)》"
    r"（鏡頭：([^；）\n]+)"
    r"(?:；圖片提示詞項：([^；）\n]+))?）"
    r"· 鎖面：(.+)$"
)
# The surface has to name what is in the picture. A match glued to a negation
# ("no pale blue sweater") describes what must be absent, so it cannot be the
# evidence that the fact is present.
# Chinese runs without spaces, so the CJK markers cannot require a preceding
# boundary the way the English ones do. A bare 無 is deliberately not a marker:
# 無袖毛衣 describes the garment rather than excluding it.
NEGATION_RE = re.compile(
    r"(?:"
    r"(?:^|[\s,;:(\[/—-])(?:no|not|non|never|without|avoid|excludes?|excluding|"
    r"free\s+of|--?no)(?:\s+(?:a|an|the|any|some))?[\s-]*"
    r"|(?:不要|不得|不能|不應|不含|不出現|沒有|未|避免|禁止|排除|去掉|移除)"
    r"(?:出現|包含|存在|帶|有)?[\s]*"
    r")$",
    re.IGNORECASE,
)


def _sections(document: str, kind: str) -> dict[str, str]:
    matches = [
        match
        for match in SECTION_RE.finditer(document)
        if match.group(1).startswith(f"{kind}-")
    ]
    return {
        match.group(1): document[
            match.start() : matches[index + 1].start()
            if index + 1 < len(matches)
            else None
        ]
        for index, match in enumerate(matches)
    }


def _fields(section: str, *, owner: str, errors: list[str]) -> dict[str, str]:
    pairs = re.findall(r"^- ([^：\n]+)：(.+)$", section, re.MULTILINE)
    fields: dict[str, str] = {}
    for key, value in pairs:
        # `- **參考**：…` is ordinary Markdown and reads as the same field to a
        # human. Taking the emphasis literally turned it into a different key,
        # so the author got "缺少參考字段" while looking straight at 參考.
        key = re.sub(r"^(?:\*\*|__|\*|_)(.+?)(?:\*\*|__|\*|_)$", r"\1", key.strip())
        if key in fields:
            errors.append(f"{owner}: 字段重複: {key}")
        fields[key] = value
    return fields


def _plain(value: str) -> str:
    return value.strip().rstrip("。")


def _contains_ref_token(value: str) -> bool:
    return "ref-" in value.casefold()


def _contains_plan_token(value: str) -> bool:
    return "plan-" in value.casefold()


def _contains_slot_token(value: str) -> bool:
    return _contains_ref_token(value) or _contains_plan_token(value)


def _is_none(value: str) -> bool:
    # `[^）]+` would stop at the first closing bracket, so a gap list that names
    # an entry in brackets -- 「江晨人物圖（IMG-...）」 -- fell through to the REF
    # syntax error, whose obvious repair is deleting the gap record. That is the
    # silent downgrade this contract exists to prevent, so the note takes any
    # content as long as it is bracketed.
    return not _contains_slot_token(value) and bool(
        re.fullmatch(r"無(?:（.+）)?", _plain(value), re.DOTALL)
    )


def _is_explicit_text_to_video(value: str) -> bool:
    return _plain(value) == EXPLICIT_TEXT_TO_VIDEO


def _has_pending_references(value: str) -> bool:
    plain = _plain(value)
    return plain.startswith("無（待補參考圖：") or bool(
        PENDING_REFERENCE_SUFFIX_RE.search(value.strip())
    )


def _is_no_external_reference(value: str) -> bool:
    return not _contains_slot_token(value) and bool(
        re.fullmatch(r"無(?:外部參考)?(?:；[^\n]*)?。?", value.strip())
    )


def _copyable_prompt(
    section: str, heading: str = r"可複製(?:通用)?提示詞"
) -> Optional[str]:
    markers = list(re.finditer(rf"^### {heading}\s*$", section, re.MULTILINE))
    if len(markers) != 1:
        return None
    body = section[markers[0].end() :]
    following = re.search(r"^###\s+|^##\s+", body, re.MULTILINE)
    if following is not None:
        body = body[: following.start()]
    lines = [line for line in body.splitlines() if line.strip()]
    if not lines or any(not line.startswith(">") for line in lines):
        return None
    prompt = "\n".join(line[1:].lstrip() for line in lines).strip()
    return prompt or None


def _copyable_prompt_cause(
    section: str, heading: str = r"可複製(?:通用)?提示詞"
) -> str:
    """Why `_copyable_prompt` returned None, as a suffix for the error.

    "缺少唯一且非空的可複製提示詞" is true of four different documents and tells
    the author nothing about which one they wrote. The expensive case is a
    single stray line -- a separator, an HTML comment, a note -- inside an
    otherwise complete block: the prompt is visibly right there, so the message
    reads as a checker bug and the real line goes unlooked at.
    """

    # Name the heading the author actually has to write, not this one's default:
    # the keyframe caller passes a different one, and pointing at the wrong
    # heading is worse than saying nothing.
    label = "### " + re.sub(r"\(\?:([^)]*)\)\?", "", heading).replace("\\", "")
    markers = list(re.finditer(rf"^### {heading}\s*$", section, re.MULTILINE))
    if not markers:
        return f"：沒有 `{label}` 小節標題"
    if len(markers) > 1:
        return f"：`{label}` 出現了 {len(markers)} 次，只能有一個"
    body = section[markers[0].end() :]
    following = re.search(r"^###\s+|^##\s+", body, re.MULTILINE)
    if following is not None:
        body = body[: following.start()]
    lines = [line for line in body.splitlines() if line.strip()]
    if not lines:
        return f"：`{label}` 下面是空的"
    intruders = [line for line in lines if not line.startswith(">")]
    if intruders:
        return (
            "：小節內有不以 `>` 開頭的行，整塊因此不算引用塊——"
            f"把它移到小節外，或刪掉：{_excerpt(intruders[0])}"
        )
    return "：引用塊裏只有空白"


def _portable_path(value: str) -> bool:
    if not value or "\\" in value or re.match(r"^[A-Za-z]:", value):
        return False
    parts = value.split("/")
    return not PurePosixPath(value).is_absolute() and not any(
        part in {"", ".", ".."} for part in parts
    )


def _inside(path: Path, root: Path) -> bool:
    resolved = path.resolve()
    return resolved == root or root in resolved.parents


class EntryIndex(NamedTuple):
    """The document entries a `PLAN-...` locator is allowed to name."""

    images: dict[str, str]
    shots: frozenset


def _slot_matches(value: str) -> list:
    """Every `REF-...` and `PLAN-...` slot in `value`, in written order.

    The two patterns cannot match the same span: a REF locator has to be an
    image path and a PLAN locator has to be an `IMG-`/`SHOT-` id.
    """
    found = []
    for kind, pattern in (("REF", REF_RE), ("PLAN", PLAN_RE)):
        for match in pattern.finditer(value):
            found.append((match.start(), match.end(), kind, match.groups()))
    found.sort(key=lambda item: item[0])
    return found


def _references(
    value: str,
    owner: str,
    project_root: Path,
    errors: list[str],
    entries: Optional[EntryIndex] = None,
) -> frozenset:
    """Validate one 輸入參考圖/參考 declaration; return the slot kinds it uses."""
    if _is_none(value):
        return frozenset()
    reference_value = PENDING_REFERENCE_SUFFIX_RE.sub("", value.strip())
    matches = _slot_matches(reference_value)
    cursor = 0
    separators_are_valid = True
    for index, (start, end, _kind, _groups) in enumerate(matches):
        if reference_value[cursor:start] != ("" if index == 0 else "；"):
            separators_are_valid = False
        cursor = end
    trailing = reference_value[cursor:]
    # Counted as slot heads on the same text the slots were matched in. A bare
    # token count would read the `ref-` in a real path like
    # `輸入/參考圖/ref-江晨.png` as a second slot and reject a correct declaration.
    declared = len(SLOT_HEAD_RE.findall(reference_value))
    kinds = frozenset(item[2] for item in matches)
    if (
        len(matches) != declared
        or not matches
        or not separators_are_valid
        or trailing not in {"", "。"}
    ):
        # A gap list joined with ； reads as a fourth REF slot and would otherwise
        # be reported as broken REF syntax, whose obvious repair is deleting the
        # gap record -- the silent downgrade this contract exists to prevent.
        if "待補參考圖" in value and not _has_pending_references(value):
            errors.append(
                f"{owner}: 待補參考圖必須寫在最後一個 REF 槽位之後，"
                "缺口之間只用、分隔"
            )
        elif _contains_plan_token(value) and not _contains_ref_token(value):
            errors.append(f"{owner}: 輸入參考圖必須使用完整 PLAN 語法")
        else:
            errors.append(f"{owner}: 輸入參考圖必須使用完整 REF 語法")
        return kinds
    groups = [item[3] for item in matches]
    slot_kinds = [item[2] for item in matches]
    slots = [group[0] for group in groups]
    orders = [int(group[1]) for group in groups]
    locators = [group[2] for group in groups]
    purposes = [(group[4] or "").strip() for group in groups]
    # A declaration made only of PLAN slots is not a REF declaration, so its
    # diagnostics must not send the creator looking for a REF line.
    noun = "PLAN" if kinds == frozenset({"PLAN"}) else "REF"
    if len(slots) != len(set(slots)):
        errors.append(f"{owner}: {noun} 槽位重複")
    if len(orders) != len(set(orders)) or sorted(orders) != list(
        range(1, len(orders) + 1)
    ):
        errors.append(f"{owner}: {noun} 順序必須唯一且從 1 連續編號")
    locator_purposes = list(zip(locators, purposes))
    if len(locator_purposes) != len(set(locator_purposes)):
        errors.append(f"{owner}: {noun} 路徑與用途完全重複")
    for slot, purpose in zip(slots, purposes):
        if not purpose:
            errors.append(
                f"{owner}: {noun} 缺少用途: {slot}；用途只能是"
                f"{'、'.join(REF_PURPOSES)}其中一個"
            )
        elif purpose not in REF_PURPOSES:
            errors.append(
                f"{owner}: {noun} 用途不在允許集合內: {slot}（{purpose}）；"
                f"只能是{'、'.join(REF_PURPOSES)}"
            )
    for role in ("起始幀", "結束幀"):
        if purposes.count(role) > 1:
            errors.append(f"{owner}: 同一條目只能有一張{role}參考圖")
    if "結束幀" in purposes and "起始幀" not in purposes:
        errors.append(f"{owner}: 綁定結束幀參考圖時必須同時綁定起始幀")
    for index, (kind, group) in enumerate(zip(slot_kinds, groups)):
        slot, raw_locator, label = group[0], group[2], group[3]
        may_control, must_not_control = group[5], group[6]
        if kind == "REF":
            if not _portable_path(raw_locator):
                errors.append(
                    f"{owner}: REF 路徑不是安全的項目相對路徑: {raw_locator}"
                )
            else:
                reference_path = project_root / raw_locator
                if not _inside(reference_path, project_root):
                    errors.append(f"{owner}: REF 路徑越出項目根目錄: {raw_locator}")
                elif not reference_path.is_file():
                    errors.append(f"{owner}: REF 文件不存在: {raw_locator}")
        else:
            _plan_locator(
                raw_locator, label, owner, slot, purposes[index], entries, errors
            )
        if not re.search(r"[\u4e00-\u9fff]", label):
            errors.append(f"{owner}: {kind} 缺少中文名稱: {slot}")
        if not may_control.strip() or not must_not_control.strip():
            errors.append(f"{owner}: {kind} 必須同時聲明控制與不得控制: {slot}")
        allowed = {item.strip() for item in re.split(r"[、,，]", may_control)}
        prohibited = {item.strip() for item in re.split(r"[、,，]", must_not_control)}
        if "" in allowed or "" in prohibited or allowed & prohibited:
            errors.append(f"{owner}: {kind} 控制與不得控制範圍衝突: {slot}")
    return kinds


def _plan_locator(
    locator: str,
    label: str,
    owner: str,
    slot: str,
    purpose: str,
    entries: Optional[EntryIndex],
    errors: list[str],
) -> None:
    """A planned picture still has to name an entry that exists today.

    The picture itself is the creator's to supply, but what it depicts is
    already decided by an `IMG-...` board or a `SHOT-...` frozen keyframe. A
    locator that resolves to neither is a reference nobody can act on.
    """
    if entries is None:
        return
    if locator.startswith("IMG-"):
        if locator not in entries.images:
            errors.append(f"{owner}: PLAN 指向不存在的 IMG 條目: {locator}")
        elif label != entries.images[locator]:
            errors.append(f"{owner}: PLAN 中文名稱與 IMG 標題不一致: {slot}")
    elif locator.startswith("SHOT-"):
        if locator not in entries.shots:
            errors.append(f"{owner}: PLAN 指向不存在的 SHOT 條目: {locator}")
        elif purpose == "起始幀":
            # The picture that opens this shot is this shot's own frozen
            # keyframe. Another shot's keyframe opens a different moment.
            own = re.sub(r"^(?:SHOT|MOTION)-", "SHOT-", owner)
            if own.startswith("SHOT-") and locator != own:
                errors.append(
                    f"{owner}: 起始幀 PLAN 必須指向本鏡的凍結關鍵幀: {locator}"
                )
    else:
        errors.append(
            f"{owner}: PLAN 定位符只能是 IMG-... 或 SHOT-...: {locator}"
        )


def _excerpt(value: str, limit: int = 60) -> str:
    """A short, single-line quote of an offending line for a diagnostic."""
    collapsed = re.sub(r"\s+", " ", value).strip()
    return collapsed if len(collapsed) <= limit else collapsed[: limit - 1] + "…"


def _unique(values: "Iterable[str]") -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _normalized(value: str) -> str:
    """Fold case and collapse whitespace so a hard-wrapped prompt still matches.

    A copyable prompt is one rendered paragraph; the line breaks the repo's
    Markdown style puts in it are not part of the text a creator wrote.
    """
    return re.sub(r"\s+", " ", value).strip().casefold()


def _wordish(character: str) -> bool:
    return bool(character) and character.isascii() and (
        character.isalnum() or character == "-"
    )


def _carries_surface(prompt: str, surface: str) -> bool:
    """Is this lock surface actually asserted by this prompt?

    Plain containment is not enough. `chipped white enamel mug` must not be
    satisfied by `unchipped ... mug`, and `no pale blue sweater` in a negative
    tail asserts the opposite of the fact the lock exists to hold.
    """
    haystack = _normalized(prompt)
    needle = _normalized(surface)
    if not needle:
        return False
    start = haystack.find(needle)
    while start != -1:
        end = start + len(needle)
        before = haystack[start - 1] if start else ""
        after = haystack[end] if end < len(haystack) else ""
        # Only ASCII words have boundaries to glue across. Chinese is written
        # without spaces, so treating an adjacent CJK character as "glued" would
        # make a Chinese surface impossible to satisfy.
        glued = (
            (_wordish(needle[:1]) and _wordish(before))
            or (_wordish(needle[-1:]) and _wordish(after))
        )
        if not glued and NEGATION_RE.search(haystack[:start]) is None:
            return True
        start = haystack.find(needle, start + 1)
    return False


class VisualEntry(NamedTuple):
    """One `視覺設定.md` entry plus every name a prompt body may call it by."""

    category: str
    name: str
    designators: list[str]

    @property
    def key(self) -> tuple[str, str]:
        return (self.category, self.name)


def _visual_entries(document: str, errors: list[str]) -> list[VisualEntry]:
    """Parse the 人物/造型/地點/道具 entries of one `視覺設定.md`.

    A heading that *looks* like an entry but does not parse would silently drop
    out of the coverage check and then reappear as "視覺依據 names an entry that
    does not exist", so it is rejected here where the cause is visible.
    """
    for line in VISUAL_SETTING_LINE_RE.findall(document):
        if VISUAL_SETTING_HEADING_RE.match(line) is None:
            errors.append(
                "視覺設定.md: 條目標題必須寫成 `## <人物|造型|地點|道具> · <名稱>`: "
                + _excerpt(line)
            )
    for line in SCREEN_NAME_LINE_RE.findall(document):
        if SCREEN_NAME_RE.match(line) is None:
            errors.append(
                "視覺設定.md: 畫面代稱必須寫成 `- 畫面代稱：<正文裏的拼寫>`: "
                + _excerpt(line)
            )
    headings = list(VISUAL_SETTING_HEADING_RE.finditer(document))
    entries: list[VisualEntry] = []
    seen: set[tuple[str, str]] = set()
    for index, heading in enumerate(headings):
        end = (
            headings[index + 1].start()
            if index + 1 < len(headings)
            else len(document)
        )
        category, name = heading.group(1), heading.group(2).strip()
        if not name:
            errors.append(f"視覺設定.md: {category}條目缺少名稱")
            continue
        if (category, name) in seen:
            errors.append(f"視覺設定.md: 條目重複: {category}「{name}」")
            continue
        seen.add((category, name))
        declared = SCREEN_NAME_RE.findall(document[heading.end() : end])
        if not declared:
            # No declaration: the entry's own name is the designator, which is
            # what a prompt body written in the project's own language calls it.
            designators = [name]
        elif all(_is_none(_plain(raw)) for raw in declared):
            # `畫面代稱：無` is the deliberate opt-out for a name too common to
            # match reliably in prose (道具「手機」 against 手機店). It removes the
            # derived name too, otherwise the opt-out would do nothing.
            designators = []
        else:
            designators = []
            for raw in declared:
                value = _plain(raw)
                if _is_none(value):
                    continue
                for item in re.split(r"[、,，]", value):
                    item = item.strip()
                    if item and item not in designators:
                        designators.append(item)
        # Only a *declared* designator earns this diagnostic: the creator chose a
        # spelling the matcher cannot honour and deserves to know. A one-character
        # entry name they never declared is simply not name-matched, the same as
        # any entry in a project whose prompt body is written in another language.
        if declared:
            for designator in designators:
                if len(designator.strip()) < 2:
                    errors.append(
                        f"視覺設定.md: {category}「{name}」的畫面代稱「{designator}」"
                        "過短，無法在正文中可靠識別；請寫成至少兩個字符，或寫「畫面代稱：無」"
                    )
        entries.append(VisualEntry(category, name, designators))
    return entries


def _named_entries(
    prompt: str,
    entries: list[VisualEntry],
    *,
    fold_case: bool = False,
    by_entry_name: bool = False,
) -> set[tuple[str, str]]:
    """Which declared entries does this frozen keyframe actually call by name?

    Longer designators win: a keyframe that shows 「江晨手機」 names the prop, and
    the 人物「江晨」 substring inside it is not a second, unrelated claim.
    """
    haystack = re.sub(r"\s+", " ", prompt).strip()
    if fold_case:
        haystack = haystack.casefold()
    owners: dict[str, list[VisualEntry]] = {}
    for entry in entries:
        # 來源 quotes 劇本.md, which is written in the project's own language and
        # calls people by their entry names — not by the 畫面代稱 a prompt body
        # uses. Matching a Chinese screenplay quote against an English designator
        # would never fire, so that text is matched by entry name instead. An
        # entry that opted out with `畫面代稱：無` opted out of being found by
        # name at all, and stays out of both.
        needles = (
            [entry.name] if by_entry_name and entry.designators else entry.designators
        )
        for designator in needles:
            needle = re.sub(r"\s+", " ", designator).strip()
            if fold_case:
                needle = needle.casefold()
            # A one-character designator matches far too much prose to be
            # evidence; _visual_entries already reports it.
            if len(needle) < 2:
                continue
            owners.setdefault(needle, []).append(entry)
    named: set[tuple[str, str]] = set()
    # Spans of every occurrence of a longer designator, whether or not it was
    # credited. 「戒指盒」 occupies its characters even when the sentence is
    # 「沒有戒指」, so 道具「戒指」 must not be read out of it.
    taken: list[tuple[int, int]] = []
    for needle in sorted(owners, key=len, reverse=True):
        occurrences: list[tuple[int, int]] = []
        start = haystack.find(needle)
        while start != -1:
            end = start + len(needle)
            occurrences.append((start, end))
            start = haystack.find(needle, start + 1)
        for start, end in occurrences:
            before = haystack[start - 1] if start else ""
            after = haystack[end] if end < len(haystack) else ""
            glued = (
                (_wordish(needle[:1]) and _wordish(before))
                or (_wordish(needle[-1:]) and _wordish(after))
            )
            # Strictly longer, so two entries sharing one designator are both
            # credited instead of the first in document order winning.
            inside_longer = any(
                taken_start <= start
                and end <= taken_end
                and taken_end - taken_start > end - start
                for taken_start, taken_end in taken
            )
            if (
                not glued
                and not inside_longer
                and NEGATION_RE.search(haystack[:start]) is None
            ):
                named.update(entry.key for entry in owners[needle])
        taken.extend(occurrences)
    return named


class VisualBasis(NamedTuple):
    """One shot's parsed 視覺依據: what it declares, and what it excludes."""

    parsed: bool
    declared: set[tuple[str, str]]
    offscreen: set[tuple[str, str]]

    @property
    def accounted(self) -> set[tuple[str, str]]:
        return self.declared | self.offscreen


def _resolve_entry(
    key: tuple[str, str],
    known: set[tuple[str, str]],
    other_headings: dict[str, str],
    owner: str,
    errors: list[str],
) -> None:
    if key in known:
        return
    category, name = key
    section = other_headings.get(name)
    if section is not None:
        errors.append(
            f"{owner}: 《視覺設定.md》裏有「{name}」，但它的分節詞是「{section}」；"
            "條目標題必須寫成 `## <人物|造型|地點|道具> · <名稱>`"
        )
    else:
        errors.append(
            f"{owner}: 視覺依據指向不存在的《視覺設定.md》條目: {category}「{name}」"
        )


def _check_named_coverage(
    prompt: str,
    owner: str,
    where: str,
    basis: "VisualBasis",
    entries: list[VisualEntry],
    errors: list[str],
    *,
    by_entry_name: bool = False,
) -> None:
    """Every entry this text calls by name is either in frame or declared 畫外."""
    # Matching is case-sensitive so an ordinary English word never impersonates a
    # character called May or Will. A body that writes the name in another case
    # would otherwise fall out of the check silently, so it is reported here.
    named = _named_entries(prompt, entries, by_entry_name=by_entry_name)
    folded = _named_entries(
        prompt, entries, fold_case=True, by_entry_name=by_entry_name
    )
    for category, name in sorted(folded - named):
        errors.append(
            f"{owner}: {where}裏的名字與畫面代稱大小寫不一致: {category}「{name}」；"
            "同一個名字全集只用一個拼寫"
        )
    for category, name in sorted(named):
        if (category, name) not in basis.accounted:
            errors.append(
                f"{owner}: {where}寫到{category}「{name}」，視覺依據沒有覆蓋；"
                "本鏡確實看不見時在視覺依據末尾加「；畫外："
                f"{category}「{name}」」，正文裏這個名字不可靠時在《視覺設定.md》"
                "寫「畫面代稱：無」"
            )


def _visual_basis(
    value: str,
    owner: str,
    entries: list[VisualEntry],
    other_headings: dict[str, str],
    errors: list[str],
) -> VisualBasis:
    """Parse one shot's 視覺依據 and resolve it against `視覺設定.md`."""
    empty = VisualBasis(True, set(), set())
    if _is_none(value):
        return empty
    plain = _plain(value)
    offscreen_raw = ""
    if OFFSCREEN_PREFIX in plain:
        plain, _, offscreen_raw = plain.partition(OFFSCREEN_PREFIX)
    prefixed = plain.startswith(VISUAL_BASIS_PREFIX)
    body = plain[len(VISUAL_BASIS_PREFIX) :] if prefixed else ""
    matches = list(VISUAL_BASIS_ENTRY_RE.finditer(body)) if prefixed else []
    cursor = 0
    separators_are_valid = True
    for index, match in enumerate(matches):
        # Repeating 《視覺設定.md》· before each entry says the same thing and
        # reads naturally; rejecting it would cost a round trip over nothing.
        separator = body[cursor : match.start()]
        allowed = (
            {""}
            if index == 0
            else {"；", "；" + VISUAL_BASIS_PREFIX}
        )
        if separator not in allowed:
            separators_are_valid = False
        cursor = match.end()
    if not prefixed or not matches or not separators_are_valid or body[cursor:]:
        errors.append(
            f"{owner}: 視覺依據必須使用完整語法："
            "《視覺設定.md》·<人物|造型|地點|道具>「<名稱>」（控制：<範圍>），多項用；連接"
        )
        # Coverage is not reported on top of a parse failure: every entry would
        # be listed as uncovered and bury the one error that matters.
        return VisualBasis(False, set(), set())
    known = {entry.key for entry in entries}
    declared: set[tuple[str, str]] = set()
    for match in matches:
        key = (match.group(1), match.group(2).strip())
        if key in declared:
            errors.append(f"{owner}: 視覺依據條目重複: {key[0]}「{key[1]}」")
        declared.add(key)
        _resolve_entry(key, known, other_headings, owner, errors)
        if not match.group(3).strip():
            errors.append(f"{owner}: 視覺依據缺少控制範圍: {key[0]}「{key[1]}」")
    offscreen: set[tuple[str, str]] = set()
    if offscreen_raw:
        offscreen_raw = offscreen_raw.replace(VISUAL_BASIS_PREFIX, "")
        remainder = OFFSCREEN_ENTRY_RE.sub("", offscreen_raw).strip("；、 ")
        offscreen_matches = list(OFFSCREEN_ENTRY_RE.finditer(offscreen_raw))
        if not offscreen_matches or remainder:
            errors.append(
                f"{owner}: 畫外清單必須寫成 `；畫外：<人物|造型|地點|道具>「<名稱>」`，多項用；連接"
            )
            return VisualBasis(False, set(), set())
        for match in offscreen_matches:
            key = (match.group(1), match.group(2).strip())
            if key in declared:
                errors.append(
                    f"{owner}: {key[0]}「{key[1]}」同時寫進視覺依據和畫外清單"
                )
            offscreen.add(key)
            _resolve_entry(key, known, other_headings, owner, errors)
    return VisualBasis(True, declared, offscreen)


class ContinuityLock(NamedTuple):
    """One declared cross-shot lock: the exact surface and where it applies."""

    lock_id: str
    surface: str
    shots: list[str]
    images: list[str]


def _continuity_locks(document: str, errors: list[str]) -> list[ContinuityLock]:
    """Parse the declared continuity locks of one 視覺設定.md."""
    locks: list[ContinuityLock] = []
    seen: set[str] = set()
    for line in LOCK_LINE_RE.findall(document):
        match = LOCK_RE.match(line)
        if match is None:
            errors.append(
                "視覺設定.md: 連續性鎖必須使用完整語法: " + _excerpt(line)
            )
            continue
        lock_id, label, scope, image_scope, surface = match.groups()
        if lock_id in seen:
            errors.append(f"{lock_id}: 連續性鎖 ID 重複")
            continue
        seen.add(lock_id)
        if not re.search(r"[\u3400-\u9fff]", label):
            errors.append(f"{lock_id}: 連續性鎖缺少中文名稱")
        surface = _plain(surface)
        if not surface:
            errors.append(f"{lock_id}: 連續性鎖缺少鎖面")
            continue
        shots = _unique(
            item.strip() for item in re.split(r"[、,，]", _plain(scope)) if item.strip()
        )
        if not shots:
            errors.append(f"{lock_id}: 連續性鎖缺少鏡頭範圍")
            continue
        if "全集" in shots and len(shots) != 1:
            errors.append(f"{lock_id}: 連續性鎖的鏡頭範圍不能把全集與具體鏡頭混寫")
            continue
        images: list[str] = []
        if image_scope is not None and not _is_none(image_scope):
            images = _unique(
                item.strip()
                for item in re.split(r"[、,，]", _plain(image_scope))
                if item.strip()
            )
            if any(not item.startswith("IMG-") for item in images):
                errors.append(f"{lock_id}: 連續性鎖的圖片提示詞項必須使用 IMG-  ID")
                continue
        locks.append(ContinuityLock(lock_id, surface, shots, images))
    return locks


def _prompt_language(project_root: Path) -> str:
    """The language a copyable prompt body is written in.

    Mirrors the skills' own routing: the project's declared prompt language,
    falling back to `en` when there is no `short-drama.json` -- which is what
    the storyboard skill tells the keyframe author to assume.
    """
    configuration = project_root / "short-drama.json"
    if not configuration.is_file():
        return "en"
    try:
        project = json.loads(configuration.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "en"
    if not isinstance(project, dict):
        return "en"
    authority = project.get("creator_authority")
    profile = (
        authority.get("production_profile") if isinstance(authority, dict) else None
    )
    if isinstance(profile, dict) and profile.get("status") == "accepted":
        choices = profile.get("choices")
        if isinstance(choices, dict):
            declared = choices.get("video_prompt_language")
            if isinstance(declared, str) and declared:
                return declared
    formats = project.get("format")
    declared = formats.get("prompt_language") if isinstance(formats, dict) else None
    return declared if isinstance(declared, str) and declared else "en"


def _check_language_designators(
    project_root: Path, *, entries: list[VisualEntry], errors: list[str]
) -> None:
    """Every character must be nameable in the prompt body's language.

    Without this, omitting `畫面代稱` is a silent opt-out of the coverage check
    for exactly the projects that need it -- the keyframe body defaults to `en`
    while `視覺設定.md` is Chinese, which is the shape issue #94 reported.

    This deliberately does not wait until some shot's 視覺依據 references the
    entry. Gating on that made the two halves of the contract land in different
    rounds: a document missing 視覺依據 got one error, and only after fixing it
    did the missing 畫面代稱 appear.
    """
    if _prompt_language(project_root).casefold().startswith("zh"):
        return
    for entry in entries:
        if entry.category != "人物":
            continue
        if entry.designators == [entry.name]:
            errors.append(
                f"視覺設定.md: 人物「{entry.name}」缺少畫面代稱；"
                "提示詞正文不是中文時，寫「畫面代稱：<正文裏的拼寫>」，"
                "正文從不點名時寫「畫面代稱：無」"
            )


def _declared_seconds(value: str) -> Optional[float]:
    """The number of seconds a 時長 field declares, however it is spelled.

    `4s`, `4 秒` and `4秒` are the same duration. Returning None for anything
    else keeps an unparseable value out of the comparison instead of turning a
    formatting difference into a false duration conflict.
    """
    match = re.search(r"(\d+(?:\.\d+)?)", value or "")
    return float(match.group(1)) if match else None


def _check_continuity_locks(
    locks: list[ContinuityLock],
    *,
    shots: dict[str, str],
    motion_by_shot: dict[str, tuple[str, str, Optional[str]]],
    image_prompts: dict[str, Optional[str]],
    errors: list[str],
) -> None:
    """Require every declared lock surface to be present where it was scoped."""
    for lock in locks:
        lock_id = lock.lock_id
        surface = lock.surface
        targets = sorted(shots) if lock.shots == ["全集"] else lock.shots
        for shot_id in targets:
            if shot_id not in shots:
                errors.append(f"{lock_id}: 連續性鎖指向不存在的鏡頭: {shot_id}")
                continue
            keyframe = _copyable_prompt(shots[shot_id], heading=r"凍結關鍵幀提示詞")
            if keyframe is None:
                errors.append(f"{lock_id}: {shot_id} 缺少可讀的凍結關鍵幀提示詞")
            elif not _carries_surface(keyframe, surface):
                errors.append(f"{lock_id}: {shot_id} 凍結關鍵幀提示詞缺少鎖面")
            motion = motion_by_shot.get(shot_id)
            if motion is None:
                continue
            motion_id, _, copyable_prompt = motion
            if copyable_prompt is not None and not _carries_surface(
                copyable_prompt, surface
            ):
                errors.append(f"{lock_id}: {motion_id} 可複製提示詞缺少鎖面")
        for image_id in lock.images:
            if image_id not in image_prompts:
                errors.append(f"{lock_id}: 連續性鎖指向不存在的 IMG 條目: {image_id}")
                continue
            image_prompt = image_prompts[image_id]
            if image_prompt is not None and not _carries_surface(image_prompt, surface):
                errors.append(f"{lock_id}: {image_id} 可複製提示詞缺少鎖面")


def _storyboard_head(storyboard: str) -> str:
    """The part of 分鏡.md that belongs to the episode rather than to a shot."""
    match = re.search(r"^## SHOT-", storyboard, re.MULTILINE)
    return storyboard if match is None else storyboard[: match.start()]


def _shot_sources(
    value: str, owner: str, scenes: "frozenset", errors: list[str]
) -> list:
    """Resolve one shot's 來源 against the scene ids that exist in 劇本.md."""
    plain = _plain(value)
    if not plain:
        errors.append(f"{owner}: 缺少來源字段")
        return []
    # 《鏡頭手藝》 asks for the scene id plus a short quote of the source line,
    # and a quote contains commas of its own. So the ids are read out of the
    # field rather than by cutting it into pieces on punctuation.
    if SCENE_ID_RE.match(plain) is None:
        errors.append(
            f"{owner}: 來源必須以《劇本.md》的場景 ID 開頭: {_excerpt(plain, 24)}"
        )
        return []
    resolved = []
    for scene_id in _unique(SCENE_ID_RE.findall(plain)):
        if scene_id not in scenes:
            errors.append(f"{owner}: 來源場景不在《劇本.md》中: {scene_id}")
        else:
            resolved.append(scene_id)
    return resolved


def _unfilmed_scenes(
    storyboard: str, scenes: "frozenset", errors: list[str]
) -> dict:
    """Scenes 分鏡.md declares it deliberately does not film, with reasons."""
    head = _storyboard_head(storyboard)
    declared: dict = {}
    # The line belongs to the episode, not to a shot. Placed inside a SHOT
    # section it would be read as that shot's field and quietly do nothing,
    # which looks exactly like forgetting to write it.
    if len(UNFILMED_LINE_RE.findall(storyboard)) != len(
        UNFILMED_LINE_RE.findall(head)
    ):
        errors.append("分鏡.md: 未拍場次要寫在第一個 SHOT 之前的正文開頭")
    for value in UNFILMED_LINE_RE.findall(head):
        value = value.strip()
        entries = UNFILMED_ENTRY_RE.findall(value)
        remainder = UNFILMED_ENTRY_RE.sub("", value).strip("；;。 ")
        if not entries or remainder:
            errors.append(
                "分鏡.md: 未拍場次必須寫成 <場景 ID>（理由：……），多項用；分隔"
            )
            continue
        for scene_id, reason in entries:
            if not reason.strip():
                errors.append(f"分鏡.md: 未拍場次缺少理由: {scene_id}")
            elif scene_id not in scenes:
                errors.append(f"分鏡.md: 未拍場次不在《劇本.md》中: {scene_id}")
            else:
                declared[scene_id] = reason.strip()
    return declared


def _spoken_key(value: str) -> str:
    """Drop punctuation and spacing so quoting choices do not decide identity."""
    return re.sub(r"[^\u3400-\u9fff0-9A-Za-z]", "", value)


def _quoted_speech(prompt: str) -> list:
    # The body is one prompt; a quote that happens to wrap across lines is the
    # same quote. Chinese does not separate words with spaces, so rejoining the
    # lines reconstructs the run exactly.
    joined = prompt.replace("\n", "")
    runs: list = []
    for match in SPOKEN_SPAN_RE.finditer(joined):
        span = next((group for group in match.groups() if group), "")
        # An unpaired quotation mark can pair with one much later and swallow
        # the narration between them. That span is not a quotation, so it is
        # not evidence of an invented line either.
        if len(span) > 200:
            continue
        runs.extend(SPOKEN_RUN_RE.findall(span))
    return runs


def _check_spoken_lines(
    prompt: str, owner: str, sources: "tuple", errors: list[str]
) -> None:
    """Quoted Chinese in a copyable body has to come from an upstream document.

    The video stage already owes the screenplay verbatim dialogue. Checking it
    here is what stops a prompt from writing the line the shot wishes the
    character had said. 視覺設定.md and 分鏡.md count as sources too: a location
    or prop entry carries the exact text on a sign, and a shot's own fields
    carry the on-screen text and sound this shot was designed around. What no
    upstream document contains is a line the prompt made up.
    """
    for run in _quoted_speech(prompt):
        key = _spoken_key(run)
        if key and not any(key in source for source in sources):
            errors.append(
                f"{owner}: 可複製提示詞的引文在《劇本.md》《視覺設定.md》《分鏡.md》裏都找不到: "
                f"{_excerpt(run, 24)}"
            )


def validate_episode(episode: Path, project_root: Optional[Path] = None) -> list[str]:
    """Return all deterministic contract errors for ``episode``."""
    episode = episode.resolve()
    project_root = (project_root or episode.parent.parent).resolve()
    errors: list[str] = []
    missing = [name for name in REQUIRED_DOCUMENTS if not (episode / name).is_file()]
    if missing:
        return [f"缺少創作文檔: {', '.join(missing)}"]

    images = (episode / "圖片提示詞.md").read_text(encoding="utf-8")
    storyboard = (episode / "分鏡.md").read_text(encoding="utf-8")
    video = (episode / "視頻提示詞.md").read_text(encoding="utf-8")
    visual = (episode / "視覺設定.md").read_text(encoding="utf-8")
    screenplay = (episode / "劇本.md").read_text(encoding="utf-8")
    scene_headings = SCENE_HEADING_RE.findall(screenplay)
    scenes = frozenset(scene_headings)
    if not scenes:
        errors.append(
            "劇本.md: 沒有可解析的場景標題；場景標題寫成 ## <場景 ID> 內|外 · 地點 · 時間"
        )
    if len(scene_headings) != len(scenes):
        errors.append("劇本.md: 場景 ID 重複")
    spoken_sources = (
        _spoken_key(screenplay),
        _spoken_key(visual),
        _spoken_key(storyboard),
    )
    unfilmed = _unfilmed_scenes(storyboard, scenes, errors)
    claimed_scenes: set = set()
    locks = _continuity_locks(visual, errors)
    visual_entries = _visual_entries(visual, errors)
    other_headings = {
        match.group(2).strip(): match.group(1).strip()
        for match in OTHER_SETTING_HEADING_RE.finditer(visual)
        if match.group(1).strip() not in VISUAL_CATEGORIES
    }
    shots = _sections(storyboard, "SHOT")
    image_pairs = re.findall(r"^## (IMG-[A-Z0-9-]+) · (.+)$", images, re.MULTILINE)
    image_headings = dict(image_pairs)
    # A planned picture names the board or keyframe that already decides what it
    # depicts, so both indexes have to exist before any declaration is read.
    entries = EntryIndex(images=image_headings, shots=frozenset(shots))
    all_image_headings = re.findall(r"^## (IMG-[A-Z0-9-]+)\b", images, re.MULTILINE)
    if len(image_pairs) != len(all_image_headings):
        errors.append("圖片提示詞.md: IMG 標題必須包含中文名稱")
    if len(image_pairs) != len(image_headings):
        errors.append("圖片提示詞.md: IMG 標題 ID 重複")
    for image_id, label in image_pairs:
        if not re.search(r"[\u3400-\u9fff]", label):
            errors.append(f"{image_id}: IMG 標題缺少中文名稱")
    image_matches = list(re.finditer(r"^## (IMG-[A-Z0-9-]+)\b", images, re.MULTILINE))
    image_prompts: dict[str, Optional[str]] = {}
    for index, match in enumerate(image_matches):
        body = images[
            match.start() : image_matches[index + 1].start()
            if index + 1 < len(image_matches)
            else None
        ]
        reference_value = _fields(body, owner=match.group(1), errors=errors).get(
            "參考", ""
        )
        if not reference_value:
            errors.append(f"{match.group(1)}: 缺少參考字段")
        elif _is_no_external_reference(reference_value):
            pass
        elif "REF-" in reference_value:
            _references(
                reference_value, match.group(1), project_root, errors, entries
            )
        else:
            errors.append(
                f"{match.group(1)}: 參考必須聲明無外部參考或使用完整 REF 語法"
            )
        image_prompt = _copyable_prompt(body)
        image_prompts[match.group(1)] = image_prompt
        if image_prompt is None:
            errors.append(
                f"{match.group(1)}: 缺少唯一且非空的可複製提示詞"
                + _copyable_prompt_cause(body)
            )

    motions = _sections(video, "MOTION")
    shot_ids = re.findall(r"^## (SHOT-[A-Z0-9-]+)\b", storyboard, re.MULTILINE)
    motion_ids = re.findall(r"^## (MOTION-[A-Z0-9-]+)\b", video, re.MULTILINE)
    if len(shot_ids) != len(set(shot_ids)):
        errors.append("分鏡.md: SHOT 標題 ID 重複")
    if len(motion_ids) != len(set(motion_ids)):
        errors.append("視頻提示詞.md: MOTION 標題 ID 重複")
    named_shots = re.findall(
        r"^## (SHOT-[A-Z0-9-]+) · ([^\n]+)$", storyboard, re.MULTILINE
    )
    named_motions = re.findall(
        r"^## (MOTION-[A-Z0-9-]+) · ([^\n]+)$", video, re.MULTILINE
    )
    if len(named_shots) != len(shot_ids):
        errors.append("分鏡.md: SHOT 標題必須包含中文名稱")
    if len(named_motions) != len(motion_ids):
        errors.append("視頻提示詞.md: MOTION 標題必須包含中文名稱")
    for shot_id, label in named_shots:
        if not re.search(r"[\u3400-\u9fff]", label):
            errors.append(f"{shot_id}: SHOT 標題缺少中文名稱")
    for motion_id, label in named_motions:
        if not re.search(r"[\u3400-\u9fff]", label):
            errors.append(f"{motion_id}: MOTION 標題缺少中文名稱")
    if not shots:
        errors.append("分鏡.md: 沒有 SHOT 條目")
    if not motions:
        errors.append("視頻提示詞.md: 沒有 MOTION 條目")

    motion_by_shot: dict[str, tuple[str, str, Optional[str]]] = {}
    motion_duration: dict[str, str] = {}
    for motion_id, body in motions.items():
        fields = _fields(body, owner=motion_id, errors=errors)
        shot_id = _plain(fields.get("分鏡", ""))
        motion_duration[shot_id] = _plain(fields.get("時長", ""))
        copyable_prompt = _copyable_prompt(body)
        if not shot_id:
            errors.append(f"{motion_id}: 缺少分鏡字段")
        elif shot_id in motion_by_shot:
            errors.append(f"{motion_id}: 分鏡 {shot_id} 被多個 MOTION 引用")
        else:
            motion_by_shot[shot_id] = (motion_id, body, copyable_prompt)
        if motion_id.removeprefix("MOTION-") != shot_id.removeprefix("SHOT-"):
            errors.append(f"{motion_id}: ID 必須與分鏡 {shot_id} 一一對應")
        if copyable_prompt is None:
            errors.append(
                f"{motion_id}: 缺少唯一且非空的可複製提示詞"
                + _copyable_prompt_cause(body)
            )

    if set(motion_by_shot) != set(shots):
        errors.append("分鏡.md/視頻提示詞.md: SHOT 與 MOTION 未一一對應")

    for shot_id, shot_body in shots.items():
        fields = _fields(shot_body, owner=shot_id, errors=errors)
        source_value = fields.get("來源", "")
        claimed_scenes.update(
            _shot_sources(source_value, shot_id, scenes, errors)
        )
        shot_seconds = _declared_seconds(_plain(fields.get("時長", "")))
        motion_seconds = _declared_seconds(motion_duration.get(shot_id, ""))
        if (
            shot_seconds is not None
            and motion_seconds is not None
            and shot_seconds != motion_seconds
        ):
            # 時長 is the value actually sent to the execution end and the term
            # VID-04/VID-13 arithmetic is built on. A downstream copy that drifts
            # from its accepted upstream is invisible in every other check.
            errors.append(
                f"{shot_id}: 分鏡時長 {shot_seconds:g} 秒與視頻提示詞 "
                f"{motion_seconds:g} 秒不一致；視頻提示詞只能原樣照抄已接受的鏡頭時長"
            )
        image_value = fields.get("圖片提示詞項", "")
        if not image_value:
            errors.append(f"{shot_id}: 缺少圖片提示詞項字段")
        image_refs = IMG_RE.findall(image_value)
        image_remainder = IMG_RE.sub("", image_value).strip("；。 ")
        if not _is_none(image_value) and (
            len(image_refs) != len(re.findall(r"\bIMG-[A-Z0-9-]+\b", image_value))
            or image_remainder
        ):
            errors.append(f"{shot_id}: 圖片提示詞項語法不完整")
        for image_id, label, _ in image_refs:
            if image_id not in image_headings:
                errors.append(f"{shot_id}: IMG 標題不存在: {image_id}")
            elif label != image_headings[image_id]:
                errors.append(f"{shot_id}: IMG 中文名稱與標題不一致: {image_id}")

        shot_input = fields.get("輸入參考圖", "")
        if not shot_input:
            errors.append(f"{shot_id}: 缺少輸入參考圖字段")
        _references(shot_input, shot_id, project_root, errors, entries)

        basis_value = fields.get("視覺依據", "")
        if not basis_value:
            errors.append(f"{shot_id}: 缺少視覺依據字段")
            basis = VisualBasis(False, set(), set())
        else:
            basis = _visual_basis(
                basis_value, shot_id, visual_entries, other_headings, errors
            )
        # The keyframe is the only place the frame's contents exist as text, so a
        # shot without one would make the coverage check below vacuous.
        keyframe = _copyable_prompt(shot_body, heading=r"凍結關鍵幀提示詞")
        if keyframe is None:
            errors.append(
                f"{shot_id}: 缺少唯一且非空的凍結關鍵幀提示詞"
                + _copyable_prompt_cause(shot_body, heading=r"凍結關鍵幀提示詞")
            )
        elif basis.parsed:
            _check_named_coverage(
                keyframe, shot_id, "凍結關鍵幀提示詞", basis, visual_entries, errors
            )
        # The closing keyframe is optional — many shots end where they began —
        # but a heading that is present and malformed is a defect, not a shot
        # that quietly has no closing frame.
        if re.search(r"^### 收尾關鍵幀提示詞\s*$", shot_body, re.MULTILINE):
            closing = _copyable_prompt(shot_body, heading=r"收尾關鍵幀提示詞")
            if closing is None:
                errors.append(
                    f"{shot_id}: 收尾關鍵幀提示詞不是唯一且非空的可複製正文"
                    + _copyable_prompt_cause(shot_body, heading=r"收尾關鍵幀提示詞")
                )
            elif basis.parsed:
                _check_named_coverage(
                    closing, shot_id, "收尾關鍵幀提示詞", basis, visual_entries, errors
                )
        if basis.parsed and source_value:
            # A shot's 來源 is its claim on the screenplay: whatever it quotes,
            # this shot is the one that films it. Quoting an action performed by
            # someone the frame never shows takes that action off everyone's
            # list — no other shot claims it, and nothing reports it missing, so
            # it simply never gets filmed. Same rule as the keyframe: in frame,
            # or declared 畫外.
            _check_named_coverage(
                source_value,
                shot_id,
                "來源引文",
                basis,
                visual_entries,
                errors,
                by_entry_name=True,
            )

        motion = motion_by_shot.get(shot_id)
        if not motion:
            continue
        motion_id, motion_body, copyable_prompt = motion
        motion_fields = _fields(motion_body, owner=motion_id, errors=errors)
        if copyable_prompt is not None:
            _check_spoken_lines(
                copyable_prompt, motion_id, spoken_sources, errors
            )
        motion_input = motion_fields.get("輸入參考圖", "")
        _references(motion_input, motion_id, project_root, errors, entries)
        if _plain(motion_input) != _plain(shot_input):
            errors.append(f"{motion_id}: 輸入參考圖與 {shot_id} 不一致")

        if _has_pending_references(shot_input):
            errors.append(f"{motion_id}: 仍有待補參考圖，不能生成最終視頻提示詞")

        # A `PLAN-...` slot is not a file, but the prompt is still written for
        # image-conditioned generation: the creator attaches those pictures at
        # generation time. What decides 生成方式 is whether the shot sends
        # pictures at all, not whether this suite can read them.
        sends_pictures = not _is_none(shot_input)
        expected_mode = "圖生視頻" if sends_pictures else "文生視頻"
        if _plain(motion_fields.get("生成方式", "")) != expected_mode:
            errors.append(f"{motion_id}: 生成方式應為{expected_mode}")
        if not sends_pictures:
            if not _is_explicit_text_to_video(shot_input):
                errors.append(
                    f"{motion_id}: 無真實輸入參考圖時不能靜默降級為文生視頻；"
                    "請先綁定已有圖片、列出待補圖片，或記錄創作者已明確選擇文生視頻"
                )
            anchor = _plain(motion_fields.get("靜態視覺錨點", ""))
            if not anchor or anchor == "無":
                errors.append(f"{motion_id}: 文生視頻缺少靜態視覺錨點")
            if (
                copyable_prompt is not None
                and anchor
                and anchor != "無"
                and anchor not in copyable_prompt
            ):
                errors.append(f"{motion_id}: 可複製提示詞沒有包含靜態視覺錨點")
            # In text-to-video the anchor carries the appearance the keyframe
            # would otherwise have carried, so it is the same claim about the
            # same frame and answers to the same visual basis. The rest of the
            # motion body is not checked: it may legitimately name an offscreen
            # speaker, which SHT-22 excludes.
            if anchor and anchor != "無" and basis.parsed:
                _check_named_coverage(
                    anchor, motion_id, "靜態視覺錨點", basis, visual_entries, errors
                )

    for scene_id in scene_headings:
        if scene_id in claimed_scenes or scene_id in unfilmed:
            continue
        errors.append(
            f"分鏡.md: 沒有鏡頭承載場景 {scene_id}；"
            "拍它就寫進某一鏡的來源，不拍就寫進未拍場次並給出理由"
        )
    for scene_id in sorted(set(unfilmed) & claimed_scenes):
        errors.append(f"分鏡.md: 場景 {scene_id} 既被鏡頭承載又記為未拍")

    _check_language_designators(
        project_root, entries=visual_entries, errors=errors
    )
    _check_continuity_locks(
        locks,
        shots=shots,
        motion_by_shot=motion_by_shot,
        image_prompts=image_prompts,
        errors=errors,
    )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path, help="包含五份 Markdown 的劇集目錄")
    parser.add_argument("--project-root", type=Path, help="用於解析 REF 項目相對路徑")
    args = parser.parse_args()
    # 診斷與劇集路徑都是中文。stdout 重定向時 Windows 用 ANSI 代碼頁，默認的
    # strict 處理器會在打印這一步拋錯；stderr 早就是 backslashreplace，這裏讓
    # stdout 用同一個處理器：能編碼就照常顯示中文，不能編碼才退成轉義。
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="backslashreplace")
    errors = validate_episode(args.episode, args.project_root)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(f"OK: {args.episode}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
