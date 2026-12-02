"""PAT（Personal Access Token）服務（M2-2；MCP_SERVER.md §4.2、§6）。

- 明文：256-bit 隨機、只在建立回應出現一次；DB 只存 SHA-256（沿用 session 的 digest 設計）。
- resolve：驗 hash／audience／過期／撤銷／使用者 active；命中更新 last_used_at。
- 撤銷時機沿用 session：使用者停用、改密碼、改權限 → 該使用者全部 token 同步撤銷
  （掛鉤在 iam.service.update_user 與 _set_password，同一交易內）。
- 稽核：token.issue／token.revoke／token.revoke_all，一律不記明文、只記 id／名稱。
"""
from __future__ import annotations

import os
import secrets
from datetime import timedelta

from reach_video.iam import db
from reach_video.iam.db import tx
from reach_video.iam.service import IamError, _now, audit, digest

MAX_TTL_DAYS = 90
DEFAULT_TTL_DAYS = 30
AUDIENCES = ("reach:api", "reach:mcp")  # r1 P2：僅允許這兩個值（/mcp 給 M2b 用）
API_AUDIENCE = "reach:api"
MCP_AUDIENCE = "reach:mcp"
_KINDS = ("pat", "oauth")  # M2c：access_tokens 同表雙用（遠端 MCP 發放走 'oauth'）


def enabled() -> bool:
    """PAT 開關（M2-3）：預設 production=off、development=on。"""
    default = "true" if os.environ.get("APP_ENV", "production") == "development" else "false"
    return os.environ.get("PAT_ENABLED", default).strip().lower() == "true"


def create_pat(user_id: int, name: str, scopes: list[str], workspace_ids: list[str] | None = None,
               ttl_days: int = DEFAULT_TTL_DAYS, audience: str = API_AUDIENCE, ip: str = "") -> tuple[str, dict]:
    """建立 PAT：回 (明文, row)。明文只回這一次；DB 存 SHA-256。ttl_days 上限 90。

    audience 固定預設 reach:api（r1 P2）；只允 AUDIENCES 內的值，未知 → 422。
    """
    if not enabled():
        raise IamError("PAT 功能未啟用", 403)
    if not isinstance(ttl_days, int) or ttl_days < 1 or ttl_days > MAX_TTL_DAYS:
        raise IamError(f"ttl_days 需為 1–{MAX_TTL_DAYS}")
    if audience not in AUDIENCES:
        raise IamError(f"audience 僅允許：{'、'.join(AUDIENCES)}", 422)
    name = str(name or "").strip()[:60]
    if not name:
        raise IamError("name 必填")
    scopes = [str(s) for s in (scopes or []) if str(s).strip()]
    if not scopes:
        raise IamError("scopes 必填（至少一個）")
    from reach_video import workspace as ws  # 函式內 import（避免與 iam.service 潛在環）
    unknown = [s for s in scopes if s not in ws.KNOWN_SCOPES]  # r1 P3：不得存入未知字串
    if unknown:
        raise IamError(f"未知 scope：{'、'.join(unknown)}", 422)
    ws_ids = [str(w) for w in (workspace_ids or []) if str(w).strip()] or None
    if ws_ids:
        with db.tx() as cur:  # r1 P3：須為使用者「目前」的成員工作區
            cur.execute(
                "SELECT req.id FROM unnest(%s::text[]) AS req(id) "
                "LEFT JOIN workspace_members m ON m.workspace_id = req.id AND m.user_id = %s "
                "WHERE m.user_id IS NULL", (ws_ids, user_id))
            missing = [r["id"] for r in cur.fetchall()]
        if missing:
            raise IamError(f"workspace_ids 含非成員工作區：{'、'.join(missing)}", 422)
    plaintext = secrets.token_urlsafe(32)  # 256-bit
    expires = _now() + timedelta(days=ttl_days)
    with db.tx() as cur:
        db.lock_user(cur, user_id)  # r5（M2C-05）：users → tokens（access_tokens.user_id FK）
        cur.execute(
            "INSERT INTO access_tokens (token_hash, kind, user_id, name, audience, scopes, workspace_ids, expires_at) "
            "VALUES (%s, 'pat', %s, %s, %s, %s, %s, %s) RETURNING *",
            (digest(plaintext), user_id, name, audience, scopes, ws_ids, expires),
        )
        row = cur.fetchone()
        audit(cur, "token.issue", user_id, str(row["id"]), ip,
              {"name": name, "kind": "pat", "scopes": scopes, "workspace_ids": ws_ids, "ttl_days": ttl_days})
    return plaintext, row


