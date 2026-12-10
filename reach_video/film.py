"""Studio 成片合成：把各鏡影片依分鏡順序串成一支成片（可選轉場、旁白、環境底噪）。

規格沿用 11/22 夜市片（deploy/chain_run.py）：
  H.264 CRF18 preset slow、yuv420p、24fps、依比例定解析度（16:9 → 1280x720）、
  AAC 192k／48kHz stereo、loudnorm I=-16 TP=-1.5 LRA=11、尾段音訊淡出 1.2s。
修正：loudnorm 會把取樣率拉高，最後補 aresample=48000。

build_args() 為純函式（不碰檔案系統），方便單元測試；run() 才實際呼叫 ffmpeg。
"""
from __future__ import annotations

import subprocess
import uuid
from pathlib import Path
from typing import Callable

SIZES = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (1080, 1080), "4:3": (960, 720)}
TRANSITIONS = ("cut", "fade", "dissolve", "fadeblack")
ORIG_VOL = {"keep": 1.0, "duck": 0.3, "mute": 0.0}
FPS = 24
SR = 48000
FADE_OUT = 1.2


def normalize_opts(body: dict | None, has_narration: bool) -> dict:
    body = body or {}
    trans = body.get("transition") if body.get("transition") in TRANSITIONS else "cut"
    try:
        tdur = min(2.0, max(0.1, float(body.get("tdur") or 0.5)))
    except (TypeError, ValueError):
        tdur = 0.5
    narration = bool(body.get("narration", True)) and has_narration
    orig = body.get("orig") if body.get("orig") in ORIG_VOL else ("duck" if narration else "keep")
    return {"transition": trans, "tdur": tdur, "narration": narration, "orig": orig,
            "ambience": bool(body.get("ambience", True))}


def build_args(ffmpeg: str, items: list[dict], size: tuple[int, int], opts: dict,
               narration: Path | None, out: Path) -> tuple[list[str], float]:
    """items: [{path, dur(要用的秒數), audio(bool)}]，依播放順序。回傳 (ffmpeg 參數, 成片秒數)。"""
    if not items:
        raise ValueError("沒有可合成的影片")
    W, H = size
    n = len(items)
    trans, tdur = opts["transition"], opts["tdur"]
    xfade = trans != "cut" and n > 1
    if xfade:
        tdur = min(tdur, min(it["dur"] for it in items) / 2)
    total = sum(it["dur"] for it in items) - (tdur * (n - 1) if xfade else 0.0)

    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for it in items:
        args += ["-i", str(it["path"])]
    idx = n
    fc: list[str] = []
    ovol = ORIG_VOL[opts["orig"]]
    for i, it in enumerate(items):
        d = f"{it['dur']:.3f}"
        fc.append(f"[{i}:v]trim=0:{d},setpts=PTS-STARTPTS,"
                  f"scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,"
                  f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS},format=yuv420p[v{i}]")
        if it["audio"]:
            fc.append(f"[{i}:a]atrim=0:{d},asetpts=PTS-STARTPTS,aresample={SR},"
                      f"aformat=channel_layouts=stereo,apad,atrim=0:{d},volume={ovol:.2f}[a{i}]")
        else:  # 沒音軌的片段補靜音，concat/xfade 才對得齊
            args += ["-f", "lavfi", "-t", d, "-i", f"anullsrc=r={SR}:cl=stereo"]
            fc.append(f"[{idx}:a]aformat=channel_layouts=stereo[a{i}]")
            idx += 1
    if not xfade:
        fc.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vo][ao]")
    else:
        pv, pa, off = "v0", "a0", 0.0
        for i in range(1, n):
            off += items[i - 1]["dur"] - tdur
            ov, oa = ("vo", "ao") if i == n - 1 else (f"vx{i}", f"ax{i}")
            fc.append(f"[{pv}][v{i}]xfade=transition={trans}:duration={tdur:.3f}:offset={off:.3f}[{ov}]")
            fc.append(f"[{pa}][a{i}]acrossfade=d={tdur:.3f}[{oa}]")
            pv, pa = ov, oa

    mix = ["[ao]"]
    if opts["narration"] and narration is not None:
        args += ["-i", str(narration)]
        fc.append(f"[{idx}:a]aresample={SR},aformat=channel_layouts=stereo,adelay=300|300,"
                  f"atrim=0:{total:.3f}[nar]")
        mix.append("[nar]")
        idx += 1
    if opts["ambience"]:
        args += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", f"anoisesrc=color=pink:sample_rate={SR}"]
        fc.append(f"[{idx}:a]highpass=f=200,lowpass=f=3200,volume=0.12,aformat=channel_layouts=stereo[amb]")
        mix.append("[amb]")
        idx += 1
    pre = (f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:dropout_transition=0:normalize=0,"
           if len(mix) > 1 else "[ao]")
    fst = max(0.0, total - FADE_OUT)
    fc.append(f"{pre}loudnorm=I=-16:TP=-1.5:LRA=11,aresample={SR},aformat=sample_fmts=fltp:channel_layouts=stereo,"
              f"afade=t=out:st={fst:.3f}:d={FADE_OUT}[am]")
    args += ["-filter_complex", ";".join(fc), "-map", "[vo]", "-map", "[am]",
             "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
             "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-movflags", "+faststart", str(out)]
    return args, total


