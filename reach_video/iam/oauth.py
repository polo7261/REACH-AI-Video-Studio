"""OAuth 2.1 Authorization Server 服務（M2c；MCP_SERVER.md §4.1/§4.2）。

- REACH 是自己的 AS：授權碼（PKCE S256 必帶、單次使用、600s）→ 不透明 access token
  （kind='oauth'、aud=reach:mcp、1h）＋ refresh token（30 天、輪替、重用偵測整串撤銷）。
- Google OIDC 只是登入方式之一：id_token 只用來確認身份、對映「已存在且 active」的
  REACH user；不儲存 Google token、不自動建號（邀請制政策不變）。
- client 支援預先註冊與 Client ID Metadata Document（RFC 7591 風格）；DCR 預設關閉。

**鎖順序（r4 M2C-05；與 iam/service.py 同一套）**

    users → invitations → password_credentials → sessions
          → oauth_codes → oauth_grants → tokens（access/refresh）

凡會發放或撤銷某使用者憑證的交易，第一步一律 `db.lock_user(cur, user_id)`
（鎖 users 該列），其後才碰 code／grant／token；不得反向取得下游鎖再回頭要 users。
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import secrets
import socket
import ssl
import threading
import time
import urllib.parse
from datetime import timedelta

import httpx
from psycopg.types.json import Jsonb

from reach_video.iam import db
from reach_video.iam.db import lock_user, retriable_tx
from reach_video.iam.service import IamError, _now, audit, digest
from reach_video.iam.tokens import MCP_AUDIENCE

ACCESS_TTL_SECONDS = 3600          # §4.2：access 1h
REFRESH_TTL_DAYS = 30              # §4.2：refresh 30 天
CODE_TTL_SECONDS = 600             # 授權碼短時效、單次使用
PENDING_TTL_SECONDS = 600
GOOGLE_SCOPES = ("openid", "email", "profile")
MAX_CID_RESPONSE = 64 * 1024       # M2C-09：CIMD 回應上限 64KB

_OIDC_CACHE: dict = {}


class OauthError(IamError):
    """OAuth 錯誤（RFC 6749 §5.2 錯誤碼＋HTTP status）。"""

    def __init__(self, error: str, description: str, status: int = 400):
        super().__init__(description, status)
        self.error = error
        self.error_description = description


def issuer() -> str:
    """AS issuer／resource 根：REACH_BASE_URL 優先，否則 request.url_root（http 層呼叫）。"""
    import os

    base = os.environ.get("REACH_BASE_URL", "").rstrip("/")
    if base:
        return base
    try:
        from flask import has_request_context, request

        if has_request_context():
            return request.url_root.rstrip("/")
    except Exception:
        pass
    return ""


def google_configured() -> bool:
    import os

    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def google_issuer() -> str:
    import os

    return os.environ.get("REACH_GOOGLE_ISSUER", "https://accounts.google.com").rstrip("/")


def cimd_enabled() -> bool:
    """Client ID Metadata Document 抓取開關（M2C-01 §1-1）：預設關閉。"""
    import os

    return os.environ.get("OAUTH_CIMD_ENABLED", "false").strip().lower() == "true"


def oauth_enabled() -> bool:
    """OAuth 2.1 AS 開關（M2C-10）：預設 false，社長上線時再開；與 PAT_ENABLED 分開。"""
    import os

    return os.environ.get("OAUTH_ENABLED", "false").strip().lower() == "true"


def google_discovery() -> dict:
    """OIDC discovery（1h cache）。"""
    iss = google_issuer()
    hit = _OIDC_CACHE.get(iss)
    if hit and hit[0] > time.time():
        return hit[1]
    r = httpx.get(f"{iss}/.well-known/openid-configuration", timeout=10)
    r.raise_for_status()
    doc = r.json()
    _OIDC_CACHE[iss] = (time.time() + 3600, doc)
    return doc


# ------------------------------------------------------------------ clients
def create_client(client_id: str, name: str, redirect_uris: list[str],
                  scopes: list[str] | None = None, kind: str = "web") -> dict:
    client_id = str(client_id or "").strip()
    if not client_id:
        raise IamError("client_id 必填", 422)
    uris = [str(u) for u in (redirect_uris or []) if str(u).strip()]
    if not uris:
        raise IamError("redirect_uris 必填（至少一個）", 422)
    with db.tx() as cur:
        cur.execute(
            "INSERT INTO oauth_clients (client_id, name, redirect_uris, scopes, kind) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING *",
            (client_id, str(name or "")[:80], uris, [str(s) for s in (scopes or [])], kind))
        return cur.fetchone()


def _is_blocked_ip(ip: str) -> bool:
    """CIMD 抓取防護（M2C-09）：只允許 global unicast。

    r3：`not is_global` 不夠——CPython 把 multicast 視為 global（224.0.0.0/4、
    239.0.0.0/8、ffXX:: 的 is_global 皆 True）。須明確封鎖 multicast／reserved／
    link-local／loopback／unspecified，加上非 global（private、shared 100.64/10 等）；
    IPv4-mapped 先轉 IPv4 再判；非 IP → 封鎖（fail-closed）。"""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return (not addr.is_global or addr.is_multicast or addr.is_reserved
            or addr.is_link_local or addr.is_loopback or addr.is_unspecified)


_CID_DEADLINE_SECONDS = 5.0  # DNS＋connect＋TLS＋HTTP＋body 共用期限（M2C-09）


def _resolve_public(host: str, deadline: float | None = None) -> str:
    """解析 host → 回第一個公有 IP；解析失敗／逾時／全被封鎖 → OauthError（fail-closed）。

    deadline（monotonic 秒）與傳輸階段共用。r3 M2C-09：DNS 跑在 **daemon 執行緒**，
    budget 到就立即返回——`with ThreadPoolExecutor()` 的 `shutdown(wait=True)` 會把
    呼叫端一直卡到 DNS 跑完（即使已判定逾時），等於期限形同虛設。
    """
    if deadline is None:
        deadline = time.monotonic() + _CID_DEADLINE_SECONDS
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise OauthError("invalid_request", "client metadata 取得逾時", 400)
    box: dict = {}

    def work():
        try:
            box["infos"] = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        except BaseException as exc:  # noqa: BLE001 — 交回主執行緒映射為 OauthError
            box["error"] = exc

    t = threading.Thread(target=work, daemon=True, name="cimd-dns")
    t.start()
    t.join(remaining)
    if t.is_alive() or not box.get("infos"):
        raise OauthError("invalid_request", "client host 解析逾時或失敗", 400)
    for info in box["infos"]:
        ip = info[4][0]
        if not _is_blocked_ip(ip):
            return ip
    raise OauthError("invalid_request", "client host 解析為保留位址", 400)


class _DeadlineSocket:
    """在**每次**阻塞 I/O 前重設 socket timeout；期限到 → TimeoutError（M2C-09 r4）。

    connect、TLS handshake、status line／header、body 的每一次讀寫都必須經過它：
    只在呼叫前檢查 deadline 不夠——`read()`／`recv()` 內部會多次讀，且 socket timeout
    是「每次呼叫」的 idle 上限，slow-drip（每 20ms 吐 1 byte）可拖到期限之外。
    """

    def __init__(self, sock, deadline: float):
        self._sock = sock
        self._deadline = deadline

    def remaining(self) -> float:
        rem = self._deadline - time.monotonic()
        if rem <= 0:
            raise TimeoutError("deadline exceeded")
        return rem

    def _prep(self) -> None:
        self._sock.settimeout(self.remaining())

    def recv(self, n: int, *args):
        self._prep()
        return self._sock.recv(n, *args)

    def recv_into(self, buf, *args):
        self._prep()
        return self._sock.recv_into(buf, *args)

    def send(self, data, *args):
        self._prep()
        return self._sock.send(data, *args)

    def sendall(self, data, *args):
        self._prep()
        return self._sock.sendall(data, *args)

    def close(self) -> None:
        self._sock.close()

    def __getattr__(self, name):
        return getattr(self._sock, name)


def _remaining(deadline: float) -> float:
    """距離 absolute deadline 的剩餘秒數；已過期 → TimeoutError。"""
    rem = deadline - time.monotonic()
    if rem <= 0:
        raise TimeoutError("deadline exceeded")
    return rem


def _tls_flush(outgoing, sock: _DeadlineSocket) -> None:
    data = outgoing.read()
    if data:
        sock.sendall(data)


def _tls_handshake(tls, incoming, outgoing, sock: _DeadlineSocket) -> None:
    """TLS handshake：讀寫都經過 deadline socket。

    不用 `ctx.wrap_socket()`——它會 `detach()` 底層 socket，handshake 的讀取就繞過
    Python 層的 socket 物件，無法套用總期限；改用 MemoryBIO 自己驅動。
    """
    while True:
        try:
            tls.do_handshake()
            return
        except ssl.SSLWantReadError:
            _tls_flush(outgoing, sock)
            data = sock.recv(4096)
            if not data:
                raise OSError("TLS handshake 中斷")
            incoming.write(data)
        except ssl.SSLWantWriteError:
            _tls_flush(outgoing, sock)


def _tls_write(tls, outgoing, sock: _DeadlineSocket, data: bytes) -> None:
    tls.write(data)
    _tls_flush(outgoing, sock)


def _tls_read(tls, incoming, outgoing, sock: _DeadlineSocket, size: int) -> bytes:
    while True:
        try:
            return tls.read(size)
        except ssl.SSLWantReadError:
            _tls_flush(outgoing, sock)
            data = sock.recv(size)
            if not data:
                return b""
            incoming.write(data)
        except ssl.SSLWantWriteError:
            _tls_flush(outgoing, sock)


def _parse_head(head: bytes) -> tuple[int, dict]:
    """解析 status line 與 headers（key 一律小寫）。

    r5（M2C-09 P3）：Transfer-Encoding 以**欄位存在**拒絕——重複 TE（chunked ＋ 空值）
    的最後一個空值會蓋掉前者而繞過值判斷；同時拒絕重複且歧義的 Content-Length。
    """
    lines = head.decode("latin-1").split("\r\n")
    parts = lines[0].split(" ", 2)
    if len(parts) < 2 or not parts[1].isdigit():
        raise OauthError("invalid_request", "client metadata 回應格式錯誤", 400)
    status = int(parts[1])
    headers: dict[str, str] = {}
    content_lengths: set[str] = set()
    for line in lines[1:]:
        if not line.strip():
            continue
        name, _, value = line.partition(":")
        lname = name.strip().lower()
        value = value.strip()
        if lname == "transfer-encoding":
            raise OauthError("invalid_request", "client metadata 回應不支援 Transfer-Encoding", 400)
        if lname == "content-length":
            content_lengths.add(value)
        headers[lname] = value
    if len(content_lengths) > 1:
        raise OauthError("invalid_request", "client metadata 回應 Content-Length 歧義", 400)
    return status, headers


def _pinned_https_get(ip: str, host: str, path: str, deadline: float | None = None):
    """以已驗證 IP 直連（SNI/Host 用原 host，防 DNS rebinding），回 (status, headers, body)。

    r4（M2C-09）：**所有**阻塞 I/O（connect、TLS handshake、status line／header、body）
    都經過 `_DeadlineSocket`，每次呼叫前重設 timeout 並檢查同一個 absolute deadline；
    `Transfer-Encoding` 欄位**存在即拒絕**（r5：含重複空 TE；metadata 很小，
    不需要任何 TE → 直接消除 chunk-size／trailer 的路徑）；
    成功返回前再檢查一次期限。
    """
    if deadline is None:
        deadline = time.monotonic() + _CID_DEADLINE_SECONDS
    ctx = ssl.create_default_context()
    raw = None
    try:
        raw = socket.create_connection((ip, 443), timeout=_remaining(deadline))
        sock = _DeadlineSocket(raw, deadline)
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        tls = ctx.wrap_bio(incoming, outgoing, server_hostname=host)
        _tls_handshake(tls, incoming, outgoing, sock)
        _tls_write(tls, outgoing, sock, (
            f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
            "Accept: application/json\r\nUser-Agent: REACH-OAuth-AS/1.0\r\n"
            "Connection: close\r\n\r\n").encode())
        buf = bytearray()
        while b"\r\n\r\n" not in buf:
            chunk = _tls_read(tls, incoming, outgoing, sock, 4096)
            if not chunk:
                raise OSError("client metadata 回應標頭未收齊")
            buf += chunk
            if len(buf) > 16 * 1024:
                raise OauthError("invalid_request", "client metadata 標頭過大", 400)
        head, _, rest = bytes(buf).partition(b"\r\n\r\n")
        status, headers = _parse_head(head)
        raw_len = headers.get("content-length")
        if raw_len is None:
            raise OauthError("invalid_request", "client metadata 回應缺 Content-Length", 400)
        try:
            length = int(raw_len)
        except ValueError:
            raise OauthError("invalid_request", "client metadata 回應格式錯誤", 400) from None
        if length < 0 or length > MAX_CID_RESPONSE:
            raise OauthError("invalid_request", "client metadata 回應過大", 400)
        body = bytearray(rest)
        while len(body) < length:
            chunk = _tls_read(tls, incoming, outgoing, sock, min(8192, length - len(body)))
            if not chunk:
                raise OSError("client metadata 回應內容未收齊")
            body += chunk
        if deadline - time.monotonic() <= 0:
            raise TimeoutError("deadline exceeded")
        return status, headers, bytes(body[:length])
    except (socket.timeout, TimeoutError, OSError):
        # fail-closed：任何傳輸層失敗（含期限到導致的 socket timeout）都不得外洩例外文字
        raise OauthError("invalid_request", "client metadata 取得逾時或失敗", 400) from None
    finally:
        if raw is not None:
            try:
                raw.close()
            except OSError:
                pass


def _fetch_cid_metadata(client_id: str) -> dict:
    """Client ID Metadata Document（fail-closed；M2C-09 SSRF 防護）。

    只允許 https、443 埠；解析 DNS 後拒絕保留位址並以**解析後的 IP** 連線；
    不追轉導（非 200 即拒）；Content-Type 須 JSON；回應上限 64KB；逾時 5s。
    """
    parsed = urllib.parse.urlsplit(client_id)
    if parsed.scheme != "https":
        raise OauthError("invalid_request", "client_id 須為 https URL", 400)
    if parsed.port is not None and parsed.port != 443:
        raise OauthError("invalid_request", "僅允許 443 埠", 400)
    host = parsed.hostname
    if not host:
        raise OauthError("invalid_request", "未知 client_id", 400)
    deadline = time.monotonic() + _CID_DEADLINE_SECONDS
    ip = _resolve_public(host, deadline=deadline)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    try:
        status, headers, body = _pinned_https_get(ip, host, path, deadline=deadline)
    except OauthError:
        raise
    except Exception:
        raise OauthError("invalid_request", "無法取得 client metadata", 400) from None
    if status != 200:
        raise OauthError("invalid_request", "client metadata 取得失敗", 400)
    if "application/json" not in (headers.get("content-type") or ""):
        raise OauthError("invalid_request", "client metadata 非 JSON", 400)
    if len(body) > MAX_CID_RESPONSE:
        raise OauthError("invalid_request", "client metadata 回應過大", 400)
    try:
        doc = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise OauthError("invalid_request", "client metadata 非 JSON", 400) from None
    uris = [u for u in (doc.get("redirect_uris") or []) if isinstance(u, str)]
    if not uris or doc.get("token_endpoint_auth_method", "none") not in ("none", None):
        raise OauthError("invalid_request", "client metadata 不符需求", 400)
    if doc.get("grant_types") and "authorization_code" not in doc["grant_types"]:
        raise OauthError("invalid_request", "client metadata 不符需求", 400)
    if doc.get("response_types") and "code" not in doc["response_types"]:
        raise OauthError("invalid_request", "client metadata 不符需求", 400)
    row = create_client(client_id, str(doc.get("client_name") or ""), uris,
                        scopes=doc.get("scope", "").split() or None, kind="cid-metadata")
    with db.tx() as cur:
        cur.execute("UPDATE oauth_clients SET metadata_doc = %s WHERE client_id = %s",
                    (Jsonb(doc), client_id))
    return row


def resolve_client(client_id: str) -> dict | None:
    """先查註冊表；未命中且為 https URL → 取 Client ID Metadata Document 並快取。"""
    with db.tx() as cur:
        cur.execute("SELECT * FROM oauth_clients WHERE client_id = %s", (client_id,))
        row = cur.fetchone()
    if row:
        return row
    if cimd_enabled() and client_id.startswith("https://"):
        return _fetch_cid_metadata(client_id)
    return None


def audience_for_resource(resource: str) -> str:
    """RFC 8707 resource → 內部 audience；僅允許 <issuer>/mcp（遠端 MCP 用途）。"""
    base = issuer()
    res = str(resource or "").rstrip("/")
    if not res:
        return MCP_AUDIENCE
    if base and res == f"{base}/mcp":
        return MCP_AUDIENCE
    raise OauthError("invalid_target", f"resource 僅允許 {base}/mcp", 400)


# ------------------------------------------------------------------ authorize
def _validate_authorize(params: dict) -> dict:
    """驗證授權請求（不簽發）：client／redirect_uri／scope／PKCE S256／resource。

    回 {client, redirect_uri, scope, audience}；任何不合規 → OauthError。
    同意畫面（M2C-01）與簽發前共用同一驗證，確保壞參數先於同意頁被拒。
    """
    client_id = str(params.get("client_id") or "")
    if params.get("response_type") != "code":
        raise OauthError("unsupported_response_type", "response_type 僅支援 code", 400)
    client = resolve_client(client_id)
    if not client:
        raise OauthError("invalid_request", "未知 client_id", 400)
    redirect_uri = str(params.get("redirect_uri") or "")
    if redirect_uri not in (client["redirect_uris"] or []):
        raise OauthError("invalid_request", "redirect_uri 未註冊", 400)
    scope = str(params.get("scope") or "").split()
    from reach_video import workspace as ws

    unknown = [s for s in scope if s not in ws.KNOWN_SCOPES]
    if unknown:
        raise OauthError("invalid_scope", f"未知 scope：{'、'.join(unknown)}", 400)
    registered = client["scopes"] or []
    ungranted = [s for s in scope if registered and s not in registered]
    if ungranted:
        raise OauthError("invalid_scope", f"未授權 scope：{'、'.join(ungranted)}", 400)
    challenge = str(params.get("code_challenge") or "")
    if not (43 <= len(challenge) <= 128):
        raise OauthError("invalid_request", "PKCE code_challenge 必填（43–128 字元）", 400)
    if params.get("code_challenge_method") != "S256":
        raise OauthError("invalid_request", "code_challenge_method 僅支援 S256", 400)
    audience = audience_for_resource(str(params.get("resource") or ""))
    return {"client": client, "redirect_uri": redirect_uri, "scope": scope, "audience": audience}


def _active_user_cur(cur, user_id: int) -> dict:
    """鎖 user（統一序列化起點）並確認 active；不可用 → invalid_grant。"""
    row = lock_user(cur, user_id)
    if not row or row["status"] != "active":
        raise OauthError("invalid_grant", "使用者不可用", 400)
    return row


@db.holds_user_lock("呼叫端（begin_authorize／approve_consent）已持該使用者的 users 鎖")
def _begin_authorize_cur(cur, user_id: int, params: dict, v: dict) -> str:
    code = secrets.token_urlsafe(32)
    cur.execute(
        "INSERT INTO oauth_codes (code_hash, client_id, redirect_uri, user_id, scopes, "
        "resource, code_challenge, code_challenge_method, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, 'S256', %s)",
        (digest(code), v["client"]["client_id"], v["redirect_uri"], user_id, v["scope"],
         v["audience"], str(params.get("code_challenge") or ""),
         _now() + timedelta(seconds=CODE_TTL_SECONDS)))
    audit(cur, "oauth.code_issue", user_id, v["client"]["client_id"], "",
          {"scopes": v["scope"], "audience": v["audience"]})
    sep = "&" if urllib.parse.urlparse(v["redirect_uri"]).query else "?"
    q = urllib.parse.urlencode({"code": code, "state": params.get("state") or "", "iss": issuer()})
    return f"{v['redirect_uri']}{sep}{q}"


@retriable_tx
def begin_authorize(user_id: int, params: dict) -> str:
    """驗證授權請求並簽發授權碼；回 redirect URL（code＋state＋iss，RFC 9207）。

    發放憑證 → 第一步鎖 user（r3 統一序列化）。
    """
    v = _validate_authorize(params)
    with db.tx() as cur:
        lock_user(cur, user_id)
        return _begin_authorize_cur(cur, user_id, params, v)

@retriable_tx
def approve_consent(user_id: int, pr_id: str, ip: str = "") -> str:
    """原子完成同意：消耗 pending → 記 grant → 發 code（M2C-01）。

    r3 P3：消耗條件寫在同一條 DELETE 裡——**僅擁有者本人、未過期**的 pending 才取得到，
    並以 `RETURNING payload`（鎖定的那一列）作為授權參數來源，不使用交易外預先讀取的
    payload（避免 read→write 其間的竄改／過期競態）。非擁有者→ 404（與過期同等，不洩漏存在性）。
    順序 user → pending → grant → code（r3 統一序列化）。
    """
    if not _valid_pr(pr_id):
        raise OauthError("invalid_request", "授權請求已過期或無效", 400)
    with db.tx() as cur:
        lock_user(cur, user_id)  # ① user 鎖（與發放／撤銷同一序列化點）
        cur.execute(
            "DELETE FROM oauth_pending "
            "WHERE id = %s AND user_id = %s AND expires_at > now() RETURNING payload",
            (pr_id, user_id))
        row = cur.fetchone()  # ② pending 消耗
        payload = dict(row["payload"] or {}) if row else {}
        if not payload.get("client_id"):
            raise OauthError("invalid_request", "授權請求已過期或無效", 404)
        v = _validate_authorize(payload)
        _record_grant_cur(cur, user_id, v["client"]["client_id"], v["scope"], ip)  # ③ grant
        return _begin_authorize_cur(cur, user_id, payload, v)  # ④ code


# ------------------------------------------------------------------ grants（M2C-01 同意畫面）
def granted_scopes(user_id: int, client_id: str) -> set:
    """該 (user, client) 已同意且未撤銷的 scope 聯集。"""
    with db.tx() as cur:
        cur.execute(
            "SELECT scopes FROM oauth_grants "
            "WHERE user_id = %s AND client_id = %s AND revoked_at IS NULL",
            (user_id, client_id))
        union: set = set()
        for row in cur.fetchall():
            union |= set(row["scopes"] or [])
    return union


def grant_covers(user_id: int, client_id: str, scopes: list[str]) -> bool:
    """授權請求 scope 是否為已同意集合的子集（子集才可靜默授權，M2C-01 §1-2）。

    無任何 active grant → False（首次同意契約：空 scope 也不得靜默授權）。
    """
    granted = granted_scopes(user_id, client_id)
    if not granted:
        return False
    return set(scopes or []) <= granted


@db.holds_user_lock("呼叫端（record_grant／approve_consent）已持該使用者的 users 鎖")
def _record_grant_cur(cur, user_id: int, client_id: str, scopes: list[str], ip: str = "") -> dict:
    cur.execute(
        "INSERT INTO oauth_grants (user_id, client_id, scopes) VALUES (%s, %s, %s) RETURNING *",
        (user_id, client_id, [str(s) for s in (scopes or [])]))
    row = cur.fetchone()
    audit(cur, "oauth.grant", user_id, client_id, ip, {"scopes": scopes})
    return row


@retriable_tx
def record_grant(user_id: int, client_id: str, scopes: list[str], ip: str = "") -> dict:
    """記錄一次同意（附稽核）。scope 擴大 → 新列（聯集覆蓋）。第一步鎖 user（r3）。"""
    with db.tx() as cur:
        lock_user(cur, user_id)
        return _record_grant_cur(cur, user_id, client_id, scopes, ip)


@retriable_tx
def revoke_grant(user_id: int, client_id: str, ip: str = "") -> int:
    """撤銷 (user, client) 的同意，並同步作廢該 client 的未兌換 code 與 refresh/access token。

    r3（M2C-01/05）：第一步先鎖 users 該列——與 exchange_code 同一序列化點，順序
    user → code → grant → token。如此撤銷必定看到 exchange 已提交的全部憑證，
    exchange 也不可能「在撤銷跑完之後」才 committing 出新 token（殘留活 token）。
    """
    with db.tx() as cur:
        lock_user(cur, user_id)  # ① user 鎖
        cur.execute(
            "DELETE FROM oauth_codes WHERE user_id = %s AND client_id = %s AND used_at IS NULL",
            (user_id, client_id))  # ② code
        n = cur.rowcount
        cur.execute(
            "UPDATE oauth_grants SET revoked_at = now() "
            "WHERE user_id = %s AND client_id = %s AND revoked_at IS NULL", (user_id, client_id))
        n += cur.rowcount  # ③ grant
        cur.execute(
            "UPDATE refresh_tokens SET revoked_at = now() "
            "WHERE user_id = %s AND client_id = %s AND revoked_at IS NULL", (user_id, client_id))
        n += cur.rowcount
        cur.execute(
            "UPDATE access_tokens SET revoked_at = now() "
            "WHERE user_id = %s AND client_id = %s AND revoked_at IS NULL", (user_id, client_id))
        n += cur.rowcount  # ④ token
        audit(cur, "oauth.grant_revoke", user_id, client_id, ip, {"count": n})
    return n


def list_grants(user_id: int) -> list[dict]:
    """列出使用者的 grant 紀錄（不含未撤銷與否以外的敏感欄位）。"""
    with db.tx() as cur:
        cur.execute(
            "SELECT id, client_id, scopes, granted_at, revoked_at "
            "FROM oauth_grants WHERE user_id = %s ORDER BY id", (user_id,))
        return cur.fetchall()


@retriable_tx
def exchange_code(code: str, verifier: str, client_id: str, redirect_uri: str,
                  resource: str) -> tuple[str, str, list[str]]:
    """兌換授權碼並原子發放 token（M2C-05）。

    r3 統一序列化（M2C-01/05）：先以 code_hash 無鎖查得歸屬 user → 鎖 users 該列 →
    再以 `FOR UPDATE` 重讀 code 並**全部重新驗證** → 查 grant → 消耗 code ＋ 發 token。
    鎖順序 user → code 與 revoke_grant／update_user／create_reset／change_password
    一致（牠們第一步也鎖同一 user 列），因此不存在 code→user 反向等待（死鎖），
    且「發 token」與「撤銷／停權／改密」完全串列化 → 不留空窗活 token。
    回 (access, refresh, scopes)。
    """
    if not code or not verifier:
        raise OauthError("invalid_grant", "code 與 code_verifier 必填", 400)
    with db.tx() as cur:
        cur.execute("SELECT user_id FROM oauth_codes WHERE code_hash = %s", (digest(code),))
        probe = cur.fetchone()
        if not probe:
            raise OauthError("invalid_grant", "授權碼無效", 400)
        _active_user_cur(cur, probe["user_id"])  # ① user 鎖（序列化點）
        cur.execute("SELECT * FROM oauth_codes WHERE code_hash = %s FOR UPDATE", (digest(code),))
        row = cur.fetchone()  # ② code 鎖：等鎖期間可能被使用／作廢 → 重新驗證
        if not row:
            raise OauthError("invalid_grant", "授權碼無效", 400)
        if row["used_at"] is not None or row["expires_at"] <= _now():
            raise OauthError("invalid_grant", "授權碼已使用或過期", 400)
        if row["client_id"] != client_id or row["redirect_uri"] != redirect_uri:
            raise OauthError("invalid_grant", "client 或 redirect_uri 不符", 400)
        audience = audience_for_resource(resource)
        if row["resource"] != audience:
            raise OauthError("invalid_target", "resource 不符", 400)
        calc = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        if not secrets.compare_digest(calc, row["code_challenge"]):
            raise OauthError("invalid_grant", "PKCE 驗證失敗", 400)
        # M2C-01：兌換前確認 grant 仍有效（revoke_grant 已刪未兌換 code，此處防呆）
        cur.execute(
            "SELECT 1 FROM oauth_grants WHERE user_id = %s AND client_id = %s "
            "AND revoked_at IS NULL LIMIT 1", (row["user_id"], row["client_id"]))
        if not cur.fetchone():
            raise OauthError("invalid_grant", "授權已撤銷", 400)
        cur.execute("UPDATE oauth_codes SET used_at = now() WHERE code_hash = %s", (row["code_hash"],))
        access, refresh, _family = issue_token_pair(
            row["user_id"], row["client_id"], row["scopes"] or [], audience, cur=cur)
    return access, refresh, row["scopes"] or []


# ------------------------------------------------------------------ Google OIDC 身份綁定（M2C-04）
def identity_user(iss: str, sub: str) -> dict | None:
    """以 (iss, sub) 取得已綁定且 active 的 REACH 使用者；未綁定／停用回 None。"""
    if not iss or not sub:
        return None
    with db.tx() as cur:
        cur.execute(
            "SELECT u.* FROM user_identities i JOIN users u ON u.id = i.user_id "
            "WHERE i.iss = %s AND i.sub = %s", (iss, sub))
        row = cur.fetchone()
    if not row or row["status"] != "active":
        return None
    return row


@retriable_tx
def link_identity(email: str, iss: str, sub: str, ip: str = "") -> dict | None:
    """首次以 email 對映既有 active 帳號並綁定 (iss, sub)（M2C-04：同交易鎖 user 重讀身份）。

    回對映到的 user；帳號不存在／停用／email 不符／已有綁定 → None（呼叫端回 403）。
    併發下兩個不同 sub 綁同一 user：FOR UPDATE 鎖 user 串列化，第二個重讀身份後回 None。
    """
    if not email or not iss or not sub:
        return None
    with db.tx() as cur:
        cur.execute("SELECT * FROM users WHERE lower(email) = %s FOR UPDATE", (email,))
        cand = cur.fetchone()
        if not cand or cand["status"] != "active" or str(cand["email"] or "").lower() != email:
            return None
        cur.execute("SELECT 1 FROM user_identities WHERE user_id = %s LIMIT 1", (cand["id"],))
        if cur.fetchone():
            return None  # 單一綁定政策：此帳號已綁定其他 (iss, sub)
        cur.execute(
            "INSERT INTO user_identities (user_id, iss, sub) VALUES (%s, %s, %s) "
            "ON CONFLICT DO NOTHING", (cand["id"], iss, sub))
        if cur.rowcount == 0:
            return None  # (iss, sub) 或 user_id 唯一衝突（防呆）
        audit(cur, "oauth.identity_bind", cand["id"], f"{iss}|{sub}", ip, {"email": email})
        return cand


def bind_identity(user_id: int, iss: str, sub: str, email: str, ip: str = "") -> None:
    """綁定 (iss, sub) → user（首次以 email 對映既有帳號時呼叫；寫稽核）。"""
    with db.tx() as cur:
        lock_user(cur, user_id)  # r5（M2C-05）：users → user_identities（user_id FK）
        cur.execute(
            "INSERT INTO user_identities (user_id, iss, sub) VALUES (%s, %s, %s) "
            "ON CONFLICT (iss, sub) DO NOTHING", (user_id, iss, sub))
        audit(cur, "oauth.identity_bind", user_id, f"{iss}|{sub}", ip, {"email": email})


@db.holds_user_lock("呼叫端（service 掛鉤）已持該使用者的 users 鎖")
def revoke_codes_for_user(user_id: int, cur=None) -> int:
    """作廢該使用者未兌換的 authorization code（M2C-05：改密碼／停用／改權限同步掛鉤）。

    cur 傳入時沿用呼叫者的交易（呼叫者已持 users 鎖）；未傳入自開交易時先鎖 users。
    """
    if cur is not None:
        cur.execute("DELETE FROM oauth_codes WHERE user_id = %s AND used_at IS NULL", (user_id,))
        return cur.rowcount
    with db.tx() as c:
        lock_user(c, user_id)  # r4：自開交易時也要先鎖 users（鎖順序）
        c.execute("DELETE FROM oauth_codes WHERE user_id = %s AND used_at IS NULL", (user_id,))
        return c.rowcount


# ------------------------------------------------------------------ token 發放
@db.holds_user_lock("呼叫端（exchange_code／rotate_refresh）已持該使用者的 users 鎖")
def issue_token_pair(user_id: int, client_id: str, scopes: list[str], audience: str,
                     family_id: int | None = None, cur=None) -> tuple[str, str, int]:
    """發放 access（kind='oauth'、1h）＋ refresh（30 天）。

    family_id 未給 → 新串（以 refresh id sequence 取唯一值）；輪替時必須傳入同一 family。
    cur 傳入時沿用呼叫者的交易（refresh 輪替需與舊 token 撤銷同一交易，M2C-03）。
    回 (access, refresh, family_id) 明文與串號。
    """
    access = secrets.token_urlsafe(32)
    refresh = secrets.token_urlsafe(32)

    def _do(c) -> int:
        c.execute(
            "INSERT INTO access_tokens (token_hash, kind, user_id, client_id, audience, scopes, expires_at) "
            "VALUES (%s, 'oauth', %s, %s, %s, %s, %s) RETURNING id",
            (digest(access), user_id, client_id, audience, scopes,
             _now() + timedelta(seconds=ACCESS_TTL_SECONDS)))
        access_id = c.fetchone()["id"]
        c.execute(
            "INSERT INTO refresh_tokens (token_hash, family_id, user_id, client_id, audience, "
            "scopes, expires_at) VALUES (%s, COALESCE(%s, nextval('refresh_tokens_id_seq')), "
            "%s, %s, %s, %s, %s) RETURNING id, family_id",
            (digest(refresh), family_id, user_id, client_id, audience, scopes,
             _now() + timedelta(days=REFRESH_TTL_DAYS)))
        row = c.fetchone()
        audit(c, "token.issue", user_id, str(access_id), "",
              {"kind": "oauth", "client_id": client_id, "scopes": scopes, "audience": audience})
        return row["family_id"]

    if cur is not None:
        family = _do(cur)
    else:
        with db.tx() as c:
            lock_user(c, user_id)  # r5（M2C-05）：自開交易時也要先鎖 users（鎖順序）
            family = _do(c)
    return access, refresh, family


@retriable_tx
def rotate_refresh(refresh_plaintext: str, client_id: str = "") -> tuple[str, str, dict]:
    """refresh 輪替：舊 token 撤銷並換新 pair（同一 family，重用偵測以 family 為單位）。

    client_id 必填且須與 refresh 原 client 一致（M2C-07，省略或不符 → invalid_grant）。
    檢查舊 token → 發新 pair → 撤銷舊 token **同一交易**並以 `SELECT … FOR UPDATE`
    鎖舊 refresh（M2C-03）；併發下兩執行緒用同一 refresh 恰一個成功。
    偵測「已撤銷 token 被重用」→ 整串（family）撤銷（RFC 9700 §4.14），提交後再回 400。
    """
    if not refresh_plaintext:
        raise OauthError("invalid_grant", "refresh_token 必填", 400)
    reused = False
    with db.tx() as cur:
        cur.execute("SELECT family_id, user_id FROM refresh_tokens WHERE token_hash = %s",
                    (digest(refresh_plaintext),))
        fam = cur.fetchone()
        if not fam:
            raise OauthError("invalid_grant", "refresh_token 無效", 400)
        # r3（M2C-01/05）：先鎖 user（與撤銷／停權同一序列化點），再取 family advisory lock。
        lock_user(cur, fam["user_id"])
        # M2C-03：以 family_id 取 advisory lock，串列化同 family 的輪替與重用撤銷。
        # 跨代競態：ancestor replay 的 family UPDATE 需在 descendant rotation commit 後
        # 才取 snapshot，否則看不到新插入的 descendant 而留下活 token。
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (fam["family_id"],))
        cur.execute("SELECT * FROM refresh_tokens WHERE token_hash = %s FOR UPDATE",
                    (digest(refresh_plaintext),))
        row = cur.fetchone()
        if not row:
            raise OauthError("invalid_grant", "refresh_token 無效", 400)
        if str(client_id or "") != str(row["client_id"] or ""):  # M2C-07：省略或不符一律 invalid_grant
            raise OauthError("invalid_grant", "client_id 不符", 400)
        reused = row["revoked_at"] is not None
        if not reused and row["expires_at"] <= _now():
            raise OauthError("invalid_grant", "refresh_token 已過期", 400)
        if reused:
            cur.execute("UPDATE refresh_tokens SET revoked_at = now() "
                        "WHERE family_id = %s AND revoked_at IS NULL", (row["family_id"],))
            audit(cur, "oauth.refresh_reuse", row["user_id"], str(row["id"]), "",
                  {"family_id": row["family_id"]})
        else:
            urow = lock_user(cur, row["user_id"])  # 已持鎖：重取並確認狀態
            if not urow or urow["status"] != "active":
                raise OauthError("invalid_grant", "使用者不可用", 400)
            access, refresh, family = issue_token_pair(
                row["user_id"], row["client_id"], row["scopes"] or [],
                row["audience"] or MCP_AUDIENCE, family_id=row["family_id"], cur=cur)
            cur.execute("SELECT id FROM refresh_tokens WHERE token_hash = %s", (digest(refresh),))
            new_id = cur.fetchone()["id"]
            cur.execute("UPDATE refresh_tokens SET revoked_at = now(), replaced_by = %s WHERE id = %s",
                        (new_id, row["id"]))
            audit(cur, "oauth.refresh_rotate", row["user_id"], str(row["id"]), "",
                  {"family_id": family})
            claims = {"user": urow, "scopes": row["scopes"] or [],
                      "audience": row["audience"] or MCP_AUDIENCE}
    if reused:  # 先提交 family 撤銷，再回 400（同交易 raise 會被 rollback）
        raise OauthError("invalid_grant", "refresh_token 已輪替或撤銷", 400)
    return access, refresh, claims


@retriable_tx
def revoke_any(plaintext: str, client_id: str = "") -> bool:
    """RFC 7009：撤銷 access 或 refresh token（client_id 有值時須相符）。

    r3：先鎖 user 再改 token 列（與發放／其他撤銷同一順序 user → token）。
    """
    if not plaintext:
        return False
    with db.tx() as cur:
        cur.execute("SELECT * FROM refresh_tokens WHERE token_hash = %s", (digest(plaintext),))
        row = cur.fetchone()
        if row:
            if client_id and row["client_id"] != client_id:
                return False
            lock_user(cur, row["user_id"])
            cur.execute("UPDATE refresh_tokens SET revoked_at = now() WHERE id = %s AND revoked_at IS NULL",
                        (row["id"],))
            audit(cur, "oauth.revoke", row["user_id"], str(row["id"]), "", {"kind": "refresh"})
            return cur.rowcount > 0
        cur.execute("SELECT * FROM access_tokens WHERE token_hash = %s", (digest(plaintext),))
        row = cur.fetchone()
        if row:
            if client_id and (row["client_id"] or "") != client_id:
                return False
            lock_user(cur, row["user_id"])
            cur.execute("UPDATE access_tokens SET revoked_at = now() WHERE id = %s AND revoked_at IS NULL",
                        (row["id"],))
            audit(cur, "token.revoke", row["user_id"], str(row["id"]), "", {"kind": "oauth"})
            return cur.rowcount > 0
    return False


# ------------------------------------------------------------------ pending（登入銜接）
def _valid_pr(pr_id: str) -> bool:
    """pending id 須為合法 UUID（防 DB InvalidTextRepresentation：被竄改的 pr）。"""
    import uuid

    try:
        uuid.UUID(str(pr_id))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def stash_pending(payload: dict, google_nonce: str = "", user_id: int | None = None) -> str:
    with db.tx() as cur:
        if user_id is not None:
            lock_user(cur, user_id)  # r5（M2C-05）：users → oauth_pending（user_id FK）
        cur.execute(
            "INSERT INTO oauth_pending (payload, google_nonce, user_id, expires_at) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (Jsonb(payload), google_nonce, user_id,
             _now() + timedelta(seconds=PENDING_TTL_SECONDS)))
        return str(cur.fetchone()["id"])


@db.holds_user_lock("呼叫端（service 掛鉤）已持該使用者的 users 鎖")
def revoke_pending_for_user(user_id: int, cur=None) -> int:
    """作廢該使用者的進行中 consent pending（M2C-05：改密碼／reset 後 pending 失效）。

    cur 傳入時沿用呼叫者的交易；未傳入自開交易。
    """
    def _do(c) -> int:
        c.execute("DELETE FROM oauth_pending WHERE user_id = %s", (user_id,))
        return c.rowcount

    if cur is not None:
        return _do(cur)
    with db.tx() as c:
        return _do(c)


@db.holds_user_lock("Google pending 為匿名（user_id IS NULL），不涉及既有 users 列")
def record_google_state(pr_id: str, state: str, nonce: str) -> None:
    """google_login 時存 state hash（M2C-06）：callback 驗證後據此原子消耗。"""
    if not _valid_pr(pr_id):
        raise OauthError("invalid_request", "授權請求已過期", 400)
    h = hashlib.sha256(f"{state}|{nonce}".encode()).hexdigest()
    with db.tx() as cur:
        cur.execute("UPDATE oauth_pending SET google_state_hash = %s WHERE id = %s", (h, pr_id))


@db.holds_user_lock("Google pending 為匿名（user_id IS NULL），不涉及既有 users 列")
def consume_google_state(pr_id: str, state: str, nonce: str) -> bool:
    """callback 驗證後原子消耗 Google state（M2C-06）：重放 → False。"""
    if not _valid_pr(pr_id):
        return False
    h = hashlib.sha256(f"{state}|{nonce}".encode()).hexdigest()
    with db.tx() as cur:
        cur.execute(
            "UPDATE oauth_pending SET google_state_consumed_at = now() "
            "WHERE id = %s AND google_state_consumed_at IS NULL AND google_state_hash = %s",
            (pr_id, h))
        return cur.rowcount > 0


def load_pending(pr_id: str) -> dict | None:
    if not _valid_pr(pr_id):
        return None
    with db.tx() as cur:
        cur.execute("SELECT * FROM oauth_pending WHERE id = %s", (pr_id,))
        row = cur.fetchone()
    if not row or row["expires_at"] <= _now():
        return None
    return dict(row["payload"] or {})


@db.holds_user_lock("pending 可能為匿名（user_id IS NULL）或屬呼叫端已持鎖的使用者")
def pop_pending(pr_id: str, user_id: int | None = None) -> dict | None:
    """消耗 pending。擁有者條件寫在 DELETE 裡（r4 M2C-01 P3）。

    - `user_id` 有值 → 只有**擁有者本人**的 pending 可被消耗（consent flow）。
    - `user_id` 為 None → 只消耗**匿名** pending（`user_id IS NULL`，Google 登入銜接）。

    兩者都不允許「不指定條件」的跨使用者消耗。
    """
    if not _valid_pr(pr_id):
        return None
    with db.tx() as cur:
        if user_id is None:
            cur.execute("DELETE FROM oauth_pending WHERE id = %s AND user_id IS NULL "
                        "RETURNING payload, google_nonce", (pr_id,))
        else:
            cur.execute(
                "DELETE FROM oauth_pending "
                "WHERE id = %s AND user_id = %s RETURNING payload, google_nonce", (pr_id, user_id))
        row = cur.fetchone()
    return dict(row["payload"] or {}) if row else None


def pending_owner(pr_id: str) -> int | None:
    """pending 的擁有者 user_id；pending 不存在或為匿名 pending → None。"""
    if not _valid_pr(pr_id):
        return None
    with db.tx() as cur:
        cur.execute("SELECT user_id FROM oauth_pending WHERE id = %s", (pr_id,))
        row = cur.fetchone()
    return row["user_id"] if row else None


def google_nonce_of(pr_id: str) -> str:
    if not _valid_pr(pr_id):
        return ""
    with db.tx() as cur:
        cur.execute("SELECT google_nonce FROM oauth_pending WHERE id = %s", (pr_id,))
        row = cur.fetchone()
    return (row["google_nonce"] if row else "") or ""


# ------------------------------------------------------------------ 網頁 Google 登入／申請
@retriable_tx
def google_web_account(email: str, display_name: str, iss: str, sub: str, ip: str = "") -> tuple[str, dict | None]:
    """網頁 Google 登入（非 MCP 授權流程）：回 (結果, user)。

    - ``ok``：已綁定或以 email 對映到 active 帳號（同 link_identity 規則）→ 可建 session
    - ``pending``：帳號（含本次新建）待管理員核准
    - ``disabled``：帳號已停用
    - ``closed``：查無帳號且未開放註冊（REGISTRATION_ENABLED != true）
    - ``bound_other``：此 email 的帳號已綁定別的 Google 帳號
    - ``full``：待核准名單已滿
    新申請一律建立 pending member 並綁 (iss, sub)，須經 Owner/Admin 核准（與 Email 申請一致）。
    """
    from reach_video.iam import service as _svc

    user = identity_user(iss, sub)
    if user:
        return "ok", user
    with db.tx() as cur:
        cur.execute("SELECT u.status FROM user_identities i JOIN users u ON u.id = i.user_id "
                    "WHERE i.iss = %s AND i.sub = %s", (iss, sub))
        bound = cur.fetchone()
    if bound:
        return ("pending" if bound["status"] == "pending" else "disabled"), None
    if not email:
        return "closed", None
    with db.tx() as cur:
        cur.execute("SELECT * FROM users WHERE lower(email) = %s", (email,))
        cand = cur.fetchone()
    if cand:
        if cand["status"] == "pending":
            return "pending", None
        if cand["status"] != "active":
            return "disabled", None
        linked = link_identity(email, iss, sub, ip=ip)
        return ("ok", linked) if linked else ("bound_other", None)
    if not _svc.registration_enabled():
        return "closed", None
    with db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM users WHERE status = 'pending'")
        if cur.fetchone()["n"] >= _svc.MAX_PENDING:
            return "full", None
        cur.execute(
            "INSERT INTO users (email, display_name, system_role, status) VALUES (%s, %s, 'member', 'pending') "
            "ON CONFLICT (email) DO NOTHING RETURNING id",
            (email, (display_name or "").strip()[:60]),
        )
        row = cur.fetchone()
        if not row:
            return "pending", None  # 併發下同 email 剛建立
        cur.execute("INSERT INTO user_identities (user_id, iss, sub) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                    (row["id"], iss, sub))
        audit(cur, "register_google", row["id"], email, ip)
    return "pending", None
