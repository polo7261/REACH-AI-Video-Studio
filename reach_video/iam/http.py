"""IAM 的 HTTP 層：Default-deny gate、登入/登出/個人 API、管理 API。"""
from __future__ import annotations

import json
import os
import re
import time
from collections import defaultdict, deque
from urllib.parse import quote, urlsplit

import psycopg
from flask import Blueprint, Flask, g, jsonify, redirect, render_template, request

from . import db, service, tokens as iam_tokens
from .service import IamError


# ------------------------------------------------------------------ M3-r1 G：郵件本文組裝
def _mail_invite(email: str, token: str, days: int) -> str:
    """邀請信：token 進信件本文；audit／回應不新增 token（既有回應欄位保留）。

    程式中唯一的兌換面是 POST /api/auth/redeem（無前端兌換頁）——信中註明該端點；
    PUBLIC_BASE_URL 未設定 → 不附任何連結，改提示向管理員索取（audit 註記 no_base_url）。"""
    from reach_video import mailer
    base = mailer.base_url()
    if base:
        text = (f"您受邀使用 REACH。\n\n"
                f"兌換網頁（{days} 天內有效，點開即可設定密碼）：\n"
                f"{base}/redeem?token={quote(token)}\n\n"
                f"或以 API 兌換：POST {base}/api/auth/redeem\n"
                f"（JSON 內容：token、password、display_name）\n\n"
                f"若非您本人操作請忽略此信。")
        note = ""
    else:
        text = ("您受邀使用 REACH。\n"
                "請向管理員索取兌換連結與操作方式。")
        note = "no_base_url"
    return mailer.send(email, "REACH 邀請", text, purpose="invite", note=note)


def _mail_reset(email: str, token: str) -> str:
    """重設密碼信：token 1 小時有效（create_reset 的 expires）——信中註明。"""
    from reach_video import mailer
    base = mailer.base_url()
    if base:
        text = (f"您的 REACH 密碼已由管理員重設。\n\n"
                f"設定新密碼網頁（1 小時內有效）：\n"
                f"{base}/redeem?token={quote(token)}\n\n"
                f"或以 API 兌換：POST {base}/api/auth/redeem\n"
                f"（JSON 內容：token、password）\n\n"
                f"若非您本人操作請立即聯絡管理員。")
        note = ""
    else:
        text = ("您的 REACH 密碼已由管理員重設。\n"
                "請向管理員索取重設連結與操作方式。")
        note = "no_base_url"
    return mailer.send(email, "REACH 密碼重設", text, purpose="reset", note=note)


def _mail_register_notice(email: str) -> str:
    """註冊申請通知（給 active Owner/Admin）：無連結無 token。"""
    from reach_video import mailer
    return mailer.send_many(
        service.active_admin_emails(),
        "REACH 新帳號申請",
        f"有新的註冊申請：{email}\n請至管理介面核准或拒絕。",
        purpose="register_notice")

COOKIE = "reach_session"
# 匿名可存取的「公開」端點（Public Allowlist）：登入／註冊／兌換，以及服務行銷／文件／設定頁需要的唯讀資料。
# 其餘 /api/* 一律 default-deny（需登入）。
PUBLIC_PATHS = {
    "/login",
    "/favicon.ico",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/redeem",
    "/api/auth/redeem/preview",
    "/api/config",           # 公開設定（key_mask 由 redact 移除）
    "/api/voices",           # 公開聲音目錄
    "/api/comfy/models",     # 本機 ComfyUI 模型清單
    "/api/skills",
    "/api/docs",
}
PUBLIC_PREFIXES = ("/static/", "/api/skills/", "/api/docs/", "/oauth/", "/.well-known/")
# 僅 admin 以上：供應商金鑰與路由設定
ADMIN_ONLY = ("/api/providers", "/api/routing", "/api/config/local", "/api/config/test")
ADMIN_ONLY_METHODS = {"/api/routing": {"PUT"}}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# 需登入的應用頁面（匿名 → 302 /login）。其餘頁面（首頁／文件／插件／下載）公開。
PRIVATE_PAGES = ("/studio", "/assets", "/canvas", "/workbench", "/director")
# 需登入的資源前綴：專案素材媒體檔依 THREAT_MODEL 僅登入者可讀（專案級授權於 S2 再補）。
LOGIN_PREFIXES = ("/media/",)
LOGIN_WINDOW, LOGIN_MAX = 60.0, 20  # 每 IP 每分鐘最多 20 次登入／兌換嘗試
REGISTER_MAX = 5  # 每 IP 每分鐘最多 5 次註冊
# PUB-01：匿名唯讀速率限制（public 專案的列表／詳情／媒體檔／專案頁）。
# 每 IP 每分鐘上限；環境變數可調（測試直接 patch 模組屬性）。
PUB_READ_WINDOW = 60.0
PUB_READ_MAX = int(os.environ.get("PUB_READ_MAX", "120"))

