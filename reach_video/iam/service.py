"""IAM 核心：本地帳號、Session、邀請/重設、稽核。不含 HTTP，方便單元測試。

**鎖順序（r4 M2C-05；全專案一致，違者可能死鎖）**

    users → invitations → password_credentials → sessions
          → oauth_codes → oauth_grants → tokens（access/refresh）

規則：一個交易若會同時碰到多張表，必須**依序**取得鎖，且 `users` 該列的鎖
（`db.lock_user`）必須是第一個鎖。不得先鎖下游表再回頭要 users 的鎖
（例：redeem 先鎖 invitations、再鎖 users → 與 change_password 先鎖 users、
再更新 invitations 形成循環）。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from psycopg.errors import CheckViolation, UniqueViolation
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from . import db

MIN_PASSWORD = 12
MAX_PASSWORD = 256
MAX_FAILED = 5
LOCK_MINUTES = 15
SESSION_DAYS = 7
INVITE_DAYS = 7
MAX_PENDING = 200  # 待核准帳號上限，避免註冊被灌爆
EMAIL_RE = re.compile(r"[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,63}")
ROLE_RANK = {"member": 1, "service": 1, "admin": 2, "owner": 3}

_hasher = PasswordHasher()  # argon2id 預設參數
_DUMMY_HASH = _hasher.hash("reach-dummy-password")  # 帳號不存在時仍做一次驗證，避免以耗時探測帳號


class IamError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_email(raw: str) -> str:
    email = (raw or "").strip().lower()
    # M3-r2：多位址／顯示名稱字元（, ; < > 引號）→ 422（語義是「多個值」而非單純格式錯）
    if not email.isascii() or any(c in email for c in ",;<>\"'"):
        raise IamError("Email 格式不正確（不可含多位址或 , ; < > 引號）", 422)
    if not EMAIL_RE.fullmatch(email):
        raise IamError("Email 格式不正確")
    return email


def check_password_policy(password: str) -> None:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        raise IamError(f"密碼至少 {MIN_PASSWORD} 個字元")
    if len(password) > MAX_PASSWORD:
        raise IamError(f"密碼不可超過 {MAX_PASSWORD} 個字元")


@db.holds_user_lock("呼叫端已持 actor 的 users 鎖；actor_id 為 NULL 時不涉及 users 列")
def audit(cur, action: str, actor_id: int | None = None, target: str = "", ip: str = "", detail: dict | None = None) -> int:
    """寫入稽核記錄（audit_logs，設計 §5 audit-first）並回傳記錄 id。

    回傳的 id 供需要「事件唯一識別」的呼叫端使用（如 D28 的 reset_notice.id，
    設計 §6：notice id 取該次 password_reset 稽核記錄的 id）。
    """
    cur.execute(
        "INSERT INTO audit_logs (actor_id, action, target, ip, detail) VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (actor_id, action, target, ip, json.dumps(detail or {}, ensure_ascii=False)),
    )
    return cur.fetchone()["id"]


def active_admin_emails() -> list[str]:
    """M3-r1 G：active 的 Owner/Admin emails（register 申請通知收件人）。"""
    with db.tx() as cur:
        cur.execute("SELECT email FROM users WHERE status = 'active' AND system_role IN ('owner', 'admin')"
                    " ORDER BY id")
        return [r["email"] for r in cur.fetchall()]


def public_user(row: dict) -> dict:
    return {k: row[k] for k in ("id", "email", "display_name", "system_role", "status")}


# ------------------------------------------------------------------ workspaces（S2）
@db.holds_user_lock("呼叫端已持該使用者的 users 鎖（建立中的新使用者則該列尚未存在）")
def ensure_personal_workspace(cur, user: dict) -> dict:
    """交易式 get-or-create 個人工作區（設計 §2.1：冪等、併發安全）。

    必須在呼叫方的交易/游標內執行：workspace.id 為不透明 TEXT 'w_<hex10>'，
    由伺服器端以 secrets.token_hex(5) 產生（設計 §2.1；呼叫端不得假設其為整數）。
    衝突以 partial unique index uq_personal_per_user 的「索引推斷」吸收
    （ON CONFLICT (created_by) WHERE ...），併發下兩個首登只會有一個 INSERT 生效，
    兩者取回同一列。
    """
    wid = "w_" + secrets.token_hex(5)  # 'w_' + 10 hex（設計 §2.1）
    cur.execute(
        "SELECT * FROM workspaces WHERE created_by = %s AND type = 'personal' "
        "AND archived_at IS NULL ORDER BY id LIMIT 1",
        (user["id"],),
    )
    ws = cur.fetchone()
    if ws:
        return ws
    cur.execute(
        "INSERT INTO workspaces (id, type, name, created_by) VALUES (%s, 'personal', %s, %s) "
        "ON CONFLICT (created_by) WHERE type = 'personal' AND archived_at IS NULL DO NOTHING",
        (wid, (user.get("display_name") or user.get("email") or "").strip()[:60], user["id"]),
    )
    cur.execute(
        "SELECT * FROM workspaces WHERE created_by = %s AND type = 'personal' "
        "AND archived_at IS NULL ORDER BY id LIMIT 1",
        (user["id"],),
    )
    ws = cur.fetchone()
    cur.execute(
        "INSERT INTO workspace_members (workspace_id, user_id, role, added_by) VALUES (%s, %s, 'owner', %s) "
        "ON CONFLICT (workspace_id, user_id) DO NOTHING",
        (ws["id"], user["id"], user["id"]),
    )
    audit(cur, "personal_workspace_ensure", user["id"], ws["id"])
    return ws


# ------------------------------------------------------------------ users
@db.holds_user_lock("新建使用者：該 users 列尚未存在，無既有列可鎖")
def _create_user(cur, email: str, password: str, role: str, display_name: str) -> dict:
    """建立帳號（密碼需先通過檢核），並於**同一交易內**建立其個人工作區
    （S2 設計 §2.1/§2.2：註冊核准／邀請兌換／bootstrap 即建立，不得只靠登入 backstop）。"""
    check_password_policy(password)
    cur.execute("SELECT 1 FROM users WHERE email = %s", (email,))
    if cur.fetchone():
        raise IamError("此 Email 已被使用", 409)
    try:
        cur.execute(
            "INSERT INTO users (email, display_name, system_role) VALUES (%s, %s, %s) RETURNING *",
            (email, display_name.strip()[:60], role),
        )
    except (UniqueViolation, CheckViolation):
        raise IamError("此 Email 已被使用或格式不支援", 409) from None
    user = cur.fetchone()
    cur.execute("INSERT INTO password_credentials (user_id, password_hash) VALUES (%s, %s)", (user["id"], _hasher.hash(password)))
    ensure_personal_workspace(cur, user)  # S2：建立即保證個人工作區存在（冪等）
    return user


def registration_enabled() -> bool:
    return os.environ.get("REGISTRATION_ENABLED", "false").strip().lower() == "true"


@db.holds_user_lock("自助註冊：新建 pending 使用者，該 users 列尚未存在")
def register(email: str, password: str, display_name: str = "", ip: str = "") -> None:
    """自助註冊：建立 pending 的 member，須經 Owner/Admin 核准。Email 已存在時不洩漏，行為與成功一致。"""
    if not registration_enabled():
        raise IamError("目前未開放註冊", 403)
    email = normalize_email(email)
    check_password_policy(password)
    password_hash = _hasher.hash(password)  # 無論帳號是否存在都雜湊一次，避免時序差異
    with db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM users WHERE status = 'pending'")
        if cur.fetchone()["n"] >= MAX_PENDING:
            raise IamError("待核准申請已達上限，請聯絡管理員", 503)
        cur.execute(
            "INSERT INTO users (email, display_name, system_role, status) VALUES (%s, %s, 'member', 'pending') "
            "ON CONFLICT (email) DO NOTHING RETURNING id",
            (email, display_name.strip()[:60]),
        )
        row = cur.fetchone()
        if not row:
            audit(cur, "register_dup", None, email, ip)
            return
        cur.execute("INSERT INTO password_credentials (user_id, password_hash) VALUES (%s, %s)", (row["id"], password_hash))
        audit(cur, "register", row["id"], email, ip)


def bootstrap_owner(email: str, password: str, display_name: str = "", ip: str = "") -> dict:
    """一次性：僅在系統沒有任何 owner 時可建立第一位 Owner；無預設密碼。"""
    email = normalize_email(email)
    with db.tx() as cur:
        cur.execute("LOCK TABLE users IN EXCLUSIVE MODE")
        cur.execute("SELECT 1 FROM users WHERE system_role = 'owner'")
        if cur.fetchone():
            raise IamError("已存在 Owner，Bootstrap 已不可用", 409)
        user = _create_user(cur, email, password, "owner", display_name)
        audit(cur, "bootstrap_owner", user["id"], email, ip)
        return public_user(user)


def get_user(user_id: int) -> dict | None:
    with db.tx() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        return cur.fetchone()


def list_users() -> list[dict]:
    with db.tx() as cur:
        cur.execute("SELECT * FROM users ORDER BY id")
        return [{**public_user(r), "created_at": r["created_at"].isoformat() if r.get("created_at") else None}
                for r in cur.fetchall()]


@db.retriable_tx
def update_user(actor: dict, user_id: int, status: str | None, role: str | None, display_name: str | None, ip: str = "") -> dict:
    """Admin 只能管理 member；Owner 才能指派 admin。最後一位 Owner 不可被停用或降級。

    核准（status → 'active'）時於同一交易內 ensure_personal_workspace（S2 設計 §2.1/§2.2）。
    """
    status, role = status or None, role or None
    display_name = display_name if display_name else None
    if status not in (None, "active", "disabled") or role not in (None, "admin", "member"):
        raise IamError("status 或 role 值不正確")
    with db.tx() as cur:
        # r5（M2C-05）：users → sessions／invitations／tokens；actor（audit_logs.actor_id FK）
        # 與 target 依 id 固定順序一起鎖，避免多使用者鎖互等。
        for uid in sorted({int(actor["id"]), int(user_id)}):
            db.lock_user(cur, uid)
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        target = cur.fetchone()
        if not target:
            raise IamError("找不到使用者", 404)
        if target["system_role"] == "owner" and (status == "disabled" or role):
            raise IamError("不可停用或降級 Owner", 403)
        if ROLE_RANK[target["system_role"]] >= ROLE_RANK[actor["system_role"]] and target["id"] != actor["id"]:
            raise IamError("權限不足：不可管理同級或更高角色", 403)
        if role == "admin" and actor["system_role"] != "owner":
            raise IamError("只有 Owner 可指派 Admin", 403)
        if user_id == actor["id"] and status == "disabled":
            raise IamError("不可停用自己", 400)
        cur.execute(
            "UPDATE users SET status = COALESCE(%s, status), system_role = COALESCE(%s, system_role), "
            "display_name = COALESCE(%s, display_name) WHERE id = %s RETURNING *",
            (status, role, display_name.strip()[:60] if display_name is not None else None, user_id),
        )
        updated = cur.fetchone()
        if updated["status"] == "active" and status == "active":
            ensure_personal_workspace(cur, updated)  # S2 §2.2：核准（啟用）即建立個人工作區（同交易內）
        if status == "disabled" or role:  # 停用或權限變更：立即撤銷既有 Session 與 PAT（M2-2）
            cur.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
            cur.execute("DELETE FROM invitations WHERE user_id = %s AND purpose = 'reset' AND used_at IS NULL", (user_id,))
            from reach_video.iam import tokens as _tokens
            _tokens.revoke_all_for_user(user_id, ip=ip, cur=cur)
            # M2C-05：停用／改權限 → 作廢未兌換的 authorization code 與進行中 pending（同一交易）
            from reach_video.iam import oauth as _oauth
            _oauth.revoke_codes_for_user(user_id, cur=cur)
            _oauth.revoke_pending_for_user(user_id, cur=cur)
        audit(cur, "user_update", actor["id"], str(user_id), ip, {"status": status, "role": role})
        return public_user(updated)


# ------------------------------------------------------------------ login / session
@db.retriable_tx
def login(email: str, password: str, ip: str = "", user_agent: str = "") -> tuple[str, dict]:
    """成功回傳 (session_token, user)。所有失敗一律同一訊息，避免洩漏帳號是否存在。

    r4（M2C-05）鎖順序：users → password_credentials → sessions。
    先**無鎖探查** user → 鎖 users 該列 → 再鎖 password_credentials → 最後 INSERT session。
    舊順序（先鎖 password_credentials，再由 session 的 FK 要 users 的 KEY SHARE）會與
    change_password（先鎖 users FOR UPDATE、再等同一 credential）互相等待。
    """
    generic = IamError("帳號或密碼錯誤，或帳號已被鎖定／停用", 401)
    try:
        email = normalize_email(email)
    except IamError:
        raise generic from None
    if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD:
        raise generic
    session_token, user, pending = "", None, False
    with db.tx() as cur:
        cur.execute("SELECT id FROM users WHERE email = %s", (email,))
        probe = cur.fetchone()
        if not probe:
            _verify(_DUMMY_HASH, password)
            audit(cur, "login_fail", None, "", ip, {"reason": "unknown"})  # 不記錄未知帳號輸入（常是誤填的密碼）
        else:
            db.lock_user(cur, probe["id"])  # ① users（統一序列化起點）
            cur.execute(
                "SELECT password_hash, failed_count, locked_until FROM password_credentials "
                "WHERE user_id = %s FOR UPDATE", (probe["id"],))  # ② password_credentials
            cred = cur.fetchone()
            cur.execute("SELECT * FROM users WHERE id = %s", (probe["id"],))
            row = cur.fetchone()
            locked = bool(cred and cred["locked_until"] and cred["locked_until"] > _now())
            ok = bool(cred) and not locked and _verify(cred["password_hash"], password)
            if locked or row["status"] != "active" or not ok:
                if not ok and not locked and cred:
                    _record_failure(cur, {**cred, "id": row["id"]})
                pending = ok and not locked and row["status"] == "pending"  # 密碼正確才告知待核准
                reason = "locked" if locked else row["status"] if row["status"] != "active" else "bad_password"
                audit(cur, "login_fail", row["id"], email, ip, {"reason": reason})
            else:
                cur.execute("UPDATE password_credentials SET failed_count = 0, locked_until = NULL WHERE user_id = %s", (row["id"],))
                ensure_personal_workspace(cur, row)  # S2：登入即保證個人工作區存在（冪等）
                session_token = _new_session(cur, row["id"], ip, user_agent)  # ③ sessions
                audit(cur, "login_ok", row["id"], email, ip)
                user = public_user(row)
                if row.get("reset_notice"):  # D28 c：未 ack 前每次登入都帶提示
                    user["reset_notice"] = row["reset_notice"]
    if not user:  # 失敗紀錄須先提交，再回報錯誤（避免 rollback 吞掉計數與稽核）
        raise IamError("帳號待管理員核准後才能登入", 403) if pending else generic
    return session_token, user


def _verify(hashed: str, password: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


@db.holds_user_lock("呼叫端（login）已持該使用者的 users 鎖")
def _record_failure(cur, row: dict) -> None:
    failed = row["failed_count"] + 1
    locked_until = _now() + timedelta(minutes=LOCK_MINUTES) if failed >= MAX_FAILED else None
    cur.execute(
        "UPDATE password_credentials SET failed_count = %s, locked_until = %s WHERE user_id = %s",
        (0 if locked_until else failed, locked_until, row["id"]),
    )


@db.holds_user_lock("呼叫端（login／create_session）已持該使用者的 users 鎖")
def _new_session(cur, user_id: int, ip: str, user_agent: str) -> str:
    token = secrets.token_urlsafe(32)
    cur.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, user_agent, ip) VALUES (%s, %s, %s, %s, %s)",
        (digest(token), user_id, _now() + timedelta(days=SESSION_DAYS), user_agent[:200], ip),
    )
    return token


def create_session(user_id: int, ip: str = "", user_agent: str = "") -> str:
    """建立 session token（Google OIDC 等 OAuth 登入銜接用；M2c）。回明文。

    r4（M2C-05）：先鎖 users 該列再 INSERT session——sessions 的 FK 需要 users 的
    KEY SHARE，與其他交易持 users FOR UPDATE 等待時依鎖順序排隊。
    """
    with db.tx() as cur:
        db.lock_user(cur, user_id)  # ① users
        return _new_session(cur, user_id, ip, user_agent)  # ② sessions


def session_user(token: str) -> dict | None:
    """以 Session token 取得有效且啟用中的使用者；過期／停用回 None。"""
    if not token:
        return None
    with db.tx() as cur:
        cur.execute(
            "SELECT u.*, s.id AS session_id FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = %s AND s.expires_at > now() AND u.status = 'active'",
            (digest(token),),
        )
        return cur.fetchone()


def logout(token: str, user: dict | None, ip: str = "") -> None:
    with db.tx() as cur:
        # r5（M2C-05）：users → sessions（session 的 user_id FK、audit_logs.actor_id FK）
        cur.execute("SELECT user_id FROM sessions WHERE token_hash = %s", (digest(token),))
        probe = cur.fetchone()
        uid = int(probe["user_id"]) if probe else (int(user["id"]) if user else None)
        if uid is not None:
            db.lock_user(cur, uid)
        cur.execute("DELETE FROM sessions WHERE token_hash = %s", (digest(token),))
        if user:
            audit(cur, "logout", user["id"], user["email"], ip)


def list_sessions(user_id: int) -> list[dict]:
    with db.tx() as cur:
        cur.execute("SELECT id, created_at, expires_at, user_agent, ip FROM sessions WHERE user_id = %s ORDER BY id", (user_id,))
        return cur.fetchall()


def revoke_session(user_id: int, session_id: int) -> bool:
    with db.tx() as cur:
        db.lock_user(cur, user_id)  # r5（M2C-05）：users → sessions
        cur.execute("DELETE FROM sessions WHERE id = %s AND user_id = %s", (session_id, user_id))
        return cur.rowcount > 0


@db.retriable_tx
def change_password(user: dict, current: str, new: str, keep_session_id: int | None, ip: str = "") -> None:
    check_password_policy(new)
    with db.tx() as cur:
        # r3（M2C-01/05）：第一步鎖 users——與 OAuth 憑證發放／撤銷同一序列化點，
        # 避免「exchange 在 revoke_all 之後才提交新 token」的空窗（及 code→user 死鎖）。
        db.lock_user(cur, user["id"])
        cur.execute("SELECT password_hash, failed_count, locked_until FROM password_credentials WHERE user_id = %s FOR UPDATE", (user["id"],))
        row = cur.fetchone()
        locked = bool(row and row["locked_until"] and row["locked_until"] > _now())
        ok = bool(row) and not locked and isinstance(current, str) and _verify(row["password_hash"], current)
        if ok:
            _set_password(cur, user["id"], new, keep_session_id)
            audit(cur, "password_change", user["id"], user["email"], ip)
        elif row and not locked:
            _record_failure(cur, {**row, "id": user["id"]})
            audit(cur, "password_change_fail", user["id"], user["email"], ip)
    if not ok:  # 失敗計數須先提交再回報
        raise IamError("目前密碼不正確", 403)


@db.holds_user_lock("呼叫端（change_password／redeem／unlock_account）已持該使用者的 users 鎖")
def _set_password(cur, user_id: int, new: str, keep_session_id: int | None) -> None:
    """設定密碼並撤銷其他 Session 與未使用的 reset token（設計 §6 D28 b）。

    **ack-only 契約（已確認，勿改）**：本函式**不動 reset_notice**——提示僅能由本人
    POST /api/auth/reset-notice-ack（clear_reset_notice 的版本 CAS）清除；
    變更密碼本身不清除提示。
    """
    cur.execute(
        "UPDATE password_credentials SET password_hash = %s, failed_count = 0, locked_until = NULL, changed_at = now() WHERE user_id = %s",
        (_hasher.hash(new), user_id),
    )
    cur.execute("DELETE FROM sessions WHERE user_id = %s AND id IS DISTINCT FROM %s", (user_id, keep_session_id))
    # 密碼已更新：其餘未使用的 reset token 一併失效，避免舊 token 再次接管帳號
    cur.execute("UPDATE invitations SET used_at = now() WHERE user_id = %s AND purpose = 'reset' AND used_at IS NULL", (user_id,))
    # M2-2：改密碼 → 撤銷該使用者全部 PAT（沿用 session 撤銷時機；同一交易）
    from reach_video.iam import tokens as _tokens
    _tokens.revoke_all_for_user(user_id, cur=cur)
    # M2C-05：改密碼 → 作廢未兌換的 authorization code 與進行中 pending（同一交易）
    from reach_video.iam import oauth as _oauth
    _oauth.revoke_codes_for_user(user_id, cur=cur)
    _oauth.revoke_pending_for_user(user_id, cur=cur)


# ------------------------------------------------------------------ invitations / reset
def create_invitation(actor: dict, email: str, role: str, ip: str = "") -> dict:
    email = normalize_email(email)
    if role not in ("admin", "member"):
        raise IamError("role 需為 admin 或 member")
    if role == "admin" and actor["system_role"] != "owner":
        raise IamError("只有 Owner 可邀請 Admin", 403)
    with db.tx() as cur:
        db.lock_user(cur, actor["id"])  # r4：鎖順序 users → invitations（invitations 的 FK 指向 users）
        cur.execute("SELECT 1 FROM users WHERE email = %s", (email,))
        if cur.fetchone():
            raise IamError("此 Email 已有帳號", 409)
        token = secrets.token_urlsafe(32)
        cur.execute(
            "INSERT INTO invitations (purpose, token_hash, email, system_role, created_by, expires_at) VALUES ('invite', %s, %s, %s, %s, %s)",
            (digest(token), email, role, actor["id"], _now() + timedelta(days=INVITE_DAYS)),
        )
        audit(cur, "invite_create", actor["id"], email, ip, {"role": role})
    return {"email": email, "token": token, "expires_in_days": INVITE_DAYS}


@db.retriable_tx
def create_reset(actor: dict, user_id: int, ip: str = "") -> dict:
    """Admin 重設密碼（D28 方案 A 加強）：a) 寫 password_reset 稽核；b) 撤銷目標全部
    Session；c) 寫 reset_notice 強制提示（未 ack 前每次登入重現）。

    reset_notice.id 取**同一交易內**該次 password_reset 稽核記錄的 id
    （audit_logs.id；設計 §6：notice id 為該次 reset 的唯一識別）。
    """
    with db.tx() as cur:
        # r5（M2C-05）：users → sessions／invitations／tokens；actor 與 target 依 id 順序鎖
        for uid in sorted({int(actor["id"]), int(user_id)}):
            db.lock_user(cur, uid)
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        target = cur.fetchone()
        if not target:
            raise IamError("找不到使用者", 404)
        if ROLE_RANK[target["system_role"]] >= ROLE_RANK[actor["system_role"]] and target["id"] != actor["id"]:
            raise IamError("權限不足：不可重設同級或更高角色", 403)
        token = secrets.token_urlsafe(32)
        cur.execute(
            "INSERT INTO invitations (purpose, token_hash, email, user_id, created_by, expires_at) VALUES ('reset', %s, %s, %s, %s, %s)",
            (digest(token), target["email"], user_id, actor["id"], _now() + timedelta(hours=1)),
        )
        reset_at = _now().isoformat()
        # D28 方案 A 加強：a) audit log（其記錄 id 即 notice id）；b) 即時撤銷目標全部 session；
        # c) 強制提示（未 ack 每次登入重現）
        notice_id = str(audit(cur, "password_reset", actor["id"], target["email"], ip, {"at": reset_at}))
        cur.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
        # r2 AUTH-04：發起重設即撤銷目標全部 PAT（與 session 撤銷同交易；沿用 M2-2 時機）
        from reach_video.iam import tokens as _tokens
        _tokens.revoke_all_for_user(user_id, ip=ip, cur=cur)
        # M2C-05：重設密碼 → 作廢未兌換的 authorization code 與進行中 pending（同一交易）
        from reach_video.iam import oauth as _oauth
        _oauth.revoke_codes_for_user(user_id, cur=cur)
        _oauth.revoke_pending_for_user(user_id, cur=cur)
        cur.execute(
            "UPDATE users SET reset_notice = %s WHERE id = %s",
            (json.dumps({"id": notice_id, "by": actor.get("display_name") or actor.get("email", ""), "at": reset_at}, ensure_ascii=False), user_id),
        )
    return {"email": target["email"], "token": token, "expires_in_minutes": 60}


def clear_reset_notice(user: dict, notice_id: str) -> None:
    """D28 c／D35（self 動作）：ack 綁通知版本——CAS 清除。

    - notice id 來源為該次 reset 的 audit_logs password_reset 記錄 id（設計 §6）；
      非字串／空值／過長 → 400；
    - 通知存在但 id 屬於**他人** → 403（ack 為本人動作，不可代確認）；
    - 本人但版本不符／已無通知 → 409 notice_superseded（舊版延遲 ack 不清除新通知）。
    """
    if not isinstance(notice_id, str) or not notice_id or len(notice_id) > 64:
        raise IamError("notice id 格式不正確", 400)
    with db.tx() as cur:
        cur.execute("SELECT reset_notice FROM users WHERE id = %s", (user["id"],))
        row = cur.fetchone()
        mine = (row or {}).get("reset_notice") or {}
        if mine.get("id") != notice_id:
            cur.execute(
                "SELECT 1 FROM users WHERE reset_notice->>'id' = %s AND id <> %s LIMIT 1",
                (notice_id, user["id"]),
            )
            if cur.fetchone():
                raise IamError("權限不足：僅本人可確認此通知", 403)
            raise IamError("notice_superseded", 409)
        cur.execute(
            "UPDATE users SET reset_notice = NULL WHERE id = %s AND reset_notice->>'id' = %s",
            (user["id"], notice_id),
        )
        if cur.rowcount == 0:
            raise IamError("notice_superseded", 409)


def preview_redeem(token: str) -> dict:
    """兌換頁預覽：token 對應的用途（invite／reset）與 email，供前端顯示表單型態。

    不消費 token、不回傳任何敏感欄位；無效／已用／過期一律與 redeem 同文案 400
    （不洩漏存在性差異）。"""
    bad = IamError("連結無效或已過期", 400)
    if not isinstance(token, str) or not token:
        raise bad
    with db.tx() as cur:
        cur.execute("SELECT purpose, email, expires_at, used_at FROM invitations WHERE token_hash = %s",
                    (digest(token),))
        inv = cur.fetchone()
    if not inv or inv["used_at"] or inv["expires_at"] <= _now():
        raise bad
    return {"purpose": inv["purpose"], "email": inv["email"]}


@db.retriable_tx
def redeem(token: str, password: str, display_name: str = "", ip: str = "") -> dict:
    """invite → 建立帳號；reset → 設定新密碼。Token 單次使用且有期限。

    r4（M2C-05）鎖順序：users → invitations。
    先**無鎖探查** invitation 的 user_id → 鎖 users 該列 → 再以 FOR UPDATE 重讀
    invitation 並重新驗證（未使用、未過期）。舊順序（先鎖 invitations、再鎖 users）
    會與 change_password（先鎖 users、再更新 invitations）形成循環死鎖。

    r5（M2C-05）：invitation 引用兩個 users 列（user_id ＋ created_by），UPDATE 該列
    時 FK 檢查會對**兩者**取 KEY SHARE → 必須事先依 id 遞增順序鎖齊，否則與
    update_user（鎖 actor ＋ target）互等。
    """
    bad = IamError("連結無效或已過期", 400)
    if not isinstance(token, str) or not token:
        raise bad
    with db.tx() as cur:
        cur.execute("SELECT id, purpose, user_id, created_by FROM invitations WHERE token_hash = %s",
                    (digest(token),))
        probe = cur.fetchone()
        if not probe:
            raise bad
        # ① users：鎖齊 invitation 會碰到的所有 users 列（依 id 遞增，固定次序）
        for uid in sorted({int(u) for u in (probe["user_id"], probe["created_by"]) if u}):
            db.lock_user(cur, uid)
        cur.execute("SELECT * FROM invitations WHERE token_hash = %s FOR UPDATE", (digest(token),))  # ② invitations
        inv = cur.fetchone()
        if not inv or inv["used_at"] or inv["expires_at"] <= _now():
            raise bad
        if inv["purpose"] == "invite":
            user = _create_user(cur, inv["email"], password, inv["system_role"], display_name)
            # S2 §2.2：兌換即建立個人工作區——由 _create_user 內的 ensure_personal_workspace 涵蓋
        else:
            check_password_policy(password)
            cur.execute("SELECT * FROM users WHERE id = %s", (inv["user_id"],))
            user = cur.fetchone()
            if not user:
                raise bad
            _set_password(cur, user["id"], password, None)
        cur.execute("UPDATE invitations SET used_at = now() WHERE id = %s", (inv["id"],))
        audit(cur, f"{inv['purpose']}_redeem", user["id"], user["email"], ip)
        return public_user(user)


def list_audit(limit: int = 100) -> list[dict]:
    with db.tx() as cur:
        cur.execute("SELECT id, at, actor_id, action, target, ip, detail FROM audit_logs ORDER BY id DESC LIMIT %s", (max(1, min(limit, 500)),))
        return cur.fetchall()


def constant_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


@db.retriable_tx
def unlock_account(email: str, new_password: str = "") -> dict:
    """Owner 救援（僅供 CLI／主機存取）：解除鎖定，可選擇同時重設密碼並撤銷所有 Session。"""
    email = normalize_email(email)
    with db.tx() as cur:
        cur.execute("SELECT id FROM users WHERE email = %s", (email,))  # r4：無鎖探查
        probe = cur.fetchone()
        if not probe:
            raise IamError("找不到使用者", 404)
        user = db.lock_user(cur, probe["id"])  # 可能改密碼→先鎖 user
        if not user:
            raise IamError("找不到使用者", 404)
        if new_password:
            check_password_policy(new_password)
            _set_password(cur, user["id"], new_password, None)
        else:
            cur.execute("UPDATE password_credentials SET failed_count = 0, locked_until = NULL WHERE user_id = %s", (user["id"],))
        audit(cur, "cli_unlock", None, email, "", {"password_reset": bool(new_password)})
        return public_user(user)