def resolve(plaintext: str, audience: str) -> "dict | None":
    """以明文換 Principal 來源（含 user row）；驗 hash／audience／exp／revoked／user active。

    命中：回 {"token": row, "user": user_row}；未命中／任何檢查不過：None（fail-closed）。
    副作用：更新 last_used_at（同交易，失敗不影響驗證結果）。
    """
    if not plaintext:
        return None
    with db.tx() as cur:
        cur.execute(
            "SELECT t.*, u.id AS u_id, u.email AS u_email, u.display_name AS u_display, "
            "u.system_role AS u_role, u.status AS u_status FROM access_tokens t "
            "JOIN users u ON u.id = t.user_id WHERE t.token_hash = %s "
            "FOR KEY SHARE OF u",  # r5（M2C-05）：users（KEY SHARE）→ tokens，且不序列化同使用者並行請求
            (digest(str(plaintext)),),
        )
        row = cur.fetchone()
        if not row:
            return None
        if row["kind"] not in _KINDS or row["revoked_at"] is not None:
            return None
        if row["expires_at"] is not None and row["expires_at"] <= _now():
            return None
        if audience != row["audience"]:  # r1 P2：嚴格相等；任一為空 → 拒（不得跳過比對）
            return None
        if row["u_status"] != "active":
            return None
        user = {"id": row["u_id"], "email": row["u_email"],
                "display_name": row["u_display"], "system_role": row["u_role"], "status": row["u_status"]}
        cur.execute("UPDATE access_tokens SET last_used_at = now() WHERE id = %s", (row["id"],))
    return {"token": row, "user": user}


@db.retriable_tx
def revoke(token_id: int, actor: dict, ip: str = "", own_only: bool = False) -> bool:
    """撤銷單一 token。回傳是否撤銷到東西。

    own_only=True（self 政策端點）：嚴格限本人——他人 token 一律 404（不洩漏存在性）。
    own_only=False（管理撤銷）：僅 admin/owner，且不可撤同級或更高角色使用者的 token
    （角色階層，r2 AUTH-06）。

    r5（M2C-05）鎖順序：users → tokens。舊順序（先鎖 access_tokens FOR UPDATE，
    再寫 audit_logs → actor FK 要 users 的 KEY SHARE）會與 change_password
    （持 users FOR UPDATE、再經 revoke_all_for_user 等 token）形成循環。
    新順序：先無鎖探查 token 擁有者 → 依 id 順序鎖 users（token 擁有者＋actor，
    audit_logs.actor_id 也是 users FK）→ 才鎖 token 列並重讀驗權。
    """
    with db.tx() as cur:
        cur.execute("SELECT user_id FROM access_tokens WHERE id = %s", (token_id,))
        probe = cur.fetchone()
        if not probe:
            raise IamError("找不到 token", 404)
        for uid in sorted({int(probe["user_id"]), int(actor["id"])}):
            db.lock_user(cur, uid)  # ① users（固定 id 順序，避免多使用者鎖互等）
        cur.execute("SELECT * FROM access_tokens WHERE id = %s FOR UPDATE", (token_id,))
        row = cur.fetchone()
        if not row:
            raise IamError("找不到 token", 404)
        if row["user_id"] != actor["id"]:
            if own_only:
                raise IamError("找不到 token", 404)  # r2 AUTH-06：self 端點嚴格限本人
            if actor["system_role"] not in ("admin", "owner"):
                raise IamError("權限不足", 403)
            from reach_video.iam.service import ROLE_RANK
            cur.execute("SELECT system_role FROM users WHERE id = %s", (row["user_id"],))
            urow = cur.fetchone()
            if urow and ROLE_RANK.get(urow["system_role"], 0) >= ROLE_RANK.get(actor["system_role"], 0):
                raise IamError("權限不足：不可撤銷同級或更高角色的 token", 403)
        if row["revoked_at"] is not None:
            return False
        cur.execute("UPDATE access_tokens SET revoked_at = now() WHERE id = %s", (token_id,))  # ② tokens
        audit(cur, "token.revoke", actor["id"], str(token_id), ip, {"name": row["name"], "kind": row["kind"]})
    return True


@db.holds_user_lock("呼叫端（service._set_password／update_user）已持該使用者的 users 鎖")
def revoke_all_for_user(user_id: int, ip: str = "", cur=None) -> int:
    """撤銷該使用者全部 token（停用／改密碼／改權限的同步撤銷）。回傳筆數。

    cur 傳入時沿用呼叫者的交易（iam.service 掛鉤，audit 由掛鉤側處理）；未傳入自開交易
    （此時自行先鎖 users，維持 users → tokens 順序）。
    """
    if cur is not None:
        cur.execute("UPDATE access_tokens SET revoked_at = now() WHERE user_id = %s AND revoked_at IS NULL", (user_id,))
        n = cur.rowcount
        cur.execute("UPDATE refresh_tokens SET revoked_at = now() WHERE user_id = %s AND revoked_at IS NULL", (user_id,))
        return n + cur.rowcount
    with db.tx() as cur2:
        db.lock_user(cur2, user_id)  # ① users
        cur2.execute("UPDATE access_tokens SET revoked_at = now() WHERE user_id = %s AND revoked_at IS NULL", (user_id,))
        n = cur2.rowcount
        cur2.execute("UPDATE refresh_tokens SET revoked_at = now() WHERE user_id = %s AND revoked_at IS NULL", (user_id,))
        n += cur2.rowcount
        if n:
            audit(cur2, "token.revoke_all", user_id, str(user_id), ip, {"count": n})
        return n


def list_for_user(user_id: int) -> list[dict]:
    """列出本人的 token（含已撤銷；不含任何明文與 hash 全值）。"""
    with db.tx() as cur:
        cur.execute(
            "SELECT id, kind, name, audience, scopes, workspace_ids, expires_at, revoked_at, created_at, last_used_at "
            "FROM access_tokens WHERE user_id = %s ORDER BY id",
            (user_id,),
        )
        return cur.fetchall()