bp = Blueprint("iam", __name__)
_attempts: dict[str, deque] = defaultdict(deque)


def _dev_anonymous() -> bool:
    return not db.configured() and os.environ.get("APP_ENV", "production") == "development"


def _ip() -> str:
    return request.remote_addr or ""


def _is_admin(user: dict | None) -> bool:
    return bool(user) and service.ROLE_RANK.get(user["system_role"], 0) >= service.ROLE_RANK["admin"]


def _admin_only(path: str, method: str) -> bool:
    for prefix in ADMIN_ONLY:
        if path == prefix or path.startswith(prefix + "/"):
            allowed = ADMIN_ONLY_METHODS.get(prefix)
            return allowed is None or method in allowed
    return False


def _rate_limited(key: str, limit: int = LOGIN_MAX, window: float = LOGIN_WINDOW) -> bool:
    now = time.monotonic()
    if len(_attempts) > 10000:  # 避免大量來源位址緩慢吃記憶體
        for k in [k for k, v in _attempts.items() if not v or now - v[-1] > window]:
            del _attempts[k]
    q = _attempts[key]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


def _csrf_ok() -> bool:
    origin = request.headers.get("Origin")
    if origin:
        return urlsplit(origin).netloc == request.host
    return bool(request.headers.get("X-Requested-With"))


_SAFE_NEXT = re.compile(r"/(?!/)[^\\\x00-\x20\x7f]*")  # 拒絕控制字元／空白（瀏覽器會剝除 Tab 而變成 //host）


def _safe_next(raw: str) -> str:
    return raw if _SAFE_NEXT.fullmatch(raw) else "/"


def _deny(status: int, message: str):
    if request.path.startswith("/api/"):
        payload = {"error": message}
        if status == 401:
            # 外掛登入牆（feat/plugin-login-wall）：保留既有 error 字串（Blender addon 等既有
            # 用戶端向下相容，不比對新欄位），新增結構化碼與站內登入路徑供前端攔截。
            # login_url 的重組與編碼同下方 302 分支：_safe_next open-redirect 防護不放寬。
            path = quote(request.path, safe="/")
            target = path + "?" + request.query_string.decode("latin-1") if request.query_string else path
            payload["code"] = "login_required"
            payload["login_url"] = "/login?next=" + quote(_safe_next(target), safe="/")
        return jsonify(payload), status
    if status == 401:
        # next 必須做 query encoding：來源路徑含 query（?pid=…&tab=…）時未編碼會被瀏覽器截斷成只剩第一個參數。
        # 目標以「原始編碼形式」重組：request.path 是 WSGI 解碼後的路徑，須重新編碼，否則路徑中的 %23、%3F
        # 會在往返後變成 fragment／query 分隔符（Codex S1 複審 r2 finding 4）；query_string 本身即原始位元組，直接保留。
        # 不可用 rstrip("?")：query 值本身可能以「?」結尾（/studio?idea=why?）會被誤刪，改以 query_string 有無判斷。
        # quote 後由 login_page 的 request.args 自動解碼一次得到原始編碼形式，再過 _safe_next，open redirect 防護不放寬。
        # 已知限制：WSGI PATH_INFO 已解碼，路徑中編碼的「/」（%2F）無法與真實斜線區分，往返後會成為路徑分段。
        path = quote(request.path, safe="/")
        target = path + "?" + request.query_string.decode("latin-1") if request.query_string else path
        return redirect("/login?next=" + quote(_safe_next(target), safe="/"))
    return message, status


