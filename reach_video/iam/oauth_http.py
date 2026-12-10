"""OAuth 2.1 AS HTTP 端點（M2c；MCP_SERVER.md §4.1）。

/.well-known/oauth-authorization-server（AS metadata）、/oauth/authorize（瀏覽器；
未登入 → /login?next=…，或 Google 登入銜接）、/oauth/token（POST；authorization_code／
refresh_token）、/oauth/revoke（RFC 7009）、/oauth/login/google＋/oauth/callback/google
（Google OIDC：id_token 僅驗身份，email 對映既有 active user；不儲存 Google token）。

端點在 PUBLIC_PREFIXES（/oauth/、/.well-known/）——gate 不要求 session／CSRF；
authorize 的登入導向由端點自行處理（302 /login?next=…）。
"""
from __future__ import annotations

import hashlib
import os
import secrets
import urllib.parse

import httpx
import psycopg
from flask import Blueprint, jsonify, redirect, render_template_string, request

from reach_video.iam import db
from reach_video.iam import oauth as asvc
from reach_video.iam.http import COOKIE, _csrf_ok, _ip, _safe_next, _secure_cookie, service
from reach_video.iam.oauth import ACCESS_TTL_SECONDS, OauthError

bp = Blueprint("oauth", __name__)
OAUTH_STATE_COOKIE = "reach_oauth_state"
WEB_STATE_PREFIX = "web:"
WEB_NONCE_COOKIE = "reach_google_web"  # 網頁 Google 登入：nonce＋next（httponly、10 分鐘、path=/oauth）


def _state_hash(state: str, nonce: str) -> str:
    """state＋nonce 的雜湊（M2C-06：短效 cookie 綁定瀏覽器，防 CSRF／登入注入）。"""
    return hashlib.sha256(f"{state}|{nonce}".encode()).hexdigest()


@bp.before_request
def _oauth_gate():
    """M2C-10：OAUTH_ENABLED=false（預設）時 OAuth 端點一律 404；與 PAT_ENABLED 分開。
    例外：網頁 Google 登入（/oauth/login/google/web 與 state 為 web: 的 callback）不受此開關影響。"""
    if request.endpoint == "oauth.google_web_login" or (
            request.endpoint == "oauth.google_callback" and request.args.get("state", "").startswith(WEB_STATE_PREFIX)):
        return None
    if not asvc.oauth_enabled():
        return jsonify({"error": "not_found", "error_description": "OAuth 未啟用"}), 404


def _oauth_error(exc: OauthError):
    return jsonify({"error": exc.error, "error_description": exc.error_description}), exc.status


def _iam_error(exc):
    """非 OauthError 的通用錯誤映射。

    r3（M2C-01/05）：DB 層例外（死鎖／序列化衝突重試後仍失敗等）→ 503＋中性描述。
    一律不得把 DB 例外文字（含 DETAIL／SQL／relation 名）回傳給前端。
    """
    if isinstance(exc, psycopg.Error):
        return jsonify({"error": "temporarily_unavailable",
                        "error_description": "服務暫時無法處理，請稍後重試"}), 503
    msg = getattr(exc, "message", None) or str(exc)
    status = getattr(exc, "status", None) or 400
    return jsonify({"error": "invalid_request", "error_description": msg}), status


@bp.errorhandler(psycopg.Error)
def _db_error(exc: psycopg.Error):
    """DB 層例外（死鎖／序列化衝突重試耗盡等）→ 503＋中性描述。

    r4（M2C-05）：OAuth blueprint 全部端點統一映射；不得回傳例外字串。
    """
    return jsonify({"error": "temporarily_unavailable",
                    "error_description": "服務暫時無法處理，請稍後重試"}), 503


@bp.get("/.well-known/oauth-authorization-server")
def as_metadata():
    base = asvc.issuer()
    return jsonify({
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "revocation_endpoint": f"{base}/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": sorted(_known_scopes()),
        "authorization_response_iss_parameter_supported": True,  # M2C-11（RFC 9207）
    })


def _known_scopes() -> set:
    from reach_video import workspace as ws

    return set(ws.KNOWN_SCOPES)


