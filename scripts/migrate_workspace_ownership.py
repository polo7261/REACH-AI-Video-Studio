#!/usr/bin/env python3
"""S2 migration：既有專案補 workspace_id ＋ 每位使用者建 personal workspace（設計 §9）。

用法：
  --dry-run --legacy-owner <uid>   只列出將做的異動（含 jobs/voice_clones 補欄數量），不改任何資料
  （無旗標）--legacy-owner <uid>   實跑：備份 → PG 003 → 建 personal → 補欄（冪等，可重跑）
  --rollback --from data.bak-<ts>/ 還原 data/ 與 PG、DROP users.reset_notice、移除 003 記錄

--legacy-owner（設計 §9.2）：必填（rollback 除外）；該 user 必須存在且為 owner/admin；
既有專案、jobs、voice_clones 全部歸到該帳號的 personal workspace。

驗收（設計 §9.6）：dry-run 前後專案檔 hash＋PG 表 dump 不變；rollback 後逐檔 hash、
PG 各表 row count/hash 與備份一致，且 users 無 reset_notice 欄。
只允許在測試 DB＋REACH_DATA_DIR 暫存驗證；正式資料先自行備份。

注意：dry-run／rollback 路徑不 import reach_video.config——其 import 有 mkdir 副作用
（設計 §7b 只讀／不變基線）；路徑由 REACH_DATA_DIR 環境變數本地推導（語意與 config 相同）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 與 reach_video/config 相同的推導（env 優先），但不 import config 以避免 mkdir 副作用
DATA_DIR = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()
PROJECTS = DATA_DIR / "projects"
JOBS = DATA_DIR / "jobs"

# 備份涵蓋全部會被 003/移轉影響的表（r1 #21：補 password_credentials/sessions/invitations，
# 移除不存在的 audit_log）。
BACKUP_TABLES = ("users", "password_credentials", "sessions", "invitations",
                 "audit_logs", "system_settings", "schema_migrations",
                 "workspaces", "workspace_members", "workspace_invitations")
# 還原順序依 FK 拓撲：users 先於所有引用它的表；schema_migrations 無 FK 放最後。
# （F5：僅還原 003 之前存在的表；003 新建表由 schema 逆操作 DROP。）
RESTORE_ORDER = ("users", "password_credentials", "sessions", "invitations",
                 "audit_logs", "schema_migrations")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan_files() -> list[Path]:
    return sorted(PROJECTS.glob("*.json"))


def job_files() -> list[Path]:
    return sorted(JOBS.glob("*.json")) if JOBS.is_dir() else []


def load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def atomic_write_json(path: Path, obj: dict) -> None:
    """原子寫（沿續 tag_projects 既有做法）：tmp + os.replace。"""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _plan_owner_hint(plan: dict):
    """舊制擁有者線索：plan 內無 ownership 欄 → 回 None（交由 --legacy-owner 決定）。"""
    return plan.get("owner_id") or plan.get("created_by")


def _pg_cmd(url: str) -> tuple[str, list[str]]:
    """回傳 (url, cmd 前綴)。本機同時有 pg_dump 與 psql → (url, [])；否則 docker exec（旗標在二進位後）→ ("", [...])。"""
    import shutil as _sh
    from urllib.parse import urlparse

    if _sh.which("pg_dump") and _sh.which("psql"):  # F5-a：兩個二進位都存在才走本機
        return url, []
    parsed = urlparse(url)
    dbn = parsed.path.lstrip("/")
    # docker exec -i CONTAINER <pg_dump|psql> -U user -d db ...（-i：psql 還原走 stdin）
    return "", ["docker", "exec", "-i", "reach-iam-postgres", "__BIN__", "-U", parsed.username, "-d", dbn]


def _pg_run(prefix: list[str], binary: str, args: list[str], **kw) -> subprocess.CompletedProcess:
    # F5-a：local 模式（prefix=[]）需自行補 binary；docker 模式以 __BIN__ 佔位替換
    if prefix:
        cmd = [binary if a == "__BIN__" else a for a in prefix]
    else:
        cmd = [binary]
    cmd += [a for a in args if a]
    if binary == "psql":
        # F5：script 內 SQL 錯誤預設不中止且 rc=0——必須 ON_ERROR_STOP 才能可靠偵測還原失敗
        idx = cmd.index("psql")
        cmd[idx + 1:idx + 1] = ["-v", "ON_ERROR_STOP=1"]
    return subprocess.run(cmd, **kw)


def backup(pg_dump_dir: Path) -> None:
    from reach_video.iam import db
    url, prefix = _pg_cmd(db.url())
    pg_dump_dir.mkdir(parents=True, exist_ok=True)
    for table in BACKUP_TABLES:
        r = _pg_run(prefix, "pg_dump", ["--data-only", "--table", table, url],
                    capture_output=True, text=True)
        if r.returncode == 0:
            (pg_dump_dir / f"{table}.sql").write_text(r.stdout, encoding="utf-8")
        else:
            print(f"⚠ pg_dump {table} 失敗：{r.stderr.strip()[:200]}")
    print(f"備份 PG 完成：{pg_dump_dir}")


def apply_003() -> None:
    from reach_video.iam import db
    db.migrate()


def resolve_legacy_owner(uid: int) -> dict:
    """--legacy-owner 驗證（設計 §9.2）：user 存在、active、role 為 owner/admin。"""
    from reach_video.iam import db

    with db.tx() as cur:
        user = cur.execute("SELECT * FROM users WHERE id = %s", (uid,)).fetchone()
        candidates = cur.execute(
            "SELECT id, email, system_role FROM users "
            "WHERE system_role IN ('owner', 'admin') AND status = 'active' ORDER BY id"
        ).fetchall()
    if user is None:
        raise SystemExit(f"--legacy-owner：user {uid} 不存在")
    if user["status"] != "active":
        raise SystemExit(f"--legacy-owner：user {uid}（{user['email']}）非 active")
    if user["system_role"] not in ("owner", "admin"):
        raise SystemExit(f"--legacy-owner：user {uid}（{user['email']}）role={user['system_role']}，須為 owner/admin")
    print(f"承接者：user {uid}（{user['email']}，{user['system_role']}）；"
          f"owner/admin 候選共 {len(candidates)} 人：{[(c['id'], c['email']) for c in candidates]}")
    return user


def ensure_personal_for_all() -> dict:
    """為每位 active 使用者建 personal workspace；回傳 user_id → workspace_id（wid 為不透明字串）。"""
    from reach_video.iam import db, service

    mapping: dict = {}
    with db.tx() as cur:
        users = cur.execute("SELECT * FROM users WHERE status = 'active'").fetchall()
        for u in users:
            ws = service.ensure_personal_workspace(cur, u)
            mapping[u["id"]] = ws["id"]
    return mapping


def tag_projects(mapping: dict, owner_map: dict, legacy_uid: int | None) -> list[tuple[Path, object]]:
    changed: list[tuple[Path, object]] = []
    for path in plan_files():
        plan = load(path)
        if plan is None:
            continue
        if plan.get("workspace_id"):
            continue  # 已標記 → 冪等略過
        pid = str(plan.get("id") or path.stem)
        uid = owner_map.get(pid) if owner_map else None
        if uid is None:
            uid = _plan_owner_hint(plan)
        if uid is None:
            uid = legacy_uid  # 設計 §9.2：全部歸承接者的 personal
        wid = mapping.get(uid) if uid is not None else None
        if wid is None:
            print(f"  ⚠ 無法判定擁有者：{pid}（未標記，留給人工；可用 --owner-map/--legacy-owner）")
            continue
        plan["workspace_id"] = wid
        atomic_write_json(path, plan)
        changed.append((path, wid))
    return changed


def tag_jobs(mapping: dict, legacy_uid: int | None) -> tuple[int, int]:
    """jobs 補 workspace_id（job→project→workspace）＋ created_by（設計 §2.3/§9.2）。

    回傳 (補 workspace_id 數, 補 created_by 數)。
    """
    plans_by_pid: dict[str, dict] = {}
    for path in plan_files():
        plan = load(path)
        if plan is not None and plan.get("workspace_id"):
            plans_by_pid[str(plan.get("id") or path.stem)] = plan
    n_ws = n_cb = 0
    for path in job_files():
        job = load(path)
        if job is None:
            continue
        touched = False
        if not job.get("workspace_id"):
            plan = plans_by_pid.get(str(job.get("project_id") or ""))
            wid = plan.get("workspace_id") if plan else mapping.get(legacy_uid) if legacy_uid is not None else None
            if wid is not None:
                job["workspace_id"] = wid
                n_ws += 1
                touched = True
            else:
                print(f"  ⚠ job {path.stem} 無法解析所屬專案的 workspace（未補 workspace_id）")
        if not job.get("created_by"):
            if legacy_uid is not None:
                job["created_by"] = legacy_uid
                n_cb += 1
                touched = True
        if touched:
            atomic_write_json(path, job)
    return n_ws, n_cb


def tag_voice_clones(legacy_uid: int | None) -> int:
    """voice_clones.json 補 created_by（設計 §2.3：只記建立者，不記 workspace_id）。

    索引格式：dict {voice_id: {created_by, created_at}}；相容讀舊 list。
    """
    path = DATA_DIR / "voice_clones.json"
    if not path.is_file() or legacy_uid is None:
        return 0
    try:
        index = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    n = 0
    changed = False
    entries = index.values() if isinstance(index, dict) else index
    for v in entries:
        if isinstance(v, dict) and not v.get("created_by"):
            v["created_by"] = legacy_uid
            n += 1
            changed = True
    if changed:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    return n


def do_dry_run(legacy_uid: int | None) -> int:
    files = plan_files()
    untagged = [p for p in files if (load(p) or {}).get("workspace_id") is None]
    jobs_missing_ws = jobs_missing_cb = 0
    for path in job_files():
        job = load(path) or {}
        if not job.get("workspace_id"):
            jobs_missing_ws += 1
        if not job.get("created_by"):
            jobs_missing_cb += 1
    vc_missing_cb = 0
    vc_path = DATA_DIR / "voice_clones.json"
    if vc_path.is_file():
        try:
            raw_index = json.loads(vc_path.read_text(encoding="utf-8"))
            entries = raw_index.values() if isinstance(raw_index, dict) else raw_index
            vc_missing_cb = sum(1 for v in entries
                                if isinstance(v, dict) and not v.get("created_by"))
        except (OSError, ValueError):
            pass
    users = 0
    if os.environ.get("DATABASE_URL", "").strip():
        from reach_video.iam import db

        with db.tx() as cur:
            users = cur.execute("SELECT count(*) AS n FROM users WHERE status='active'").fetchone()["n"]
    print(f"dry-run：將建 personal workspace × {users}；將補欄專案檔 × {len(untagged)}、"
          f"jobs（workspace_id × {jobs_missing_ws}、created_by × {jobs_missing_cb}）、"
          f"voice_clones（created_by × {vc_missing_cb}）：")
    for p in untagged:
        print(f"  - {p.name} → 承接者（user {legacy_uid}）personal")
    print("（不改任何資料）")
    return 0


def do_rollback(from_dir: Path) -> int:
    if not from_dir.is_dir():
        print(f"找不到備份目錄：{from_dir}", file=sys.stderr)
        return 2
    # ① data/ 整體覆回（projects/jobs/media/voice_clones——含 jobs/voice_clones 補欄的逆操作）
    for sub in ("projects", "jobs", "media", "voice_clones.json"):
        src = from_dir / sub
        dst = DATA_DIR / sub
        if src.is_dir():
            if dst.is_dir():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        elif src.is_file():
            shutil.copy2(src, dst)
    # ②③ PG：清空→依 FK 拓撲還原→移除 003 schema 變更（先還原、後 DROP，順序不破壞還原）
    dump_dir = from_dir / "pg" if (from_dir / "pg").is_dir() else from_dir
    from reach_video.iam import db
    url, prefix = _pg_cmd(db.url())
    with db.tx() as cur:  # 遷移可能改動過這些表的內容 → 全部清空後還原
        existing = {r["tablename"] for r in cur.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()}
        targets = [t for t in BACKUP_TABLES if t in existing]
        if targets:
            cur.execute(f"TRUNCATE {', '.join(targets)} RESTART IDENTITY CASCADE")
    failed: list[str] = []
    # F5：只還原 003 之前就存在的表（RESTORE_ORDER）；003 新建的表（workspaces/members/
    # invitations/system_settings）由下方 schema 逆操作 DROP，還原它們沒有意義。
    for table in RESTORE_ORDER:
        sql = dump_dir / f"{table}.sql"
        if not sql.is_file():
            print(f"  · {table}：備份目錄無 dump，略過")
            continue
        r = _pg_run(prefix, "psql", ["-q", "-f", "-", url],
                    input=sql.read_text(encoding="utf-8"), capture_output=True, text=True)
        if r.returncode != 0:
            failed.append(table)
            print(f"✗ 還原 {table} 失敗（rc={r.returncode}）：{r.stderr.strip()[:300]}")
    if failed:
        # F5：schema 逆操作不可在還原不完整時執行（失敗即中止，保留現場供檢查/重跑）
        print(f"rollback 中止：{len(failed)} 個表還原失敗（{', '.join(failed)}）——"
              f"schema 逆操作未執行；檢查備份後重跑", file=sys.stderr)
        return 1
    with db.tx() as cur:
        cur.execute("ALTER TABLE users DROP COLUMN IF EXISTS reset_notice")  # 003 逆操作（D36 定案）
        cur.execute("DROP TABLE IF EXISTS workspace_invitations")
        cur.execute("DROP TABLE IF EXISTS workspace_members")
        cur.execute("DROP INDEX IF EXISTS uq_personal_per_user")
        cur.execute("DROP TABLE IF EXISTS workspaces")
        cur.execute("ALTER TABLE audit_logs DROP COLUMN IF EXISTS state")
        cur.execute("DROP TABLE IF EXISTS system_settings")
        cur.execute("DELETE FROM schema_migrations WHERE name = '003_workspaces.sql'")
    print("rollback 完成：data/ 與 PG 已還原；重跑 003 可行")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--rollback", action="store_true")
    ap.add_argument("--from", dest="from_dir")
    ap.add_argument("--legacy-owner", type=int, dest="legacy_owner",
                    help="承接者 user_id（設計 §9.2：必填——須存在且為 owner/admin；rollback 除外）")
    ap.add_argument("--owner-map", help="JSON 檔：{\"project_id\": user_id}，逐專案覆寫承接者")
    args = ap.parse_args()

    if args.rollback:
        if not args.from_dir:
            print("--rollback 需 --from <備份目錄>", file=sys.stderr)
            return 2
        return do_rollback(Path(args.from_dir))

    if args.legacy_owner is None:
        print("--legacy-owner <user_id> 必填（設計 §9.2：既有專案與資源全部歸該帳號的 personal workspace）",
              file=sys.stderr)
        return 2

    has_db = bool(os.environ.get("DATABASE_URL", "").strip())
    if has_db:
        resolve_legacy_owner(args.legacy_owner)

    if args.dry_run:
        return do_dry_run(args.legacy_owner)

    owner_map: dict = {}
    if args.owner_map:
        owner_map = {str(k): v for k, v in json.loads(Path(args.owner_map).read_text()).items()}

    bak = DATA_DIR.parent / f"data.bak-{time.strftime('%Y%m%d-%H%M%S')}"
    # ① 備份 data/（受 REACH_DATA_DIR 邊界）＋ PG
    shutil.copytree(DATA_DIR, bak, dirs_exist_ok=True)
    if has_db:
        backup(bak / "pg")
    # ② PG 003（冪等）＋ personal workspaces
    if has_db:
        apply_003()
        mapping = ensure_personal_for_all()
    else:
        mapping = {}
        print("⚠ DATABASE_URL 未設定：無法建 personal workspace／驗證承接者，僅能補 created_by")
    # ③ 專案檔／jobs／voice_clones 補欄（冪等）
    changed = tag_projects(mapping, owner_map, args.legacy_owner)
    n_job_ws, n_job_cb = tag_jobs(mapping, args.legacy_owner)
    n_vc = tag_voice_clones(args.legacy_owner)
    print(f"完成：建立 personal × {len(mapping)}、補欄專案 × {len(changed)}、"
          f"jobs（workspace_id × {n_job_ws}、created_by × {n_job_cb}）、"
          f"voice_clones（created_by × {n_vc}）；備份於 {bak}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