def _secure_cookie() -> bool:
    if request.is_secure or os.environ.get("PUBLIC_BASE_URL", "").startswith("https://"):
        return True
    return os.environ.get("APP_ENV", "production") != "development" and os.environ.get("COOKIE_SECURE", "true").lower() != "false"


def _private_page(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in PRIVATE_PAGES)


# PUB-01：匿名唯讀（public 專案）的 API 路徑——列表／詳情／專案媒體檔（GET/HEAD）。
# /media/director/<dp_id>/…（dp_id 非 10 碼 hex）不匹配 → 對匿名維持登入牆；
# 可見性不在本層判定：放行後由 app._ws_enforce 以專案現值驗（非 public 一律 404 不洩漏）。
_ANON_API_RES = (
    re.compile(r"^/api/projects$"),
    re.compile(r"^/api/projects/[^/]+$"),
    re.compile(r"^/media/[a-f0-9]{10}/[^/]+$"),
)

# app.py 於模組載入後注入 `_pid_is_public(pid)`（唯讀檔查；避免 http→app 循環匯入）。
PUBLIC_PROJECT_CHECK = None


def _anon_public_page(path: str, method: str) -> bool:
    """/studio?pid=<public> 專案頁：匿名可唯讀瀏覽 public 專案（其餘頁面照舊登入牆）。"""
    if path != "/studio" or method not in SAFE_METHODS or PUBLIC_PROJECT_CHECK is None:
        return False
    pid = request.args.get("pid")
    if not pid:
        return False
    try:
        return bool(PUBLIC_PROJECT_CHECK(pid))
    except Exception:
        return False


def _anon_read_allowed(path: str, method: str) -> bool:
    return any(rx.fullmatch(path) for rx in _ANON_API_RES) or _anon_public_page(path, method)


def gate():
    """Default-deny gate：所有 /api/* 預設要求登入，只有 Public Allowlist 例外。

    M2-3：Authorization: Bearer 存在 → 走 PAT token 驗證（不讀 Cookie；免 CSRF）。
    Bearer 只能用於 /api/* 且「有宣告 token_scopes」的路由（scope 檢查在 app._ws_enforce）；
    頁面路由一律拒絕 Bearer。同時帶 Cookie 時以 Bearer 為準。
    非 API 頁面：首頁／文件／插件／下載公開可瀏覽；studio/assets/canvas/workbench/director
    等應用頁面需登入（匿名 → 302 /login）。"""
    g.user = None
    g.session_id = None
    g.principal = None  # M2-3：Bearer 時為 services.authz.Principal（Cookie 請求維持 None）
    path = request.path
    bearer = request.headers.get("Authorization", "")
    parts = bearer.split(None, 1)
    if parts and parts[0].lower() == "bearer":
        # r2 AUTH-01：scheme 大小寫不敏感；認得 Bearer 即不回退 Cookie（驗證失敗一律 401）
        token = parts[1].strip() if len(parts) == 2 else ""
        if not path.startswith("/api/"):
            return _deny(403, "Bearer 僅可用於 API 路由")  # 頁面不接受 Bearer
        if not token or not iam_tokens.enabled():
            return _deny(401, "請先登入")  # PAT_ENABLED=false：既有 PAT 一律驗證失敗（fail-closed）
        hit = iam_tokens.resolve(token, audience=iam_tokens.API_AUDIENCE)  # r1 P2：固定 reach:api
        if not hit:
            return _deny(401, "請先登入")
        from reach_video.services import authz as _authz
        g.user = hit["user"]
        g.principal = _authz.Principal(
            user_id=hit["user"]["id"], token_id=str(hit["token"]["id"]),
            scopes=frozenset(hit["token"]["scopes"] or ()),
            workspace_allowlist=(frozenset(hit["token"]["workspace_ids"])
                                 if hit["token"]["workspace_ids"] else None),
        )
        return None  # 免 CSRF；scope/allowlist 交集由 _ws_enforce 與 services.authz.authorize 執行
    if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
        # 公開端點仍解析有效 Session（僅在 DB 已設定時），讓 redact() 能對 owner/admin 保留 key_mask；
        # DB 未設定或解析失敗時一律按匿名處理（fail-closed：遮蔽，公開頁不得 500）。
        if db.configured():
            try:
                g.user = service.session_user(request.cookies.get(COOKIE, ""))
            except Exception:
                g.user = None
        return None
    if _dev_anonymous():
        return None
    if not db.configured():
        return _deny(503, "尚未設定 DATABASE_URL，IAM 未啟用；正式環境不允許匿名存取")
    user = service.session_user(request.cookies.get(COOKIE, ""))
    g.user = user
    g.session_id = user["session_id"] if user else None
    if request.method not in SAFE_METHODS and not _csrf_ok():
        return _deny(403, "CSRF 檢查失敗")
    if _admin_only(path, request.method):
        if not _is_admin(user):
            return _deny(403, "權限不足：需要管理員")
        return None
    if not user:
        # PUB-01：匿名唯讀——public 專案的列表／詳情／媒體檔 GET＋/studio?pid 專案頁；
        # 每 IP 每分鐘 PUB_READ_MAX 次速率限制（超量 429）。可見性由 _ws_enforce／handler
        # 以專案現值驗（非 public 一律 404，不洩漏存在）。
        if request.method in SAFE_METHODS and _anon_read_allowed(path, request.method):
            if _rate_limited(f"pubread:{_ip()}", PUB_READ_MAX, PUB_READ_WINDOW):
                return _deny(429, "嘗試次數過多，請稍後再試")
            return None
        if path.startswith("/api/"):
            return _deny(401, "請先登入")
        if path.startswith(LOGIN_PREFIXES) or _private_page(path):
            # PUB-01：匿名打 /media/ 但不符合 public 檔案形（路徑穿越、director 媒體）
            # → 404（與 handler 404 語義一致，不導 /login 教育攻擊者）；頁面照舊 302 /login。
            if path.startswith("/media/"):
                return _deny(404, "not_found")
            return _deny(401, "請先登入")
    return None


