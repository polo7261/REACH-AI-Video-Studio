#!/usr/bin/env python3
"""Offline self-test for cut-list parsing and mechanical checks.

Runs without ffmpeg: every assertion here is about the document, not the media.
The media-dependent paths are exercised by the suite's tests instead.
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from edit_tool import (  # noqa: E402
    _unaccounted_shots,
    DEFAULT_REMOTION_CONCURRENCY,
    REMOTION_SOURCE,
    REMOTION_SOURCE_FILES,
    EditError,
    _ass_text,
    _build_ass,
    _shot_match_filter,
    _subtitle_cues,
    check_cuts,
    parse_cut_list,
)

MINIMUM_PYTHON = (3, 9)
if sys.version_info < MINIMUM_PYTHON:
    raise SystemExit("selftest.py requires Python 3.9 or newer")

MOTION = """# EP001 視頻提示詞

## MOTION-EP001-010 · 手指停在發佈鍵上

## MOTION-EP001-011 · 認證彈窗展開
"""

SCREENPLAY = """# EP001

## EP001-SC003 內 · 房間 · 夜

角色甲：這條路我自己走。
"""

CUT_LIST = """# EP001 剪輯單

- 成片目標時長：5.00 秒
- 交付響度：-16 LUFS
- 未採用鏡頭：MOTION-EP001-009（理由：文件缺失——尚未生產）

## CUT-EP001-001 · 手指停在發佈鍵上

- 來源：MOTION-EP001-010 · media/010.mp4
- 入點：0.60
- 出點：3.60
- 時長：3.00
- 取捨：入點=手指已經在下壓；出點=界面開始響應
- 聲音：保留原聲
- 字幕：無

## CUT-EP001-002 · 那句話

