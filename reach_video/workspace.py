"""S2 工作區授權核心（設計 docs/design/s2-workspace-ownership.md §2.2/§3/§7）。

- `authorize(action, workspace_id)`：每請求即時查 PG（I3 無快取）；非成員一律 404（I4
  嚴格隔離語義；D34：僅保證狀態碼與 body 一致，時序側通道為接受風險）。
- `@requires(policy)`（D16a 預設拒絕）：路由必須宣告 §13 政策類別；實際資源檢查在
  handler 內解析 pid/jid 後呼叫 `authorize()`（資源得先解析）。未宣告的路由在啟動
  檢查與矩陣測試直接失敗。
- `verify_route_declarations(app)`（D16a）：比對 `app.url_map` 全部規則與政策登記
  ＋白名單；缺宣告 → raise。由 `app.py` 模組尾端呼叫（`python app.py`、waitress/WSGI
  import、`app.test_client()` 三種載入都會執行模組層程式碼，設計 §7a）。
"""
from __future__ import annotations

from functools import wraps
from typing import Callable

from flask import g

from reach_video.iam import db

# 角色可執行的動作（設計 §3/§4 權限矩陣：owner 另有 manage——邀請／移除成員、改角色、
# 改名、封存 workspace、專案移轉來源端）。D13：admin 不因系統角色取得 workspace
# 資源；稽核唯讀走 §6 開關（唯讀檢視路徑）。
ROLE_ACTIONS: dict[str, set[str]] = {
    "owner": {"read", "write", "delete", "manage"},
    "editor": {"read", "write"},
    "viewer": {"read"},
}

# D16a 啟動檢查白名單：
# - PREFIX_PUBLIC：前綴比對（static/Skill 庫/文件；與 iam/http.PUBLIC_PREFIXES 同源概念）。
# - EXACT_PUBLIC：精確 rule（頁面、auth、遮蔽設定等「登入即可、無 workspace 語義」者），
#   由 app.py 於路由註冊後填入；verify_route_declarations 對兩者放行。
PREFIX_PUBLIC = ("/static/", "/api/skills/", "/api/docs/")
EXACT_PUBLIC: set[str] = set()