@bp.get("/oauth/authorize")
def authorize():
    """授權請求（瀏覽器）。已登入且 scope 為已同意子集 → 簽發授權碼並 302 回 client；
    已登入但未同意／scope 擴大 → 302 /oauth/consent（不發 code，M2C-01）；
    未登入：Google 已設定 → 暫存請求轉 /oauth/login/google；否則 → /login?next=…。"""
    try:
        pr = request.args.get("pr", "")
        params = dict(request.args) if not pr else (asvc.load_pending(pr) or {})
        if not params.get("client_id"):
            return _oauth_error(OauthError("invalid_request", "缺少 client_id", 400))
        from flask import g

        user = g.user  # gate 已解析 session（/oauth/ 在公開前綴，session_user 仍會解析）
        if not user:
            if asvc.google_configured() and not pr:
                payload = dict(request.args)
                nonce = secrets.token_urlsafe(16)
                pr_id = asvc.stash_pending(payload, google_nonce=nonce)
                return redirect(f"/oauth/login/google?pr={pr_id}")
            target = _safe_next(request.full_path if request.query_string else request.path)
            return redirect("/login?next=" + urllib.parse.quote(target, safe="/"))
        # M2C-01：先驗參數（壞參數先於同意頁被拒），再判定是否需同意
        v = asvc._validate_authorize(params)
        client_id = v["client"]["client_id"]
        # r4（M2C-01 P3）：pending 擁有者檢查——已綁 user 的 consent pending 只能由
        # 擁有者本人消耗；匿名 Google pending（user_id IS NULL）不受此限。
        pr_owner = asvc.pending_owner(pr) if pr else None
        if pr and pr_owner is not None and pr_owner != user["id"]:
            return _oauth_error(OauthError("invalid_request", "授權請求已過期或無效", 404))
        if not asvc.grant_covers(user["id"], client_id, v["scope"]):
            if pr:
                asvc.pop_pending(pr, user_id=pr_owner)  # 拋棄 Google 登入的暫存，改存同意請求
            new_pr = asvc.stash_pending(params, user_id=user["id"])
            return redirect(f"/oauth/consent?pr={new_pr}")
        redirect_to = asvc.begin_authorize(user["id"], params)
        if pr:
            asvc.pop_pending(pr, user_id=pr_owner)
        return redirect(redirect_to)
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:
        return _iam_error(exc)


# ------------------------------------------------------------------ 同意畫面（M2C-01）
SCOPE_LABELS = {
    "project:read": "列出／讀取有權限的一般專案",
    "director:read": "列出／讀取有權限的 DirectorProject、來源、劇本、分鏡、artifact",
    "director:write": "建立專案、匯入、修改劇本／分鏡／角色／場景／風格、掛 Skill",
    "skill:read": "讀取 Skill 庫",
    "model:read": "讀取 Model Registry",
    "asset:read": "讀取素材列表",
    "asset:write": "上傳素材",
    "generate:image": "送出圖片生成 Job（另受額度與核准政策限制）",
    "generate:video": "送出影片生成 Job（另受額度與核准政策限制）",
    "generate:audio": "送出音訊生成 Job（另受額度與核准政策限制）",
    "canvas:read": "讀取 Canvas Graph",
    "canvas:write": "寫入 Canvas Graph",
    "canvas:execute": "執行 Canvas Graph",
    "timeline:write": "寫入時間軸",
    "export:write": "匯出",
    "job:read": "查詢 Job",
    "job:cancel": "取消 Job",
}

_CONSENT_HTML = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<title>授權請求</title></head><body>
<h1>授權請求</h1>
<p><strong>{{ client_name }}</strong> 請求存取你的 REACH 帳號。</p>
<p>轉向目標：{{ host }}</p>
<p>要求的權限：</p>
<ul>{% for scope, label in labels %}<li>{{ scope }} — {{ label }}</li>{% endfor %}</ul>
<form method="post" action="/oauth/consent">
  <input type="hidden" name="pr" value="{{ pr }}">
  <button type="submit" name="approve" value="1">同意</button>
  <button type="submit" name="approve" value="0">拒絕</button>