- 來源：MOTION-EP001-011 · media/011.mp4
- 入點：0.00
- 出點：2.00
- 時長：2.00
- 取捨：入點=文件起點；出點=句尾收音後
- 聲音：保留原聲
- 字幕：這條路我自己走
"""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def build(root: Path, cut_list: str) -> Path:
    episode = root / "劇集" / "EP001"
    (episode / "media").mkdir(parents=True)
    (episode / "視頻提示詞.md").write_text(MOTION, encoding="utf-8")
    (episode / "劇本.md").write_text(SCREENPLAY, encoding="utf-8")
    (episode / "剪輯單.md").write_text(cut_list, encoding="utf-8")
    for name in ("010.mp4", "011.mp4"):
        (episode / "media" / name).write_bytes(b"")
    return episode


def check_subtitle_geometry() -> None:
    """FontSize is already in PlayRes units; scaling it by the frame twice ruins it.

    Letting ffmpeg convert an SRT hands libass a 384-high canvas and every size
    is then multiplied by height/384 on the way to the frame. Computing the size
    from the real height on top of that produced type a third of the frame wide,
    sitting in the middle of the picture with both ends of the line cut off — and
    it shipped, because the render after the style change was checked with
    numbers instead of a frame.
    """

    width, height = 768, 1344
    ass = _build_ass([(1.0, 2.0, "這條路我自己走")], width, height)
    require(f"PlayResX: {width}" in ass, "PlayResX 必須等於畫面寬")
    require(f"PlayResY: {height}" in ass, "PlayResY 必須等於畫面高")
    style = next(line for line in ass.splitlines() if line.startswith("Style:"))
    fields = style.split(":", 1)[1].split(",")
    font_size = float(fields[2])
    require(
        height * 0.02 <= font_size <= height * 0.06,
        f"字號 {font_size} 不在畫面高度的 2%–6% 之間",
    )
    margin_v = float(fields[21])
    require(margin_v < height * 0.2, f"底邊距 {margin_v} 會把字幕推離安全區")
    margin_h = float(fields[19])
    require(margin_h > 0, "左右邊距為 0 時長句會頂到畫面邊緣")
    require("這條路我自己走" in ass, "臺詞原文必須原樣進 ASS")


def check_subtitle_timing() -> None:
    """Cues follow the segments that were written, not the numbers in the document.

    Each segment lands on a frame boundary, so it runs a few milliseconds past
    its declared length. Accumulating the declared numbers drifts, and the
    subtitle leaves before the actor stops speaking.
    """

    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        episode = build(root, CUT_LIST)
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        declared = [cut.end - cut.start for cut in cuts]
        measured = [span + 0.04 for span in declared]

        drifting = _subtitle_cues(cuts, declared)
        真實 = _subtitle_cues(cuts, measured)
        require(len(真實) == 1, f"應有一條字幕，實際 {len(真實)}")
        require(
            真實[0][0] > drifting[0][0],
            "分段比聲明更長時，後面的字幕必須相應後移",
        )
        require(
            abs(真實[0][0] - (drifting[0][0] + 0.04)) < 1e-6,
            "位移必須等於前面各段的實測差之和",
        )


def check_shot_match() -> None:
    """A declared correction is applied; an undeclared one never is.

    Generated shots drift a stop apart, so the join reads as a mistake. The
    correction has to be visible in the document — a tool that measured clips
    and adjusted them on its own would be changing pictures nobody could review.
    """

    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        episode = build(root, CUT_LIST)
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        require(_shot_match_filter(cuts[0]) == "", "沒寫畫面的段不得被改動")

        listed = CUT_LIST.replace(
            "- 聲音：保留原聲\n- 字幕：無",
            "- 聲音：保留原聲\n- 畫面：亮度 +0.06；色溫 -6\n- 字幕：無", 1)
        (episode / "剪輯單.md").write_text(listed, encoding="utf-8")
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        chain = _shot_match_filter(cuts[0])
        require("brightness=0.06" in chain, f"亮度沒進濾鏡鏈: {chain}")
        require("colorbalance" in chain and "rm=-0.06" in chain, f"色溫沒進濾鏡鏈: {chain}")

        # ffmpeg 的 eq 只接受 0..3 的飽和度；負數在文檔裏通過、渲染時才炸。
        negative = CUT_LIST.replace(
            "- 聲音：保留原聲\n- 字幕：無",
            "- 聲音：保留原聲\n- 畫面：飽和 -1.5\n- 字幕：無", 1)
        (episode / "剪輯單.md").write_text(negative, encoding="utf-8")
        try:
            parse_cut_list(episode / "剪輯單.md")
        except EditError as error:
            require("超出允許範圍" in str(error), f"負飽和度報錯不對: {error}")
        else:
            raise AssertionError("飽和 -1.5 應當被拒絕——ffmpeg 不接受負飽和度")

        # 超出範圍是重新調色，不是接鏡，必須擋住。
        wild = CUT_LIST.replace(
            "- 聲音：保留原聲\n- 字幕：無",
            "- 聲音：保留原聲\n- 畫面：亮度 +0.9\n- 字幕：無", 1)
        (episode / "剪輯單.md").write_text(wild, encoding="utf-8")
        try:
            parse_cut_list(episode / "剪輯單.md")
        except EditError as error:
            require("超出允許範圍" in str(error), f"越界報錯不對: {error}")
        else:
            raise AssertionError("亮度 +0.9 應當被拒絕")

        # 寫了內容卻沒有可執行項，是寫錯了，不能靜默當成不校正。
        vague = CUT_LIST.replace(
            "- 聲音：保留原聲\n- 字幕：無",
            "- 聲音：保留原聲\n- 畫面：調暖一點\n- 字幕：無", 1)
        (episode / "剪輯單.md").write_text(vague, encoding="utf-8")
        try:
            parse_cut_list(episode / "剪輯單.md")
        except EditError as error:
            require("沒有可執行的項" in str(error), f"含混報錯不對: {error}")
        else:
            raise AssertionError("「調暖一點」應當被拒絕")


def check_multi_subtitle() -> None:
    """A shot can carry several lines, and all of them must reach the screen.

    The exchange "就是什麼 / 就是少了點東西 / 少了什麼" is one over-shoulder shot.
    A cut list that holds only one subtitle per cut silently drops the other
    two: the film plays lines that never appear, and nothing reports it.
    """

    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        episode = build(root, CUT_LIST)
        (episode / "劇本.md").write_text(
            SCREENPLAY + "\n江晨：就是什麼。\n江晨：就是少了點東西。\n江晨：少了什麼。\n",
            encoding="utf-8",
        )
        multi = CUT_LIST.replace(
            "- 字幕：這條路我自己走",
            "- 字幕 1：0.10-0.60 就是什麼\n"
            "- 字幕 2：0.80-1.40 就是少了點東西\n"
            "- 字幕 3：1.50-1.90 少了什麼",
        )
        (episode / "剪輯單.md").write_text(multi, encoding="utf-8")
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        require(len(cuts[1].subtitles) == 3, f"三句應全部解析，實際 {len(cuts[1].subtitles)}")
        require(cuts[1].subtitles[2][2] == "少了什麼", "字幕順序錯了")
        require(not check_cuts(episode, cuts, root, probe=False), "三句合法字幕不該報錯")
        cues = _subtitle_cues(cuts, [cut.end - cut.start for cut in cuts])
        require(len(cues) == 3, f"三句應各自成為一條 cue，實際 {len(cues)}")

        # 編號必須連續：跳號意味着有一句被漏掉了。
        gap = CUT_LIST.replace(
            "- 字幕：這條路我自己走",
            "- 字幕 1：0.10-0.60 就是什麼\n- 字幕 3：1.50-1.90 少了什麼",
        )
        (episode / "剪輯單.md").write_text(gap, encoding="utf-8")
        try:
            parse_cut_list(episode / "剪輯單.md")
        except EditError as error:
            require("連續" in str(error), f"跳號報錯不對: {error}")
        else:
            raise AssertionError("字幕編號跳號應當被拒絕")

        # 兩句不能同時在屏上。
        overlap = CUT_LIST.replace(
            "- 字幕：這條路我自己走",
            "- 字幕 1：0.10-1.00 就是什麼\n- 字幕 2：0.80-1.40 就是少了點東西",
        )
        (episode / "剪輯單.md").write_text(overlap, encoding="utf-8")
        try:
            parse_cut_list(episode / "剪輯單.md")
        except EditError as error:
            require("重疊" in str(error), f"重疊報錯不對: {error}")
        else:
            raise AssertionError("字幕時間重疊應當被拒絕")

        # 多句時每句必須自帶時間，否則無從擺放。
        untimed = CUT_LIST.replace(
            "- 字幕：這條路我自己走",
            "- 字幕 1：就是什麼\n- 字幕 2：0.80-1.40 就是少了點東西",
        )
        (episode / "剪輯單.md").write_text(untimed, encoding="utf-8")
        try:
            parse_cut_list(episode / "剪輯單.md")
        except EditError as error:
            require("各自帶時間" in str(error), f"缺時間報錯不對: {error}")
        else:
            raise AssertionError("多句字幕缺時間應當被拒絕")


def check_stale_window() -> None:
    """Regenerating a shot invalidates every subtitle window bound to it.

    The windows were reverse-engineered from the old take's audio. Nothing else
    notices the change: the numbers stay in range, the render still succeeds,
    and the subtitle appears at a moment when nobody is speaking.
    """

    import os
    import time

    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        # Anchored on the field, not on the line's wording: the fixture's dialogue
        # is illustrative and gets rewritten, and a test that breaks when an
        # example changes is a test nobody trusts.
        timed = re.sub(
            r"^(- 字幕：(?!無).+)$",
            r"\1\n- 字幕時間：0.30-1.60",
            CUT_LIST,
            count=1,
            flags=re.MULTILINE,
        )
        require(timed != CUT_LIST, "夾具裏應當有一條帶臺詞的字幕")
        episode = build(root, timed)
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        require(
            not check_cuts(episode, cuts, root, probe=False),
            "素材不比剪輯單新時不該報陳舊",
        )

        media = episode / "media" / "011.mp4"
        listing = episode / "剪輯單.md"
        newer = listing.stat().st_mtime + 60
        os.utime(media, (newer, newer))
        findings = check_cuts(episode, cuts, root, probe=False)
        require(
            any("素材比剪輯單新" in item for item in findings),
            f"重出後的陳舊字幕時間沒抓到: {findings}",
        )

        # 改過剪輯單之後就不再報——那正是「重測並改」的動作。
        time.sleep(0.01)
        listing.write_text(timed, encoding="utf-8")
        later = newer + 60
        os.utime(listing, (later, later))
        _, cuts, _ = parse_cut_list(listing)
        require(
            not any("素材比剪輯單新" in item for item in check_cuts(episode, cuts, root, probe=False)),
            "改過剪輯單之後不該繼續報陳舊",
        )


def check_ass_escaping() -> None:
    """A quoted line keeps every character it had in 劇本.md.

    `{`…`}` is an override block in ASS: unescaped, libass drops the braces and
    everything between them, on screen, with no error anywhere. EDT-05 exists to
    keep the burned text equal to the screenplay's character for character.
    """

    line = "他念出來：{姓名}，請簽字。"
    escaped = _ass_text(line)
    require("\\{" in escaped and "\\}" in escaped, f"花括號沒有轉義: {escaped}")
    require("姓名" in escaped, "轉義把字弄丟了")
    ass = _build_ass([(1.0, 2.0, line)], 1080, 1920)
    dialogue = [row for row in ass.splitlines() if row.startswith("Dialogue")][0]
    require(dialogue.endswith(escaped), f"Dialogue 行沒有用轉義後的正文: {dialogue}")
    require(
        _ass_text("反斜槓 \\N 不是換行").count("\\\\") == 1,
        "反斜槓沒有轉義，\\N 會被當成換行",
    )


def check_remotion_sources_all_shipped() -> None:
    """The sync list is a whitelist; a file left out of it is missing at render.

    Nothing else notices until someone has already paid for that render.
    """

    # `as_posix`, because the whitelist is written with forward slashes and
    # `relative_to` yields backslashes on Windows.
    on_disk = {
        path.relative_to(REMOTION_SOURCE).as_posix()
        for path in REMOTION_SOURCE.rglob("*")
        if path.is_file()
        and path.suffix in {".ts", ".tsx", ".json"}
        and "node_modules" not in path.parts
    }
    listed = set(REMOTION_SOURCE_FILES)
    require(not (on_disk - listed), f"Remotion 源文件沒進同步清單: {sorted(on_disk - listed)}")
    require(not (listed - on_disk), f"同步清單裏有不存在的文件: {sorted(listed - on_disk)}")


def check_remotion_concurrency_is_capped() -> None:
    """Remotion defaults to one browser per core, each holding a full frame."""

    require(DEFAULT_REMOTION_CONCURRENCY >= 1, "併發上限必須是正數")
    source = Path(__file__).resolve().with_name("edit_tool.py").read_text(encoding="utf-8")
    require("--concurrency=" in source, "render 必須顯式傳 --concurrency，不能用 Remotion 的默認值")


def check_grain_is_a_delivery_wide_decision() -> None:
    """Grain is declared once for the film, and refused when it is not grain.

    Per cut it would become one more thing that differs between segments, which
    is the defect it exists to cover.
    """

    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        episode = build(root, CUT_LIST)
        path = episode / "剪輯單.md"
        baseline = path.read_text(encoding="utf-8")

        delivery, _, _ = parse_cut_list(path)
        require(delivery.grain is None, "沒聲明顆粒時應當是 None")

        anchor = "- 交付響度："
        require(anchor in baseline, "夾具裏應當有交付響度那一行")
        path.write_text(baseline.replace(anchor, "- 顆粒：6\n" + anchor, 1), encoding="utf-8")
        delivery, _, _ = parse_cut_list(path)
        require(delivery.grain == 6.0, f"顆粒沒有解析出來: {delivery.grain}")

        path.write_text(baseline.replace(anchor, "- 顆粒：無\n" + anchor, 1), encoding="utf-8")
        delivery, _, _ = parse_cut_list(path)
        require(delivery.grain is None, "「無」應當解析成不加顆粒")

        path.write_text(baseline.replace(anchor, "- 顆粒：80\n" + anchor, 1), encoding="utf-8")
        try:
            parse_cut_list(path)
        except EditError as error:
            require("超出" in str(error), f"越界報錯沒說清: {error}")
        else:
            raise AssertionError("顆粒 80 應當被拒絕")


def check_missing_shots_are_reported() -> None:
    """A shot absent from the film must be absent on purpose.

    Absence is invisible in a finished film — nobody watching can tell that an
    episode's opening seven shots were never made. The only place it can be
    caught is here, against the document that lists them.
    """

    known = {f"MOTION-EP006-{i:03d}" for i in range(1, 5)}

    class Stub:
        def __init__(self, motion): self.motion = motion

    used = [Stub("MOTION-EP006-003"), Stub("MOTION-EP006-004")]
    findings = _unaccounted_shots(known, used, [])
    require(findings, "少了兩鏡卻沒有任何 finding")
    require("001" in findings[0] and "002" in findings[0], f"沒點名缺的鏡頭: {findings}")

    excused = _unaccounted_shots(
        known, used, ["MOTION-EP006-001（理由：質量不可用）", "MOTION-EP006-002（理由：文件缺失）"]
    )
    require(not excused, f"寫進未採用的鏡頭不該再報: {excused}")

    require(not _unaccounted_shots(known, [Stub(m) for m in known], []), "全採用時不該報")


def main() -> int:
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        episode = build(root, CUT_LIST)
        delivery, cuts, unused = parse_cut_list(episode / "剪輯單.md")
        require(delivery.target_seconds == 5.0, "目標時長沒有解析出來")
        require(delivery.loudness_lufs == -16.0, "交付響度沒有解析出來")
        require(len(cuts) == 2, f"應解析出 2 段，實際 {len(cuts)}")
        require(len(unused) == 1, "未採用鏡頭沒有解析出來")
        require(cuts[1].subtitles[0][2] == "這條路我自己走", "字幕文字沒有解析出來")

        clean = check_cuts(episode, cuts, root, probe=False)
        require(not clean, f"完好的剪輯單不該有 findings: {clean}")

        # 出點 - 入點 與聲明時長不符必須抓到。
        drifted = CUT_LIST.replace("- 時長：3.00", "- 時長：2.50")
        (episode / "剪輯單.md").write_text(drifted, encoding="utf-8")
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        findings = check_cuts(episode, cuts, root, probe=False)
        require(any("與「時長" in item for item in findings), f"時長漂移沒抓到: {findings}")

        # 字幕必須能在劇本里找到原文；轉寫猜出來的字不行。
        invented = CUT_LIST.replace("字幕：這條路我自己走", "字幕：這條陸我自己走")
        (episode / "剪輯單.md").write_text(invented, encoding="utf-8")
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        findings = check_cuts(episode, cuts, root, probe=False)
        require(any("找不到原文" in item for item in findings), f"編造的字幕沒抓到: {findings}")

        # 未知 MOTION 必須抓到。
        unknown = CUT_LIST.replace("MOTION-EP001-011", "MOTION-EP001-099")
        (episode / "剪輯單.md").write_text(unknown, encoding="utf-8")
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        findings = check_cuts(episode, cuts, root, probe=False)
        require(any("不在《視頻提示詞.md》中" in item for item in findings), f"未知 MOTION 沒抓到: {findings}")

        # 素材缺失必須抓到。
        (episode / "media" / "011.mp4").unlink()
        (episode / "剪輯單.md").write_text(CUT_LIST, encoding="utf-8")
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        findings = check_cuts(episode, cuts, root, probe=False)
        require(any("素材不存在" in item for item in findings), f"缺素材沒抓到: {findings}")

        # 同一素材上的兩段不得重疊。
        overlapping = CUT_LIST.replace(
            "- 來源：MOTION-EP001-011 · media/011.mp4", "- 來源：MOTION-EP001-011 · media/010.mp4"
        ).replace("- 入點：0.00", "- 入點：1.00").replace("- 出點：2.00", "- 出點：3.00")
        (episode / "media" / "011.mp4").write_bytes(b"")
        (episode / "剪輯單.md").write_text(overlapping, encoding="utf-8")
        _, cuts, _ = parse_cut_list(episode / "剪輯單.md")
        findings = check_cuts(episode, cuts, root, probe=False)
        require(any("區間重疊" in item for item in findings), f"同源重疊沒抓到: {findings}")

        # 缺字段是文檔缺陷，報出來而不是崩掉。
        (episode / "剪輯單.md").write_text(
            CUT_LIST.replace("- 出點：3.60\n", ""), encoding="utf-8"
        )
        try:
            parse_cut_list(episode / "剪輯單.md")
        except EditError as error:
            require("出點" in str(error), f"缺字段的報錯沒點名字段: {error}")
        else:
            raise AssertionError("缺「出點」應當報錯")

    check_subtitle_geometry()
    check_subtitle_timing()
    check_shot_match()
    check_ass_escaping()
    check_multi_subtitle()
    check_stale_window()
    check_missing_shots_are_reported()
    check_grain_is_a_delivery_wide_decision()
    check_remotion_sources_all_shipped()
    check_remotion_concurrency_is_capped()
    print("short-drama-edit self-tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