def run(mdir: Path, shots: list[dict], ratio: str, opts: dict, narration_file: str | None,
        ffmpeg: str, probe: Callable[[Path], tuple[float, bool, tuple[int, int]]],
        name_ok: Callable[[str], bool]) -> dict:
    """shots 依順序，每項需有 video（檔名）與 duration_seconds。失敗丟 RuntimeError。"""
    missing = [s["id"] for s in shots if not s.get("video")]
    if missing:
        raise RuntimeError("以下分鏡還沒有影片：" + "、".join(missing))
    items, warnings = [], []
    for s in shots:
        f = str(s["video"])
        p = mdir / f
        if not name_ok(f) or not p.is_file():
            raise RuntimeError(f"{s['id']} 的影片檔不存在")
        fdur, has_a, _ = probe(p)
        want = float(s.get("duration_seconds") or fdur or 5)
        use = min(fdur, want) if fdur > 0 else want
        if fdur and fdur + 0.05 < want:
            warnings.append(f"{s['id']} 影片只有 {fdur:.1f}s（分鏡設定 {want:.1f}s）")
        items.append({"path": p, "dur": max(0.5, use), "audio": has_a})
    nar = None
    if opts["narration"] and narration_file and name_ok(narration_file) and (mdir / narration_file).is_file():
        nar = mdir / narration_file
    elif opts["narration"]:
        opts = {**opts, "narration": False}
        warnings.append("找不到旁白音檔，已略過旁白")
    size = SIZES.get(ratio, SIZES["16:9"])
    name = f"film-{uuid.uuid4().hex[:6]}.mp4"
    args, total = build_args(ffmpeg, items, size, opts, nar, mdir / name)
    if nar is not None:
        ndur, _, _ = probe(nar)
        if ndur > total - 0.3:
            warnings.append(f"旁白 {ndur:.1f}s 比成片 {total:.1f}s 長，超出部分已截掉")
    r = subprocess.run(args, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg 合成失敗：" + (r.stderr or "")[-300:])
    real, _, _ = probe(mdir / name)
    cover = name.replace(".mp4", "-cover.jpg")
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{min(3.0, real / 2):.2f}",
                    "-i", str(mdir / name), "-frames:v", "1", "-q:v", "2", str(mdir / cover)],
                   capture_output=True, timeout=60)
    return {"file": name, "cover": cover if (mdir / cover).is_file() else None,
            "duration": round(real, 2), "width": size[0], "height": size[1], "fps": FPS,
            "clips": len(items), "transition": opts["transition"], "narration": bool(nar is not None),
            "ambience": opts["ambience"], "orig": opts["orig"], "warnings": warnings}
