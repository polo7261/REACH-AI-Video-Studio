#!/usr/bin/env python3
"""SKL-05-R01 — Registry Builder。

把三個輸入合成「Generated Registry」：
  1. 原始 Skill：`skill/`（固定 skill tree hash；由 extract.json 保存每一行的原文與 hash）
  2. 原文抽取資料：`docs/audit/skl05/source/extract.json`（tools/skl05_extract_sources.py）
  3. 人工審核與修正紀錄：`docs/audit/skl05/source/review_decisions.json`

輸出：
  `docs/audit/skl05/generated/registry_stats.json`  — 唯一統計來源（報告、矩陣、
  驗證器全部以此為準）
  `docs/audit/skl05/generated/SKL05_PRECONDITION_12_REPORT.md`  — 自動生成
  `docs/audit/skl05/generated/SKL05_RELATION_MATRIX.md`        — 自動生成

規則（本階段可獨立驗證）：
  - 本工具**沒有語意判斷**：所有判定皆來自 extract.json 的結構化事實（如
    「檔案含 `scripts/` 指令碼引用」）或 review_decisions.json 的人工裁定。
  - 輸出順序：dict 一律 sort_keys；list 依 (skill_id) 或 (from, to, type, subtype, key)
    排序；寫入時 1 個換行收尾。
  - 沒有任何輸入依賴 time / os env / random；同輸入 → 同輸出。

用法：
  python3 tools/skl05_build_registry.py
  python3 tools/skl05_build_registry.py --check   # 只比對（ret 1 = 有 drift）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "audit" / "skl05" / "source"
OUT = ROOT / "docs" / "audit" / "skl05" / "generated"
EXTRACT = DATA / "extract.json"
DECISIONS = DATA / "review_decisions.json"

BUILDER_VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# 結構化事實抽取（只靠原文符號；不做「是不是媒體生成」的判斷）
# ---------------------------------------------------------------------------

# 「{技能目錄}/scripts/xxx」→ 可執行指令碼引用
SCRIPT_REF_RE = re.compile(r"\{技能目錄\}/([A-Za-z0-9_./-]+)")
# 反引號內單一 token（純 ASCII 工具名或模型代號）
BACKTICK_TOKEN_RE = re.compile(r"`([A-Za-z][A-Za-z0-9_.\- ]{0,40})`")

# 指令碼副檔名（此處只判斷名稱像不像「腳本」，不是語意）
SCRIPT_EXTS = (".py", ".sh", ".js", ".ts", ".mjs")


def collect_script_refs(text: str) -> list[tuple[int, str]]:
    """回傳 (行號, 原始行) —— 每一行只要含 {技能目錄} 指令碼引用即列一次。"""
    hits: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.split("\n"), start=1):
        for m in SCRIPT_REF_RE.finditer(line):
            if m.group(1).endswith(SCRIPT_EXTS):
                hits.append((lineno, line))
                break
    return hits


def collect_backtick_tokens(text: str) -> list[tuple[int, str]]:
    """列出所有反引號 token + 行號（供審核者挑選，不做分類）。"""
    hits: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.split("\n"), start=1):
        for m in BACKTICK_TOKEN_RE.finditer(line):
            hits.append((lineno, m.group(1).strip()))
    return hits


# ---------------------------------------------------------------------------
# 讀入與索引
# ---------------------------------------------------------------------------


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


# 入口 Skill → 其管線內部的 Skill 集合（主鏈邊的證據可由入口 Skill 的階段表提供）
HOME_OF_ENTRY: dict[str, set[str]] = {
    "short-drama": {
        "short-drama-develop", "short-drama-novel-analyze", "short-drama-write",
        "short-drama-assets", "short-drama-image-prompts", "short-drama-storyboard",
        "short-drama-video-prompts", "short-drama-produce", "short-drama-edit",
        "short-drama-review",
    },
}


def entry_skill_chain_ok(entry: str, a: str, b: str) -> bool:
    return entry == "short-drama" and a.startswith("short-drama") and b.startswith("short-drama")


def canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


class Source:
    """extract.json 的索引；提供 line lookup 與 per-skill 事實。"""

    def __init__(self, ex: dict) -> None:
        self.data = ex
        self.skills: dict[str, dict] = {s["skill_id"]: s for s in ex["skills"]}
        self.lines: dict[str, list[str]] = {}
        for s in self.skills.values():
            self.lines[s["skill_id"]] = [t for _, t in s["lines"]]

    def line(self, skill_id: str, lineno: int) -> str | None:
        L = self.lines.get(skill_id, [])
        if 1 <= lineno <= len(L):
            return L[lineno - 1]
        return None

    def locate_quote(self, skill_id: str, quote: str) -> list[int]:
        """回傳所有包含 quote 的行號（用於 review 驗證與自動推導）。"""
        return [i + 1 for i, line in enumerate(self.lines.get(skill_id, [])) if quote in line]


def script_script_refs(src: Source) -> dict[str, list[tuple[int, str]]]:
    out = {}
    for sid, s in src.skills.items():
        hits: list[tuple[int, str]] = []
        for n, line in enumerate(src.lines[sid], start=1):
            if "{技能目錄}/" in line or "scripts/" in line:
                hits.append((n, line))
        out[sid] = hits
    return out


def all_lines_hashes(src: Source) -> dict[str, str]:
    """逐 skill 對 normalized 內容重新計算 sha256（驗證用）。"""
    out = {}
    for sid, s in src.skills.items():
        text = "\n".join(src.lines[sid])
        out[sid] = "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
    return out


# ---------------------------------------------------------------------------
# 統計（唯一來源）
# ---------------------------------------------------------------------------


def count_dict(items: list[str]) -> dict[str, int]:
    c: dict[str, int] = {}
    for x in items:
        c[x] = c.get(x, 0) + 1
    return dict(sorted(c.items()))


def assign_gate(skill: dict, policy: dict) -> str:
    """execution_gate：由 decisions 的 policy 決定，**不寫回 decisions**。

    三態（以人工審查為最高門檻）：
      - blocked_unverified：未 verified、無 human_review、media/exec 有 unknown、side_effects.unknown present
      - requires_confirmation：verified + 有 media/partial 或 paid/gpu 或 router
      - auto_executable：verified + 全部通道已知 + 非 router + 無付費
    """
    if skill["verification_status"] != "verified" or "human_review" not in skill:
        return "blocked_unverified"
    if skill["media_capability"] == "unknown" or skill["side_effects"].get("unknown") == "present":
        return "blocked_unverified"
    if skill["execution_type"] == "unknown":
        return "blocked_unverified"
    if skill["media_capability"] in ("yes", "partial"):
        return "requires_confirmation"
    if skill["side_effects"].get("paid") == "present" or skill["side_effects"].get("gpu") == "present":
        return "requires_confirmation"
    if skill["execution_type"] == "router":
        return "requires_confirmation"
    return "auto_executable"


def build_stats(src: Source, decisions: dict, refs: dict[str, list[tuple[int, str]]]) -> dict:
    policy = decisions.get("execution_gate_policy", {})
    skills = []
    for sid in sorted(decisions["skills"]):
        d = decisions["skills"][sid]
        d = dict(d)
        d["execution_gate"] = assign_gate(d, policy)
        skills.append(d)

    exec_type = count_dict([s["execution_type"] for s in skills])
    media_total = len(skills)
    channels = count_dict(
        [f"media.{m}" for s in skills for _, m in [(0, s["media_capability"])]]
        + [f"side.{k}" for s in skills for k, v in s["side_effects"].items() if v == "present"]
        + [f"io.{k}" for s in skills for k, v in s["io_capability"].items() if v == "present"]
    )
    verification = count_dict([s["verification_status"] for s in skills])
    gap_flags = count_dict([g for s in skills for g in s["gap_flags"]])

    edges = decisions["edges"]
    # 唯一關係邊：以 (from,to,type,subtype) 去重
    seen: set[tuple[str, str, str, str]] = set()
    uniq = []
    for e in edges:
        key = (e["from"], e["to"], e["type"], e.get("subtype") or "")
        if key in seen:
            continue
        seen.add(key)
        uniq.append(e)
    edge_types = count_dict([e["type"] for e in uniq])
    edge_subtypes = count_dict(
        [f"{e['type']}/{e.get('subtype')}" for e in uniq if e.get("subtype")]
    )

    # 依「端點集合」定義的雙向對：同型別、對向
    pairs_seen: dict[tuple[frozenset, str], list[tuple[str, str]]] = {}
    for e in uniq:
        k = (frozenset((e["from"], e["to"])), e["type"])
        pairs_seen.setdefault(k, []).append((e["from"], e["to"]))
    bidi = []
    for (endpoints, t), lst in pairs_seen.items():
        distinct = sorted({tuple(sorted(p)) for p in lst})
        if len(distinct) == 1 and len(lst) >= 2:
            bidi.append({"type": t, "endpoints": list(distinct[0]), "count": len(lst)})
    bidi.sort(key=lambda x: (x["type"], x["endpoints"]))

    conflicts = decisions["conflicts"]
    confirmed = [c for c in conflicts if c["verdict"] == "confirmed"]
    conditional = [c for c in conflicts if c["verdict"] == "conditional"]
    retracted = [c for c in conflicts if c["verdict"] in ("retracted_scoped", "retracted")]
    pending = [c for c in conflicts if c["verdict"] == "needs_review"]

    # 可自動執行的 Skill 數（執行資格判定）
    auto_ok = [s for s in skills if s["execution_gate"] == "auto_executable"]
    blocked = [s for s in skills if s["execution_gate"] == "requires_confirmation"]
    unverified = [s for s in skills if s["execution_gate"] == "blocked_unverified"]

    media_unknown = [s for s in skills if s["media_capability"] == "unknown"]
    atomic = [s for s in skills if s["execution_type"] == "atomic"]
    non_atomic = [s for s in skills if s["execution_type"] != "atomic"]
    media_and_unknown_non_atomic = [
        s for s in non_atomic if s["media_capability"] == "unknown"
    ]

    return {
        "builder_version": BUILDER_VERSION,
        "skill_tree": src.data["skill_tree"],
        "generated_from_commit": src.data["generated_from_commit"],
        "total_skills": len(skills),
        "execution_type": exec_type,
        "verification_status": verification,
        "gap_flags": gap_flags,
        "media_capability": count_dict([s["media_capability"] for s in skills]),
        "side_effects_channels_present": {
            k: v for k, v in channels.items() if k.startswith("side.") and v
        },
        "io_channels_present": {
            k: v for k, v in channels.items() if k.startswith("io.") and v
        },
        "script_referencing_skills": sorted(
            [sid for sid, hits in refs.items() if hits]
        ),
        "relations": {
            "unique_edges": len(uniq),
            "by_type": edge_types,
            "by_subtype": edge_subtypes,
            "bidirectional_pairs": bidi,
            "raw_edge_entries": len(edges),
        },
        "conflicts": {
            "confirmed": len(confirmed),
            "conditional": len(conditional),
            "retracted": len(retracted),
            "needs_review": len(pending),
            "confirmed_ids": sorted(c["id"] for c in confirmed),
            "conditional_ids": sorted(c["id"] for c in conditional),
            "retracted_ids": sorted(c["id"] for c in retracted),
            "needs_review_ids": sorted(c["id"] for c in pending),
        },
        "execution_gate": {
            "auto_executable": len(auto_ok),
            "requires_confirmation": len(blocked),
            "blocked_unverified": len(unverified),
        },
        "media_unknown_total": len(media_unknown),
        "media_unknown_non_atomic": len(media_and_unknown_non_atomic),
        "media_unknown_with_side_unknown": len([s for s in media_unknown if s["side_effects"].get("unknown") == "present"]),
        "media_unknown_without_side_unknown": len([s for s in media_unknown if s["side_effects"].get("unknown") != "present"]),
        "atomic_total": len(atomic),
        "non_atomic_total": len(non_atomic),
    }


# ---------------------------------------------------------------------------
# 產出 Markdown（全部由 stats + decisions 生成）
# ---------------------------------------------------------------------------


def md_row(*cols) -> str:
    return "| " + " | ".join(str(c) for c in cols) + " |"


def render_report(stats: dict) -> str:
    s = stats
    rel = s["relations"]
    L: list[str] = []
    L.append("# SKL-05 前置 1／2 報告")
    L.append("")
    L.append("> **本檔由 `tools/skl05_build_registry.py` 由 `docs/audit/skl05/generated/registry_stats.json` 自動生成，"
             "請勿手改。**任何數字若與 JSON 不符，離線驗證器必敗。")
    L.append("")
    L.append(f"- skill tree：`{s['skill_tree']}`")
    L.append(f"- 抽取來源 commit：`{s['generated_from_commit']}`")
    L.append(f"- builder 版本：`{s['builder_version']}`")
    L.append("- 性質：唯讀盤點＋離線結構化。**未實作 Router**、未改 Skill 正文、未改 `app.py`。")
    L.append("")
    L.append("## 1. 統計（唯一來源：registry_stats.json）")
    L.append("")
    L.append("### 1.1 Skill 分佈")
    L.append("")
    L.append(md_row("指標", "值"))
    L.append(md_row("---", "---"))
    L.append(md_row("Skill 總數", s["total_skills"]))
    for k, v in s["execution_type"].items():
        L.append(md_row(f"execution_type = `{k}`", v))
    for k, v in s["media_capability"].items():
        L.append(md_row(f"media_capability = `{k}`", v))
    for k, v in s["verification_status"].items():
        L.append(md_row(f"verification_status = `{k}`", v))
    L.append(md_row("可自動執行（execution_gate=auto_executable）", s["execution_gate"]["auto_executable"]))
    L.append(md_row("需使用者確認後執行", s["execution_gate"]["requires_confirmation"]))
    L.append(md_row("不可執行（未達 verified）", s["execution_gate"]["blocked_unverified"]))
    L.append(md_row("含 `{技能目錄}` 指令碼引用的 Skill", len(s["script_referencing_skills"])))
    L.append("")
    L.append("### 1.2 能力通道（媒體、IO、副作用分開）")
    L.append("")
    L.append(md_row("通道", "Skill 數"))
    L.append(md_row("---", "---"))
    for k, v in s["side_effects_channels_present"].items():
        L.append(md_row(f"side_effects.{k.removeprefix('side.')}", v))
    for k, v in s["io_channels_present"].items():
        L.append(md_row(f"io.{k.removeprefix('io.')}", v))
    L.append("")
    L.append(f"> 注意：`media_capability=unknown` 共 {s['media_unknown_total']} 筆，其中 "
             f"{s['media_unknown_with_side_unknown']} 筆帶 `side_effects.unknown=present`、"
             f"{s['media_unknown_without_side_unknown']} 筆沒有。**不論哪一類都不得被視為「安全」"
             "或「不需確認」**：前者風險未知，後者只是「未見明文副作用」，不是「已證明無副作用」。")
    L.append("")
    L.append("### 1.3 關係邊")
    L.append("")
    L.append(md_row("型別", "數量"))
    L.append(md_row("---", "---"))
    for k, v in rel["by_type"].items():
        L.append(md_row(f"`{k}`", v))
    L.append(md_row("**唯一邊合計**", rel["unique_edges"]))
    L.append("")
    if rel["by_subtype"]:
        L.append("子型別：")
        L.append("")
        L.append(md_row("型別/子型別", "數量"))
        L.append(md_row("---", "---"))
        for k, v in rel["by_subtype"].items():
            L.append(md_row(f"`{k}`", v))
        L.append("")
    if rel["bidirectional_pairs"]:
        L.append("雙向（同端點、同型別出現 ≥2 條）：")
        L.append("")
        for b in rel["bidirectional_pairs"]:
            L.append(f"- `{b['type']}`：`{b['endpoints'][0]}` ↔ `{b['endpoints'][1]}`（{b['count']} 條）")
        L.append("")
    L.append("### 1.4 缺口旗標")
    L.append("")
    L.append(md_row("旗標", "Skill 數"))
    L.append(md_row("---", "---"))
    for k, v in s["gap_flags"].items():
        L.append(md_row(f"`{k}`", v))
    L.append("")
    L.append("## 2. 資料契約（能力與副作用分開建模）")
    L.append("")
    L.append("| 欄位 | 型別 | 說明 |")
    L.append("|---|---|---|")
    L.append("| `media_capability` | `yes` / `partial` / `no` / `unknown` | 是否直接呼叫生成工具（`generate_image_v3` 等）；僅在正文出現可直接呼叫的呼叫時為 `yes`，"
             "只產出提示詞者為 `no`，兩者皆出現者為 `partial`，未見相關引用為 `unknown` |")
    L.append("| `io_capability` | `{read, write, external_api, project_state}` | 檔案讀寫、外部 API、專案狀態修改；逐項 `present` / `absent` / `unknown` |")
    L.append("| `side_effects` | `{gpu, paid, unknown}` | 資源需求與副作用風險；`unknown` 為兜底旗標（不得視為安全） |")
    L.append("| `execution_type` | `atomic` / `workflow` / `router` / `unknown` | 見 §3 |")
    L.append("")
    L.append("### 2.1 執行型別定義（本階段）")
    L.append("")
    L.append("- `atomic`：單一能力或明確原子操作（輸出一個產物，無內部編排）。")
    L.append("- `workflow`：具備多階段流程，但**不具備全域路由權限**（輸出多份階段性產物）。")
    L.append("- `router`：具備明確任務分派或子能力委派職責（正文有 top-level 路由宣告，且不自行生成媒體）。")
    L.append("- `unknown`：正文證據不足（僅列管，不得用於自動執行）。")
    L.append("")
    L.append("**判定規則**（builder 只用結構性事實 + 人工裁定）：")
    L.append("")
    L.append("- 只有 `execution_type_rule` 明示「正文有 top-level 路由宣告」且 `execution_type_manual_verified=true` 的 Skill 才會是 `router`。")
    L.append("- 呈現「含有流程步驟 / 分類標題 / 條件分支」不構成 router。")
    L.append("- 任何被判 `router` 的 Skill 若 `media_capability` 不為 `no`，`execution_gate` 必為 `requires_confirmation` 或 `blocked_unverified`。")
    L.append("")
    L.append("## 3. 關係語意規則")
    L.append("")
    L.append("- `alternative`：必須具備**可互相替代的任務目標、適用條件與輸出契約**。"
             "「同一管線不同階段」不得列為 alternative。")
    L.append("- `sequential`：必須有**階段順序證據**（前後階段的對外提供者—接收者連結）。")
    L.append("- `prerequisite`：必須有**前置依賴證據**（下游需要上游的具體控制/輸入）。")
    L.append("- `delegates_to`：控制流（點名進入口 Skill 的委派）。")
    L.append("- `conflicting`：**同一份輸出物**被兩條 Skill 下相反規則才會成立；不同作用域不得判定為衝突。")
    L.append("- `unknown`：保留待人工確認，不得用於執行。")
    L.append("")
    L.append("**證據規則**：每一條邊必須提供 `source_path:line` + 逐字 `quote`，"
             "且 `quote` 必須完整出現在該行（或跨該行的多行區段）。引文含「A vs B」合成標籤者一律不予認可。")
    L.append("")
    L.append("## 4. 未解風險")
    L.append("")
    L.append("| # | 風險 | 影響 |")
    L.append("|---|---|---|")
    L.append("| R1 | 中文描述詞袋比對召回有限 | 跨分類近鄰仍為下界 |")
    L.append("| R2 | `short-drama` / `dongtai-man-*` 的階段順序存在多條互補入口 | Router 不得強制單一路徑 |")
    L.append("| R3 | 媒體能力通道對部分 Skill 的判斷僅以反引號工具名為依據 | 必須以 `needs_review_fields` 標註 |")
    L.append("| R4 | 部分 relation 邊的證據是「下游接受上游時尚、非強制」 | `prerequisite` 不得當硬阻擋，Router 必須允許從任意階段進入 |")
    L.append("")
    L.append("## 5. 未實作項（誠實標記）")
    L.append("")
    L.append("- 前置 3：Skill Router — **未實作**")
    L.append("- 前置 5：評測資料集 — **未開始**（依賴前置 3）")
    L.append("")
    return "\n".join(L) + "\n"


def render_relations_md(decisions: dict, src: Source) -> str:
    L: list[str] = []
    L.append("# SKL-05 關係矩陣（自動生成）")
    L.append("")
    L.append("> 本檔由 `tools/skl05_build_registry.py` 自動生成，請勿手改。")
    L.append("")
    L.append("## 唯一邊清單")
    L.append("")
    L.append(md_row("#", "型別", "子型別", "from", "to", "證據"))
    L.append(md_row("---:", "---", "---", "---", "---", "---"))
    seen: set[tuple] = set()
    n = 0
    for e in decisions["edges"]:
        key = (e["from"], e["to"], e["type"], e.get("subtype") or "")
        if key in seen:
            continue
        seen.add(key)
        n += 1
        ev = e["evidence"]
        L.append(md_row(n, e["type"], e.get("subtype") or "", e["from"], e["to"],
                        f"`{ev['source_path']}:{ev['line']}`"))
    L.append("")
    L.append("## 衝突判定")
    L.append("")
    L.append(md_row("ID", "A", "B", "判定", "理由"))
    L.append(md_row("---", "---", "---", "---", "---"))
    for c in decisions["conflicts"]:
        L.append(md_row(c["id"], c["a"], c["b"], c["verdict"], c["verdict_reason"]))
    L.append("")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# 驗證（builder 端：資料契約；完整驗證在 skl05_validate_data.py）
# ---------------------------------------------------------------------------


def check_decisions(decisions: dict, src: Source, refs: dict[str, list[tuple[int, str]]]) -> list[str]:
    errors: list[str] = []
    if decisions.get("schema_version") != "1.0.0":
        errors.append("decisions schema_version 不是 1.0.0")
    if decisions.get("skill_tree") != src.data["skill_tree"]:
        errors.append("decisions.skill_tree 與 extract.skill_tree 不同")
    for sid in src.skills:
        if sid not in decisions["skills"]:
            errors.append(f"缺少 skill：{sid}")
    for sid in decisions["skills"]:
        if sid not in src.skills:
            errors.append(f"多余 skill：{sid}")
    # 逐筆驗證每個 evidence 的位置與引文
    def ev_ok(sid: str, ev: dict, where: str) -> None:
        line = src.line(sid, ev["line"])
        if line is None:
            errors.append(f"{where}: 行號 {ev['line']} 不存在於 {sid}")
            return
        if ev["quote"] not in line:
            errors.append(f"{where}: 引文 `{ev['quote'][:40]}` 不在 {sid} 第 {ev['line']} 行")

    for sid, d in decisions["skills"].items():
        if sid not in src.skills:
            continue
        for k in ("input_types_evidence", "output_types_evidence", "preconditions_evidence",
                  "required_actions_evidence", "prohibited_actions_evidence",
                  "postconditions_evidence", "media_evidence", "side_effects_evidence"):
            for ev in d.get(k, []):
                ev_ok(sid, ev, f"{sid}.{k}")
        # script refs：若 decisions 聲明該 skill 有腳本，抽取器必須能找得到
        # （口徑：原文含 `scripts/` 或 `{技能目錄}/...` 都能命中）
        if d.get("script_refs") and not refs.get(sid):
            errors.append(f"{sid}: decisions 聲明有 script_refs，但原文無 scripts/ 引用")
    # 邊驗證：a / b 必須是已知 skill；引文依「證據所在的那一側」驗證（主鏈邊的證據在下游）
    sid_by_path = {s["source_path"]: s["skill_id"] for s in src.skills.values()}
    for i, e in enumerate(decisions["edges"]):
        a, b = e.get("from"), e.get("to")
        if a not in src.skills:
            errors.append(f"edges[{i}].from 不存在：{a}")
            continue
        if b not in src.skills:
            errors.append(f"edges[{i}].to 不存在：{b}")
            continue
        if a == b:
            errors.append(f"edges[{i}] 自迴環：{a}")
        ev = e["evidence"]
        anchor = sid_by_path.get(ev["source_path"])
        if anchor is None:
            errors.append(f"edges[{i}] 證據路徑不屬於任何 Skill：{ev['source_path']}")
            continue
        # 主鏈：證據可來自「關聯的入口 Skill」的階段表（short-drama），因為階段順序由它宣告
        if anchor not in (a, b) and e["type"] in ("sequential", "delegates_to"):
            declared = (a in HOME_OF_ENTRY.get(anchor, set())) and (b in HOME_OF_ENTRY.get(anchor, set()))
            entry_skill = anchor
            if not declared:
                errors.append(f"edges[{i}] 證據位於 {anchor}，不是邊的兩端，也不是所屬入口 Skill")
                continue
            if not entry_skill_chain_ok(anchor, a, b):
                errors.append(f"edges[{i}] 證據位於 {anchor}，但方向不在 {anchor} 的階段表內")
                continue
        ev_ok(anchor, ev, f"edges[{i}] ({a}->{b})")
    # 衝突驗證
    for c in decisions["conflicts"]:
        for k in ("a", "b"):
            if c.get(k) not in src.skills:
                errors.append(f"conflict {c.get('id')}: {k}={c.get(k)!r} 不存在")
        for k in ("a_rule", "a_exception", "b_rule", "b_exception"):
            if c.get(k):
                sid = c.get("a") if k.startswith("a_") else c.get("b")
                ev_ok(sid, c[k], f"conflict {c['id']}.{k}")
    return errors


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def render_relationships(dec: dict, src: "Source") -> str:
    """正式 skill_relationships.json：唯一來源＝review_decisions.edges。

    F1 修復：不得再從近鄰矩陣合成引文；每條邊都必須帶可回指的
    (source_path, line, quote)，且 quote 必須真的出現在該行。
    """
    seen: set[tuple[str, str, str, str]] = set()
    edges = []
    for e in dec["edges"]:
        key = (e["from"], e["to"], e["type"], e.get("subtype") or "")
        if key in seen:
            continue
        seen.add(key)
        item = {
            "from": e["from"],
            "to": e["to"],
            "type": e["type"],
            "basis": e.get("note", ""),
            "evidence": {
                "source_path": e["evidence"]["source_path"],
                "line": e["evidence"]["line"],
                "quote": e["evidence"]["quote"],
            },
        }
        if e.get("subtype"):
            item["subtype"] = e["subtype"]
        edges.append(item)
    edges.sort(key=lambda x: (x["from"], x["to"], x["type"], x.get("subtype") or ""))
    nodes = sorted({e["from"] for e in edges} | {e["to"] for e in edges})
    doc = {
        "schema_version": "2.0.0",
        "builder_version": BUILDER_VERSION,
        "generated_from_commit": dec.get("generated_from_commit", ""),
        "rule": "只有 review_decisions.edges 中具可回指原文證據的關係才會進入本檔；"
                "Jaccard 相似度僅作召回，不得直接視為 alternative。",
        "nodes": nodes,
        "edges": edges,
    }
    return canonical(doc)


def build() -> tuple[dict, str, str, str, list[str]]:
    ex = load_json(EXTRACT)
    dec = load_json(DECISIONS)
    src = Source(ex)
    refs = script_script_refs(src)
    errors = check_decisions(dec, src, refs)
    stats = build_stats(src, dec, refs)
    report = render_report(stats)
    rel_md = render_relations_md(dec, src)
    rel_json = render_relationships(dec, src)
    return stats, report, rel_md, rel_json, errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    stats, report, rel_md, rel_json, errors = build()
    if errors:
        for e in errors[:20]:
            print(f"FAIL  {e}", file=sys.stderr)
        return 1

    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "registry_stats.json": canonical(stats),
        "SKL05_PRECONDITION_12_REPORT.md": report,
        "SKL05_RELATION_MATRIX.md": rel_md,
    }
    # 正式衍生資料（與 generated/ 同一來源；F1 修復後由 builder 產出）
    formal_files = {"skill_relationships.json": rel_json}
    drift = []
    for name, content in list(files.items()) + list(formal_files.items()):
        p = (OUT if name in files else ROOT / "docs" / "audit" / "skl05") / name
        if args.check:
            cur = p.read_text(encoding="utf-8") if p.exists() else None
            if cur != content:
                drift.append(name)
            continue
        p.write_text(content, encoding="utf-8")
    if args.check:
        if drift:
            print(f"FAIL  registry drift：{drift}")
            return 1
        print(f"PASS  registry 與 generated/／正式資料一致（{len(files)}＋{len(formal_files)} 檔）")
        return 0
    print(f"wrote {len(files)} 檔到 {OUT.relative_to(ROOT)} ＋ {len(formal_files)} 檔正式資料")
    print(canonical({"skills": stats["total_skills"], "edges": stats["relations"]["unique_edges"],
                     "exec": stats["execution_type"], "media": stats["media_capability"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