def _strip_key_mask(value):
    if isinstance(value, dict):
        return {k: _strip_key_mask(v) for k, v in value.items() if k != "key_mask"}
    if isinstance(value, list):
        return [_strip_key_mask(v) for v in value]
    return value


def redact(resp):
    """非管理員看不到金鑰片段（key_mask）。"""
    if (
        not _is_admin(getattr(g, "user", None))
        and not _dev_anonymous()
        and request.path.startswith(("/api/config", "/api/providers"))
        and resp.mimetype == "application/json"
        and resp.status_code == 200
    ):
        resp.set_data(json.dumps(_strip_key_mask(resp.get_json()), ensure_ascii=False))
    return resp


def harden(resp):
    """防 clickjacking；認證相關回應不得被快取。"""
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    if request.path in ("/login", "/redeem") or request.path.startswith("/api/auth/"):
        resp.headers["Cache-Control"] = "no-store"
    # r1 P2：專案列表／詳情／媒體檔——回應隨請求者（成員角色／allowlist／可見性）不同，
    # 不得被瀏覽器或中間層共享快取。
    if request.path == "/api/projects" or request.path.startswith("/api/projects/") \
            or request.path.startswith("/media/"):
        resp.headers["Cache-Control"] = "private, no-store"
        resp.headers["Vary"] = "Cookie, Authorization"
    return resp


@bp.errorhandler(IamError)
def _iam_error(exc: IamError):
    return jsonify({"error": exc.message}), exc.status


@bp.errorhandler(psycopg.Error)
def _db_error(exc: psycopg.Error):
    """DB 層例外（死鎖／序列化衝突重試耗盡等）→ 503＋中性描述。

    r4（M2C-05）：IAM blueprint 全部端點統一映射；不得把例外字串（含 DETAIL／SQL／
    relation 名）回傳給前端。
    """
    return jsonify({"error": "temporarily_unavailable",
                    "error_description": "服務暫時無法處理，請稍後重試"}), 503