</form>
</body></html>"""


@bp.get("/oauth/consent")
def consent_page():
    """同意頁：列出 client 名稱、redirect host、scope 中文說明；不發 code。"""
    try:
        pr = request.args.get("pr", "")
        params = asvc.load_pending(pr) if pr else None
        if not params or not params.get("client_id"):
            return _iam_error(OauthError("invalid_request", "授權請求已過期或無效", 400))
        from flask import g

        user = g.user
        if not user:
            target = _safe_next(request.full_path if request.query_string else request.path)
            return redirect("/login?next=" + urllib.parse.quote(target, safe="/"))
        if asvc.pending_owner(pr) != user["id"]:  # r3 P3：僅擁有者本人可見此 pending
            return _oauth_error(OauthError("invalid_request", "授權請求已過期或無效", 404))
        client = asvc.resolve_client(str(params.get("client_id") or ""))
        if not client:
            return _iam_error(OauthError("invalid_request", "未知 client_id", 400))
        host = urllib.parse.urlsplit(str(params.get("redirect_uri") or "")).netloc or "(未指定)"
        scopes = str(params.get("scope") or "").split()
        labels = [(s, SCOPE_LABELS.get(s, s)) for s in scopes]
        return render_template_string(_CONSENT_HTML, client_name=client["name"] or client["client_id"],
                                      host=host, labels=labels, pr=pr)
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:
        return _iam_error(exc)


@bp.post("/oauth/consent")
def consent_submit():
    """同意提交：CSRF＋一次性 request id 綁定；同意才寫 grant 並發 code。"""
    try:
        if not _csrf_ok():
            return _iam_error(OauthError("invalid_request", "CSRF 檢查失敗", 403))
        from flask import g

        user = g.user
        if not user:
            return _iam_error(OauthError("invalid_request", "請先登入", 401))
        pr = request.form.get("pr", "")
        if not pr:
            return _iam_error(OauthError("invalid_request", "授權請求已過期或無效", 400))
        if asvc.pending_owner(pr) != user["id"]:
            # r3 P3：同意與拒絕都只對擁有者本人有效（非擁有者不得看到、不得消耗）
            return _oauth_error(OauthError("invalid_request", "授權請求已過期或無效", 404))
        if request.form.get("approve", "").strip() != "1":
            asvc.pop_pending(pr, user_id=user["id"])
            return redirect("/")
        redirect_to = asvc.approve_consent(user["id"], pr, ip=_ip())
        return redirect(redirect_to)
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:
        return _iam_error(exc)


# ------------------------------------------------------------------ 管理端 client 註冊＋self grant 管理（M2C-01 §1-1/1-2）
@bp.post("/api/admin/oauth/clients")
def admin_create_client():
    """管理員預先註冊 OAuth client（admin 政策，gate 的 ADMIN_ONLY 已把關）。"""
    try:
        from flask import g

        if not g.user:
            return _iam_error(OauthError("invalid_request", "請先登入", 401))
        b = request.get_json(silent=True) or {}
        row = asvc.create_client(
            str(b.get("client_id") or ""), str(b.get("name") or ""),
            b.get("redirect_uris") or [], scopes=b.get("scopes"), kind="web")
        return jsonify({k: row[k] for k in ("client_id", "name", "redirect_uris", "scopes", "kind")}), 201
    except Exception as exc:
        return _iam_error(exc)


@bp.get("/api/auth/oauth/grants")
def grants_list():
    """列出本人 OAuth grant（帳號頁撤銷用）。"""
    try:
        from flask import g

        if not g.user:
            return _iam_error(OauthError("invalid_request", "請先登入", 401))
        return jsonify(grants=asvc.list_grants(g.user["id"]))
    except Exception as exc:
        return _iam_error(exc)


@bp.post("/api/auth/oauth/grants/revoke")
def grants_revoke():
    """撤銷本人某 client 的 grant（同步撤銷該 client 的 refresh/access token）。"""
    try:
        if not _csrf_ok():
            return _iam_error(OauthError("invalid_request", "CSRF 檢查失敗", 403))
        from flask import g

        if not g.user:
            return _iam_error(OauthError("invalid_request", "請先登入", 401))
        b = request.get_json(silent=True) or {}
        client_id = str(b.get("client_id") or "").strip()
        if not client_id:
            return _iam_error(OauthError("invalid_request", "client_id 必填", 400))
        n = asvc.revoke_grant(g.user["id"], client_id, ip=_ip())
        return jsonify({"ok": True, "revoked": n})
    except Exception as exc:
        return _iam_error(exc)


@bp.post("/oauth/token")
def token():
    """token 端點：grant_type=authorization_code（PKCE S256）或 refresh_token（輪替）。"""
    try:
        form = request.form
        grant = form.get("grant_type", "")
        client_id = form.get("client_id", "")
        if grant == "authorization_code":
            access, refresh, scopes = asvc.exchange_code(
                form.get("code", ""), form.get("code_verifier", ""), client_id,
                form.get("redirect_uri", ""), form.get("resource", ""))
            return jsonify({
                "access_token": access, "token_type": "Bearer",
                "expires_in": ACCESS_TTL_SECONDS, "refresh_token": refresh,
                "scope": " ".join(scopes),
            })
        if grant == "refresh_token":
            access, refresh, claims = asvc.rotate_refresh(form.get("refresh_token", ""),
                                                         form.get("client_id", ""))
            return jsonify({
                "access_token": access, "token_type": "Bearer",
                "expires_in": ACCESS_TTL_SECONDS, "refresh_token": refresh,
                "scope": " ".join(claims["scopes"]),
            })
        return jsonify({"error": "unsupported_grant_type",
                        "error_description": "grant_type 僅支援 authorization_code、refresh_token"}), 400
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:
        return _iam_error(exc)


@bp.post("/oauth/revoke")
def revoke():
    """RFC 7009：撤銷 access／refresh token；無效 token 仍回 200。"""
    try:
        asvc.revoke_any(request.form.get("token", ""), request.form.get("client_id", ""))
        return jsonify({"revoked": True})
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:  # r4（M2C-05）：DB 層例外也要走 503 映射，不得 500
        return _iam_error(exc)


# ------------------------------------------------------------------ Google OIDC
@bp.get("/oauth/login/google")
def google_login():
    """轉送 Google 授權（state＝`pr:隨機`；nonce 存 pending；短效 cookie 綁瀏覽器，M2C-06）。"""
    try:
        if not asvc.google_configured():
            return _iam_error(OauthError("access_denied", "Google 登入未設定", 403))
        pr = request.args.get("pr", "")
        if not pr or asvc.load_pending(pr) is None:
            return _iam_error(OauthError("invalid_request", "授權請求已過期", 400))
        disc = asvc.google_discovery()
        nonce = asvc.google_nonce_of(pr)
        state = f"{pr}:{secrets.token_urlsafe(16)}"
        asvc.record_google_state(pr, state, nonce)  # M2C-06：state 供 callback 一次性消耗
        q = urllib.parse.urlencode({
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "redirect_uri": f"{asvc.issuer()}/oauth/callback/google",
            "response_type": "code", "scope": " ".join(asvc.GOOGLE_SCOPES),
            "state": state, "nonce": nonce,
            "access_type": "online",
        })
        resp = redirect(f"{disc['authorization_endpoint']}?{q}")
        resp.set_cookie(OAUTH_STATE_COOKIE, _state_hash(state, nonce), max_age=600,
                        httponly=True, samesite="Lax", secure=_secure_cookie(), path="/oauth")
        return resp
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:
        return _iam_error(exc)


@bp.get("/oauth/login/google/web")
def google_web_login():
    """網頁登入視窗的「使用 Google 帳號」：與 MCP 授權流程共用同一個 Google redirect_uri
    （/oauth/callback/google），以 state 前綴 web: 區分；state／nonce 綁瀏覽器短效 cookie。"""
    nxt = _safe_next(request.args.get("next", "/"))
    if not asvc.google_configured():
        return redirect(_with_auth_flag(nxt, "auth_error", "google_unconfigured"))
    try:
        disc = asvc.google_discovery()
    except Exception:
        return redirect(_with_auth_flag(nxt, "auth_error", "google_unreachable"))
    nonce = secrets.token_urlsafe(24)
    state = f"{WEB_STATE_PREFIX}{secrets.token_urlsafe(24)}"
    q = urllib.parse.urlencode({
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "redirect_uri": f"{asvc.issuer()}/oauth/callback/google",
        "response_type": "code", "scope": " ".join(asvc.GOOGLE_SCOPES),
        "state": state, "nonce": nonce, "access_type": "online", "prompt": "select_account",
    })
    resp = redirect(f"{disc['authorization_endpoint']}?{q}")
    resp.set_cookie(OAUTH_STATE_COOKIE, _state_hash(state, nonce), max_age=600,
                    httponly=True, samesite="Lax", secure=_secure_cookie(), path="/oauth")
    resp.set_cookie(WEB_NONCE_COOKIE, f"{nonce}|{nxt}", max_age=600,
                    httponly=True, samesite="Lax", secure=_secure_cookie(), path="/oauth")
    return resp


def _with_auth_flag(nxt: str, key: str, val: str) -> str:
    sep = "&" if "?" in nxt else "?"
    return f"{nxt}{sep}{key}={urllib.parse.quote(val)}"


def _google_claims(code: str, nonce: str) -> dict:
    """code → id_token → JWKS 驗簽（aud／iss／exp）→ nonce 比對。失敗丟 OauthError。"""
    disc = asvc.google_discovery()
    tr = httpx.post(disc["token_endpoint"], data={
        "grant_type": "authorization_code", "code": code,
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "redirect_uri": f"{asvc.issuer()}/oauth/callback/google",
    }, timeout=15)
    tr.raise_for_status()
    id_token = (tr.json() or {}).get("id_token", "")
    import jwt as pyjwt
    jwk = pyjwt.PyJWKClient(disc["jwks_uri"]).get_signing_key_from_jwt(id_token)
    claims = pyjwt.decode(id_token, jwk.key, algorithms=["RS256"],
                          audience=os.environ["GOOGLE_CLIENT_ID"], issuer=asvc.google_issuer(),
                          options={"require": ["iss", "aud", "exp", "iat", "sub", "nonce"]}, leeway=60)
    if claims.get("nonce") != nonce:
        raise OauthError("invalid_request", "nonce 驗證失敗", 400)
    return claims


def _google_web_callback():
    """網頁 Google 登入回呼：成功 → session cookie 回 next；其他情況帶 auth_error／auth=pending 回 next。"""
    raw = request.cookies.get(WEB_NONCE_COOKIE, "")
    nonce, _, nxt = raw.partition("|")
    nxt = _safe_next(nxt or "/")

    def back(key: str, val: str):
        resp = redirect(_with_auth_flag(nxt, key, val))
        resp.delete_cookie(OAUTH_STATE_COOKIE, path="/oauth")
        resp.delete_cookie(WEB_NONCE_COOKIE, path="/oauth")
        return resp

    if not asvc.google_configured():
        return back("auth_error", "google_unconfigured")
    if request.args.get("error"):
        return back("auth_error", "google_cancelled")
    code, state = request.args.get("code", ""), request.args.get("state", "")
    cookie = request.cookies.get(OAUTH_STATE_COOKIE, "")
    if not code or not nonce or not cookie or not secrets.compare_digest(cookie, _state_hash(state, nonce)):
        return back("auth_error", "google_state")
    try:
        claims = _google_claims(code, nonce)
    except Exception:
        return back("auth_error", "google_verify")
    if claims.get("email_verified") is not True:
        return back("auth_error", "google_email_unverified")
    iss, sub = str(claims.get("iss") or asvc.google_issuer()), str(claims.get("sub") or "")
    email = service.normalize_email(claims.get("email", "")) if claims.get("email") else ""
    try:
        result, user = asvc.google_web_account(email, str(claims.get("name") or ""), iss, sub, ip=_ip())
    except Exception:
        return back("auth_error", "google_db")
    if result != "ok" or not user:
        return back("auth", "pending") if result == "pending" else back("auth_error", f"google_{result}")
    token = service.create_session(user["id"], _ip(), request.headers.get("User-Agent", ""))
    resp = back("auth", "google_ok")
    resp.set_cookie(COOKIE, token, max_age=service.SESSION_DAYS * 86400, httponly=True,
                    samesite="Lax", secure=_secure_cookie(), path="/")
    return resp


@bp.get("/oauth/callback/google")
def google_callback():
    """Google 回呼：驗 state 綁瀏覽器（cookie）→ 換 id_token → JWKS 驗簽 → nonce 一律驗證
    → (iss,sub) 對映 → 建 session cookie → 回 /oauth/authorize?pr=…（或 /）。"""
    if request.args.get("state", "").startswith(WEB_STATE_PREFIX):
        return _google_web_callback()
    try:
        if not asvc.google_configured():
            return _iam_error(OauthError("access_denied", "Google 登入未設定", 403))
        if request.args.get("error"):
            return _iam_error(OauthError("access_denied", request.args.get("error"), 403))
        code = request.args.get("code", "")
        state = request.args.get("state", "")
        if not code:
            return _iam_error(OauthError("invalid_request", "code 遺失", 400))
        if not state:
            return _iam_error(OauthError("invalid_request", "state 遺失", 400))
        # M2C-06：state 綁瀏覽器——短效 cookie 存 hash(state|nonce)；不符即拒
        pr = state.split(":", 1)[0] if ":" in state else ""
        if not pr or asvc.load_pending(pr) is None:
            return _iam_error(OauthError("invalid_request", "授權請求已過期", 400))
        nonce = asvc.google_nonce_of(pr)
        cookie = request.cookies.get(OAUTH_STATE_COOKIE, "")
        if not cookie or not secrets.compare_digest(cookie, _state_hash(state, nonce)):
            return _iam_error(OauthError("invalid_request", "state 驗證失敗", 400))
        disc = asvc.google_discovery()
        tr = httpx.post(disc["token_endpoint"], data={
            "grant_type": "authorization_code", "code": code,
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "redirect_uri": f"{asvc.issuer()}/oauth/callback/google",
        }, timeout=15)
        tr.raise_for_status()
        id_token = (tr.json() or {}).get("id_token", "")
        import jwt as pyjwt  # 延遲 import：未裝 PyJWT 時 import app／python app.py 仍可啟動
        jwk = pyjwt.PyJWKClient(disc["jwks_uri"]).get_signing_key_from_jwt(id_token)
        claims = pyjwt.decode(id_token, jwk.key, algorithms=["RS256"],
                              audience=os.environ["GOOGLE_CLIENT_ID"],
                              issuer=asvc.google_issuer(),
                              options={"require": ["iss", "aud", "exp", "iat", "sub", "nonce"]},
                              leeway=60)
        # M2C-06：nonce 一律驗證（不因 pr 有無而跳過）
        if claims.get("nonce") != nonce:
            return _iam_error(OauthError("invalid_request", "nonce 驗證失敗", 400))
        # M2C-06：成功 callback 立即原子消耗 state（同 state/nonce 重放 → 拒）
        if not asvc.consume_google_state(pr, state, nonce):
            return _iam_error(OauthError("invalid_request", "state 已使用或過期", 400))
        # M2C-04：只接受 email_verified=true
        if claims.get("email_verified") is not True:
            return jsonify({"error": "access_denied",
                            "error_description": "Google 帳號 email 未驗證"}), 403
        iss = str(claims.get("iss") or asvc.google_issuer())
        sub = str(claims.get("sub") or "")
        if not sub:
            return jsonify({"error": "access_denied",
                            "error_description": "Google id_token 缺 sub"}), 403
        # 已綁定 → 只以 (iss, sub) 比對，不再看 email
        user = asvc.identity_user(iss, sub)
        if not user:
            # 首次：以 email 對映既有 active 帳號（email 相符且該帳號尚未綁定其他 sub）
            email = service.normalize_email(claims.get("email", ""))
            user = asvc.link_identity(email, iss, sub, ip=_ip())
            if not user:
                return jsonify({"error": "access_denied",
                                "error_description": "此 Google 帳號未註冊 REACH（邀請制）"}), 403
        token = service.create_session(user["id"], _ip(), request.headers.get("User-Agent", ""))
        resp = redirect(f"/oauth/authorize?pr={pr}" if pr else "/")
        resp.set_cookie(COOKIE, token, max_age=service.SESSION_DAYS * 86400, httponly=True,
                        samesite="Lax", secure=_secure_cookie(), path="/")
        resp.delete_cookie(OAUTH_STATE_COOKIE, path="/oauth")  # M2C-06：成功後清 state cookie
        return resp
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:
        return _iam_error(exc)


def init_app(app) -> None:
    app.register_blueprint(bp)
