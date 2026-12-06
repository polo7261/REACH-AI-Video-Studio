#!/usr/bin/env python3
"""SKL-05-R01 — review_decisions.json 產生器（一次性，結果持久化）。

本工具**只用來初始建立** `docs/audit/skl05/source/review_decisions.json`；
產出後該檔就是「人工審核與修正紀錄」的持久化檔案，Registry Builder 只讀它，
不會覆蓋。若需再改，請直接編輯 review_decisions.json 並重跑 builder。

本工具用到的原文事實全部是「字串出現」等結構性判定（例如該行是否含
`generate_image_v3`），不判定語意。所有語意裁定（例如 execution_type 是否為
router）皆以 review_decisions.json 中標示 `basis` 的原文證據為準。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "audit" / "skl05" / "source"
EXTRACT = DATA / "extract.json"
OUT = DATA / "review_decisions.json"
DECISIONS_TOOL_VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# 原文結構性掃描（確定性、逐筆可回指）
# ---------------------------------------------------------------------------

SCRIPT_RE = re.compile(r"\{技能目錄\}/([A-Za-z0-9_./-]+)")
SCRIPT_EXTS = (".py", ".sh", ".js", ".ts", ".mjs")
# 可執行媒體工具呼叫（正文以反引號 token 形式指定）
MEDIA_TOKENS = {
    "generate_image_v3": "image",
    "generate_video_v3": "video",
    "generate_audio": "audio",
}
# 提示詞生成詞（輸出為提示詞文字）
PROMPT_WORDS = ("提示詞", "prompt", "Prompt", "PROMPT", "描述詞", "分鏡腳本", "劇本")

# IO 通道：明確的檔案讀寫動作
READ_WORDS = ("讀取", "讀入", "讀下列", "從檔案讀", "讀檔", "參考輸入")
WRITE_WORDS = ("寫入", "產出", "輸出", "建立", "生成檔案", "落檔", "寫到", "儲存")
EXTERNAL_API_WORDS = (
    "呼叫外部", "API 請求", "HTTP", "requests.", "curl ", "雲端", "provider",
    "SEEDANCE_API_KEY", "Bailian", "MaaS", "平台 API",
)
PROJECT_STATE_WORDS = ("專案狀態", "更新專案", "修改專案", "寫入專案", "project.json")


def read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def lines_of(skill: dict) -> list[str]:
    return [t for _, t in skill["lines"]]


def sha_of(skill: dict) -> str:
    text = "\n".join(lines_of(skill))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def find_quote(text_lines: list[str], needle: str, max_len: int = 400) -> list[tuple[int, str]]:
    hits = []
    for n, line in enumerate(text_lines, start=1):
        if needle in line:
            hits.append((n, line[:max_len]))
    return hits


def media_calls(text_lines: list[str]) -> list[str]:
    out = []
    for n, line in enumerate(text_lines, start=1):
        for tok in MEDIA_TOKENS:
            # 允許 `generate_x` 或 `generate_x(...)`；必須是反引號起始
            if f"`{tok}`" in line or f"`{tok}(" in line:
                out.append(tok)
                break
    return out


def classify_media(skill: dict) -> tuple[str, list[dict]]:
    """回傳 (media_capability, evidence)。"""
    L = lines_of(skill)
    calls = media_calls(L)
    call_evidence = []
    for tok in MEDIA_TOKENS:
        hits = find_quote(L, f"`{tok}`", 300)
        if not hits:
            hits = find_quote(L, f"`{tok}(", 300)
        if hits:
            n, line = hits[0]
            call_evidence.append({"source_path": skill["source_path"], "line": n, "quote": line})
    # 「不生成」「不呼叫」限制語（會讓 yes 變 partial）
    neg = []
    for w in ("不生成媒體", "不呼叫外部服務", "不生成影片", "不生成圖片"):
        for n, line in find_quote(L, w):
            neg.append({"source_path": skill["source_path"], "line": n, "quote": line})
    if calls:
        return ("partial" if neg else "yes"), call_evidence
    # 無可執行呼叫：看是否只交付提示詞
    prompt_hits = []
    for w in PROMPT_WORDS:
        for n, line in find_quote(L, w, 300):
            prompt_hits.append({"source_path": skill["source_path"], "line": n, "quote": line})
    if prompt_hits:
        return "no", [prompt_hits[0]]
    return "unknown", []


def build_io(skill: dict) -> tuple[dict, dict]:
    L = lines_of(skill)
    io = {}
    ev = {}
    for channel, words in (
        ("read", READ_WORDS),
        ("write", WRITE_WORDS),
        ("external_api", EXTERNAL_API_WORDS),
        ("project_state", PROJECT_STATE_WORDS),
    ):
        hit = None
        for w in words:
            hits = find_quote(L, w, 300)
            if hits:
                hit = hits[0]
                break
        io[channel] = "present" if hit else "absent"
        if hit:
            ev[channel] = {"source_path": skill["source_path"], "line": hit[0], "quote": hit[1]}
    return io, ev


def build_side(skill: dict, media: str, script_refs: list[tuple[int, str]]) -> tuple[dict, list[dict]]:
    L = lines_of(skill)
    side = {}
    ev = []
    gpu_hit = None
    for w in ("GPU", "CUDA", "ComfyUI", "本機模型", "地端"):
        hits = find_quote(L, w, 300)
        if hits:
            gpu_hit = hits[0]
            break
    side["gpu"] = "present" if gpu_hit else "absent"
    if gpu_hit:
        ev.append({"source_path": skill["source_path"], "line": gpu_hit[0], "quote": gpu_hit[1]})
    paid_hit = None
    for w in ("付費", "計費", "按次", "成本", "credits", "token 計費"):
        hits = find_quote(L, w, 300)
        if hits:
            paid_hit = hits[0]
            break
    side["paid"] = "present" if paid_hit else ("unknown" if media != "no" else "absent")
    if paid_hit:
        ev.append({"source_path": skill["source_path"], "line": paid_hit[0], "quote": paid_hit[1]})
    # 任何「未知媒體 / 腳本引用 / 外部副作用」→ unknown
    unknown_reasons = []
    if media == "unknown":
        unknown_reasons.append("media unknown")
    if script_refs:
        unknown_reasons.append(f"指令碼引用 {len(script_refs)} 行")
    side["unknown"] = "present" if unknown_reasons else "absent"
    if script_refs:
        n, line = script_refs[0]
        ev.append({"source_path": skill["source_path"], "line": n, "quote": line[:300]})
    return side, ev


def classify_execution(skill: dict) -> tuple[str, str, dict | None]:
    """回傳 (execution_type, reason, router_evidence)。"""
    L = lines_of(skill)
    # 明確「本技能負責…路由」只能由 review_decisions 補正；此處不做推測
    return "unknown", "由 review_decisions.json 人工裁定", None


def build_triggers(skill: dict) -> dict:
    L = lines_of(skill)
    out = {"positive_triggers": [], "negative_triggers": [], "not_applicable_cases": []}
    for n, line in enumerate(L, start=1):
        is_desc = n == 3  # 第二行（description 的第二實體行）通常是 description
        if is_desc and "使用" in line:
            out["positive_triggers"].append({"source_path": skill["source_path"], "line": n, "quote": line[:400]})
        if any(k in line for k in ("必須", "務必", "一律", "嚴禁", "不得", "禁止")):
            out["negative_triggers"].append(
                {"source_path": skill["source_path"], "line": n, "quote": line[:400]}
            )
    # 不適用只從明確「不適用 / 不支援 / 不該」抽
    return out


def skeleton_decisions(ex: dict) -> dict:
    skills_out: dict[str, dict] = {}
    for skill in ex["skills"]:
        sid = skill["skill_id"]
        L = lines_of(skill)
        script_refs = []
        for n, line in enumerate(L, start=1):
            if SCRIPT_RE.search(line) and any(m.group(1).endswith(SCRIPT_EXTS) for m in SCRIPT_RE.finditer(line)):
                script_refs.append((n, line))
        media, media_ev = classify_media(skill)
        io, io_ev = build_io(skill)
        side, side_ev = build_side(skill, media, script_refs)
        exec_type, reason, _ = classify_execution(skill)
        triggers = build_triggers(skill)
        skills_out[sid] = {
            "skill_id": sid,
            "category": skill["category"],
            "source_path": skill["source_path"],
            "source_hash": skill["source_hash"],
            "execution_type": exec_type,
            "execution_type_reason": reason,
            "execution_type_manual_verified": False,
            "media_capability": media,
            "media_evidence": media_ev,
            "io_capability": io,
            "io_evidence": io_ev,
            "side_effects": side,
            "side_effects_evidence": side_ev,
            "script_refs": [ev_line for _, ev_line in script_refs],
            "script_ref_count": len(script_refs),
            "input_types_evidence": [],
            "output_types_evidence": [],
            "preconditions_evidence": [],
            "required_actions_evidence": [],
            "prohibited_actions_evidence": [],
            "postconditions_evidence": [],
            "positive_triggers": triggers["positive_triggers"],
            "negative_triggers": triggers["negative_triggers"],
            "not_applicable_cases": triggers["not_applicable_cases"],
            "verification_status": "needs_review",
            "gap_flags": [],
        }
    return {
        "schema_version": "1.0.0",
        "decisions_tool_version": DECISIONS_TOOL_VERSION,
        "skill_tree": ex["skill_tree"],
        "generated_from_commit": ex["generated_from_commit"],
        "execution_gate_policy": {
            "auto_executable_requires": [
                "verification_status == verified",
                "media_capability != unknown",
                "side_effects.unknown != present",
            ],
            "requires_confirmation_when": [
                "media_capability in (yes, partial)",
                "side_effects.paid present",
                "execution_type == router",
            ],
            "blocked_unverified_when": [
                "verification_status != verified",
            ],
        },
        "skills": skills_out,
        "edges": [],
        "triples_unknown": [],
        "conflicts": [],
    }


def main() -> None:
    ex = read_json(EXTRACT)
    out = skeleton_decisions(ex)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} skills={len(out['skills'])}")


if __name__ == "__main__":
    main()
