#!/usr/bin/env python3
"""一次性修補 skill/ markdown 的轉義殘骸。

背景：早期批次匯入流程的 YAML frontmatter 解析／換行處理不當，在檔案中留下
轉義殘骸：行尾反斜線、被轉義的標點（\\# \\* 等）、降級 frontmatter 的孤立
``---`` 開欄、被併入 description 值的獨立鍵行。本腳本掃描 markdown、逐檔重寫。

保護區（逐字保留，不做任何變更）：
- ``` 圍欄（整行，含語言標記）
- 行內程式碼 `` `…` ``（同一行內成對的 backtick run，長度須相等）

修補（僅施加於保護區之外）：
- 行尾反斜線：行尾 1–2 個 `` \\ `` 移除
- 轉義標點：`` \\# \\* \\_ \\[ \\] \\~ \\" \\. \\\\ `` 還原
- LaTeX（如 `` $\\rightarrow$ ``）不在標點集，自然保留
- 降級 frontmatter：fm 閉欄後的孤立 `` --- `` 開欄行移除
- 被併行的 fm 鍵：description 值內 `` \\"\\ version: 3\\" `` 類殘骸拆回獨立行；
  折疊純量殘骸 `` "&gt;\\ `` 前綴移除
- 降級舊鍵殘骸（r1 P2）：fm 閉欄後的 `` ## name: …``／`` namespace: …`` 等
  舊 frontmatter 鍵行移除

用法：
  python3 tools/repair_skill_escapes.py                  # dry-run：列出將修改的檔
  python3 tools/repair_skill_escapes.py --apply          # 寫入預設範圍 skill/**/*.md
  python3 tools/repair_skill_escapes.py --apply FILE ... # 寫入指定檔
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sys

# 行尾 1–2 個反斜線（匯入器把換行轉成續行符的殘骸）
EOL_RE = re.compile(r"\\{1,2}$")
# 轉義標點（含 \\ 本身）；刻意不含字母 → LaTeX 命令不受影響
UNESC_RE = re.compile(r"\\([#*_\[\]~\".\\])")
# 圍欄整行
FENCE_RE = re.compile(r"^```.*$", re.M)
# frontmatter：開欄、內容、閉欄
FM_RE = re.compile(r"^---[ \t]*\n(.*?\n)---[ \t]*\n", re.S)
# 行內程式碼：同一行內成對且等長的 backtick run（\` 跳脫的反引號不算 span）
INLINE_RE = re.compile(r"(?<!\\)(`+)(.*?)\1")
MASK = "\x00"

# description 值被併入下一個鍵：`"…"\ version: 3"` → 拆回兩行
MERGED_KEY_RE = re.compile(r'^(description: ".*?")\s*\\\s*([A-Za-z][\w-]*): (.*)"$', re.M)
# 折疊純量殘骸：`"&gt;\ 創作…` → `"創作…`
FOLDED_DESC_RE = re.compile(r'^description: "&gt;[\\\s]+', re.M)
# fm 後的降級舊鍵殘骸：`## name: …`／`namespace: …` 等獨立行（r1 P2）
DEBRIS_KEY_RE = re.compile(r"^(?:#{1,6}\s+)?(?:name|namespace|title|description|version):\s")


def unescape_line(line: str) -> str:
    """單行：先剥行尾反斜線，再還原轉義標點。"""
    line = EOL_RE.sub("", line)
    return UNESC_RE.sub(r"\1", line)


def transform_segment(seg: str) -> str:
    """圍欄外區段：行內程式碼先遮罩，修補後還原。"""
    out = []
    for line in seg.split("\n"):
        spans = []

        def _mask(m: re.Match) -> str:
            spans.append(m.group(0))
            return MASK + str(len(spans) - 1) + MASK

        line = INLINE_RE.sub(_mask, line)
        line = unescape_line(line)
        line = re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], line)
        out.append(line)
    return "\n".join(out)


def transform(text: str) -> str:
    """圍欄感知：圍欄兩兩配對（open/close），圍欄內與圍欄行原文逐字保留。

    圍欄數為奇數時，最後一個圍欄視為未閉欄，其後內容一律保留不修。"""
    fences = list(FENCE_RE.finditer(text))
    pieces, last = [], 0
    for i, m in enumerate(fences):
        gap = text[last:m.start()]
        if i % 2 == 0:  # 開欄：其前區段在圍欄外
            pieces.append(transform_segment(gap))
        else:           # 閉欄：其前為圍欄內容，原文保留
            pieces.append(gap)
        pieces.append(m.group(0))
        last = m.end()
    tail = text[last:]
    if len(fences) % 2 == 0:
        pieces.append(transform_segment(tail))
    else:
        pieces.append(tail)
    return "".join(pieces)


def drop_demoted_frontmatter(text: str) -> str:
    """fm 閉欄後的孤立 `` --- `` 開欄（被降級的舊 frontmatter）移除。

    無孤立開欄時原樣保留（含 fm 後的空行）。"""
    m = FM_RE.match(text)
    if not m:
        return text
    probe = text[m.end():].lstrip("\n")
    if not probe.startswith("---\n"):
        return text
    while probe.startswith("---\n"):
        probe = probe[4:].lstrip("\n")
    return text[:m.end()] + probe


def fix_merged_frontmatter(text: str) -> str:
    """僅在 fm 區段內：拆回被併行的鍵、移除折疊純量殘骸。"""
    m = FM_RE.match(text)
    if not m:
        return text
    fm = m.group(0)
    fm = MERGED_KEY_RE.sub(lambda x: f'{x.group(1)}\n{x.group(2)}: {x.group(3)}', fm)
    fm = FOLDED_DESC_RE.sub('description: "', fm)
    return fm + text[m.end():]


def drop_demoted_old_keys(text: str) -> str:
    """fm 閉欄後的降級舊 frontmatter 鍵行（``## name: …``／``namespace: …`` 等）
    移除；鍵行間的空行收合為 fm 與正文之間恰一空行。

    僅處理 fm 閉欄後的連續殘骸區；正文深處的同名鍵行（表格欄、說明文字）
    不受影響。無殘骸時原樣保留。"""
    m = FM_RE.match(text)
    if not m:
        return text
    lines = text[m.end():].split("\n")
    removed = False
    i = 0
    while i < len(lines):
        if DEBRIS_KEY_RE.match(lines[i]):
            removed = True
            i += 1
            continue
        if not lines[i].strip() and removed:
            i += 1  # 殘骸區內的空行一併吞掉
            continue
        break  # 首個非殘骸內容行（或未移除任何鍵時的首行）——停
    if not removed:
        return text
    body = "\n".join(lines[i:])
    return text[:m.end()] + ("\n" + body if body else "")


def repair_text(text: str) -> str:
    # 順序：先移除降級舊鍵行（會讓其後的孤立 `` --- `` 開欄露出），再移除該開欄
    return drop_demoted_frontmatter(
        drop_demoted_old_keys(fix_merged_frontmatter(transform(text))))


def default_targets() -> list[str]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return sorted(glob.glob(os.path.join(root, "skill", "**", "*.md"), recursive=True))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="修補 skill markdown 的轉義殘骸")
    ap.add_argument("--apply", action="store_true", help="寫入（預設 dry-run）")
    ap.add_argument("paths", nargs="*", help="限定檔案（預設 skill/**/*.md）")
    args = ap.parse_args(argv)
    targets = args.paths or default_targets()
    changed = 0
    for f in targets:
        with open(f, encoding="utf-8") as fh:
            t = fh.read()
        t2 = repair_text(t)
        if t2 == t:
            continue
        changed += 1
        if args.apply:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(t2)
            print("repaired:", f)
        else:
            print("would repair:", f)
    print(f"{'repaired' if args.apply else 'would repair'}: {changed}/{len(targets)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