class AuthzError(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


def not_found() -> AuthzError:
    """I4：非成員＝不存在；body 由 app 統一 404 handler 輸出（與「檔案不存在」一致）。"""
    return AuthzError(404, "not_found")


def forbidden() -> AuthzError:
    return AuthzError(403, "forbidden")


def _roles_of(user_id: int | None) -> dict[str, str]:
    """本人所屬 workspace → role（一次查詢；設計 §3：無快取、每請求即時）。

    workspace_id 為不透明字串（設計 §2.1 TEXT 'w_<hex10>'），不做型別假設。
    """
    if user_id is None or not db.configured():
        return {}
    with db.tx() as cur:
        cur.execute(
            "SELECT workspace_id, role FROM workspace_members WHERE user_id = %s",
            (user_id,),
        )
        return {r["workspace_id"]: r["role"] for r in cur.fetchall()}


def _current_user_id() -> int | None:
    """g.user 為 None／缺 id／無 app context（worker 執行緒）時回 None，不得 AttributeError
    或 RuntimeError（設計 §3：user is None → 404 fail-closed）。"""
    try:
        return (getattr(g, "user", None) or {}).get("id")
    except RuntimeError:  # Working outside of application context
        return None


def authorize(action: str, workspace_id: str | None, user_id: int | None = None) -> None:
    """檢查 user 對 workspace 的 action。非成員 → 404；角色不足 → 403（設計 §5 分流）。

    未登入（user_id 為 None）→ 404（fail-closed 防禦，設計 §3 authorize 原文）。
    """
    user_id = user_id if user_id is not None else _current_user_id()
    role = _roles_of(user_id).get(workspace_id)
    if role is None:
        raise not_found()
    if action not in ROLE_ACTIONS[role]:
        raise forbidden()


def personal_workspace(user_id: int) -> dict | None:
    if not db.configured():
        return None
    with db.tx() as cur:
        cur.execute(
            "SELECT * FROM workspaces WHERE created_by = %s AND type = 'personal' "
            "AND archived_at IS NULL ORDER BY id LIMIT 1",
            (user_id,),
        )
        return cur.fetchone()


def owns_workspace(workspace_id: str | None, user_id: int | None = None) -> bool:
    """P1b 後僅歷史用途（2026-12-09 裁示：額度發放限 system:admin，owner 條件移除）；
    保留供日後 workspace 級檢查使用。"""
    user_id = user_id if user_id is not None else _current_user_id()
    if user_id is None or workspace_id is None:
        return False
    return _roles_of(user_id).get(workspace_id) == "owner"


# ------------------------------------------------------------------ D16a
# endpoint 名稱 → §13 政策類別標籤（例："project:write"、"system:admin"、"self"）。
# 由 @requires 於 import 時登記；verify_route_declarations 經 url_map 的 endpoint 對映。
POLICIES: dict[str, str] = {}

# (rule, method) → 政策標籤：由 verify_route_declarations 自 url_map × POLICIES 逐
# method 產生（設計 §7a）。矩陣測試／稽核可用；非空代表啟動檢查已通過。
REQUIREMENTS: dict[tuple[str, str], str] = {}

# §13 政策類別全集合：@requires／POLICIES 直填值必須屬於其中；未知政策一律拒絕
# （設計 D16a 預設拒絕——打錯字在啟動即敗，不得静默放行）。
KNOWN_POLICIES: frozenset[str] = frozenset({
    "project:list", "project:create", "project:read", "project:write", "project:delete",
    "director:list", "director:create", "director:read", "director:write", "director:delete",
    "to-project", "voice:list", "voice:clone", "voice:use",
    "system:admin", "account:admin", "self", "page",
})

# 政策 → project action 對映（設計 §4）；_ws_enforce 對不在表內的政策（如 system/self/
# voice:*/account:*）走各自檢查，對完全未知的政策必須拒絕而非放行。
POLICY_ACTIONS: dict[str, str] = {
    "project:read": "read", "project:write": "write",
    "project:delete": "delete", "project:list": "read",
}

# Token scopes（MCP_SERVER.md §4.3；M2-4）：@requires(token_scopes=...) 只能宣告這些值，
# 未知 scope 於 import 時即敗（與未知政策同待遇）。OAuth/agent scope 集合，M2c 不擴充。
KNOWN_SCOPES: frozenset[str] = frozenset({
    "project:read",  # 社長裁定 r1-1：一般專案列表（/api/projects）；director:read 只管 DirectorProject
    "director:read", "director:write", "skill:read", "model:read",
    "asset:read", "asset:write", "generate:image", "generate:video", "generate:audio",
    "canvas:read", "canvas:write", "canvas:execute", "timeline:write", "export:write",
    "job:read", "job:cancel",
})

# endpoint → 該路由宣告的 token scopes。Bearer 請求只能打「有宣告」的路由
#（缺宣告者一律 403，M2-3）；啟動檢查 verify_route_declarations 對 key 一致性驗證。
TOKEN_SCOPES: dict[str, tuple[str, ...]] = {}


def requires(policy: str, token_scopes: tuple[str, ...] = ()) -> Callable:
    """政策宣告裝飾器（D16a）。@bp.route 之下直接套在 view function 上（import 時登記）。

    未知政策 → RuntimeError（import 即敗）：保證 _ws_enforce 不會收到未知標籤而静默放行。
    """
    if policy not in KNOWN_POLICIES:
        raise RuntimeError(f"D16a：未知政策「{policy}」（須為 KNOWN_POLICIES 之一）")
    bad = [s for s in token_scopes if s not in KNOWN_SCOPES]
    if bad:
        raise RuntimeError(f"D16a：未知 token scope「{bad[0]}」（須為 KNOWN_SCOPES 之一，MCP_SERVER.md §4.3）")

    def deco(fn: Callable) -> Callable:
        POLICIES[fn.__name__] = policy
        if token_scopes:
            TOKEN_SCOPES[fn.__name__] = tuple(token_scopes)

        @wraps(fn)
        def wrapper(*args, **kwargs):
            return fn(*args, **kwargs)

        return wrapper

    return deco


def verify_route_declarations(app) -> None:
    """D16a 啟動檢查：每條非白名單規則的**每個 method** 必須有政策宣告，缺/未知 →
    RuntimeError（啟動即敗）。同時產生 (rule, method) → policy 的 REQUIREMENTS 登記。
    """
    REQUIREMENTS.clear()
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        if any(rule.rule.startswith(p) for p in PREFIX_PUBLIC) or rule.rule in EXACT_PUBLIC:
            continue
        policy = POLICIES.get(rule.endpoint)
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            if policy is None:
                raise RuntimeError(
                    f"D16a：路由缺政策宣告（預設拒絕）—— {method} {rule.rule} ({rule.endpoint})"
                )
            if policy not in KNOWN_POLICIES:
                raise RuntimeError(
                    f"D16a：路由宣告未知政策「{policy}」—— {method} {rule.rule} ({rule.endpoint})"
                )
            REQUIREMENTS[(rule.rule, method)] = policy
    # M2-4：token_scopes 宣告的 endpoint 必須存在於 POLICIES（防：裝飾器拼錯函式名）
    orphans = [k for k in TOKEN_SCOPES if k not in POLICIES]
    if orphans:
        raise RuntimeError(f"D16a：token_scopes 宣告在未知 endpoint「{orphans[0]}」")
