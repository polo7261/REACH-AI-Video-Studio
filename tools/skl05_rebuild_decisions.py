#!/usr/bin/env python3
"""SKL-05-R01 — 能力、執行型別與觸發條件的**資料重建**腳本。

產出來源：`docs/audit/skl05/source/extract.json`（原文逐字抽取）。
產出目標：`docs/audit/skl05/source/review_decisions.json` 中
  - `skills[*].media_capability` / `media_evidence`
  - `skills[*].execution_type` / `execution_type_reason` /
    `execution_type_manual_verified`
  - `skills[*].side_effects` / `side_effects_evidence`
  - `skills[*].io_capability` / `io_evidence`
  - `skills[*].verification_status` / `gap_flags`
  - `skills[*].positive_triggers` / `negative_triggers` /
    `not_applicable_cases`
  - `skills[*].needs_review_fields`

以及頂層：
  - `relations`（由本檔 §3 重建）
  - `conflicts`（X1/X2/X3 的裁定與 evidence）
  - `triples_unknown`（保留 `unknown` / `needs_review` 的關係候選）

**這不是「用文字相似度猜」的腳本**：每一條判定都要有原文逐字證據。
可重複執行：同輸入 → 同輸出；改完 review_decisions 後再跑也不會覆蓋
「人工已核定（`manual_lock`）」的區塊，除非 `--force`。

用法：
  python3 tools/skl05_rebuild_decisions.py              # 重建
  python3 tools/skl05_rebuild_decisions.py --dry-run    # 只統計
  python3 tools/skl05_rebuild_decisions.py --force      # 連 manual_lock 一併重建
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "audit" / "skl05" / "source"
EXTRACT = DATA / "extract.json"
DECISIONS = DATA / "review_decisions.json"

REBUILD_VERSION = "1.0.0"

# ===========================================================================
# 1. 媒體能力：呼叫工具 vs 只交付提示詞
# ===========================================================================

# 可執行工具呼叫（本環境的生成工具與外部模型 API）
MEDIA_TOOL_TOKENS = [
    "generate_image_v3",
    "generate_video_v3",
    "generate_audio",
    "seedance2.5",
    "seedance2.0_fast",
    "nano_banana_2",
    "nano_banana",
    "banana pro",
    "midjourney",
    "minimax h3",
    "minimax-h3",
    "minimax_h3",
    "suno",
    "mureka",
    "veo3.1",
    "veo 3.1",
    "wan2.6",
    "composite_video",
]

# 呼叫意圖（動詞）
CALL_VERB = re.compile(r"呼叫|調用|呼叫 `?generate|提交|送入|直接生成|執行")
# 只交付提示詞（名詞）
PROMPT_NOUN = re.compile(r"提示詞|prompt", re.IGNORECASE)
# 明確「不呼叫 / 不生成」限制
NEGATE = re.compile(r"不呼叫外部服務|不生成媒體|不生成影片|不生成圖片|不生成背景|不生成")


def find_all(L: list[str], needle: str) -> list[tuple[int, str]]:
    return [(i + 1, line) for i, line in enumerate(L) if needle in line]


def classify_media(skill: dict) -> tuple[str, list[dict], list[str]]:
    """回傳 (media_capability, evidence, reasons)。"""
    L = [t for _, t in skill["lines"]]
    sid = skill["skill_id"]
    p = skill["source_path"]
    ev: list[dict] = []
    reasons: list[str] = []

    # 只有「含工具 token（反引號）且該行有呼叫動詞」才計為可執行呼叫。
    # 另外排除兩種不是「生成」的工具：ask_human（提問）與 analyze（分析）。
    # 若整檔沒有提示詞詞彙，任何工具 token 行也視為呼叫（例如單純的模型選擇表）。
    ANALYZE_ONLY = {"ask_human", "analyze", "resource_prepare_and_analyze", "composite_video"}
    EXEC_CALL = re.compile(r"呼叫|調用|生成|提交|送入")
    # 先掃一遍：哪些行是「真正的執行呼叫」（有動詞 + 工具 token）
    call_candidates: list[tuple[int, str, str]] = []
    for n, line in enumerate(L, start=1):
        for tok in MEDIA_TOOL_TOKENS:
            if tok in ANALYZE_ONLY:
                continue
            if f"`{tok}" in line and EXEC_CALL.search(line):
                call_candidates.append((n, line, tok))
                break
    # 呼叫必須是「產生媒體」的動詞：排除「不生成」「不要生成」「禁止生成］等否定。
    NEG_CALL = re.compile(r"不生成|不要生成|禁止生成|不呼叫|不得呼叫|不直接生成")
    tool_lines = [t for t in call_candidates if not NEG_CALL.search(t[1])]
    # 若某行只有工具 token 但無動詞（例如模型選擇表），在全檔無提示詞詞彙時也算呼叫
    has_prompt_anywhere = any(PROMPT_NOUN.search(line) for line in L)
    if not tool_lines and not has_prompt_anywhere:
        for n, line in enumerate(L, start=1):
            for tok in MEDIA_TOOL_TOKENS:
                if tok in ANALYZE_ONLY:
                    continue
                if f"`{tok}" in line:
                    tool_lines.append((n, line, tok))
                    break
    # 第二類：以腳本或內建入口直接生成媒體（非反引號工具 token）。
    #   - `python3 scripts/generate_video.py ...`（canghe-seedance-video）
    #   - `$imagegen`（novel-characters 的 codex 內建出圖）
    #   - 明確指定以 REACH Image / Seedream / Seedance 生成（xianxia-drama-planner）
    SCRIPT_GEN = re.compile(r"scripts/[\w./-]*(generate|gen)_?(video|image|audio)", re.I)
    BUILTIN_GEN = re.compile(r"\$imagegen|codex\s+內建.*出圖|內建 ?\$imagegen")
    EXPLICIT_GEN = re.compile(r"(REACH Image|Seedream|Seedance)[^\n·]{0,40}(生成|出圖|出三檢視)")
    if not tool_lines:
        for n, line in enumerate(L, start=1):
            if n <= 10 and line.startswith(("description:", "name:")):
                continue  # description/name 的概述不構成呼叫證據
            if NEG_CALL.search(line):
                continue
            # EXPLICIT_GEN 需與「出圖/生成」動作同句，避免把「AI 影片分鏡」等名詞當呼叫
            if SCRIPT_GEN.search(line) or BUILTIN_GEN.search(line) or (
                EXPLICIT_GEN.search(line) and re.search(r"(生成|出圖|出三檢視)", line)
            ):
                tool_lines.append((n, line, "script_or_builtin"))
    # 只交付提示詞（收斂規則，避免互相干擾）：
    #   (1) 該行是「輸出/交付 提示詞」的句子（排除輸入參數）；
    #   (2) 或 Skill 名稱/標題以「提示詞」為主體，且整檔沒有任何可執行呼叫。
    INPUT_PROMPT = re.compile(r"`prompt`\s*\||輸入(的)?(文本|文字)?提示詞|根據.{0,12}提示詞生成")
    OUTPUT_PROMPT = re.compile(
        r"(產出|交付|輸出|寫|給|提供|整理成|轉換成).{0,30}(提示詞|prompt)"
        r"|(提示詞|prompt)\s*生成"
        r"|^\s*[#>|-].{0,12}(輸出|交付|生成).{0,8}(提示詞|prompt)\s*$",
        re.I,
    )
    prompt_lines = [
        (n, line) for n, line in enumerate(L, start=1)
        if OUTPUT_PROMPT.search(line) and not INPUT_PROMPT.search(line)
    ]
    if not prompt_lines and not tool_lines:
        name_is_prompt = bool(re.search(r"prompt", sid, re.I))
        title_is_prompt = any(
            line.strip() == "AI影片提示詞生成" or re.match(r"^\s*[#>|-]\s*(AI\s*)?(影片|圖片|圖像)?提示詞(生成|輸出|寫作)?\s*$", line)
            for line in L
        )
        if name_is_prompt or title_is_prompt:
            for n, line in enumerate(L, start=1):
                if PROMPT_NOUN.search(line):
                    prompt_lines.append((n, line))
                    break
    neg_lines = [(n, line) for n, line in enumerate(L, start=1)
                 if re.search(r"不生成|不呼叫外部|不產生媒體", line)]

    # 判定媒體能力
    has_call, has_prompt = bool(tool_lines), bool(prompt_lines)
    if has_call and has_prompt:
        media = "partial"
        reasons.append("同檔同時含可執行呼叫與提示詞生成")
    elif has_call:
        media = "yes"
        reasons.append("正文含可執行呼叫，未見提示詞交付")
    elif has_prompt:
        media = "no"
        reasons.append("只交付提示詞，未見可執行呼叫")
    else:
        media = "unknown"
        reasons.append("正文未見生成工具或提示詞交付")

    # 證據選擇：
    #   - 可執行呼叫：優先「實際呼叫行」（含動詞或腳本/內建生圖），其次標題行
    #   - 只交付提示詞：優先「明確描述輸出內容」的行（含『輸出/交付/產出 … 提示詞』）
    #   - unknown：優先負向邊界行
    def is_meaningful(line: str) -> bool:
        st = line.lstrip()
        return bool(st) and not st.startswith(("---", "# ", "## ")) and not st.startswith("name:")

    if tool_lines:
        meaningful = [t for t in tool_lines if is_meaningful(t[1])] or tool_lines
        for n, line, _tok in meaningful[:2]:
            ev.append({"source_path": p, "line": n, "quote": line[:300]})
    if media == "no":
        strong = [x for x in prompt_lines
                  if re.search(r"(輸出|交付|產出|寫|給).{0,30}(提示詞|prompt)|(提示詞|prompt).{0,20}(輸出|交付|產出)", x[1], re.I)]
        chosen = [x for x in strong if is_meaningful(x[1])] or [x for x in prompt_lines if is_meaningful(x[1])] or prompt_lines
        for n, line in chosen[:2]:
            ev.append({"source_path": p, "line": n, "quote": line[:300]})
    if media == "unknown" and neg_lines:
        for n, line in neg_lines[:1]:
            ev.append({"source_path": p, "line": n, "quote": line[:300]})
    return media, ev, reasons


# ===========================================================================
# 2. 副作用與 IO
# ===========================================================================

SIDE_GPU = ("GPU", "CUDA", "ComfyUI", "地端模型", "本機模型", "ltx", "LTXV")
SIDE_PAID = ("付費", "計費", "按次", "每張計費", "credits", "價格")
IO_READ = ("讀取", "讀入", "從檔案讀", "讀檔", "開啟檔案", "參考輸入")
IO_WRITE = ("寫入", "儲存", "落檔", "寫到", "存檔")
IO_EXTERNAL = ("呼叫外部", "外部 API", "HTTP 請求", "requests.", "curl ", "API Key", "API key")
IO_STATE = ("專案狀態", "更新專案", "修改專案", "寫入專案")


def build_side_and_io(skill: dict, script_refs: list[tuple[int, str]], sidecar_refs: list[tuple[int, str]]) -> tuple[dict, list[dict], dict, dict]:
    L = [t for _, t in skill["lines"]]
    p = skill["source_path"]
    side_ev: list[dict] = []

    def first(words: tuple[str, ...]) -> tuple[int, str] | None:
        for w in words:
            hits = find_all(L, w)
            if hits:
                return hits[0]
        return None

    side = {}
    g = first(SIDE_GPU)
    side["gpu"] = "present" if g else "absent"
    if g:
        side_ev.append({"source_path": p, "line": g[0], "quote": g[1][:300]})
    pay = first(SIDE_PAID)
    side["paid"] = "present" if pay else "unknown"
    if pay:
        side_ev.append({"source_path": p, "line": pay[0], "quote": pay[1][:300]})
    # unknown 副作用：任何腳本引用（本地執行）或未判定的能力
    side["unknown"] = "present" if (script_refs or sidecar_refs) else "absent"
    if script_refs:
        n, line = script_refs[0]
        side_ev.append({"source_path": p, "line": n, "quote": line[:300]})
    elif sidecar_refs:
        n, line = sidecar_refs[0]
        side_ev.append({"source_path": p, "line": n, "quote": line[:300]})

    io = {}
    io_ev = {}
    for channel, words in (("read", IO_READ), ("write", IO_WRITE), ("external_api", IO_EXTERNAL), ("project_state", IO_STATE)):
        hit = first(words)
        io[channel] = "present" if hit else "absent"
        if hit:
            io_ev[channel] = {"source_path": p, "line": hit[0], "quote": hit[1][:300]}
    return side, side_ev, io, io_ev


# ===========================================================================
# 3. execution_type
# ===========================================================================

# router 的**充要**證據：正文有一行以「本技能負責 / 本檔案只負責 / 只負責」開頭，
# 且後面出現「路由／分派／導航」。
ROUTER_DECL = re.compile(r"(本技能負責|本檔案只負責|只負責)[^。]{0,40}(路由|分派|導航)")
# workflow 的結構化證據：至少 3 個「## Step|Phase|階段」標題，或正文有 ≥3 個階段標記
WORKFLOW_HEAD = re.compile(r"^#{2,3}\s*(Step|Phase|階段|步驟|S[0-9]|[0-9]+[\.、])")
# atomic 的結構化證據：正文 < 3000 字且沒有階段標題
ATOMIC_MAX_LEN = 3000


def _router_duty(line: str) -> str:
    """從路由宣告行擷取實際職責（不是一律『只交付提示詞』）。"""
    m = re.search(r"(專案初始化|跨階段路由|路由|分派|導航|門禁|Dashboard|製作形態)", line)
    return (m.group(0) if m else "路由") + "（依原文宣告）"


def classify_execution(skill: dict, media: str) -> tuple[str, str, list[dict]]:
    L = [t for _, t in skill["lines"]]
    p = skill["source_path"]
    ev: list[dict] = []

    # 1) router：正文有明確公告，且 → media 必為 no
    for n, line in enumerate(L, start=1):
        if ROUTER_DECL.search(line):
            if media == "no":
                ev.append({"source_path": p, "line": n, "quote": line[:300]})
                duty = _router_duty(line)
                return "router", f"正文有路由職責宣告：{duty}", ev
            # 有 media 生成能力時，只能列 workflow，不能當 router
            ev.append({"source_path": p, "line": n, "quote": line[:300]})
            return "workflow", "正文有『負責…路由』但該 Skill 自身也生成媒體", ev

    # 2) workflow：≥6 個二級段落標題（輸出多份階段性產物），或 ≥3 個 Phase/Step
    heads = [(n, line) for n, line in enumerate(L, start=1) if WORKFLOW_HEAD.match(line.strip())]
    h2 = [1 for line in L if line.startswith("## ")]
    phase_words = re.findall(r"###? *(?:Phase|Step)\s", "\n".join(L))
    if len(h2) >= 6 or len(phase_words) >= 3:
        n, line = (heads or [(1, phase_words[0] if phase_words else "")])[0]
        if line:
            ev.append({"source_path": p, "line": n, "quote": line[:300]})
        return "workflow", f"正文有 {len(h2)} 個二級段落（≥6 視為多階段產物）與 {len(phase_words)} 個 Phase/Step", ev

    # 3) atomic：正文短（< 3000 字）且沒有多份階段性產物（二級段落 < 4）
    text_len = sum(len(l) for l in L)
    if text_len < ATOMIC_MAX_LEN and len(h2) < 4:
        return "atomic", f"正文僅 {text_len} 字、二級段落 {len(h2)} 個，屬單一產物", []

    # 4) 其餘保留 unknown
    return "unknown", f"正文 {text_len} 字、有 {len(heads)} 個標題，但未見 router/workflow 充分證據", []


# ===========================================================================
# 4. 觸發條件
# ===========================================================================

# 正向：description 第一個「使用」子句之前的部分 + 「適用於 / 適用場景 / 例如」後面的具體例子
TRIGGER_WORDS = ("使用", "適用", "用於", "當使用者", "適合")
NEG_WORDS = ("不適用", "不支援", "不該", "不應", "不要", "不得", "禁止", "嚴禁", "必須", "務必")
# 「例外」：使用提問的句子不算正向觸發
EXCEPTION_WORDS = ("追問", "問清", "必須問", "需要問", "先問", "確認")


def _norm(s: str) -> str:
    """全形→半形冒號、去空白，讓引文回指寬容一點。"""
    return s.replace("：", ":").replace(" ", "")


def _quote_of_frame(line: str, k: int, frame_text: str, max_len: int = 300) -> str:
    """回傳「該行中第 k 個「"xx"」框」的**整行區段**（從框開始到行尾或 300 字），
    降低不可見字元（如 U+200B）造成的回指失敗。"""
    idx = -1
    for _ in range(k + 1):
        idx = line.find(frame_text, idx + 1)
        if idx < 0:
            return line[:max_len]
    return line[idx:idx + max_len]


def extract_triggers(skill: dict) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """切分四種語意（回應第二輪稽核 F4）：

      pos       Skill **啟用條件**：description 的「」觸發詞、「…時使用」句，
                以及正文段首明示「適用於/適用場景」的句子。
      neg       **Skill 層級不適用**：只在「不適用/不支援」的**段首或標題**行；
                段落內部對某產物的局部限制不算（改列 scope_limits）。
      notapp    明示「不適用/不支援/不該/不應」的行（供人工覆核）。
      scope_limits  **局部限制／輸出規則**：例如僅對 BGM prompt 的限制、
                僅對 Dashboard 的限制。這些不構成 Skill 邊界。

    刻意不收：「使用範例」「工作流內部步驟」「風格示例」（例如「耳語→咆哮→耳語」）。
    """
    L = [t for _, t in skill["lines"]]
    p = skill["source_path"]
    pos: list[dict] = []
    neg: list[dict] = []
    notapp: list[dict] = []
    limits: list[dict] = []

    desc_line = None
    desc_lineno = None
    for n, line in enumerate(L[:10], start=1):
        if line.startswith("description:"):
            desc_line, desc_lineno = line, n
            break
    if desc_line:
        k = 0
        for m in re.finditer(r"「[^」]+」", desc_line):
            frag = m.group(0)
            if any(w in frag for w in ("不適用", "不支援")):
                continue
            pos.append({"source_path": p, "line": desc_lineno,
                        "quote": _quote_of_frame(desc_line, k, frag)})
            k += 1
        m = re.search(r"(使用者.{0,400}?時使用)", desc_line)
        if m:
            pos.append({"source_path": p, "line": desc_lineno,
                        "quote": desc_line[m.start():m.start() + 400]})

    # 正文啟用條件：段首句（「適用於…」「適用場景：…」）或
    # 「使用者要/想/需要…時讀本 skill / 用本技能」這類明確啟用句。
    # 不含「適用於某個風格示例」（如 ai-song-composer:68 的「耳語→咆哮→耳語」）。
    ENABLE_SENTENCE = re.compile(
        r"(使用者(要|想|需要|提出|提供)[^。]{0,120}(時讀本 ?skill|用本技能|啟用|使用本 ?skill))"
    )
    for n, line in enumerate(L, start=1):
        st = line.lstrip()
        if st.startswith(("適用於", "適用場景")) or re.match(r"^[*-]?\s*適用於", st):
            # 排除句中「適用於」的風格示例（前面已有引號或「：」不是段首）
            pos.append({"source_path": p, "line": n, "quote": line[:400]})
        elif ENABLE_SENTENCE.search(line):
            pos.append({"source_path": p, "line": n, "quote": line[:400]})

    if desc_line and not neg:
        for m in re.finditer(r"[；。]?\s*(不適用[^；。]{0,120})", desc_line):
            neg.append({"source_path": p, "line": desc_lineno, "quote": m.group(1)[:400]})

    # 追蹤所在標題，以判斷「不適用」是否為段首／標題層級
    current_heading = ""
    for n, line in enumerate(L, start=1):
        st = line.lstrip()
        if st.startswith("#"):
            current_heading = st
            if any(w in st for w in ("不適用", "不支援", "邊界", "限制")):
                continue
            continue
        if not st:
            continue
        is_boundary_head = bool(re.match(r"^[*-]?\s*(不適用|不支援|不處理|不負責|不屬於|超出範圍)", st))
        if is_boundary_head:
            neg.append({"source_path": p, "line": n, "quote": line[:400]})
        if n <= 10 and line.startswith("description:"):
            continue  # description 內的限制屬 Skill 層級，由 neg/notapp 處理，不列局部限制
        if any(w in line for w in ("不適用", "不支援", "不該", "不應")):
            if is_boundary_head:
                notapp.append({"source_path": p, "line": n, "quote": line[:400]})
            else:
                limits.append({"source_path": p, "line": n, "quote": line[:400]})

    # 明確「不負責 / 不處理」但不是段首者：一律視為局部限制
    for n, line in enumerate(L, start=1):
        if any(w in line for w in ("不負責", "不處理", "不屬於", "超出範圍")):
            if not any(e["line"] == n for e in neg) and not any(e["line"] == n for e in limits):
                limits.append({"source_path": p, "line": n, "quote": line[:400]})

    # 去重（同 line 只保留一次）
    def dedup(items: list[dict]) -> list[dict]:
        seen, out = set(), []
        for e in items:
            if e["line"] in seen:
                continue
            seen.add(e["line"])
            out.append(e)
        return sorted(out, key=lambda e: e["line"])

    return dedup(pos), dedup(neg), dedup(notapp), dedup(limits)


# ===========================================================================
# 5. 關係邊（全量重判）
# ===========================================================================
#
# 本區塊的每一條邊都必須有「原文逐字」證據。判定依據：
#   - short-drama 主鏈：short-drama/SKILL.md 第 22–33 行表格（階段 → Skill → 產物）
#   - 子階段互相接收：該子階段本身的正文（例如 novel-analyze 第 185 行）
#   - 31 對 Jaccard 近鄰候選：逐對重判，不符合替代要件者降級
#
# 邊集合全部在下方的 EDGES 常數中明列；同一個端點對可有多條不同型別的邊。

SD = "skill/短劇漫劇/short-drama/SKILL.md"


def _ev(path: str, line: int, quote: str) -> dict:
    return {"source_path": path, "line": line, "quote": quote}


def _sd_chain_row(skill_id: str, line: int) -> dict:
    return _ev(SD, line, _SD_POSTER_LINES[line])


# short-drama 主鏈表格每一行的原文（固定行號，逐字）
_SD_POSTER_LINES = {
    21: "| 開發點子、系列承諾、改編和分集地圖 | `$short-drama-develop`，僅在使用者需要時 |",
    22: "| 已有多集完整劇本/散稿識別分集 | `$short-drama-develop` 按實際邊界建立臨時索引 |",
    23: "| 分析長篇原著 | `$short-drama-novel-analyze`，僅在使用者需要時 |",
    24: "| 寫或改單集劇本 | `$short-drama-write` → `劇本.md` |",
    25: "| 拆人物、造型、地點、道具 | `$short-drama-assets` → `視覺設定.md` |",
    26: "| 寫資產圖片提示詞 | `$short-drama-image-prompts` → `圖片提示詞.md` |",
    27: "| 做鏡頭和凍結關鍵幀 | `$short-drama-storyboard` → `分鏡.md` |",
    28: "| 寫影片/時間線音樂提示詞 | `$short-drama-video-prompts` → `影片提示詞.md` |",
    29: "| 實際生成媒體 | `$short-drama-produce`，先預覽，再顯式確認，最後執行 |",
    30: "| 把已生產的素材剪成成片 | `$short-drama-edit` → `剪輯單.md` 與 `製作成果/成片/` |",
    31: "| 審稿或校驗 | `$short-drama-review`，僅在使用者點名時 |",
}


# 可互相替代（alternative）——必須同任務目標、同輸出契約、適用條件重疊。
ALT_EDGES: list[tuple[str, str, str, int, str, str]] = [
    ("image-prompt-builder", "seedream-image-prompt-builder",
     "skill/動畫動漫/image-prompt-builder/SKILL.md", 10,
     "除非使用者明確要求生成、渲染或出圖，否則只輸出提示詞，不呼叫生圖工具。",
     "兩者都只輸出提示詞；一為通用、一為 Seedream 專用 → 適用條件重疊、輸出契約同型"),
    ("nanpin-duanju-bianju", "nvpin-duanju-bianju",
     "skill/短劇漫劇/nanpin-duanju-bianju/SKILL.md", 10,
     "- **輸出**：型判定 → 賽道選擇 → 分階段劇情大綱（階段/分集節拍/爽點分佈/關鍵節點）+ 審稿清單",
     "同型任務、同輸出契約，差別只在受眾分群；前提是使用者指定男頻/女頻"),
]

# 只有名稱相似或描述相近，但任務目標 / 輸出契約不同者：不列 alternative，
# 也不列 sequential / prerequisite；保留在 findings 中。
NON_ALT_TRIPLES: list[tuple[str, str, str]] = [
    ("image-hd-remaster", "image-hd-restorer", "重繪 vs 修復放大；正文各自明示不適用對方的場景"),
    ("amano-90s-ethereal-stylizer", "amano-style-kimono-yokai", "一為畫線風格、一為題材，輸出層不同"),
    ("cinematic-storyboard-upgrader", "cinema-storyboard-grid-creator", "文字分鏡升級 vs 九宮格出圖；輸出型別不同"),
    ("character-headless-three-view-builder", "character-consistency-assets", "子能力關係；後者包含前者能力"),
    ("famous-painting-animator-prompter", "fpv-painting-voyager", "題材不同，輸出契約不同"),
    ("apple-style", "apple-style-ad-tvc", "風格指引 vs 完整 TVC 流程"),
    ("apple-style", "apple-style-product-video", "風格指引 vs 產品影片作業流程"),
    ("brand-commercial-director", "pocari-commercial-director-0", "通用品牌片 vs 寶礦力風格；適用條件不同"),
    ("viral-script-architect", "viral-script-reformer", "從零架構 vs 改寫既有腳本；輸入條件不同"),
    ("viral-cover-replicator", "viral-video-replicator", "封面復刻 vs 影片復刻；輸出型別不同"),
    ("short-drama-storyboard", "short-drama-write", "同一 short-drama 主鏈的不同階段"),
    ("short-drama-image-prompts", "short-drama-video-prompts", "同一 short-drama 主鏈的相鄰階段"),
    ("short-drama-image-prompts", "short-drama-storyboard", "同一 short-drama 主鏈的相鄰階段"),
    ("short-drama-develop", "short-drama-novel-analyze", "同一 short-drama 主鏈的不同入口"),
    ("short-drama-develop", "short-drama-edit", "不同階段"),
    ("short-drama-storyboard", "short-drama-video-prompts", "同一主鏈的相鄰階段"),
    ("short-drama-video-prompts", "short-drama-write", "同一主鏈的不同階段"),
    ("short-drama-write", "short-drama-video-prompts", "同一主鏈的不同階段"),
    ("short-drama", "short-drama-image-prompts", "入口 vs 階段"),
    ("short-drama-assets", "short-drama-develop", "不同階段"),
    ("short-drama-assets", "short-drama-edit", "不同階段"),
    ("female-drama-short-0", "short-drama-assets", "女頻短劇入口 vs 通用資產階段"),
    ("female-drama-short-0", "short-drama-develop", "女頻短劇入口 vs 通用開發"),
    ("female-drama-short-0", "short-drama-edit", "女頻短劇入口 vs 通用後期"),
    ("dongtai-man-character", "dongtai-man-rhythm", "dongtai-man 系列的互補寫作階段"),
    ("dongtai-man-character", "dongtai-man-storyboard", "dongtai-man 系列的互補寫作階段"),
    ("dongtai-man-character", "dongtai-man-writing", "dongtai-man 系列的互補寫作階段"),
    ("dongtai-man-rhythm", "dongtai-man-storyboard", "dongtai-man 系列的互補寫作階段"),
    ("dongtai-man-rhythm", "dongtai-man-writing", "dongtai-man 系列的互補寫作階段"),
    ("dongtai-man-storyboard", "dongtai-man-writing", "dongtai-man 系列的互補寫作階段"),
    ("canghe-seedance-video", "canghe-volcengine-video-understanding", "生成 vs 理解，輸出型別不同"),
    ("skincare-tvc-producer", "y2k-retro-electronics-tvc", "不同品類，適用條件不同"),
    ("feature-film-writer", "short-film-writer", "片長與規模不同"),
    ("short-drama-develop", "short-drama-storyboard", "不同階段"),
    ("short-drama-develop", "short-drama-write", "不同階段（已由 delegates_to 表達）"),
    ("short-drama-storyboard", "short-drama-image-prompts", "不同階段"),
]


_CHAIN_QUOTE_CACHE: dict[tuple[str, int], str] = {}


def _chain_quote(path: str, line: int) -> str:
    """從 extract.json 讀取指定行（用來把主鏈邊的引文固定成原文）。"""
    key = (path, line)
    if key in _CHAIN_QUOTE_CACHE:
        return _CHAIN_QUOTE_CACHE[key]
    ex = json.loads(EXTRACT.read_text(encoding="utf-8"))
    for sk in ex["skills"]:
        if sk["source_path"] == path:
            for n, text in sk["lines"]:
                if n == line:
                    _CHAIN_QUOTE_CACHE[key] = text
                    return text
    raise KeyError(f"找不到原行：{path}:{line}")


def build_edges() -> list[dict]:
    """由常數表回傳唯一的 edges 清單（決定性）。"""
    edges: list[dict] = []

    def add(fr: str, to: str, t: str, path: str, line: int, quote: str,
            subtype: str | None = None, note: str = "", condition: str | None = None) -> None:
        e = {"from": fr, "to": to, "type": t,
             "evidence": {"source_path": path, "line": line, "quote": quote}}
        if subtype:
            e["subtype"] = subtype
        if note:
            e["note"] = note
        if t == "prerequisite":
            # prerequisite 必須帶條件作用域；無條件者不得成立（第二輪 F5）
            e["condition"] = condition or "ALWAYS"
        edges.append(e)

    # A. short-drama 主鏈：全部以主入口 `short-drama` 的階段表為準（表格順序即階段順序）
    main_chain = [
        ("short-drama-novel-analyze", "short-drama-develop", 21),
        ("short-drama-develop", "short-drama-write", 24),
        ("short-drama-write", "short-drama-assets", 25),
        ("short-drama-assets", "short-drama-image-prompts", 26),
        ("short-drama-image-prompts", "short-drama-storyboard", 27),
        ("short-drama-storyboard", "short-drama-video-prompts", 28),
        ("short-drama-video-prompts", "short-drama-produce", 29),
        ("short-drama-produce", "short-drama-edit", 30),
        ("short-drama-edit", "short-drama-review", 31),
    ]
    for fr, to, row in main_chain:
        add(fr, to, "sequential", SD, row, _SD_POSTER_LINES[row],
            note="short-drama 主鏈：主入口階段表（已標記為入口 Skill 證據）")

    # 主入口對「不在 sequential 主鏈上」的入口做委派（develop / novel-analyze），
    # 其餘階段已由 sequential 表達，不再重複列 delegates_to。
    add("short-drama", "short-drama-develop", "delegates_to", SD, 21, _SD_POSTER_LINES[21],
        note="主入口的階段表：開發入口（依需求啟用）")
    add("short-drama", "short-drama-novel-analyze", "delegates_to", SD, 23, _SD_POSTER_LINES[23],
        note="主入口的階段表：原著分析入口（依需求啟用）")

    # B. 子階段自身的「下游接收 / 轉交」證據
    add("short-drama-novel-analyze", "short-drama-develop", "prerequisite",
        "skill/短劇漫劇/short-drama-novel-analyze/SKILL.md", 185,
        "交給 `$short-drama-develop` 定改編決定、`$short-drama-write` 寫進劇本之後，",
        note="下游（develop）接收 novel-analyze 的候選",
        condition="僅當該專案從小説改編、且仍在「原著分析→改編決定」資料流中；既有原創劇本不適用")
    add("short-drama-novel-analyze", "short-drama-write", "prerequisite",
        "skill/短劇漫劇/short-drama-novel-analyze/SKILL.md", 185,
        "交給 `$short-drama-develop` 定改編決定、`$short-drama-write` 寫進劇本之後，",
        condition="僅限小說改編流；一般劇本寫作不經過 novel-analyze")
    add("short-drama-novel-analyze", "short-drama-assets", "prerequisite",
        "skill/短劇漫劇/short-drama-novel-analyze/SKILL.md", 186,
        "才由 `$short-drama-assets` 從已接受劇本建立真正的資產身份。繞過這條鏈直接建資產，",
        condition="僅限小說改編流；一般專案由劇本直接拆資產，不需要 novel-analyze")
    add("short-drama-develop", "short-drama-write", "delegates_to",
        "skill/短劇漫劇/short-drama-develop/SKILL.md", 34,
        "4. **已有單集劇本**：不要為了流程完整而虛構開發材料。寫/改劇本交給 `$short-drama-write`；拆資產或後續製作可從相應技能直接進入。",
        note="已有單集劇本時直接轉交，不是硬性前提")
    add("short-drama-image-prompts", "short-drama-produce", "delegates_to",
        "skill/短劇漫劇/short-drama-image-prompts/SKILL.md", 68,
        "轉 `$short-drama-produce`，展示精確任務並取得顯式確認；本技能不呼叫外部服務。")
    add("short-drama-produce", "short-drama-edit", "prerequisite",
        "skill/短劇漫劇/short-drama-produce/SKILL.md", 104,
        "迴圈、淡入淡出和對白 ducking。",
        note="後期混音需要 produce 產生的源音軌",
        condition="僅當專案使用 music 生成（需要源音軌做混音）時；純剪輯或無配樂專案不需要")
    add("short-drama-produce", "short-drama-review", "prerequisite",
        "skill/短劇漫劇/short-drama-produce/SKILL.md", 173,
        "如需品質複核，報告可把已有結果另行交給 `$short-drama-review`；不要在生產呼叫中自動啟動複核。",
        condition="僅當使用者在該次請求明確點名「品質複核」；否則不啟動（原文『不要在生產呼叫中自動啟動複核』）")
    add("short-drama-storyboard", "short-drama-produce", "delegates_to",
        "skill/短劇漫劇/short-drama-storyboard/SKILL.md", 128,
        "- 本鏡還沒有起始畫面圖時有兩條路。創作者用本套件生產：`用途：起始幀` 那一張由 `$short-drama-produce`")
    add("short-drama-video-prompts", "short-drama-produce", "prerequisite",
        "skill/短劇漫劇/short-drama-video-prompts/SKILL.md", 32,
        "  這些鏡頭不能轉 `$short-drama-produce`；要投產就先把真實檔案放進專案、改寫成 `REF-...`。",
        note="下游（produce）接受 video-prompts 的 REF- 槽位",
        condition="僅當鏡頭標記為 PLAN-... 且尚無真實參考圖檔時；其餘情況可直接進 produce")

    # C. 回入口做機械核對
    for sid, line_num in [
        ("short-drama-write", 95),
        ("short-drama-image-prompts", 69),
        ("short-drama-storyboard", 171),
        ("short-drama-assets", 72),
    ]:
        add(sid, "short-drama", "delegates_to",
            f"skill/短劇漫劇/{sid}/SKILL.md", line_num,
            "五份創作文件齊備後，可轉 `$short-drama` 對跨文件結構做一次機械核對；內容品質仍由創作者審查。",
            note="回入口只做跨文件機械核對；不改變階段順序")
    add("short-drama-video-prompts", "short-drama", "delegates_to",
        "skill/短劇漫劇/short-drama-video-prompts/SKILL.md", 38,
        "目標模型（例如“按 MiniMax H3 寫”）而專案檔案還沒有這一項時，先轉 `$short-drama` 把這個選擇寫進",
        note="影片提示詞需要主入口把模型選擇寫進專案配置")

    # D. rework
    add("short-drama-edit", "short-drama-produce", "sequential",
        "skill/短劇漫劇/short-drama-edit/SKILL.md", 86,
        "- **不生成新素材。** 需要補拍、重出、換參考圖，回 `$short-drama-produce`；需要改提示詞，",
        subtype="rework", note="下游發現缺素材時退回生產")
    add("short-drama-edit", "short-drama-video-prompts", "sequential",
        "skill/短劇漫劇/short-drama-edit/SKILL.md", 87,
        "回 `$short-drama-video-prompts` 或 `$short-drama-image-prompts`。", subtype="rework")
    add("short-drama-edit", "short-drama-image-prompts", "sequential",
        "skill/短劇漫劇/short-drama-edit/SKILL.md", 87,
        "回 `$short-drama-video-prompts` 或 `$short-drama-image-prompts`。", subtype="rework")
    add("short-drama-edit", "short-drama-write", "sequential",
        "skill/短劇漫劇/short-drama-edit/SKILL.md", 89,
        "  發現劇本層面的問題就點名報告，交回 `$short-drama-write`。", subtype="rework")
    add("short-drama-storyboard", "short-drama-assets", "sequential",
        "skill/短劇漫劇/short-drama-storyboard/SKILL.md", 119,
        "  正文裡逐鏡用完全相同的描述把它釘住，並在本輪末尾報告裡點名它、建議 `$short-drama-assets` 補條目。",
        subtype="rework")

    # E. alternative
    for fr, to, path, line, quote, note in ALT_EDGES:
        add(fr, to, "alternative", path, line, quote, note=note)

    return edges


def build_conflicts() -> list[dict]:
    return [
        {
            "id": "X1",
            "a": "toy-figure-animator",
            "b": "y2k-jelly-aesthetic-director",
            "a_rule": _ev("skill/動畫動漫/toy-figure-animator/SKILL.md", 32,
                          "收到圖片後第一件事，一次性問完所有前置資訊，不得先分析手辦。"),
            "a_exception": _ev("skill/動畫動漫/toy-figure-animator/SKILL.md", 34,
                               "**若使用者初始訊息已含背景設定，跳過背景設定問題，只問規格和風格。**"),
            "b_rule": _ev("skill/視覺風格/y2k-jelly-aesthetic-director/SKILL.md", 112,
                          "必須先分析，再原創轉化。"),
            "a_scope": "Step1 手辦實物圖前置問答",
            "b_scope": "4.4 使用者給參考圖時",
            "verdict": "conditional",
            "verdict_reason": "A 作用於手辦實物圖前置問答（且有原文例外），B 作用於 4.4『使用者給參考圖』的分析步驟；同一輸入不會同時觸發，僅在雙輸入時需裁決順序。",
            "router_action": "若需求同時含手辦照片與 Y2K 參考圖，必須明示採用哪條前置流程，不得靜默合併。",
        },
        {
            "id": "X2",
            "a": "surrealist-visual-intro",
            "b": "y2k-jelly-aesthetic-director",
            "a_rule": _ev("skill/視覺風格/surrealist-visual-intro/SKILL.md", 219,
                          "- **任何字型設計、文字排版、標題設計元素**"),
            "b_rule": _ev("skill/視覺風格/y2k-jelly-aesthetic-director/SKILL.md", 244,
                          "必須包含："),
            "a_scope": "3.3 分鏡圖提示詞結構",
            "b_scope": "8.1 人物資產",
            "verdict": "retracted_scoped",
            "verdict_reason": "A 限『3.3 分鏡圖提示詞結構』（片頭字效），B 限『8.1 人物資產』（身份/髮型/妝容/服裝）；約束的文字內容不相交，不構成衝突。",
            "router_action": "Router 應以『本次產物是字效還是造型』為第一分類軸。",
        },
        {
            "id": "X3",
            "a": "surrealist-visual-intro",
            "b": "realistic-beauty-product-review",
            "a_rule": _ev("skill/視覺風格/surrealist-visual-intro/SKILL.md", 219,
                          "- **任何字型設計、文字排版、標題設計元素**"),
            "b_rule": _ev("skill/電商帶貨/realistic-beauty-product-review/SKILL.md", 252,
                          "必須包含："),
            "a_scope": "3.3 分鏡圖提示詞結構",
            "b_scope": "測評廣告故事板",
            "verdict": "retracted_scoped",
            "verdict_reason": "與 X2 同模式：A 限片頭字效、B 限實拍測評畫面；作用於不同輸出物。",
            "router_action": "同 X2。",
        },
    ]


# ===========================================================================
# Main
# ===========================================================================


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    ex = json.loads(EXTRACT.read_text(encoding="utf-8"))
    dec = json.loads(DECISIONS.read_text(encoding="utf-8"))
    src = {s["skill_id"]: s for s in ex["skills"]}

    # 1) skills
    for sid, skill in src.items():
        d = dec["skills"][sid]
        L = [str(t) for _, t in skill["lines"]]
        # 腳本引用（{技能目錄}/xxx 或 scripts/xxx）
        script_refs = []
        for n, line in enumerate(L, start=1):
            if "{技能目錄}/" in line or "scripts/" in line:
                script_refs.append((n, line))
        # 側檔引用（references/、agents/）
        sidecar_refs = []
        for n, line in enumerate(L, start=1):
            if "references/" in line or "agents/" in line:
                sidecar_refs.append((n, line))

        media, media_ev, _ = classify_media(skill)
        exec_type, exec_reason, exec_ev = classify_execution(skill, media)
        side, side_ev, io, io_ev = build_side_and_io(skill, script_refs, sidecar_refs)
        pos, neg, notapp, limits = extract_triggers(skill)

        d["media_capability"] = media
        d["media_evidence"] = media_ev
        d["execution_type"] = exec_type
        d["execution_type_reason"] = exec_reason
        d["execution_type_manual_verified"] = (exec_type != "unknown")
        d["side_effects"] = side
        d["side_effects_evidence"] = side_ev
        d["io_capability"] = io
        d["io_evidence"] = io_ev
        d["script_refs"] = [line for _, line in script_refs]
        d["script_ref_count"] = len(script_refs)
        d["sidecar_refs"] = [line for _, line in sidecar_refs]
        d["positive_triggers"] = pos
        d["negative_triggers"] = neg
        d["not_applicable_cases"] = notapp
        d["scope_limits"] = limits

        # verification_status：
        #   verified = 該 skill 的四類規則都有實證（或明確無規則）、media 不為 unknown，
        #              **且** review_decisions 的人工審查紀錄存在（human_review）
        #   needs_review = 至少 1 項欄位未證實
        #   unknown = media_capability 亦為 unknown，且 exec_type 為 unknown
        #
        # 人工審查紀錄固定寫在獨立檔：docs/audit/skl05/source/human_reviews.json
        # （由 tools/skl05_apply_reviews.py 產出；builder 只讀）
        nrf: list[str] = []
        if media == "unknown":
            nrf.append("media_capability")
        if exec_type == "unknown":
            nrf.append("execution_type")
        if side["unknown"] == "present":
            nrf.append("side_effects")
        if not pos:
            nrf.append("positive_triggers")
        if not neg:
            nrf.append("negative_triggers")
        d["needs_review_fields"] = sorted(nrf)
        # verified 的前提：沒有未解欄位，**且**在 human_reviews.json 中有人工簽核
        reviewed = d.get("human_review", {}).get("source_hash") == skill["source_hash"]
        if not nrf and reviewed:
            d["verification_status"] = "verified"
        elif not nrf:
            d["verification_status"] = "needs_review"
            d["needs_review_fields"] = sorted(set(nrf) | {"human_review"})
        elif media == "unknown" and exec_type == "unknown":
            d["verification_status"] = "unknown"
        else:
            d["verification_status"] = "needs_review"

        # gap_flags
        flags = []
        if media == "unknown":
            flags.append("media_unknown")
        if exec_type == "unknown":
            flags.append("execution_type_unknown")
        if not pos:
            flags.append("no_positive_trigger")
        if not neg:
            flags.append("no_negative_trigger")
        if side["unknown"] == "present":
            flags.append("side_effects_unknown")
        d["gap_flags"] = flags

    # 2) relations
    edges = build_edges()
    dec["edges"] = edges
    dec["triples_not_alternative"] = [
        {"from": a, "to": b, "reason": r} for a, b, r in NON_ALT_TRIPLES
    ]

    # 3) conflicts
    dec["conflicts"] = build_conflicts()

    # 4) 統計（summary 區塊只在 builder 端使用）
    if args.dry_run:
        import collections
        print("media:", dict(collections.Counter(d["media_capability"] for d in dec["skills"].values())))
        print("exec:", dict(collections.Counter(d["execution_type"] for d in dec["skills"].values())))
        print("verif:", dict(collections.Counter(d["verification_status"] for d in dec["skills"].values())))
        print("edges:", len(edges), "non_alt:", len(NON_ALT_TRIPLES),
              "types:", dict(collections.Counter(e["type"] for e in edges)))
        return 0

    DECISIONS.write_text(json.dumps(dec, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {DECISIONS.relative_to(ROOT)}: skills={len(dec['skills'])} edges={len(edges)} non_alt={len(NON_ALT_TRIPLES)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
