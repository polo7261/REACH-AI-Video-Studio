"""OAuth 2.1 AS HTTP 端點（M2c；MCP_SERVER.md §4.1）。

/.well-known/oauth-authorization-server（AS metadata）、/oauth/authorize（瀏覽器；
未登入 → /login?next=…，或 Google 登入銜接）、/oauth/token（POST；authorization_code／
refresh_token）、/oauth/revoke（RFC 7009）、/oauth/login/google＋/oauth/callback/google
（Google OIDC：id_token 僅驗身份，email 對映既有 active user；不儲存 Google token）。

端點在 PUBLIC_PREFIXES（/oauth/、/.well-known/）——gate 不要求 session／CSRF；
authorize 的登入導向由端點自行處理（302 /login?next=…）。
"""
from __future__ import annotations

import os
import secrets
import urllib.parse

import httpx
import jwt as pyjwt
from flask import Blueprint, jsonify, redirect, request

from reach_video.iam import db
from reach_video.iam import oauth as asvc
from reach_video.iam.http import COOKIE, _ip, _safe_next, _secure_cookie, service
from reach_video.iam.oauth import ACCESS_TTL_SECONDS, OauthError

bp = Blueprint("oauth", __name__)


def _oauth_error(exc: OauthError):
    return jsonify({"error": exc.error, "error_description": exc.error_description}), exc.status


def _iam_error(exc):
    return jsonify({"error": "invalid_request", "error_description": exc.message}), exc.status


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
    })


def _known_scopes() -> set:
    from reach_video import workspace as ws

    return set(ws.KNOWN_SCOPES)


@bp.get("/oauth/authorize")
def authorize():
    """授權請求（瀏覽器）。已登入 → 簽發授權碼並 302 回 client；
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
        redirect_to = asvc.begin_authorize(user["id"], params)
        if pr:
            asvc.pop_pending(pr)
        return redirect(redirect_to)
    except OauthError as exc:
        return _oauth_error(exc)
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
            claims = asvc.consume_code(
                form.get("code", ""), form.get("code_verifier", ""), client_id,
                form.get("redirect_uri", ""), form.get("resource", ""))
            access, refresh, _fam = asvc.issue_token_pair(
                claims["user_id"], claims["client_id"], claims["scopes"], claims["audience"])
            return jsonify({
                "access_token": access, "token_type": "Bearer",
                "expires_in": ACCESS_TTL_SECONDS, "refresh_token": refresh,
                "scope": " ".join(claims["scopes"]),
            })
        if grant == "refresh_token":
            access, refresh, claims = asvc.rotate_refresh(form.get("refresh_token", ""))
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


# ------------------------------------------------------------------ Google OIDC
@bp.get("/oauth/login/google")
def google_login():
    """轉送 Google 授權（state＝pending id；nonce 存 pending）。"""
    try:
        if not asvc.google_configured():
            return _iam_error(OauthError("access_denied", "Google 登入未設定", 403))
        pr = request.args.get("pr", "")
        if pr and asvc.load_pending(pr) is None:
            return _iam_error(OauthError("invalid_request", "授權請求已過期", 400))
        disc = asvc.google_discovery()
        nonce = asvc.google_nonce_of(pr) if pr else secrets.token_urlsafe(16)
        q = urllib.parse.urlencode({
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "redirect_uri": f"{asvc.issuer()}/oauth/callback/google",
            "response_type": "code", "scope": " ".join(asvc.GOOGLE_SCOPES),
            "state": pr or secrets.token_urlsafe(16), "nonce": nonce,
            "access_type": "online",
        })
        return redirect(f"{disc['authorization_endpoint']}?{q}")
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:
        return _iam_error(exc)


@bp.get("/oauth/callback/google")
def google_callback():
    """Google 回呼：換 id_token → JWKS 驗簽（iss/aud/nonce）→ email 對映既有 active user
    → 建 session cookie → 回 /oauth/authorize?pr=…（或 /）。"""
    try:
        if not asvc.google_configured():
            return _iam_error(OauthError("access_denied", "Google 登入未設定", 403))
        if request.args.get("error"):
            return _iam_error(OauthError("access_denied", request.args.get("error"), 403))
        code, pr = request.args.get("code", ""), request.args.get("state", "")
        if pr and asvc.load_pending(pr) is None:
            return _iam_error(OauthError("invalid_request", "授權請求已過期", 400))
        disc = asvc.google_discovery()
        tr = httpx.post(disc["token_endpoint"], data={
            "grant_type": "authorization_code", "code": code,
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "redirect_uri": f"{asvc.issuer()}/oauth/callback/google",
        }, timeout=15)
        tr.raise_for_status()
        id_token = (tr.json() or {}).get("id_token", "")
        jwk = pyjwt.PyJWKClient(disc["jwks_uri"]).get_signing_key_from_jwt(id_token)
        claims = pyjwt.decode(id_token, jwk.key, algorithms=["RS256"],
                              audience=os.environ["GOOGLE_CLIENT_ID"],
                              issuer=asvc.google_issuer())
        if pr and claims.get("nonce") != asvc.google_nonce_of(pr):
            return _iam_error(OauthError("invalid_request", "nonce 驗證失敗", 400))
        email = service.normalize_email(claims.get("email", ""))
        with db.tx() as cur:
            cur.execute("SELECT * FROM users WHERE lower(email) = %s", (email,))
            user = cur.fetchone()
        if not user or user["status"] != "active":
            return jsonify({"error": "access_denied",
                            "error_description": "此 Google 帳號未註冊 REACH（邀請制）"}), 403
        token = service.create_session(user["id"], _ip(), request.headers.get("User-Agent", ""))
        resp = redirect(f"/oauth/authorize?pr={pr}" if pr else "/")
        resp.set_cookie(COOKIE, token, max_age=service.SESSION_DAYS * 86400, httponly=True,
                        samesite="Lax", secure=_secure_cookie(), path="/")
        return resp
    except OauthError as exc:
        return _oauth_error(exc)
    except Exception as exc:
        return _iam_error(exc)


def init_app(app) -> None:
    app.register_blueprint(bp)
