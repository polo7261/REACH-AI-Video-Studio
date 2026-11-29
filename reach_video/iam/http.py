"""IAM 的 HTTP 層：Default-deny gate、登入/登出/個人 API、管理 API。"""
from __future__ import annotations

import json
import os
import re
import time
from collections import defaultdict, deque
from urllib.parse import urlsplit

from flask import Blueprint, Flask, g, jsonify, redirect, render_template, request

from . import db, service
from .service import IamError

COOKIE = "reach_session"
PUBLIC_PATHS = {"/login", "/api/auth/login", "/api/auth/me", "/api/auth/redeem", "/api/auth/register", "/favicon.ico"}
PUBLIC_PREFIXES = ("/static/",)
# 僅 admin 以上：供應商金鑰與路由設定
ADMIN_ONLY = ("/api/providers", "/api/routing", "/api/config/local", "/api/config/test")
ADMIN_ONLY_METHODS = {"/api/routing": {"PUT"}}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# 需要帳戶的「生成」動作（會呼叫外部付費模型）：出圖、出片、畫布執行、配音、旁白、劇本擴寫、AI 對話、聲音複製／試聽、供應商測試
GEN_PATH_RE = re.compile(
    r"^/api/(config/test|voices/clone)$"
    r"|^/api/projects$"  # 一句話建專案＝自動規劃分鏡，視為生成
    r"|/characters$"
    r"|/characters/[^/]+/regenerate$"
    r"|/shots/[^/]+/(image|video)$"
    r"|/canvas/run$"
    r"|/canvas/[^/]+/audio-plan$"
    r"|/(tts|narration)$"
    r"|/voices/preview$"
    r"|/script/expand$"
    r"|/director/chat$"
    r"|/workbench/[^/]+/chat$"
)
# F08：Adopt／Bind 是會改寫分鏡版本／身份關聯的 mutation，需登入身份（非付費生成，但同樣要求帳戶）。
AUTH_MUTATION_RE = re.compile(r"/canvas/[^/]+/(adopt|bind)$")
LOGIN_WINDOW, LOGIN_MAX = 60.0, 20  # 每 IP 每分鐘最多 20 次登入／兌換嘗試
REGISTER_MAX = 5  # 每 IP 每分鐘最多 5 次註冊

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


def _rate_limited(key: str, limit: int = LOGIN_MAX) -> bool:
    now = time.monotonic()
    if len(_attempts) > 10000:  # 避免大量來源位址緩慢吃記憶體
        for k in [k for k, v in _attempts.items() if not v or now - v[-1] > LOGIN_WINDOW]:
            del _attempts[k]
    q = _attempts[key]
    while q and now - q[0] > LOGIN_WINDOW:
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
        return jsonify({"error": message}), status
    if status == 401:
        return redirect("/login?next=" + _safe_next(request.full_path.rstrip("?")))
    return message, status


def _secure_cookie() -> bool:
    if request.is_secure or os.environ.get("PUBLIC_BASE_URL", "").startswith("https://"):
        return True
    return os.environ.get("APP_ENV", "production") != "development" and os.environ.get("COOKIE_SECURE", "true").lower() != "false"


def gate():
    """每個請求必經：匿名可瀏覽；「生成」動作與管理 API 需登入（allowlist 例外）。"""
    g.user = None
    g.session_id = None
    path = request.path
    if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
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
        # 唯一關卡：匿名者可瀏覽頁面與操作資料，但「生成」動作與 Adopt／Bind 需先登入／註冊
        if request.method not in SAFE_METHODS:
            if AUTH_MUTATION_RE.search(path):
                return _deny(401, "請先登入後再採用")
            if GEN_PATH_RE.search(path):
                return _deny(401, "請先登入後再生成")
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
    if request.path == "/login" or request.path.startswith("/api/auth/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.errorhandler(IamError)
def _iam_error(exc: IamError):
    return jsonify({"error": exc.message}), exc.status


def _body() -> dict:
    """只保留字串欄位，型別錯誤的值一律視為空字串（避免下游 500）。"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {}
    return {k: (v if isinstance(v, str) else "") for k, v in data.items()}


@bp.get("/login")
def login_page():
    """登入頁已取消：登入／註冊改由右上角帳戶選單的彈出視窗處理。"""
    return redirect(_safe_next(request.args.get("next", "/")))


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
    return jsonify({"ok": True, "message": "已送出申請，管理員核准後即可登入"}), 202


@bp.post("/api/auth/logout")
def logout():
    service.logout(request.cookies.get(COOKIE, ""), g.user, _ip())
    resp = jsonify({"ok": True})
    resp.delete_cookie(COOKIE, path="/")
    return resp


@bp.get("/api/auth/me")
def me():
    return jsonify({"user": service.public_user(g.user) if g.user else None, "anonymous_dev": _dev_anonymous()})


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


@bp.post("/api/auth/redeem")
def redeem():
    if _rate_limited("redeem:" + _ip()):
        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
    if not _csrf_ok():
        return jsonify({"error": "CSRF 檢查失敗"}), 403
    body = _body()
    user = service.redeem(body.get("token", ""), body.get("password", ""), body.get("display_name", ""), _ip())
    return jsonify({"user": user})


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
    return jsonify(service.create_invitation(g.user, b.get("email", ""), b.get("role", "member"), _ip())), 201


@bp.post("/api/admin/users/<int:uid>/reset")
def admin_reset(uid: int):
    return _need_admin() or (jsonify(service.create_reset(g.user, uid, _ip())), 201)


@bp.get("/api/admin/audit")
def admin_audit():
    return _need_admin() or jsonify({"logs": service.list_audit(request.args.get("limit", 100, type=int))})


def init_app(app: Flask) -> None:
    app.register_blueprint(bp)
    app.before_request(gate)
    app.after_request(redact)
    app.after_request(harden)