def _body() -> dict:
    """只保留字串欄位，型別錯誤的值一律視為空字串（避免下游 500）。"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {}
    return {k: (v if isinstance(v, str) else "") for k, v in data.items()}


@bp.get("/login")
def login_page():
    """未登入 → 顯示首頁（內含登入彈窗）；已登入 → 回 next。"""
    user = getattr(g, "user", None)
    if user is None and db.configured():
        try:
            user = service.session_user(request.cookies.get(COOKIE, ""))
        except Exception:
            user = None  # DB 異常時按未登入處理；公開頁不得因殘留 cookie 而 500
    if user:
        return redirect(_safe_next(request.args.get("next", "/")))
    return render_template("home.html")


@bp.post("/api/auth/login")
def login():
    if _rate_limited("login:" + _ip()):
        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
    if not _csrf_ok():
        return jsonify({"error": "CSRF 檢查失敗"}), 403
    body = _body()
    token, user = service.login(body.get("email", ""), body.get("password", ""), _ip(), request.headers.get("User-Agent", ""))
    resp = jsonify({"user": user})
    resp.set_cookie(COOKIE, token, max_age=service.SESSION_DAYS * 86400, httponly=True, samesite="Lax", secure=_secure_cookie(), path="/")
    return resp


@bp.post("/api/auth/register")
def register():
    if _rate_limited("register:" + _ip(), REGISTER_MAX):
        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
    if not _csrf_ok():
        return jsonify({"error": "CSRF 檢查失敗"}), 403
    b = _body()
    service.register(b.get("email", ""), b.get("password", ""), b.get("display_name", ""), _ip())
    # M3-r1 G：通知 active Owner/Admin（無連結無 token）；回應保留既有欄位＋mail
    return jsonify({"ok": True, "message": "已送出申請，管理員核准後即可登入",
                    "mail": _mail_register_notice(b.get("email", ""))}), 202


@bp.post("/api/auth/logout")
def logout():
    service.logout(request.cookies.get(COOKIE, ""), g.user, _ip())
    resp = jsonify({"ok": True})
    resp.delete_cookie(COOKIE, path="/")
    return resp


@bp.get("/api/auth/me")
def me():
    return jsonify({"user": service.public_user(g.user) if g.user else None, "anonymous_dev": _dev_anonymous()})


# ------------------------------------------------------------------ M2-6：PAT 管理（self）
@bp.get("/api/auth/tokens")
def tokens_list():
    if not g.user:
        return jsonify({"error": "請先登入"}), 401
    from . import tokens as iam_tokens
    return jsonify(tokens=iam_tokens.list_for_user(g.user["id"]))


@bp.post("/api/auth/tokens")
def tokens_create():
    if not g.user:
        return jsonify({"error": "請先登入"}), 401
    if not _csrf_ok():
        return jsonify({"error": "CSRF 檢查失敗"}), 403
    from . import tokens as iam_tokens
    b = request.get_json(silent=True) or {}  # _body() 只留字串欄位；scopes 是 list，須直接解析
    try:
        # r2 AUTH-09：僅在欄位省略時套用預設；明確傳入空值／非字串交 create_pat 白名單驗證（422）
        aud = b["audience"] if "audience" in b else iam_tokens.API_AUDIENCE
        plaintext, row = iam_tokens.create_pat(
            g.user["id"], name=b.get("name", ""),
            scopes=b.get("scopes") or [],
            workspace_ids=b.get("workspace_ids"),
            ttl_days=int(b.get("ttl_days") or iam_tokens.DEFAULT_TTL_DAYS),
            audience=aud,
            ip=_ip(),
        )
    except IamError as exc:
        return jsonify({"error": str(exc)}), exc.status
    return jsonify({"ok": True, "token": plaintext, "row": iam_tokens.list_for_user(g.user["id"])[-1]}), 201


@bp.delete("/api/auth/tokens/<int:token_id>")
def tokens_revoke(token_id: int):
    if not g.user:
        return jsonify({"error": "請先登入"}), 401
    if not _csrf_ok():
        return jsonify({"error": "CSRF 檢查失敗"}), 403
    from . import tokens as iam_tokens
    try:
        revoked = iam_tokens.revoke(token_id, g.user, ip=_ip(), own_only=True)  # r2 AUTH-06
    except IamError as exc:
        return jsonify({"error": str(exc)}), exc.status
    return jsonify({"ok": True, "revoked": revoked})


@bp.post("/api/auth/password")
def change_password():
    if not g.user:
        return jsonify({"error": "請先登入"}), 401
    if _rate_limited(f"pw:{g.user['id']}"):
        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
    body = _body()
    service.change_password(g.user, body.get("current", ""), body.get("new", ""), g.session_id, _ip())
    return jsonify({"ok": True})


@bp.get("/api/auth/sessions")
def sessions():
    if not g.user:
        return jsonify({"error": "請先登入"}), 401
    rows = service.list_sessions(g.user["id"])
    return jsonify({"sessions": [{**r, "current": r["id"] == g.session_id} for r in rows]})


@bp.delete("/api/auth/sessions/<int:sid>")
def revoke(sid: int):
    if not g.user:
        return jsonify({"error": "請先登入"}), 401
    return jsonify({"ok": service.revoke_session(g.user["id"], sid)})


@bp.get("/redeem")
def redeem_page():
    """M3-r1 G follow-up：邀請／密碼重設的兌換網頁——信中連結的落地頁（匿名公開）。

    token 由 query 帶入、僅供表單預填；實際兌換仍走 POST /api/auth/redeem（既有端點不變）。"""
    return render_template("redeem.html")


@bp.get("/api/auth/redeem/preview")
def redeem_preview():
    """兌換頁預覽：回傳 purpose/email 供表單切換（invite 顯示名稱欄；reset 隱藏）。"""
    if _rate_limited("redeem-preview:" + _ip()):
        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
    try:
        return jsonify(service.preview_redeem(request.args.get("token", "")))
    except service.IamError as exc:
        return jsonify({"error": exc.message}), exc.status


@bp.post("/api/auth/redeem")
def redeem():
    if _rate_limited("redeem:" + _ip()):
        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
    if not _csrf_ok():
        return jsonify({"error": "CSRF 檢查失敗"}), 403
    body = _body()
    user = service.redeem(body.get("token", ""), body.get("password", ""), body.get("display_name", ""), _ip())
    return jsonify({"user": user})


@bp.post("/api/auth/reset-notice-ack")
def reset_notice_ack():
    """D28 c／D35（self）：本人點擊「我知道了」後清除重設提示；版本 CAS，0 列 → 409。

    notice id 為該次 reset 的 audit_logs password_reset 記錄 id（設計 §6）；
    非字串欄位經 _body 正規化為空字串 → service 以 400 拒絕。
    """
    body = _body()
    try:
        service.clear_reset_notice(g.user, body.get("id", ""))
    except service.IamError as exc:
        return jsonify({"error": exc.message}), exc.status
    return jsonify({"ok": True})


# ---- 管理 API（admin 以上）
def _need_admin():
    return None if _is_admin(g.user) else (jsonify({"error": "權限不足：需要管理員"}), 403)


@bp.get("/api/admin/users")
def admin_users():
    return _need_admin() or jsonify({"users": service.list_users()})


@bp.patch("/api/admin/users/<int:uid>")
def admin_user_update(uid: int):
    denied = _need_admin()
    if denied:
        return denied
    b = _body()
    return jsonify({"user": service.update_user(g.user, uid, b.get("status"), b.get("role"), b.get("display_name"), _ip())})


@bp.post("/api/admin/invitations")
def admin_invite():
    denied = _need_admin()
    if denied:
        return denied
    b = _body()
    r = service.create_invitation(g.user, b.get("email", ""), b.get("role", "member"), _ip())
    # M3-r1 G：邀請信（create_invitation 的交易已提交後才寄）
    r["mail"] = _mail_invite(r["email"], r["token"], r["expires_in_days"])
    return jsonify(r), 201


@bp.post("/api/admin/users/<int:uid>/reset")
def admin_reset(uid: int):
    denied = _need_admin()
    if denied:
        return denied
    r = service.create_reset(g.user, uid, _ip())
    # M3-r1 G：重設密碼信（交易已提交後才寄；信中註明 1 小時有效）
    r["mail"] = _mail_reset(r["email"], r["token"])
    return jsonify(r), 201


@bp.get("/api/admin/audit")
def admin_audit():
    return _need_admin() or jsonify({"logs": service.list_audit(request.args.get("limit", 100, type=int))})


def init_app(app: Flask) -> None:
    app.register_blueprint(bp)
    from reach_video.iam import oauth_http  # M2c：OAuth 2.1 AS 端點

    oauth_http.init_app(app)
    app.before_request(gate)
    app.after_request(redact)
    app.after_request(harden)
