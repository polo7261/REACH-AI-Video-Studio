#!/usr/bin/env python3
"""D16b：工作區一致性檢查（只讀；設計 docs/design/s2-workspace-ownership.md §7b）。

檢查（任一發現 → 結束碼 1；無發現 → 0）：
  ①孤兒專案——專案檔缺 workspace_id 欄
  ②無效 workspace_id——不存在於 PG workspaces
  ③PG workspace 無任何 owner 成員
  ④workspace_members 引用不存在的 user（FK 應擋，仍列出）
  ⑤voice_clones 索引的 created_by 不存在於 users
  ⑥移轉 audit 殘留——project_move 停在 state='pending'（現值已等於／不等於 meta 目標都回報）

環境：DATABASE_URL（正式或測試）、REACH_DATA_DIR（預設 ./data）。只讀，不寫任何資料。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 與 reach_video/config 相同的推導（env 優先），但不 import config——其 import 會 mkdir
# data/projects/jobs/media（設計 §7b：本腳本只讀，不得觸發寫入）。
DATA_DIR = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()

ISSUES: list[str] = []


def issue(msg: str) -> None:
    ISSUES.append(msg)
    print("✗", msg)


def main() -> int:
    # ---- 檔案側
    projects: dict[str, dict] = {}
    for path in sorted((DATA_DIR / "projects").glob("*.json")):
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            issue(f"①專案檔無法解析：{path.name}（{exc}）")
            continue
        projects[plan.get("id") or path.stem] = plan
        if not plan.get("workspace_id"):
            issue(f"①孤兒專案（缺 workspace_id）：{plan.get('id') or path.stem}")

    voice_index_path = DATA_DIR / "voice_clones.json"
    # 索引格式：dict {voice_id: {created_by, created_at}}；相容讀舊 list（設計 §2.3）
    voice_index: list[tuple] = []  # (voice_id, entry)
    if voice_index_path.is_file():
        try:
            raw_index = json.loads(voice_index_path.read_text(encoding="utf-8"))
            if isinstance(raw_index, dict):
                voice_index = [(vid, e) for vid, e in raw_index.items() if isinstance(e, dict)]
            else:
                voice_index = [(v.get("voice_id"), v) for v in raw_index if isinstance(v, dict)]
        except (OSError, ValueError) as exc:
            issue(f"⑤voice_clones.json 無法解析：{exc}")

    # ---- PG 側
    pg_ws: dict[int, dict] = {}
    pg_members: list[dict] = []
    pg_users: set[int] = set()
    move_pending: list[dict] = []
    db_ok = bool(os.environ.get("DATABASE_URL", "").strip())
    if db_ok:
        from reach_video.iam import db

        with db.tx() as cur:
            pg_ws = {r["id"]: r for r in cur.execute("SELECT * FROM workspaces").fetchall()}
            pg_members = cur.execute(
                "SELECT workspace_id, user_id, role FROM workspace_members").fetchall()
            pg_users = {r["id"] for r in cur.execute("SELECT id FROM users").fetchall()}
            move_pending = cur.execute(
                "SELECT id, actor_id, detail, at FROM audit_logs "
                "WHERE action='project_move' AND state='pending' ORDER BY id").fetchall()

        for pid, plan in projects.items():
            wid = plan.get("workspace_id")
            if wid and wid not in pg_ws:
                issue(f"②無效 workspace_id：專案 {pid} → {wid}（不存在於 workspaces）")
        counts: dict[int, int] = {}
        for m in pg_members:
            if m["role"] == "owner":  # ③：以 owner 成員計（personal 建立時必帶 owner，同樣檢查）
                counts[m["workspace_id"]] = counts.get(m["workspace_id"], 0) + 1
            if m["user_id"] not in pg_users:
                issue(f"④成員引用不存在的 user：workspace {m['workspace_id']} → user {m['user_id']}")
        for wid in pg_ws:
            if counts.get(wid, 0) == 0:
                issue(f"③workspace 無任何 owner 成員：{wid}（type={pg_ws[wid]['type']}）")
        user_ids = {m["user_id"] for m in pg_members}
        for vid, v in voice_index:
            cb = v.get("created_by")
            if db_ok and cb is not None and cb not in pg_users:
                issue(f"⑤voice clone {vid} 的 created_by={cb} 不存在於 users")

    # ---- 檔案↔PG 交叉（DB 不可用時只檢檔案側）
    if db_ok:
        for row in move_pending:
            detail = row.get("detail") or {}
            pid = str(detail.get("pid") or detail.get("resource_id") or "")
            to = detail.get("to") or detail.get("target_workspace_id")
            plan = projects.get(pid)
            if plan is None:
                issue(f"⑥移轉殘留：audit #{row['id']} 指向不存在的專案 {pid}（state=pending）")
            elif to is not None and plan.get("workspace_id") == to:
                issue(f"⑥移轉殘留（②完成③崩潰——move 已生效僅缺 done）：audit #{row['id']} pid={pid}")
            else:
                issue(f"⑥移轉殘留（②前崩潰——move 未生效）：audit #{row['id']} pid={pid} to={to}")

    print(f"\n檢查完成：專案 {len(projects)}、workspaces {len(pg_ws) if db_ok else '（DB 未設定）'}、"
          f"發現 {len(ISSUES)} 項")
    return 1 if ISSUES else 0


if __name__ == "__main__":
    raise SystemExit(main())
