"""M2c 驗收測試（MCP_SERVER.md §4：OAuth 2.1 AS＋Google OIDC）。

涵蓋：migration 006（kind=oauth＋client_id、refresh_tokens、oauth_clients、oauth_codes、
oauth_pending）、AS metadata、/oauth/authorize（PKCE S256、登入導向、參數驗證）、
/oauth/token（authorization_code／refresh_token 輪替＋重用偵測整串撤銷、resource 綁定）、
/oauth/revoke、Client ID Metadata Document（mock httpx）、Google OIDC 全流程（stub IdP）、
OAuth access token 打 /mcp（ASGI root 整合）。
環境：隔離 PG（TEST_DATABASE_URL）＋隔離 REACH_DATA_DIR；不碰 35350。
"""
import base64
import contextlib
import hashlib
import json
import os
import secrets
import socket
import ssl
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import httpx

TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
H = {"X-Requested-With": "fetch"}
PW = "correct-horse-battery"
PW2 = "new-correct-horse-battery"
ISSUER = "https://reach.test"
_TL = threading.local()  # 執行緒內暫停點（r3：在指定步驟交錯，非開頭 Barrier）


def _tmp_data():
    import tempfile

    d = Path(tempfile.mkdtemp(prefix="reach-oauth-"))
    for sub in ("projects", "jobs", "media", "director", "idempotency"):
        (d / sub).mkdir()
    return d


def _pkce():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def _qs(url: str) -> dict:
    return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}


class _FakeTLSSock:
    """假 TLS 層（ssl.MemoryBIO 介面）：明文直通，不做加密。

    產品碼用 `ctx.wrap_bio()` 自行驅動 handshake／讀寫（wrap_socket 會 detach fd，
    無法套用總期限），故測試假 TLS 只需實作 do_handshake／write／read。
    """

    def __init__(self, incoming, outgoing, server_hostname=None, handshake_delay=0.0):
        self._incoming = incoming
        self._outgoing = outgoing
        self.server_hostname = server_hostname
        self.handshake_delay = handshake_delay
        self.request = b""

    def do_handshake(self):
        if self.handshake_delay:
            time.sleep(self.handshake_delay)

    def write(self, data):
        self.request += bytes(data)
        return len(data)

    def read(self, size):
        data = self._incoming.read(size)
        if not data:
            raise ssl.SSLWantReadError()
        return data


class _FakeScriptedSock:
    """假 socket：依腳本供給伺服器位元組（每次 recv 只吐 1 byte＝slow-drip），
    並尊重 settimeout（等待超過 timeout 就 raise socket.timeout）。"""

    def __init__(self, script, connect_delay=0.0):
        self.script = list(script)  # [(每次位元組間隔秒數, bytes), ...]
        self.timeout = None
        self.sent = b""
        self.connect_delay = connect_delay
        self.recv_calls = 0

    def settimeout(self, t):
        self.timeout = t

    def gettimeout(self):
        return self.timeout

    def recv(self, n, *args):
        self.recv_calls += 1
        if not self.script:
            return b""
        delay, data = self.script[0]
        if delay:
            if self.timeout is not None and delay > self.timeout:
                time.sleep(max(self.timeout, 0.0))
                raise socket.timeout("timed out")
            time.sleep(delay)
        out, rest = data[:1], data[1:]
        if rest:
            self.script[0] = (delay, rest)
        else:
            self.script.pop(0)
        return out

    def sendall(self, data):
        self.sent += bytes(data)

    def close(self):
        pass


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class OauthM2cTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data), "PAT_ENABLED": "true",
            "OAUTH_ENABLED": "true",  # M2C-10：OAuth 開關（預設 false，測試開啟）
            "REACH_BASE_URL": ISSUER,
        })
        cls._env.start()
        from reach_video.iam import db
        import app as appmod
        from reach_video import store
        from reach_video.services import idempotency as svc_idem

        cls.db = db
        cls.appmod = appmod
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        cls.tokens = __import__("reach_video.iam.tokens", fromlist=["x"])
        cls.oauth = __import__("reach_video.iam.oauth", fromlist=["x"])
        cls.oauth_http = __import__("reach_video.iam.oauth_http", fromlist=["x"])
        cls._paths = mock.patch.multiple(
            appmod, DATA=cls._data, PROJECTS=cls._data / "projects")
        cls._paths.start()
        cls._store_paths = mock.patch.multiple(
            store, PROJECTS=cls._data / "projects",
            JOBS=cls._data / "jobs", MEDIA=cls._data / "media",
            DIRECTOR=cls._data / "director")
        cls._store_paths.start()
        cls._idem_paths = mock.patch.object(svc_idem, "IDEM_ROOT", cls._data / "idempotency")
        cls._idem_paths.start()
        cls.migrated = db.migrate()
        appmod.ws.verify_route_declarations(appmod.app)

    @classmethod
    def tearDownClass(cls):
        cls._idem_paths.stop()
        cls._store_paths.stop()
        cls._paths.stop()
        cls._env.stop()

    def setUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens, "
                        "refresh_tokens, oauth_clients, oauth_codes, oauth_pending, oauth_grants, user_identities "
                        "RESTART IDENTITY CASCADE")
        self.c = self.appmod.app.test_client()
        self.appmod.iam_http._attempts.clear()  # 每測試重置登入限流（本檔 login 次數多）
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        r = self.c.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()
        self.db.reset_tx_attempts()  # r4：歸零交易嘗試計數（驗「不得 deadlock」）

    def _client(self, client_id="app-client", redirect="http://127.0.0.1:19999/callback"):
        self.oauth.create_client(client_id, name="M2c 測試", redirect_uris=[redirect],
                                 scopes=["director:read", "director:write"])
        return client_id, redirect

    def _grant(self, client_id, scopes, user=None):
        self.oauth.record_grant((user or self.a)["id"], client_id, scopes)

    def _authorize(self, client_id, redirect, challenge, scopes="director:read director:write",
                   resource=f"{ISSUER}/mcp", extra="", client=None):
        url = (f"/oauth/authorize?response_type=code&client_id={client_id}"
               f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
               f"&scope={urllib.parse.quote(scopes)}&state=st123"
               f"&code_challenge={challenge}&code_challenge_method=S256"
               f"&resource={urllib.parse.quote(resource, safe='')}{extra}")
        return (client or self.c).get(url)

    def _authorize_code(self, client_id, redirect, challenge, scopes="director:read director:write",
                        resource=f"{ISSUER}/mcp", extra="", client=None):
        """授權並自動走同意頁（M2C-01）：回 code。"""
        cli = client or self.c
        r = self._authorize(client_id, redirect, challenge, scopes, resource, extra, client=cli)
        if r.status_code == 302 and r.headers["Location"].startswith("/oauth/consent"):
            pr = _qs(r.headers["Location"])["pr"]
            page = cli.get(r.headers["Location"])
            self.assertEqual(page.status_code, 200, page.get_data(as_text=True)[:300])
            r = cli.post("/oauth/consent", data={"pr": pr, "approve": "1"}, headers=H)
        self.assertEqual(r.status_code, 302, r.get_json())
        return _qs(r.headers["Location"])["code"]

    def _exchange(self, code, verifier, client_id, redirect, resource=f"{ISSUER}/mcp"):
        return self.c.post("/oauth/token", data={
            "grant_type": "authorization_code", "code": code, "code_verifier": verifier,
            "client_id": client_id, "redirect_uri": redirect, "resource": resource,
        })

    # ---- M2c-1 migration ----
    def test_migration_shape(self):
        with self.db.tx() as cur:
            cur.execute("INSERT INTO access_tokens (token_hash, kind, user_id, client_id, audience, scopes) "
                        "VALUES ('h1', 'oauth', %s, 'app-client', 'reach:mcp', '{director:read}')",
                        (self.a["id"],))
            cur.execute("SELECT kind, client_id FROM access_tokens WHERE token_hash='h1'")
            row = cur.fetchone()
            cur.execute("SELECT to_regclass('refresh_tokens') IS NOT NULL AS ok")
            self.assertTrue(cur.fetchone()["ok"])
            cur.execute("SELECT to_regclass('oauth_clients') IS NOT NULL AS ok")
            self.assertTrue(cur.fetchone()["ok"])
            cur.execute("SELECT to_regclass('oauth_codes') IS NOT NULL AS ok")
            self.assertTrue(cur.fetchone()["ok"])
        self.assertEqual(row["kind"], "oauth")
        self.assertEqual(row["client_id"], "app-client")

    # ---- M2c-3 AS metadata ----
    def test_as_metadata(self):
        r = self.c.get("/.well-known/oauth-authorization-server")
        self.assertEqual(r.status_code, 200, r.get_json())
        body = r.get_json()
        self.assertEqual(body["issuer"], ISSUER)
        self.assertEqual(body["authorization_endpoint"], f"{ISSUER}/oauth/authorize")
        self.assertEqual(body["token_endpoint"], f"{ISSUER}/oauth/token")
        self.assertEqual(body["revocation_endpoint"], f"{ISSUER}/oauth/revoke")
        self.assertEqual(body["code_challenge_methods_supported"], ["S256"])
        self.assertIn("authorization_code", body["grant_types_supported"])
        self.assertIn("refresh_token", body["grant_types_supported"])
        self.assertNotIn("registration_endpoint", body)  # DCR 預設關閉
        self.assertTrue(body.get("authorization_response_iss_parameter_supported"))  # M2C-11

    # ---- /oauth/authorize ----
    def test_authorize_requires_login(self):
        self._client()
        v, ch = _pkce()
        anon = self.appmod.app.test_client()
        r = anon.get("/oauth/authorize?response_type=code&client_id=app-client"
                     f"&redirect_uri=http%3A%2F%2F127.0.0.1%3A19999%2Fcallback&scope=director:read"
                     f"&state=s&code_challenge={ch}&code_challenge_method=S256")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].startswith("/login?next="))

    def test_authorize_param_validation(self):
        cid, redirect = self._client()
        v, ch = _pkce()
        base = dict(client_id=cid, redirect=redirect, challenge=ch)
        cases = [
            # (覆寫參數, 預期失敗訊息)
            (dict(scopes="director:read unknown:scope"), "未知 scope"),
            (dict(scopes="generate:video"), "未授權 scope"),  # client 未註冊此 scope
        ]
        for over, msg in cases:
            r = self._authorize(**base, **over)
            self.assertEqual(r.status_code, 400, (over, r.get_json()))
            self.assertIn(msg, r.get_json()["error_description"])
        # 未知 client
        r = self._authorize("ghost", redirect, ch)
        self.assertEqual(r.status_code, 400)
        # redirect_uri 未註冊
        r = self._authorize(cid, "https://evil.example/cb", ch)
        self.assertEqual(r.status_code, 400)
        # 缺 PKCE
        r = self.c.get(f"/oauth/authorize?response_type=code&client_id={cid}"
                       f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
                       f"&scope=director:read&state=s")
        self.assertEqual(r.status_code, 400)
        # method 非 S256
        r = self.c.get(f"/oauth/authorize?response_type=code&client_id={cid}"
                       f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
                       f"&scope=director:read&state=s&code_challenge={ch}&code_challenge_method=plain")
        self.assertEqual(r.status_code, 400)
        # response_type 非 code
        r = self.c.get(f"/oauth/authorize?response_type=token&client_id={cid}"
                       f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
                       f"&scope=director:read&state=s&code_challenge={ch}&code_challenge_method=S256")
        self.assertEqual(r.status_code, 400)

    def test_authorize_issues_code_redirect(self):
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        r = self._authorize(cid, redirect, ch)
        self.assertEqual(r.status_code, 302, r.get_json())
        loc = r.headers["Location"]
        self.assertTrue(loc.startswith(redirect), loc)
        q = _qs(loc)
        self.assertIn("code", q)
        self.assertEqual(q["state"], "st123")
        self.assertEqual(q["iss"], ISSUER)  # RFC 9207

    # ---- /oauth/token：authorization_code ----
    def test_full_flow_and_code_reuse(self):
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        r = self._authorize(cid, redirect, ch)
        code = _qs(r.headers["Location"])["code"]
        tok = self._exchange(code, v, cid, redirect)
        self.assertEqual(tok.status_code, 200, tok.get_json())
        body = tok.get_json()
        self.assertEqual(body["token_type"], "Bearer")
        self.assertEqual(body["expires_in"], 3600)
        self.assertIn("refresh_token", body)
        self.assertIn("director:read", body["scope"])
        hit = self.tokens.resolve(body["access_token"], audience="reach:mcp")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["token"]["kind"], "oauth")
        self.assertEqual(hit["token"]["client_id"], cid)
        # code 單次使用
        again = self._exchange(code, v, cid, redirect)
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.get_json()["error"], "invalid_grant")
        # 錯 verifier
        r2 = self._authorize(cid, redirect, ch)
        code2 = _qs(r2.headers["Location"])["code"]
        bad = self._exchange(code2, "wrong-verifier-wrong-verifier-wrong-verifier", cid, redirect)
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.get_json()["error"], "invalid_grant")

    def test_code_expired(self):
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        with self.db.tx() as cur:
            cur.execute("UPDATE oauth_codes SET expires_at = now() - interval '1 second'")
        tok = self._exchange(code, v, cid, redirect)
        self.assertEqual(tok.status_code, 400)
        self.assertEqual(tok.get_json()["error"], "invalid_grant")

    def test_resource_binding(self):
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        tok = self._exchange(code, v, cid, redirect, resource=f"{ISSUER}/api")
        self.assertEqual(tok.status_code, 400)
        self.assertEqual(tok.get_json()["error"], "invalid_target")

    # ---- /oauth/token：refresh 輪替與重用偵測 ----
    def test_refresh_rotation_and_reuse_revoke(self):
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        body = self._exchange(code, v, cid, redirect).get_json()
        rt1 = body["refresh_token"]
        # 輪替：舊 refresh → 新 pair
        rot = self.c.post("/oauth/token", data={
            "grant_type": "refresh_token", "refresh_token": rt1, "client_id": cid})
        self.assertEqual(rot.status_code, 200, rot.get_json())
        rt2 = rot.get_json()["refresh_token"]
        self.assertNotEqual(rt1, rt2)
        # 舊 refresh 重用 → 整串撤銷
        reuse = self.c.post("/oauth/token", data={
            "grant_type": "refresh_token", "refresh_token": rt1, "client_id": cid})
        self.assertEqual(reuse.status_code, 400)
        # rt2 也一併失效（同 family）
        dead = self.c.post("/oauth/token", data={
            "grant_type": "refresh_token", "refresh_token": rt2, "client_id": cid})
        self.assertEqual(dead.status_code, 400)
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM refresh_tokens WHERE revoked_at IS NULL")
            self.assertEqual(cur.fetchone()["n"], 0)

    def test_refresh_rotation_concurrent_single_winner(self):
        """M2C-03：兩執行緒並行用同一 refresh → 恰一個成功，另一個觸發 family 撤銷。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        body = self._exchange(code, v, cid, redirect).get_json()
        rt1 = body["refresh_token"]
        barrier = threading.Barrier(2)
        results: list[tuple[str, str]] = []

        def worker():
            barrier.wait()
            try:
                _a, _r, _c = self.oauth.rotate_refresh(rt1, client_id=cid)
                results.append(("ok", _r))
            except Exception as exc:  # noqa: BLE001 — 期望 OauthError
                results.append(("err", type(exc).__name__))

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        oks = [r for r in results if r[0] == "ok"]
        self.assertEqual(len(oks), 1, f"應恰一個成功，得 {results}")
        self.assertEqual(len(results) - len(oks), 1, f"應恰一個失敗，得 {results}")
        # 重用觸發整條 family 撤銷：新發的 refresh 也失效
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM refresh_tokens WHERE revoked_at IS NULL")
            self.assertEqual(cur.fetchone()["n"], 0, "family 應全部撤銷")

    # ---- /oauth/revoke ----
    def test_refresh_client_id_required_and_must_match(self):
        """M2C-07：refresh grant 須驗證 client_id 與原 client 一致（省略或不符 → invalid_grant）。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        rt = self._exchange(code, v, cid, redirect).get_json()["refresh_token"]
        omit = self.c.post("/oauth/token", data={"grant_type": "refresh_token", "refresh_token": rt})
        self.assertEqual(omit.status_code, 400)
        self.assertEqual(omit.get_json()["error"], "invalid_grant")
        wrong = self.c.post("/oauth/token", data={"grant_type": "refresh_token",
                                                  "refresh_token": rt, "client_id": "other-client"})
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.get_json()["error"], "invalid_grant")
        # 不符不觸發 family 撤銷：正確 client_id 仍可輪替
        ok = self.c.post("/oauth/token", data={"grant_type": "refresh_token",
                                               "refresh_token": rt, "client_id": cid})
        self.assertEqual(ok.status_code, 200, ok.get_json())

    # ---- /oauth/revoke ----
    def test_revoke_endpoint(self):
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        body = self._exchange(code, v, cid, redirect).get_json()
        rev = self.c.post("/oauth/revoke", data={"token": body["access_token"], "client_id": cid})
        self.assertEqual(rev.status_code, 200)
        self.assertIsNone(self.tokens.resolve(body["access_token"], audience="reach:mcp"))

    # ---- Client ID Metadata Document ----
    def test_cid_metadata_client(self):
        doc = {"client_id": "https://agent.example/meta.json",
               "redirect_uris": ["http://127.0.0.1:18888/callback"],
               "token_endpoint_auth_method": "none",
               "grant_types": ["authorization_code", "refresh_token"],
               "response_types": ["code"], "client_name": "測試 Agent"}
        body = json.dumps(doc).encode()
        with mock.patch.dict(os.environ, {"OAUTH_CIMD_ENABLED": "true"}), \
                mock.patch.object(self.oauth, "_resolve_public", return_value="93.184.216.34"), \
                mock.patch.object(self.oauth, "_pinned_https_get",
                                  return_value=(200, {"content-type": "application/json"}, body)):
            v, ch = _pkce()
            r = self._authorize("https://agent.example/meta.json",
                                "http://127.0.0.1:18888/callback", ch,
                                scopes="director:read")
        self.assertEqual(r.status_code, 302, r.get_json())
        with self.db.tx() as cur:
            cur.execute("SELECT kind FROM oauth_clients WHERE client_id=%s",
                        ("https://agent.example/meta.json",))
            self.assertEqual(cur.fetchone()["kind"], "cid-metadata")
        # 解析／抓取失敗 → fail-closed
        with mock.patch.dict(os.environ, {"OAUTH_CIMD_ENABLED": "true"}), \
                mock.patch.object(self.oauth, "_resolve_public",
                                  side_effect=self.oauth.OauthError("invalid_request", "down", 400)):
            r2 = self._authorize("https://agent2.example/meta.json",
                                 "http://127.0.0.1:18888/callback", ch, scopes="director:read")
        self.assertEqual(r2.status_code, 400)

    # ---- M2C-09：CIMD SSRF 防護 ----
    def test_cimd_ssrf_ip_filter(self):
        oauth = self.oauth
        for ip in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "::ffff:127.0.0.1"):
            self.assertTrue(oauth._is_blocked_ip(ip), ip)
        self.assertFalse(oauth._is_blocked_ip("93.184.216.34"))

    def test_cimd_ssrf_resolve_and_scheme_guard(self):
        oauth = self.oauth
        # 非 https、非 443 埠
        for bad in ("http://x.test/meta.json", "https://x.test:8443/meta.json"):
            with self.assertRaises(oauth.OauthError):
                oauth._fetch_cid_metadata(bad)
        # 解析到保留位址 → 拒絕（mock DNS，不連外）
        with mock.patch.object(oauth.socket, "getaddrinfo",
                               return_value=[(None, None, None, None, ("10.0.0.1", 443))]):
            with self.assertRaises(oauth.OauthError):
                oauth._fetch_cid_metadata("https://x.test/meta.json")

    def test_cimd_ssrf_response_guard(self):
        oauth = self.oauth
        patch = mock.patch.object(oauth, "_resolve_public", return_value="93.184.216.34")
        patch.start()
        self.addCleanup(patch.stop)
        # 重導（非 200）→ 拒絕
        with mock.patch.object(oauth, "_pinned_https_get",
                               return_value=(302, {"content-type": "application/json", "location": "http://evil"}, b"{}")):
            with self.assertRaises(oauth.OauthError):
                oauth._fetch_cid_metadata("https://x.test/meta.json")
        # 超大回應 → 拒絕
        with mock.patch.object(oauth, "_pinned_https_get",
                               return_value=(200, {"content-type": "application/json"}, b"x" * (oauth.MAX_CID_RESPONSE + 1))):
            with self.assertRaises(oauth.OauthError):
                oauth._fetch_cid_metadata("https://x.test/meta.json")
        # 非 JSON content-type → 拒絕
        with mock.patch.object(oauth, "_pinned_https_get",
                               return_value=(200, {"content-type": "text/html"}, b"<html>")):
            with self.assertRaises(oauth.OauthError):
                oauth._fetch_cid_metadata("https://x.test/meta.json")

    # ---- M2C-10：OAUTH_ENABLED 開關 ----
    def test_oauth_gate_disabled_by_default(self):
        """OAUTH_ENABLED=false（預設）→ OAuth 端點 404。"""
        with mock.patch.dict(os.environ, {"OAUTH_ENABLED": "false"}):
            r = self.c.get("/.well-known/oauth-authorization-server")
            self.assertEqual(r.status_code, 404, r.get_json())
            r2 = self.c.post("/oauth/token", data={"grant_type": "authorization_code"})
            self.assertEqual(r2.status_code, 404, r2.get_json())

    def test_oauth_token_works_with_pat_disabled(self):
        """PAT_ENABLED=false 但 OAUTH_ENABLED=true → OAuth token 仍可發放與 resolve。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        with mock.patch.dict(os.environ, {"PAT_ENABLED": "false", "OAUTH_ENABLED": "true"}):
            tok = self._exchange(code, v, cid, redirect)
            self.assertEqual(tok.status_code, 200, tok.get_json())
            hit = self.tokens.resolve(tok.get_json()["access_token"], audience="reach:mcp")
            self.assertIsNotNone(hit)
            self.assertEqual(hit["token"]["kind"], "oauth")

    # ---- M2C-01：同意畫面（§1-2）----
    def test_consent_required_before_code(self):
        """未同意的 client 開授權 URL → 顯示同意頁、不發 code；同意後才發。"""
        cid, redirect = self._client()
        v, ch = _pkce()
        r = self._authorize(cid, redirect, ch)
        self.assertEqual(r.status_code, 302, r.get_json())
        loc = r.headers["Location"]
        self.assertTrue(loc.startswith("/oauth/consent"), loc)
        pr = _qs(loc)["pr"]
        # 同意頁列出 client 名稱、redirect host、scope 中文說明
        page = self.c.get(loc)
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("M2c 測試", html)
        self.assertIn("127.0.0.1", html)  # redirect host
        self.assertIn("director:read", html)
        # 尚未同意：資料庫無 code、無 grant
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM oauth_codes")
            self.assertEqual(cur.fetchone()["n"], 0)
            cur.execute("SELECT count(*) AS n FROM oauth_grants")
            self.assertEqual(cur.fetchone()["n"], 0)
        # 同意 → 302 回 client redirect_uri 並帶 code
        sub = self.c.post("/oauth/consent", data={"pr": pr, "approve": "1"}, headers=H)
        self.assertEqual(sub.status_code, 302, sub.get_json())
        self.assertTrue(sub.headers["Location"].startswith(redirect))
        code = _qs(sub.headers["Location"])["code"]
        tok = self._exchange(code, v, cid, redirect)
        self.assertEqual(tok.status_code, 200, tok.get_json())

    def test_consent_scope_expansion_requires_reconsent(self):
        """scope 擴大需再次同意；子集才可靜默授權。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read"])
        v, ch = _pkce()
        # 子集（director:read）→ 靜默授權，不進同意頁
        silent = self._authorize(cid, redirect, ch, scopes="director:read")
        self.assertEqual(silent.status_code, 302)
        self.assertTrue(silent.headers["Location"].startswith(redirect))
        # 擴大（加 director:write）→ 需再次同意
        wide = self._authorize(cid, redirect, ch, scopes="director:read director:write")
        self.assertEqual(wide.status_code, 302)
        self.assertTrue(wide.headers["Location"].startswith("/oauth/consent"))

    def test_revoke_grant_revokes_refresh(self):
        """撤銷 grant 後 refresh 失效。"""
        cid, redirect = self._client()
        v, ch = _pkce()
        code = self._authorize_code(cid, redirect, ch)
        body = self._exchange(code, v, cid, redirect).get_json()
        rt = body["refresh_token"]
        rev = self.c.post("/api/auth/oauth/grants/revoke", json={"client_id": cid}, headers=H)
        self.assertEqual(rev.status_code, 200, rev.get_json())
        dead = self.c.post("/oauth/token", data={
            "grant_type": "refresh_token", "refresh_token": rt, "client_id": cid})
        self.assertEqual(dead.status_code, 400)

    # ---- M2C-01：撤銷 grant 作廢 code；同意／grant 契約 ----
    def test_revoke_grant_invalidates_unexchanged_code(self):
        """M2C-01（真 PG）：撤銷 grant 後，未兌換 code 不得再兌換（不留新 refresh）。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        self.oauth.revoke_grant(self.a["id"], cid, ip="")
        tok = self._exchange(code, v, cid, redirect)
        self.assertEqual(tok.status_code, 400, tok.get_json())
        self.assertEqual(tok.get_json()["error"], "invalid_grant")
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM refresh_tokens "
                        "WHERE user_id = %s AND revoked_at IS NULL", (self.a["id"],))
            self.assertEqual(cur.fetchone()["n"], 0)

    def test_consent_concurrent_single_winner(self):
        """M2C-01（真 PG 雙連線）：兩執行緒並行同意同一 pending → 恰 1 成功、1 code、1 grant。"""
        cid, redirect = self._client()
        v, ch = _pkce()
        r = self._authorize(cid, redirect, ch, scopes="director:read")
        pr = _qs(r.headers["Location"])["pr"]
        barrier = threading.Barrier(2)
        results: list[tuple[str, str]] = []

        def approve():
            barrier.wait()
            try:
                loc = self.oauth.approve_consent(self.a["id"], pr, ip="")
                results.append(("ok", loc))
            except Exception as exc:  # noqa: BLE001 — 期望 OauthError
                results.append(("err", type(exc).__name__))

        threads = [threading.Thread(target=approve) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len([r for r in results if r[0] == "ok"]), 1, results)
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM oauth_codes")
            self.assertEqual(cur.fetchone()["n"], 1, "應只發 1 code")
            cur.execute("SELECT count(*) AS n FROM oauth_grants")
            self.assertEqual(cur.fetchone()["n"], 1, "應只記 1 grant")

    def test_grant_covers_empty_scope_requires_consent(self):
        """M2C-01：無任何 grant 時，空 scope 也不得靜默授權（首次同意契約）。"""
        cid, _ = self._client()
        self.assertFalse(self.oauth.grant_covers(self.a["id"], cid, []))

    def test_consent_pending_owner_isolation(self):
        """M2C-01 P3：pending 屬建立者本人——其他使用者不得看到／同意／拒絕同一 pr。

        B 存取 A 的 consent：GET 與 POST（approve／decline）一律拒絕，且不產生任何
        grant／code；A（擁有者）之後仍可正常同意同一 pr。
        """
        cid, redirect = self._client()
        v, ch = _pkce()
        r = self._authorize(cid, redirect, ch, scopes="director:read")
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:300])
        loc = r.headers["Location"]
        self.assertTrue(loc.startswith("/oauth/consent"), loc)
        pr = _qs(loc)["pr"]
        self._member("b@example.com")
        c2 = self.appmod.app.test_client()
        login = c2.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        self.assertEqual(login.status_code, 200, login.get_json())
        page = c2.get(loc)
        self.assertIn(page.status_code, (403, 404), page.get_data(as_text=True)[:300])
        for data in ({"pr": pr, "approve": "1"}, {"pr": pr, "approve": "0"}):
            res = c2.post("/oauth/consent", data=data, headers=H)
            self.assertIn(res.status_code, (403, 404), res.get_json())
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM oauth_grants")
            self.assertEqual(cur.fetchone()["n"], 0, "非擁有者不得產生 grant")
            cur.execute("SELECT count(*) AS n FROM oauth_codes")
            self.assertEqual(cur.fetchone()["n"], 0, "非擁有者不得取得 code")
        # 擁有者仍可同意同一 pr（未被非擁有者消耗），且 code 歸屬擁有者
        ra = self.c.post("/oauth/consent", data={"pr": pr, "approve": "1"}, headers=H)
        self.assertEqual(ra.status_code, 302, ra.get_json())
        with self.db.tx() as cur:
            cur.execute("SELECT user_id FROM oauth_codes")
            self.assertEqual(cur.fetchone()["user_id"], self.a["id"], "code 須發給擁有者")

    def test_consent_expired_pending_not_approvable(self):
        """M2C-01：過期 pending 不得同意／消耗（以交易內 expires_at 為準，非預先讀取）。"""
        cid, redirect = self._client()
        v, ch = _pkce()
        r = self._authorize(cid, redirect, ch, scopes="director:read")
        pr = _qs(r.headers["Location"])["pr"]
        with self.db.tx() as cur:
            cur.execute("UPDATE oauth_pending SET expires_at = now() - interval '1 second' WHERE id = %s",
                        (pr,))
        res = self.c.post("/oauth/consent", data={"pr": pr, "approve": "1"}, headers=H)
        self.assertIn(res.status_code, (400, 404), res.get_json())
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM oauth_codes")
            self.assertEqual(cur.fetchone()["n"], 0)
            cur.execute("SELECT count(*) AS n FROM oauth_grants")
            self.assertEqual(cur.fetchone()["n"], 0)

    # ---- M2C-03：跨代 family 競態 ----
    def test_refresh_family_cross_generation_race(self):
        """M2C-03（真 PG 雙連線）：descendant 輪替（rotate_refresh(b)）停在 commit 前、
        ancestor 重放（rotate_refresh(a)）同時打進來 → 重放必撤銷整 family，且回
        invalid_grant。r3：兩邊都必須真跑 rotate_refresh，不得手寫 SQL 模擬、不得吞任意例外。
        """
        cid, redirect = self._client()
        self._grant(cid, ["director:read"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch, scopes="director:read").headers["Location"])["code"]
        a = self._exchange(code, v, cid, redirect).get_json()["refresh_token"]
        b = self.c.post("/oauth/token", data={
            "grant_type": "refresh_token", "refresh_token": a, "client_id": cid}).get_json()["refresh_token"]
        with self.db.tx() as cur:
            cur.execute("SELECT family_id FROM refresh_tokens WHERE token_hash = %s",
                        (self.service.digest(a),))
            fam = cur.fetchone()["family_id"]
        at_pause = threading.Event()
        go = threading.Event()
        real_audit = self.oauth.audit

        def audit_pausing(cur, action, user_id, target, ip, meta):
            real_audit(cur, action, user_id, target, ip, meta)
            if action == "oauth.refresh_rotate" and not at_pause.is_set():
                at_pause.set()  # T1 停在輪替寫完、commit 前（真交易，非模擬）
                go.wait(timeout=15)

        with mock.patch.object(self.oauth, "audit", audit_pausing), self._tx_pids() as pids:
            j1 = self._spawn(self.oauth.rotate_refresh, b, client_id=cid)  # T1：合法輪替 b
            self.assertTrue(at_pause.wait(timeout=20), "rotation 未停在 commit 前")
            try:
                j2 = self._spawn(self.oauth.rotate_refresh, a, client_id=cid)  # T2：ancestor 重放
                self.assertTrue(
                    self._await_blocked_by(self._pid_of(pids, j2[0]), self._pid_of(pids, j1[0])),
                    "重放未被 rotation 的連線阻擋")
                go.set()
                j1[0].join(30)
                j2[0].join(30)
                self.assertFalse(j1[0].is_alive() or j2[0].is_alive(), "輪替／重放未結束")
                self.assertIsNone(j1[1].get("error"), f"合法輪替不該失敗：{j1[1].get('error')!r}")
                err = j2[1].get("error")
                self.assertIsInstance(err, self.oauth.OauthError, f"重放未回 OauthError：{err!r}")
                self.assertEqual(err.error, "invalid_grant", err.error_description)
            finally:
                go.set()
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM refresh_tokens "
                        "WHERE family_id = %s AND revoked_at IS NULL", (fam,))
            self.assertEqual(cur.fetchone()["n"], 0, "跨代重放後 family 應全部撤銷")

    # ---- M2C-04：首次 linking 競態 ----
    @contextlib.contextmanager
    def _fake_google_idp(self, sub_by_code: dict[str, tuple[str, str]], iss: str = "https://idp.test"):
        """httpx.post → 依 code 回不同 sub 的 RS256 id_token（不連外；sub_by_code[code]=(sub,nonce)）。"""
        import jwt as pyjwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = int(time.time())

        def make_id_token(sub, nonce):
            claims = {"iss": iss, "aud": "google-app", "sub": sub, "email": "a@example.com",
                      "email_verified": True, "nonce": nonce, "iat": now, "exp": now + 300}
            return pyjwt.encode(
                claims, key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()),
                algorithm="RS256", headers={"kid": "stub-1"})

        jwks = mock.Mock()
        jwks.get_signing_key_from_jwt.return_value = mock.Mock(key=key.public_key())

        def fake_post(url, data=None, **kw):
            sub, nonce = sub_by_code[(data or {}).get("code", "")]
            resp = mock.Mock()
            resp.json.return_value = {"id_token": make_id_token(sub, nonce)}
            resp.raise_for_status = lambda: None
            return resp

        with mock.patch.dict(os.environ, {
                "GOOGLE_CLIENT_ID": "google-app", "GOOGLE_CLIENT_SECRET": "google-secret",
                "REACH_GOOGLE_ISSUER": iss}), \
                mock.patch.object(self.oauth, "google_discovery", return_value={
                    "token_endpoint": f"{iss}/token", "jwks_uri": f"{iss}/jwks"}), \
                mock.patch("jwt.PyJWKClient", return_value=jwks), \
                mock.patch.object(self.oauth_http.httpx, "post", side_effect=fake_post):
            yield

    def _google_state_pair(self, nonce: str, tag: str) -> tuple[str, str]:
        """Google 登入銜接用的 pending＋state（回 (pr, state) 並登記 state hash）。"""
        pr = self.oauth.stash_pending({"client_id": "app-client"}, google_nonce=nonce)
        state = f"{pr}:tok-{tag}"
        self.oauth.record_google_state(pr, state, nonce)
        return pr, state

    def _callback_get(self, state: str, nonce: str, code: str, barrier=None) -> int:
        """獨立 test_client（自帶 state cookie）打 /oauth/callback/google；回 status code。"""
        anon = self.appmod.app.test_client()
        anon.set_cookie(self.oauth_http.OAUTH_STATE_COOKIE,
                        self.oauth_http._state_hash(state, nonce), path="/oauth")
        if barrier is not None:
            barrier.wait()
        return anon.get("/oauth/callback/google",
                        query_string={"code": code, "state": state}).status_code

    def test_first_linking_concurrent_single_winner(self):
        """M2C-04（真 PG 雙連線）：兩個不同 sub 的**完整** Google callback 並行首次綁定同一
        user → 恰一個成功（302＋新 session）、另一個 4xx；identity 僅 1 筆、session 僅新增 1 個。

        r3：不得只測 link_identity——那驗證不到 end-to-end 只建立一個 session。
        """
        with self._fake_google_idp({"code-A": ("sub-A", "nonce-A"), "code-B": ("sub-B", "nonce-B")}):
            barrier = threading.Barrier(2)
            pairs = []
            for tag, (nonce, code) in (("A", ("nonce-A", "code-A")), ("B", ("nonce-B", "code-B"))):
                _pr, state = self._google_state_pair(nonce, tag)
                pairs.append((state, nonce, code))
            # r4（D）：證明交易內真的重疊——先到的 callback 鎖住 user 列後暫停，
            # 另一個必須被它的連線阻擋（pg_blocking_pids），而非只是同時進來。
            with self._pause_after_sql("FROM users WHERE lower(email) = %s FOR UPDATE") as (pids, at, go):
                jobs = [self._spawn(self._callback_get, state, nonce, code, barrier)
                        for state, nonce, code in pairs]
                self.assertTrue(at.wait(timeout=20), "link_identity 未停在 user 鎖")
                blocked, holder = self._assert_one_blocked_by_other(pids, jobs)
                self.assertIsNotNone(blocked, "另一個 callback 未被 user 鎖阻擋（交易未重疊）")
                go.set()
                for j, _ in jobs:
                    j.join(30)
            self.assertFalse(any(j.is_alive() for j, _ in jobs), "callback 未結束")
            for _, box in jobs:
                self.assertIsNone(box.get("error"), f"callback 例外外洩：{box.get('error')!r}")
            statuses = sorted(box["result"] for _, box in jobs)
        self.assertEqual(statuses, [302, 403], "恰一個 callback 成功，另一個必須被拒")
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM user_identities")
            self.assertEqual(cur.fetchone()["n"], 1, "並行首次綁定只能成 1 筆 identity")
            cur.execute("SELECT count(*) AS n FROM sessions")
            self.assertEqual(cur.fetchone()["n"], 2, "setUp login 1 ＋ 贏家 1，不得多建 session")

    # ---- M2C-05：create_reset 掛鉤；consume 與改密碼交錯 ----
    def test_create_reset_invalidates_unexchanged_code(self):
        """M2C-05（真 PG）：create_reset 後舊 code 不得兌換。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        self.service.create_reset(self.a, self.a["id"], ip="")
        tok = self._exchange(code, v, cid, redirect)
        self.assertEqual(tok.status_code, 400, tok.get_json())
        self.assertEqual(tok.get_json()["error"], "invalid_grant")

    def test_consume_reset_interleaving_no_live_refresh(self):
        """M2C-05（真 PG 雙連線）：code 兌換與改密碼交錯 → 不得留下新 refresh。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch, scopes="director:read").headers["Location"])["code"]
        barrier = threading.Barrier(2)

        def exchange():
            barrier.wait()
            try:
                self.oauth.exchange_code(code, v, cid, redirect, f"{ISSUER}/mcp")
            except Exception:  # noqa: BLE001 — code 可能已被改密碼刪除
                pass

        def reset():
            barrier.wait()
            self.service.change_password(self.a, PW, "new-correct-horse-battery", None, ip="")

        t1 = threading.Thread(target=exchange)
        t2 = threading.Thread(target=reset)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM refresh_tokens "
                        "WHERE user_id = %s AND revoked_at IS NULL", (self.a["id"],))
            self.assertEqual(cur.fetchone()["n"], 0, "交錯後不得留活 refresh")

    # ---- r3 A：統一序列化（user → code → grant → token）----
    def _live_tokens(self, user_id, client_id=None):
        """該使用者（可限 client）未撤銷的 access＋refresh 筆數。"""
        cond, args = "user_id = %s AND revoked_at IS NULL", [user_id]
        if client_id:
            cond += " AND client_id = %s"
            args.append(client_id)
        with self.db.tx() as cur:
            cur.execute(f"SELECT count(*) AS n FROM refresh_tokens WHERE {cond}", args)
            n = cur.fetchone()["n"]
            cur.execute(f"SELECT count(*) AS n FROM access_tokens WHERE {cond}", args)
            return n + cur.fetchone()["n"]

    def _member(self, email):
        """邀請＋兌換：建立可被 admin 管理的 member（owner 不可被降級／停用）。"""
        inv = self.service.create_invitation(self.a, email, "member", ip="")
        return self.service.redeem(inv["token"], PW, "Member", ip="")

    def _spawn(self, fn, *args, **kwargs):
        """獨立執行緒跑 fn（tx() 各自新連線）；例外存 box 交回主測試，不吞。"""
        box: dict = {}

        def run():
            try:
                box["result"] = fn(*args, **kwargs)
            except BaseException as exc:  # noqa: BLE001 — 一律交回主測試判定
                box["error"] = exc

        t = threading.Thread(target=run, daemon=True)
        t.start()
        return t, box

    @contextlib.contextmanager
    def _patch_tx(self, traced):
        """把各 iam 模組的交易入口換成代理（db.tx ＋ 仍直接 import tx 的模組）。"""
        from reach_video.iam import db as dbmod
        from reach_video.iam import oauth as oauthmod
        from reach_video.iam import service as servicemod
        from reach_video.iam import tokens as tokensmod

        patches = [mock.patch.object(mod, "tx", traced)
                   for mod in (dbmod, oauthmod, servicemod, tokensmod) if hasattr(mod, "tx")]
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            yield

    @contextlib.contextmanager
    def _tx_pids(self):
        """記錄各執行緒的交易連線 backend pid（供 pg_blocking_pids 驗證鎖關係）。

        回 pids：{thread ident: backend pid}。
        """
        real_tx = self.db.tx
        pids: dict[int, int] = {}

        @contextlib.contextmanager
        def traced():
            with real_tx() as cur:
                cur.execute("SELECT pg_backend_pid() AS pid")
                pids[threading.get_ident()] = cur.fetchone()["pid"]
                yield cur

        with self._patch_tx(traced):
            yield pids

    def _pid_of(self, pids, thread, timeout=10.0):
        """等某執行緒的 backend pid 出現（交易剛開、pid 才被記錄）。"""
        limit = time.monotonic() + timeout
        while time.monotonic() < limit:
            pid = pids.get(thread.ident)
            if pid:
                return pid
            time.sleep(0.02)
        return None

    def _await_blocked_by(self, blocked_pid, blocker_pid, timeout=8.0):
        """斷言 blocked_pid 那條連線**確實被** blocker_pid 阻擋。

        r4（M2C-05 D）：舊的 `_await_lock_wait` 只看「cluster 內有人等鎖」，
        無關連線即可滿足 → 可能退化成順序執行。改用 pg_blocking_pids 指定 blocker。
        """
        self.assertIsNotNone(blocked_pid, "拿不到被阻擋連線的 backend pid")
        self.assertIsNotNone(blocker_pid, "拿不到阻擋者的 backend pid")
        limit = time.monotonic() + timeout
        while time.monotonic() < limit:
            with self.db.tx() as cur:
                cur.execute("SELECT pg_blocking_pids(%s) AS blockers", (blocked_pid,))
                blockers = list(cur.fetchone()["blockers"] or [])
                if blocker_pid in blockers:
                    return True
            time.sleep(0.05)
        return False

    def _join(self, jobs, allow_codes=(), allow_errors=(), timeout=30):
        """等待各執行緒並回傳結果；只接受明確列出的錯誤。

        r4（M2C-05 D）：舊版允許「任意 OauthError」→ 錯拒也可能通過。改為：
        - `allow_codes`：OauthError 的 error 碼白名單（如 invalid_grant）；
        - `allow_errors`：(例外型別, status) 白名單（如業務錯誤 IamError 403）。
        其餘例外（含 deadlock／serialization failure）一律使測試失敗。
        """
        import psycopg

        fatal = (psycopg.errors.DeadlockDetected, psycopg.errors.SerializationFailure)
        out = []
        for t, box in jobs:
            t.join(timeout)
            self.assertFalse(t.is_alive(), f"執行緒未在 {timeout}s 內結束（死鎖或未放行）")
            err = box.get("error")
            if err is not None:
                self.assertNotIsInstance(err, fatal, f"交易不得以 {type(err).__name__} 收場")
                code = getattr(err, "error", None)
                if code is not None:
                    self.assertIn(code, allow_codes, f"非預期錯誤碼：{code}（{err}）")
                else:
                    self.assertIn((type(err), getattr(err, "status", None)), allow_errors,
                                  f"非預期例外：{type(err).__name__}({err})")
                out.append(None)
                continue
            out.append(box.get("result"))
        return out

    @contextlib.contextmanager
    def _paused_exchange(self):
        """讓 exchange 執行緒在「已持 code 鎖、尚未發 token」的點暫停（命中交錯）。"""
        at, go = threading.Event(), threading.Event()
        real_now = self.oauth._now

        def hook():
            if getattr(_TL, "pause", False):
                _TL.pause = False
                at.set()
                if not go.wait(timeout=20):
                    raise AssertionError("exchange 未於期限內放行")
            return real_now()

        def worker(code, verifier, cid, redirect, resource=f"{ISSUER}/mcp"):
            _TL.pause = True
            return self.oauth.exchange_code(code, verifier, cid, redirect, resource)

        with mock.patch.object(self.oauth, "_now", hook):
            yield (at, go, worker)

    @contextlib.contextmanager
    def _paused_before_issue(self):
        """讓 exchange 停在「已通過 grant／user 檢查、尚未發 token」的點。"""
        at, go = threading.Event(), threading.Event()
        real_issue = self.oauth.issue_token_pair

        def slow_issue(*args, **kwargs):
            at.set()
            if not go.wait(timeout=20):
                raise AssertionError("exchange 未於期限內放行")
            return real_issue(*args, **kwargs)

        with mock.patch.object(self.oauth, "issue_token_pair", side_effect=slow_issue):
            yield (at, go)

    def test_exchange_x_revoke_grant_leaves_no_live_token(self):
        """M2C-01（真 PG 雙連線）：exchange 停在發 token 前、revoke_grant 同時進行
        → 撤銷完成後不得留下該 grant 的 active access／refresh。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read"])
        v, ch = _pkce()
        code = self._authorize_code(cid, redirect, ch, scopes="director:read")
        with self._tx_pids() as pids, self._paused_before_issue() as (at_issue, release):
            j1 = self._spawn(self.oauth.exchange_code, code, v, cid, redirect, f"{ISSUER}/mcp")
            self.assertTrue(at_issue.wait(timeout=20), "exchange 未停在發 token 前")
            j2 = self._spawn(self.oauth.revoke_grant, self.a["id"], cid)
            self.assertTrue(
                self._await_blocked_by(self._pid_of(pids, j2[0]), self._pid_of(pids, j1[0])),
                "revoke_grant 未被 exchange 的連線阻擋")
            release.set()
            results = self._join([j1, j2])
        self.assertIsNotNone(results[0], "exchange 必須成功回傳 token")
        self.assertEqual(self.db.tx_attempts("exchange_code"), 1, "exchange 發生過 deadlock")
        self.assertEqual(self.db.tx_attempts("revoke_grant"), 1, "revoke_grant 發生過 deadlock")
        self.assertEqual(self._live_tokens(self.a["id"], cid), 0, "撤銷後不得留下 active token")

    def test_exchange_x_change_password_leaves_no_live_token(self):
        """M2C-05（真 PG 雙連線）：exchange 停在發 token 前、一般 change_password 同時進行
        → 改密碼後不得留下 active access／refresh。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read"])
        v, ch = _pkce()
        code = self._authorize_code(cid, redirect, ch, scopes="director:read")
        with self._tx_pids() as pids, self._paused_before_issue() as (at_issue, release):
            j1 = self._spawn(self.oauth.exchange_code, code, v, cid, redirect, f"{ISSUER}/mcp")
            self.assertTrue(at_issue.wait(timeout=20), "exchange 未停在發 token 前")
            j2 = self._spawn(self.service.change_password, self.a, PW, PW2, None, "")
            self.assertTrue(
                self._await_blocked_by(self._pid_of(pids, j2[0]), self._pid_of(pids, j1[0])),
                "change_password 未被 exchange 的連線阻擋")
            release.set()
            results = self._join([j1, j2])
        self.assertIsNotNone(results[0], "exchange 必須成功回傳 token")
        self.assertEqual(self.db.tx_attempts("exchange_code"), 1, "exchange 發生過 deadlock")
        self.assertEqual(self.db.tx_attempts("change_password"), 1, "change_password 發生過 deadlock")
        self.assertEqual(self._live_tokens(self.a["id"]), 0, "改密碼後不得留下 active token")

    def test_exchange_x_update_user_no_deadlock(self):
        """M2C-05（真 PG）：exchange 持 code、update_user（改權限）同時進行
        → 不得 deadlock／serialization abort，結果一致（無活 token）。"""
        b = self._member("b@example.com")
        cid, redirect = self._client()
        self._grant(cid, ["director:read"], user=b)
        v, ch = _pkce()
        c2 = self.appmod.app.test_client()
        login = c2.post("/api/auth/login", json={"email": "b@example.com", "password": PW}, headers=H)
        self.assertEqual(login.status_code, 200, login.get_json())
        code = self._authorize_code(cid, redirect, ch, scopes="director:read", client=c2)
        with self._tx_pids() as pids, self._paused_exchange() as (at, go, worker):
            j1 = self._spawn(worker, code, v, cid, redirect)
            self.assertTrue(at.wait(timeout=20), "exchange 未停在 code 鎖後")
            j2 = self._spawn(self.service.update_user, self.a, b["id"], None, "member", None, "")
            self.assertTrue(
                self._await_blocked_by(self._pid_of(pids, j2[0]), self._pid_of(pids, j1[0])),
                "update_user 未被 exchange 的連線阻擋")
            go.set()
            results = self._join([j1, j2])
        self.assertIsNotNone(results[0], "exchange 必須成功回傳 token")
        self.assertEqual(self.db.tx_attempts("exchange_code"), 1, "exchange 發生過 deadlock")
        self.assertEqual(self.db.tx_attempts("update_user"), 1, "update_user 發生過 deadlock")
        self.assertEqual(self._live_tokens(b["id"]), 0, "改權限後不得留下 active token")

    def test_exchange_x_create_reset_no_deadlock(self):
        """M2C-05（真 PG）：exchange 持 code、create_reset 同時進行 → 不得 deadlock。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read"])
        v, ch = _pkce()
        code = self._authorize_code(cid, redirect, ch, scopes="director:read")
        with self._tx_pids() as pids, self._paused_exchange() as (at, go, worker):
            j1 = self._spawn(worker, code, v, cid, redirect)
            self.assertTrue(at.wait(timeout=20), "exchange 未停在 code 鎖後")
            j2 = self._spawn(self.service.create_reset, self.a, self.a["id"], "")
            self.assertTrue(
                self._await_blocked_by(self._pid_of(pids, j2[0]), self._pid_of(pids, j1[0])),
                "create_reset 未被 exchange 的連線阻擋")
            go.set()
            results = self._join([j1, j2])
        self.assertIsNotNone(results[0], "exchange 必須成功回傳 token")
        self.assertEqual(self.db.tx_attempts("exchange_code"), 1, "exchange 發生過 deadlock")
        self.assertEqual(self.db.tx_attempts("create_reset"), 1, "create_reset 發生過 deadlock")
        self.assertEqual(self._live_tokens(self.a["id"]), 0, "重設後不得留下 active token")

    def test_exchange_x_reset_redeem_no_deadlock(self):
        """M2C-05（真 PG）：exchange 持 code、reset redeem 同時進行 → 不得 deadlock。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read"])
        v, ch = _pkce()
        # create_reset 會踢出 session 並作廢既有 code → 先拿 token，再登入取新 code
        tok = self.service.create_reset(self.a, self.a["id"], ip="")["token"]
        login = self.c.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
        self.assertEqual(login.status_code, 200, login.get_json())
        code = self._authorize_code(cid, redirect, ch, scopes="director:read")
        with self._tx_pids() as pids, self._paused_exchange() as (at, go, worker):
            j1 = self._spawn(worker, code, v, cid, redirect)
            self.assertTrue(at.wait(timeout=20), "exchange 未停在 code 鎖後")
            j2 = self._spawn(self.service.redeem, tok, PW2, "", "")
            self.assertTrue(
                self._await_blocked_by(self._pid_of(pids, j2[0]), self._pid_of(pids, j1[0])),
                "reset redeem 未被 exchange 的連線阻擋")
            go.set()
            results = self._join([j1, j2])
        self.assertIsNotNone(results[0], "exchange 必須成功回傳 token")
        self.assertEqual(self.db.tx_attempts("exchange_code"), 1, "exchange 發生過 deadlock")
        self.assertEqual(self.db.tx_attempts("redeem"), 1, "reset redeem 發生過 deadlock")
        self.assertEqual(self._live_tokens(self.a["id"]), 0, "reset redeem 後不得留下 active token")

    def test_deadlock_retried_once_then_succeeds(self):
        """deadlock_detected → 有界重試一次並成功（不得把 DB 競態直接丟給呼叫端）。"""
        import psycopg

        cid, _ = self._client()
        real_tx = self.db.tx  # r4：oauth.py 一律走 db.tx（可被測試替換交易工廠）
        state = {"n": 0}

        def flaky_tx():
            state["n"] += 1
            if state["n"] == 1:
                raise psycopg.errors.DeadlockDetected("deadlock detected")
            return real_tx()

        with mock.patch.object(self.db, "tx", flaky_tx):
            self.oauth.revoke_grant(self.a["id"], cid)
        self.assertEqual(state["n"], 2, "應重試一次後成功")

    def test_db_error_maps_to_503_without_detail(self):
        """oauth_http：DB 例外不得回傳例外字串 → 503＋中性錯誤（修 r3 映射）。"""
        import psycopg

        cid, redirect = self._client()
        err = psycopg.errors.DeadlockDetected(
            "deadlock detected\nDETAIL: Process 4242 waits for ShareLock on transaction 99")
        with mock.patch.object(self.oauth, "exchange_code", side_effect=err):
            r = self._exchange("code-x", "verifier-x", cid, redirect)
        self.assertEqual(r.status_code, 503, r.get_json())
        body = r.get_data(as_text=True)
        for leak in ("deadlock", "detail", "process 4242", "sharelock", "oauth_codes"):
            self.assertNotIn(leak, body.lower(), body[:400])
        self.assertEqual(r.get_json()["error"], "temporarily_unavailable")

    # ---- r5：PAT revoke × change_password、update_user × reset redeem ----
    def test_pat_revoke_x_change_password_no_deadlock(self):
        """r5（M2C-05）：PAT revoke × change_password 交錯 → 不得死鎖。

        鎖順序 users → tokens：revoke 先鎖 users（token 擁有者＋actor，audit_logs.actor_id
        也是 users FK）再鎖 token；change_password 先鎖 users 再撤 token → 同一序列化點。
        修正前 revoke 先鎖 access_tokens、再寫 audit（要 users 的 KEY SHARE），
        而 change_password 持 users FOR UPDATE 又要 token → 循環。
        """
        member = self._member("m@example.com")
        _plain, row = self.tokens.create_pat(member["id"], "mypat", ["director:read"])
        self.db.reset_tx_attempts()
        with self._pause_after_sql("FROM access_tokens WHERE id = %s FOR UPDATE") as (pids, at, go):
            j1 = self._spawn(self.tokens.revoke, row["id"], member, "", True)
            self.assertTrue(at.wait(timeout=20), "revoke 未停在 token 鎖")
            j2 = self._spawn(self.service.change_password, member, PW, PW2, None, "")
            blocked, holder = self._assert_one_blocked_by_other(pids, [j1, j2])
            self.assertIsNotNone(blocked, "change_password 未被 revoke 的連線阻擋（交易未重疊）")
            go.set()
            self._join([j1, j2])
        self.assertEqual(self.db.tx_attempts("revoke"), 1, "revoke 發生過 deadlock")
        self.assertEqual(self.db.tx_attempts("change_password"), 1, "change_password 發生過 deadlock")
        with self.db.tx() as cur:
            cur.execute("SELECT revoked_at FROM access_tokens WHERE id = %s", (row["id"],))
            self.assertIsNotNone(cur.fetchone()["revoked_at"], "PAT 應已撤銷")

    def test_update_user_x_reset_redeem_no_deadlock(self):
        """r5（M2C-05）：update_user × reset redeem 交錯 → 不得死鎖。

        redeem 先鎖 users 再鎖 invitation；update_user 先鎖 users（actor＋target）→
        同一序列化點。修正前 redeem 先鎖 invitation 再等 users，與 update_user 的
        user→DELETE invitations 形成循環。
        """
        member = self._member("m@example.com")
        tok = self.service.create_reset(self.a, member["id"], ip="")["token"]
        self.db.reset_tx_attempts()
        with self._pause_after_sql("FROM invitations WHERE token_hash = %s FOR UPDATE") as (pids, at, go):
            j1 = self._spawn(self.service.redeem, tok, PW2, "", "")
            self.assertTrue(at.wait(timeout=20), "reset redeem 未停在 invitation 鎖")
            j2 = self._spawn(self.service.update_user, self.a, member["id"], None, "member", None, "")
            blocked, holder = self._assert_one_blocked_by_other(pids, [j1, j2])
            self.assertIsNotNone(blocked, "update_user 未被 redeem 的連線阻擋（交易未重疊）")
            go.set()
            self._join([j1, j2])
        self.assertEqual(self.db.tx_attempts("redeem"), 1, "redeem 發生過 deadlock")
        self.assertEqual(self.db.tx_attempts("update_user"), 1, "update_user 發生過 deadlock")

    # ---- r4 C：authorize?pr= 的 pending 擁有者 ----
    def test_authorize_pr_cannot_consume_other_users_pending(self):
        """r4（M2C-01 P3）：A 的 consent pending 不得被 B 以 /oauth/authorize?pr= 消耗。

        修正前 authorize 不驗 owner，`pop_pending(pr)` 也不限 owner → B 可以刪掉 A 的
        pending（並另建自己的）。修正後：非擁有者 → 404；A 的 pending 仍在；
        B 不得取得任何 grant／code。
        """
        cid, redirect = self._client()
        v, ch = _pkce()
        # A（已登入的 owner）發起授權請求 → 產生 A 的 consent pending
        r = self._authorize(cid, redirect, ch, scopes="director:read")
        self.assertEqual(r.status_code, 302, r.get_json())
        self.assertTrue(r.headers["Location"].startswith("/oauth/consent"), r.headers["Location"])
        pr = _qs(r.headers["Location"])["pr"]
        self.assertEqual(self.oauth.pending_owner(pr), self.a["id"], "pending 應屬 A")
        # B（另一個使用者）登入後帶 A 的 pr 打 authorize
        b = self._member("b@example.com")
        b_client = self.appmod.app.test_client()
        br = b_client.post("/api/auth/login", json={"email": "b@example.com", "password": PW},
                            headers=H)
        self.assertEqual(br.status_code, 200, br.get_json())
        r2 = b_client.get(f"/oauth/authorize?pr={pr}")
        self.assertEqual(r2.status_code, 404, r2.get_data(as_text=True)[:200])
        # A 的 pending 不得被 B 消耗；B 也不得取得 grant／code
        self.assertEqual(self.oauth.pending_owner(pr), self.a["id"], "A 的 pending 不得被 B 消耗")
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM oauth_grants WHERE user_id = %s", (b["id"],))
            self.assertEqual(cur.fetchone()["n"], 0, "B 不得取得 grant")
            cur.execute("SELECT count(*) AS n FROM oauth_codes WHERE user_id = %s", (b["id"],))
            self.assertEqual(cur.fetchone()["n"], 0, "B 不得取得 code")

    # ---- r4 A：503 全面化 ＋ 鎖順序（users → invitations → credentials）----
    @contextlib.contextmanager
    def _tx_raising_on(self, pattern: str):
        """讓 db.tx 的代理在命中 pattern 的 SQL 上拋 DeadlockDetected。

        回 (hits)：被觸發的 SQL 清單——真正被 retriable_tx 包住的 service 會重試，
        因此同一個 pattern 應出現 2 次（第 1 次失敗、第 2 次仍失敗 → 拋出）。
        """
        import psycopg

        real_tx = self.db.tx
        hits: list[str] = []

        class _Cur:
            def __init__(self, cur):
                self._cur = cur

            def execute(self, sql, params=None):
                if pattern in sql:
                    hits.append(" ".join(sql.split()))
                    raise psycopg.errors.DeadlockDetected(
                        "deadlock detected\nDETAIL: Process 4242 waits for ShareLock")
                if params is None:
                    return self._cur.execute(sql)
                return self._cur.execute(sql, params)

            def __getattr__(self, name):
                return getattr(self._cur, name)

        @contextlib.contextmanager
        def traced():
            with real_tx() as cur:
                yield _Cur(cur)

        with mock.patch.object(self.db, "tx", traced):
            yield hits

    @contextlib.contextmanager
    def _pause_after_sql(self, pattern: str, timeout: float = 20.0):
        """讓第一個命中 pattern 的 SQL **執行完**（鎖已取得）後暫停該執行緒。

        同時記錄各執行緒的 backend pid（供 pg_blocking_pids 驗證鎖關係）。
        回 (pids, at, go)：pids ＝ {thread ident: backend pid}；at ＝ 已暫停；go.set() 放行。
        """
        at, go = threading.Event(), threading.Event()
        real_tx = self.db.tx
        pids: dict[int, int] = {}

        class _Cur:
            def __init__(self, cur):
                self._cur = cur

            def execute(self, sql, params=None):
                res = self._cur.execute(sql, params) if params is not None else self._cur.execute(sql)
                if pattern in sql and not at.is_set():
                    at.set()
                    if not go.wait(timeout=timeout):
                        raise AssertionError("暫停點未於期限內放行")
                return res

            def __getattr__(self, name):
                return getattr(self._cur, name)

        @contextlib.contextmanager
        def traced():
            tid = threading.get_ident()
            with real_tx() as cur:
                cur.execute("SELECT pg_backend_pid() AS pid")
                pids[tid] = cur.fetchone()["pid"]
                yield _Cur(cur)

        with self._patch_tx(traced):
            yield pids, at, go

    def _assert_one_blocked_by_other(self, pids, jobs, timeout=8.0):
        """兩個並行工作中恰有一個被另一個阻擋；回 (被阻擋 pid, 阻擋 pid)。

        r4（M2C-05 D）：證明交易內真的重疊（不是只有 HTTP 起點同時進來）。
        """
        limit = time.monotonic() + timeout
        while time.monotonic() < limit:
            known = [self._pid_of(pids, j[0], timeout=1.0) for j in jobs]
            if all(known):
                with self.db.tx() as cur:
                    blockers = {}
                    for pid in known:
                        cur.execute("SELECT pg_blocking_pids(%s) AS b", (pid,))
                        blockers[pid] = list(cur.fetchone()["b"] or [])
                for blocked in known:
                    for holder in known:
                        if blocked != holder and holder in blockers[blocked]:
                            return blocked, holder
            time.sleep(0.05)
        return None, None

    def test_db_failure_maps_to_503_on_all_entrypoints(self):
        """r4（M2C-05）：真正被 retriable_tx 包住的 service 重試耗盡 → HTTP 503＋中性描述。

        覆蓋 5 個端點：/oauth/revoke、reset redeem、change password、login、
        admin update user。body 不得含 DB 例外文字（deadlock／DETAIL／SQL）。
        """
        member = self._member("m@example.com")
        cid, redirect = self._client()
        self._grant(cid, ["director:read"])
        v, ch = _pkce()
        code = self._authorize_code(cid, redirect, ch, scopes="director:read")
        refresh = self._exchange(code, v, cid, redirect).get_json()["refresh_token"]
        reset = self.service.create_reset(self.a, member["id"], ip="")
        cases = [
            # (端點, method, body, body 形式, 觸發重試的 SQL 樣式)
            ("/oauth/revoke", "post", {"token": refresh, "client_id": cid}, "form", "FROM refresh_tokens"),
            ("/api/auth/redeem", "post", {"token": reset["token"], "password": PW2}, "json", "FROM invitations"),
            ("/api/auth/password", "post", {"current": PW, "new": PW2}, "json",
             "FROM users WHERE id = %s FOR UPDATE"),
            ("/api/auth/login", "post", {"email": "a@example.com", "password": PW}, "json", "password_credentials"),
            (f"/api/admin/users/{member['id']}", "patch", {"status": "disabled"}, "json",
             "FROM users WHERE id = %s FOR UPDATE"),
        ]
        for path, method, body, form, pattern in cases:
            with self.subTest(path=path):
                with self._tx_raising_on(pattern) as hits:
                    if form == "form":
                        r = self.c.post(path, data=body, headers=H)
                    elif method == "post":
                        r = self.c.post(path, json=body, headers=H)
                    else:
                        r = self.c.patch(path, json=body, headers=H)
                self.assertEqual(r.status_code, 503, (path, r.get_data(as_text=True)[:200]))
                text = r.get_data(as_text=True)
                for leak in ("deadlock", "detail", "sharelock", "process 4242"):
                    self.assertNotIn(leak, text.lower(), text[:300])
                self.assertEqual(r.get_json()["error"], "temporarily_unavailable", path)
                self.assertEqual(len(hits), 2, f"{path}: 應重試 2 次，實得 {len(hits)}")

    def test_reset_redeem_x_change_password_no_deadlock(self):
        """r4（M2C-05）：reset redeem 與 change_password 交錯 → 不得死鎖。

        鎖順序 users → invitations：redeem 先鎖 users 再鎖 invitation；
        change_password 先鎖 users 再更新 invitation。修正前 redeem 先鎖 invitation、
        再等 users，而 change_password 持 users 又要 invitation → 循環等待。
        """
        member = self._member("m@example.com")
        reset = self.service.create_reset(self.a, member["id"], ip="")
        self.db.reset_tx_attempts()  # 只計這次交錯的嘗試
        with self._pause_after_sql("FROM invitations WHERE token_hash = %s FOR UPDATE") as (_pids, at, go):
            j1 = self._spawn(self.service.redeem, reset["token"], PW2, "", "")
            self.assertTrue(at.wait(timeout=20), "redeem 未停在 invitation 鎖")
            j2 = self._spawn(self.service.change_password, member, PW, PW2 + "-x", None, "")
            # r5（D）：以 pg_blocking_pids 精確證明重疊（不再用 sleep＋is_alive 猜）
            blocked, holder = self._assert_one_blocked_by_other(_pids, [j1, j2])
            self.assertIsNotNone(blocked, "change_password 未被 redeem 的連線阻擋（交易未重疊）")
            go.set()
            # redeem 先提交（密碼已換成 PW2）→ change_password 以「密碼不正確」收場（預期）
            self._join([j1, j2], allow_errors=((self.service.IamError, 403),))
        # 不得發生死鎖（否則會被 retriable_tx 重試掩蓋）：嘗試次數必須是 1
        self.assertEqual(self.db.tx_attempts("redeem"), 1, "redeem 發生過 deadlock（被重試掩蓋）")
        self.assertEqual(self.db.tx_attempts("change_password"), 1, "change_password 發生過 deadlock")
        # redeem 必須成功（密碼已換成 PW2）
        self.assertEqual(self.service.login("m@example.com", PW2, ip="")[1]["id"], member["id"])

    def test_login_x_change_password_no_deadlock(self):
        """r4（M2C-05）：change_password 與 login 交錯 → 不得死鎖。

        修正前 login 先鎖 password_credentials、再由 session 的 FK 要 users 的
        KEY SHARE；change_password 先鎖 users、再等同一 credential → 循環等待。
        修正後 login 也先鎖 users → 同一序列化點排隊。
        """
        member = self._member("m@example.com")
        self.db.reset_tx_attempts()  # 只計這次交錯的嘗試
        with self._pause_after_sql("FROM users WHERE id = %s FOR UPDATE") as (_pids, at, go):
            j1 = self._spawn(self.service.change_password, member, PW, PW2, None, "")
            self.assertTrue(at.wait(timeout=20), "change_password 未停在 users 鎖")
            j2 = self._spawn(self.service.login, "m@example.com", PW, "", "")
            # r5（D）：以 pg_blocking_pids 精確證明重疊（不再用 sleep＋is_alive 猜）
            blocked, holder = self._assert_one_blocked_by_other(_pids, [j1, j2])
            self.assertIsNotNone(blocked, "login 未被 change_password 的連線阻擋（交易未重疊）")
            go.set()
            # change_password 先提交（密碼已換成 PW2）→ login 以「帳號或密碼錯誤」收場（預期）
            self._join([j1, j2], allow_errors=((self.service.IamError, 401),))
        # 不得發生死鎖（否則會被 retriable_tx 重試掩蓋）：嘗試次數必須是 1
        self.assertEqual(self.db.tx_attempts("change_password"), 1, "change_password 發生過 deadlock")
        self.assertEqual(self.db.tx_attempts("login"), 1, "login 發生過 deadlock（被重試掩蓋）")

    # ---- M2C-06：state/nonce 一次性 ----
    def test_google_state_single_use(self):
        """M2C-06（真 PG）：同 state/nonce 配兩個不同 Google code → 第二次 callback 必拒。

        r3：重放前**把 state cookie 放回**，讓 cookie 檢查過得去——擋下重放的只能是
        server 端的一次性消耗（`consume_google_state`），不是「cookie 已被清掉」。
        """
        pr = self.oauth.stash_pending({"client_id": "app-client"}, google_nonce="nonce1")
        state = f"{pr}:randomtok"
        self.oauth.record_google_state(pr, state, "nonce1")
        cookie = self.oauth_http._state_hash(state, "nonce1")
        with self._fake_google_idp({"code-A": ("sub-A", "nonce1"), "code-B": ("sub-B", "nonce1")}):
            anon = self.appmod.app.test_client()
            anon.set_cookie(self.oauth_http.OAUTH_STATE_COOKIE, cookie, path="/oauth")
            cb1 = anon.get("/oauth/callback/google", query_string={"code": "code-A", "state": state})
            self.assertEqual(cb1.status_code, 302, cb1.get_json())
            anon.set_cookie(self.oauth_http.OAUTH_STATE_COOKIE, cookie, path="/oauth")  # 重放前補回
            cb2 = anon.get("/oauth/callback/google", query_string={"code": "code-B", "state": state})
            self.assertEqual(cb2.status_code, 400, cb2.get_json())
            self.assertEqual(cb2.get_json()["error"], "invalid_request")
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM user_identities")
            self.assertEqual(cur.fetchone()["n"], 1, "應只綁定 1 筆 identity")
            cur.execute("SELECT count(*) AS n FROM sessions")
            self.assertEqual(cur.fetchone()["n"], 2, "setUp login 1 + 成功 callback 1")

    def test_google_state_concurrent_single_use(self):
        """M2C-06（真 PG 雙連線）：同一 state/nonce 的兩個 callback 並行 → 恰一個 302、
        另一個 400（一次性消耗不得被競態繞過）。"""
        pr = self.oauth.stash_pending({"client_id": "app-client"}, google_nonce="nonce1")
        state = f"{pr}:randomtok"
        self.oauth.record_google_state(pr, state, "nonce1")
        barrier = threading.Barrier(2)
        with self._fake_google_idp({"code-A": ("sub-A", "nonce1"), "code-B": ("sub-B", "nonce1")}):
            # r4（D）：證明交易內重疊——先到的 callback 消耗 state（UPDATE pending 列）後暫停，
            # 另一個必須被它的連線阻擋（pg_blocking_pids）。
            with self._pause_after_sql("SET google_state_consumed_at = now()") as (pids, at, go):
                jobs = [self._spawn(self._callback_get, state, "nonce1", code, barrier)
                        for code in ("code-A", "code-B")]
                self.assertTrue(at.wait(timeout=20), "consume_google_state 未停在 pending 列鎖")
                blocked, holder = self._assert_one_blocked_by_other(pids, jobs)
                self.assertIsNotNone(blocked, "另一個 callback 未被 pending 列鎖阻擋（交易未重疊）")
                go.set()
                for j, _ in jobs:
                    j.join(30)
            self.assertFalse(any(j.is_alive() for j, _ in jobs), "callback 未結束")
            for _, box in jobs:
                self.assertIsNone(box.get("error"), f"callback 例外外洩：{box.get('error')!r}")
            statuses = sorted(box["result"] for _, box in jobs)
        self.assertEqual(statuses, [302, 400], statuses)
        with self.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM sessions")
            self.assertEqual(cur.fetchone()["n"], 2, "僅贏家新增 1 個 session")

    # ---- M2C-09：shared address 與整體 deadline ----
    def test_cimd_ssrf_shared_address_blocked(self):
        oauth = self.oauth
        for ip in ("100.64.0.1", "100.127.255.254", "::ffff:100.64.0.1"):
            self.assertTrue(oauth._is_blocked_ip(ip), ip)

    def test_cimd_ssrf_dns_overall_deadline(self):
        oauth = self.oauth

        def slow_dns(host, port, type=None):
            time.sleep(0.3)
            return [(None, None, None, None, ("93.184.216.34", 443))]

        with mock.patch.object(oauth.socket, "getaddrinfo", side_effect=slow_dns):
            with self.assertRaises(oauth.OauthError):
                oauth._resolve_public("x.test", deadline=time.monotonic() + 0.05)

    def test_cimd_dns_returns_within_budget(self):
        """r3 M2C-09：DNS 逾時不得讓呼叫端等完整解析時間。

        `with ThreadPoolExecutor(...)` 的 shutdown(wait=True) 會把 wall-clock 拖成
        DNS 全程（300ms）而非 budget（50ms）→ 本測要求 < 100ms 返回。
        """
        oauth = self.oauth

        def slow_dns(host, port, type=None):
            time.sleep(0.3)
            return [(None, None, None, None, ("93.184.216.34", 443))]

        with mock.patch.object(oauth.socket, "getaddrinfo", side_effect=slow_dns):
            started = time.monotonic()
            with self.assertRaises(oauth.OauthError):
                oauth._resolve_public("x.test", deadline=time.monotonic() + 0.05)
            elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.1, f"DNS budget 到期後未立即返回：{elapsed:.3f}s")

    def _run_pinned(self, sock, handshake_delay=0.0, budget=0.05, connect_delay=0.0):
        """以假 socket／假 TLS 跑 _pinned_https_get；回耗時秒數（預期拋 OauthError）。"""
        oauth = self.oauth
        ctx = mock.Mock()
        ctx.wrap_bio.side_effect = lambda incoming, outgoing, server_hostname=None: _FakeTLSSock(
            incoming, outgoing, server_hostname, handshake_delay)

        def fake_connect(addr, timeout=None):
            if connect_delay:
                time.sleep(connect_delay)
            sock.settimeout(timeout)
            return sock

        with mock.patch.object(oauth.ssl, "create_default_context", return_value=ctx), \
                mock.patch.object(oauth.socket, "create_connection", side_effect=fake_connect):
            started = time.monotonic()
            with self.assertRaises(oauth.OauthError):
                oauth._pinned_https_get("93.184.216.34", "x.test", "/",
                                        deadline=time.monotonic() + budget)
            return time.monotonic() - started

    def test_cimd_slow_drip_body_fails_within_budget(self):
        """r3/r4 M2C-09：body 須分塊讀取、每次讀取都受總期限約束。

        slow-drip（每 30ms 吐 1 byte）在 budget 50ms 下必須失敗，且 wall-clock < 100ms。
        """
        header = (b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n"
                  b"Content-Type: application/json\r\n\r\n")
        sock = _FakeScriptedSock([(0.0, header), (0.03, b"{}")])
        elapsed = self._run_pinned(sock)
        self.assertLess(elapsed, 0.1, f"slow-drip 未在 budget 內中止：{elapsed:.3f}s")

    def test_cimd_slow_drip_header_fails_within_budget(self):
        """r4 M2C-09：header slow-drip 也不得突破總期限。

        修正前 status line／header 由 http.client 內部多次讀取，只在呼叫前檢查
        deadline → 每 20ms 吐 1 byte 可拖到 240ms 才回錯。
        """
        header = (b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n"
                  b"Content-Type: application/json\r\n\r\n{}")
        sock = _FakeScriptedSock([(0.02, header)])
        elapsed = self._run_pinned(sock)
        self.assertLess(elapsed, 0.1, f"header slow-drip 未在 budget 內中止：{elapsed:.3f}s")

    def test_cimd_chunked_response_rejected_immediately(self):
        """r4 M2C-09：只接受 Content-Length；Transfer-Encoding: chunked 一律拒絕。

        metadata 很小，不需要 chunked → 直接在標頭階段拒絕，chunk-size／trailer
        的讀取路徑完全不存在。
        """
        sock = _FakeScriptedSock([
            (0.0, b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
                   b"Content-Type: application/json\r\n\r\n"),
            (0.02, b"2\r\n{}\r\n0\r\n\r\n"),
        ])
        elapsed = self._run_pinned(sock)
        self.assertLess(elapsed, 0.1, f"chunked 未即時拒絕：{elapsed:.3f}s")
        self.assertEqual(len(sock.script), 1, "chunked body／trailer 不應被讀取")

    def test_cimd_terminal_trailer_slow_drip_rejected_immediately(self):
        """r4 M2C-09：terminal trailer slow-drip 不得拖住呼叫端。

        修正前 chunked 的 trailer 在 read1 內讀完後回空 bytes，外層直接 return
        （甚至逾時也回 200）。修正後 chunked 在標頭階段就被拒 → 不等 trailer。
        """
        sock = _FakeScriptedSock([
            (0.0, b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
                   b"Content-Type: application/json\r\n\r\n"),
            (0.02, b"0\r\nX-Trailer: v\r\n\r\n"),
        ])
        elapsed = self._run_pinned(sock)
        self.assertLess(elapsed, 0.1, f"trailer slow-drip 未即時中止：{elapsed:.3f}s")
        self.assertEqual(len(sock.script), 1, "trailer 不應被讀取")

    def test_cimd_connect_and_tls_budget_consumed_then_fails(self):
        """r4 M2C-09：connect／TLS handshake 消耗掉預算後，即使 body 正常也必須失敗。

        修正前 wrap_socket 沿用 connect 前的 timeout、且只在呼叫前檢查 deadline →
        各階段的時間沒有真正共用同一個 absolute deadline。
        """
        header = (b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n"
                  b"Content-Type: application/json\r\n\r\n{}")
        for label, kwargs in (("connect", {"connect_delay": 0.06}),
                              ("tls handshake", {"handshake_delay": 0.06})):
            with self.subTest(stage=label):
                sock = _FakeScriptedSock([(0.0, header)])
                elapsed = self._run_pinned(sock, **kwargs)
                self.assertLess(elapsed, 0.1, f"{label} 消耗預算後未及時失敗：{elapsed:.3f}s")

    def test_cimd_ssrf_multicast_reserved_link_local_blocked(self):
        """r3 M2C-09 過濾回歸：Python 的 is_global 對 multicast（224/239、ffXX）為 True，
        只靠 `not is_global` 會放過多播／保留／連結本地位址。"""
        oauth = self.oauth
        for ip in ("224.0.0.1", "239.1.2.3", "ff02::1", "ff0e::1", "100.64.0.1",
                   "169.254.1.1", "0.0.0.0", "::", "240.0.0.1", "192.0.2.1",
                   "fe80::1", "::ffff:239.1.2.3", "::ffff:100.64.0.1", "::ffff:169.254.1.1"):
            self.assertTrue(oauth._is_blocked_ip(ip), ip)
        for ok in ("93.184.216.34", "2001:4860:4860::8888", "::ffff:93.184.216.34"):
            self.assertFalse(oauth._is_blocked_ip(ok), ok)

    # ---- Google OIDC（stub IdP）----
    def _google_callback(self, anon, stub, cid, redirect, scopes="director:read director:write"):
        """跑 authorize → /oauth/login/google → stub /auth → 回 callback 回應。"""
        v, ch = _pkce()
        r = anon.get(f"/oauth/authorize?response_type=code&client_id={cid}"
                     f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
                     f"&scope={urllib.parse.quote(scopes)}&state=st123"
                     f"&code_challenge={ch}&code_challenge_method=S256"
                     f"&resource={urllib.parse.quote(ISSUER + '/mcp', safe='')}")
        self.assertEqual(r.status_code, 302, r.get_json())
        g = anon.get(r.headers["Location"])
        self.assertEqual(g.status_code, 302)
        import httpx as _httpx
        g2 = _httpx.get(g.headers["Location"], follow_redirects=False)
        self.assertEqual(g2.status_code, 302, g2.text[:200])
        cb_t = urllib.parse.urlsplit(g2.headers["Location"])
        return anon.get(cb_t.path + "?" + cb_t.query)

    def test_google_email_verified_required(self):
        """M2C-04：email_verified=false → 拒絕、不建 session。"""
        stub = _GoogleStub(email="a@example.com", email_verified=False)
        stub.start()
        try:
            with mock.patch.dict(os.environ, {
                "GOOGLE_CLIENT_ID": "google-app", "GOOGLE_CLIENT_SECRET": "google-secret",
                "REACH_GOOGLE_ISSUER": stub.issuer,
            }):
                anon = self.appmod.app.test_client()
                cid, redirect = self._client()
                cb = self._google_callback(anon, stub, cid, redirect)
                self.assertEqual(cb.status_code, 403, cb.get_json())
                self.assertNotIn("reach_session", cb.headers.get("Set-Cookie", ""))
        finally:
            stub.stop()

    def test_google_same_email_diff_sub_rejected(self):
        """M2C-04：已綁定帳號只以 (iss,sub) 比對；同 email 不同 sub 不得登入已綁定帳號。"""
        self.oauth.bind_identity(self.a["id"], "https://accounts.test", "bound-sub", "a@example.com")
        stub = _GoogleStub(email="a@example.com", sub="other-sub")
        stub.start()
        try:
            with mock.patch.dict(os.environ, {
                "GOOGLE_CLIENT_ID": "google-app", "GOOGLE_CLIENT_SECRET": "google-secret",
                "REACH_GOOGLE_ISSUER": stub.issuer,
            }):
                anon = self.appmod.app.test_client()
                cid, redirect = self._client()
                cb = self._google_callback(anon, stub, cid, redirect)
                self.assertEqual(cb.status_code, 403, cb.get_json())
        finally:
            stub.stop()

    def test_google_state_required_and_bound(self):
        """M2C-06：空 state 或不符 cookie → 拒絕。"""
        stub = _GoogleStub(email="a@example.com")
        stub.start()
        try:
            with mock.patch.dict(os.environ, {
                "GOOGLE_CLIENT_ID": "google-app", "GOOGLE_CLIENT_SECRET": "google-secret",
                "REACH_GOOGLE_ISSUER": stub.issuer,
            }):
                anon = self.appmod.app.test_client()
                self._client()
                # 空 state → 400
                cb = anon.get("/oauth/callback/google?code=GCODE-STUB")
                self.assertEqual(cb.status_code, 400, cb.get_json())
                # 有 state 但無對應 cookie → 400
                cb2 = anon.get("/oauth/callback/google?code=GCODE-STUB&state=fake%3Afaketoken")
                self.assertEqual(cb2.status_code, 400, cb2.get_json())
        finally:
            stub.stop()

    def test_google_id_token_required_claims(self):
        """M2C-08：id_token 必含 iss/aud/exp/iat/sub/nonce（缺 exp → 拒絕）。"""
        stub = _GoogleStub(email="a@example.com", omit=("exp", "iat"))
        stub.start()
        try:
            with mock.patch.dict(os.environ, {
                "GOOGLE_CLIENT_ID": "google-app", "GOOGLE_CLIENT_SECRET": "google-secret",
                "REACH_GOOGLE_ISSUER": stub.issuer,
            }):
                anon = self.appmod.app.test_client()
                cid, redirect = self._client()
                self._grant(cid, ["director:read", "director:write"])
                cb = self._google_callback(anon, stub, cid, redirect)
                self.assertIn(cb.status_code, (400, 403), cb.get_json())
        finally:
            stub.stop()

    def test_google_flow_full(self):
        stub = _GoogleStub(email="a@example.com")
        stub.start()
        try:
            with mock.patch.dict(os.environ, {
                "GOOGLE_CLIENT_ID": "google-app", "GOOGLE_CLIENT_SECRET": "google-secret",
                "REACH_GOOGLE_ISSUER": stub.issuer,
            }):
                anon = self.appmod.app.test_client()  # 未登入：走 Google 登入銜接
                cid, redirect = self._client()
                self._grant(cid, ["director:read", "director:write"])  # 預同意（Google 登入後靜默授權）
                v, ch = _pkce()
                r = anon.get(f"/oauth/authorize?response_type=code&client_id={cid}"
                             f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
                             f"&scope=director:read director:write&state=st123"
                             f"&code_challenge={ch}&code_challenge_method=S256"
                             f"&resource={urllib.parse.quote(ISSUER + '/mcp', safe='')}")
                self.assertEqual(r.status_code, 302)
                loc = r.headers["Location"]
                self.assertTrue(loc.startswith("/oauth/login/google"), loc)
                pr = _qs(loc)["pr"]
                g = anon.get(loc)  # → Google 授權頁（stub /auth；由瀏覽器側造訪）
                self.assertEqual(g.status_code, 302)
                import httpx as _httpx
                g2 = _httpx.get(g.headers["Location"], follow_redirects=False)  # 瀏覽器打 stub
                self.assertEqual(g2.status_code, 302, g2.text[:200])
                cb_url = g2.headers["Location"]
                self.assertTrue("/oauth/callback/google" in cb_url, cb_url)
                cb_t = urllib.parse.urlsplit(cb_url)
                cb = anon.get(cb_t.path + "?" + cb_t.query)
                self.assertEqual(cb.status_code, 302, cb.get_json())
                self.assertTrue(cb.headers["Location"].startswith("/oauth/authorize?pr="))
                done = anon.get(cb.headers["Location"])
                self.assertEqual(done.status_code, 302, done.get_json())
                q = _qs(done.headers["Location"])
                self.assertIn("code", q)
                tok = self._exchange(q["code"], v, cid, redirect)
                self.assertEqual(tok.status_code, 200, tok.get_json())
                hit = self.tokens.resolve(tok.get_json()["access_token"], audience="reach:mcp")
                self.assertIsNotNone(hit)
        finally:
            stub.stop()

    def test_google_unknown_email_rejected(self):
        stub = _GoogleStub(email="ghost@example.com")
        stub.start()
        try:
            with mock.patch.dict(os.environ, {
                "GOOGLE_CLIENT_ID": "google-app", "GOOGLE_CLIENT_SECRET": "google-secret",
                "REACH_GOOGLE_ISSUER": stub.issuer,
            }):
                anon = self.appmod.app.test_client()
                cid, redirect = self._client()
                v, ch = _pkce()
                loc = anon.get(f"/oauth/authorize?response_type=code&client_id={cid}"
                               f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
                               f"&scope=director:read&state=s&code_challenge={ch}"
                               f"&code_challenge_method=S256"
                               f"&resource={urllib.parse.quote(ISSUER + '/mcp', safe='')}"
                               ).headers["Location"]
                g = anon.get(loc)
                import httpx as _httpx
                g2 = _httpx.get(g.headers["Location"], follow_redirects=False)
                self.assertEqual(g2.status_code, 302, g2.text[:200])
                cb_target = urllib.parse.urlsplit(g2.headers["Location"])
                cb = anon.get(cb_target.path + "?" + cb_target.query)
                self.assertEqual(cb.status_code, 403, cb.get_json())
        finally:
            stub.stop()

    # ---- 停用使用者 → refresh 全撤銷 ----
    def test_disable_user_revokes_refresh(self):
        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "m@example.com", "member")
        m = self.service.redeem(inv["token"], PW)
        cm = self.appmod.app.test_client()
        r = cm.post("/api/auth/login", json={"email": "m@example.com", "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()
        cid, redirect = self._client()
        self._grant(cid, ["director:read"], user=m)
        v, ch = _pkce()
        r = cm.get(f"/oauth/authorize?response_type=code&client_id={cid}"
                   f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
                   f"&scope=director:read&state=s&code_challenge={ch}&code_challenge_method=S256"
                   f"&resource={urllib.parse.quote(ISSUER + '/mcp', safe='')}")
        self.assertEqual(r.status_code, 302, r.get_json())
        code = _qs(r.headers["Location"])["code"]
        body = self._exchange(code, v, cid, redirect).get_json()
        owner = self.a | {"system_role": "owner"}
        self.service.update_user(owner, m["id"], status="disabled", role=None,
                                 display_name=None, ip="")
        rot = self.c.post("/oauth/token", data={
            "grant_type": "refresh_token", "refresh_token": body["refresh_token"], "client_id": cid})
        self.assertEqual(rot.status_code, 400)

    # ---- M2C-05：改密碼／停用 → 作廢未兌換 code ----
    def test_password_change_revokes_unexchanged_code(self):
        """預取 code → 改密碼 → 兌換失敗（未兌換的 authorization code 同步作廢）。"""
        cid, redirect = self._client()
        self._grant(cid, ["director:read", "director:write"])
        v, ch = _pkce()
        code = _qs(self._authorize(cid, redirect, ch).headers["Location"])["code"]
        self.service.change_password(self.a, PW, "new-correct-horse-battery", None, ip="")
        tok = self._exchange(code, v, cid, redirect)
        self.assertEqual(tok.status_code, 400, tok.get_json())
        self.assertEqual(tok.get_json()["error"], "invalid_grant")

    def test_disable_user_revokes_unexchanged_code(self):
        """預取 code → 停用 → 兌換失敗。"""
        inv = self.service.create_invitation(self.a | {"system_role": "owner"}, "m2@example.com", "member")
        m = self.service.redeem(inv["token"], PW)
        cid, redirect = self._client()
        self._grant(cid, ["director:read"], user=m)
        cm = self.appmod.app.test_client()
        self.appmod.iam_http._attempts.clear()
        r = cm.post("/api/auth/login", json={"email": "m2@example.com", "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()
        v, ch = _pkce()
        r = cm.get(f"/oauth/authorize?response_type=code&client_id={cid}"
                   f"&redirect_uri={urllib.parse.quote(redirect, safe='')}"
                   f"&scope=director:read&state=s&code_challenge={ch}&code_challenge_method=S256"
                   f"&resource={urllib.parse.quote(ISSUER + '/mcp', safe='')}")
        self.assertEqual(r.status_code, 302, r.get_json())
        code = _qs(r.headers["Location"])["code"]
        self.service.update_user(self.a | {"system_role": "owner"}, m["id"], status="disabled",
                                 role=None, display_name=None, ip="")
        tok = self._exchange(code, v, cid, redirect)
        self.assertEqual(tok.status_code, 400, tok.get_json())
        self.assertEqual(tok.get_json()["error"], "invalid_grant")


@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
class OauthMcpIntegrationTest(unittest.IsolatedAsyncioTestCase):
    """M2c-4：OAuth 發放的 access token 打 /mcp（ASGI root；Starlette middleware resolve）。"""

    @classmethod
    def setUpClass(cls):
        cls._data = _tmp_data()
        cls._env = mock.patch.dict(os.environ, {
            "DATABASE_URL": TEST_URL, "APP_ENV": "production",
            "REACH_DATA_DIR": str(cls._data), "PAT_ENABLED": "true",
            "OAUTH_ENABLED": "true",  # M2C-10
            "REACH_BASE_URL": "http://127.0.0.1:35353",
        })
        cls._env.start()
        import importlib

        from reach_video.iam import db

        cls.db = db
        cls.appmod = __import__("app", fromlist=["x"])
        cls.service = __import__("reach_video.iam.service", fromlist=["x"])
        cls.oauth = __import__("reach_video.iam.oauth", fromlist=["x"])
        cls.tokens = __import__("reach_video.iam.tokens", fromlist=["x"])
        db.migrate()
        cls.serve = importlib.import_module("serve_asgi")

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()

    async def asyncSetUp(self):
        with self.db.tx() as cur:
            cur.execute("TRUNCATE users, invitations, audit_logs, access_tokens, refresh_tokens, "
                        "oauth_clients, oauth_codes, oauth_pending, oauth_grants, user_identities RESTART IDENTITY CASCADE")
        self.c = self.appmod.app.test_client()
        self.appmod.iam_http._attempts.clear()
        self.a = self.service.bootstrap_owner("a@example.com", PW)
        r = self.c.post("/api/auth/login", json={"email": "a@example.com", "password": PW}, headers=H)
        assert r.status_code == 200, r.get_json()
        self.oauth.create_client("mcp-agent", name="MCP", redirect_uris=["http://127.0.0.1:17777/cb"],
                                 scopes=["director:read", "director:write"])
        self.oauth.record_grant(self.a["id"], "mcp-agent", ["director:read", "director:write"])
        v, ch = _pkce()
        r = self.c.get(f"/oauth/authorize?response_type=code&client_id=mcp-agent"
                       f"&redirect_uri={urllib.parse.quote('http://127.0.0.1:17777/cb', safe='')}"
                       f"&scope=director:read&state=s&code_challenge={ch}&code_challenge_method=S256"
                       f"&resource={urllib.parse.quote('http://127.0.0.1:35353/mcp', safe='')}")
        code = _qs(r.headers["Location"])["code"]
        tok = self.c.post("/oauth/token", data={
            "grant_type": "authorization_code", "code": code, "code_verifier": v,
            "client_id": "mcp-agent", "redirect_uri": "http://127.0.0.1:17777/cb",
            "resource": "http://127.0.0.1:35353/mcp"})
        assert tok.status_code == 200, tok.get_json()
        self.access = tok.get_json()["access_token"]
        # SDK session manager 需 lifespan：沿 M2b 模式起真 uvicorn thread（daemon 自收）
        import socket
        import threading
        import time

        import uvicorn

        with socket.socket() as sk:
            sk.bind(("127.0.0.1", 0))
            port = sk.getsockname()[1]
        config = uvicorn.Config(self.serve.build_root(), host="127.0.0.1", port=port,
                                log_level="error")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        for _ in range(100):
            with socket.socket() as sk:
                if sk.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.05)
        self._base = f"http://127.0.0.1:{port}"
        self.http = httpx.AsyncClient(base_url=self._base)

    async def asyncTearDown(self):
        if hasattr(self, "_server"):
            self._server.should_exit = True
            self._thread.join(timeout=5)

    async def _post_mcp(self, rid, method, arguments=None):
        params = arguments if method == "tools/call" else {}
        return await self.http.post(f"{self._base}/mcp",
                                    headers={"Authorization": f"Bearer {self.access}"},
                                    json={"jsonrpc": "2.0", "id": rid, "method": method,
                                          "params": params})

    async def test_oauth_token_calls_mcp(self):
        r = await self._post_mcp(1, "tools/list")
        self.assertEqual(r.status_code, 200, r.text[:200])
        tools = r.json()["result"]["tools"]
        self.assertGreaterEqual(len(tools), 17)

    async def test_oauth_scopes_enforced_on_mcp(self):
        # 只發 director:read 的 token 打 write 工具 → 工具錯誤（forbidden_scope）
        r = await self._post_mcp(2, "tools/call",
                                 {"name": "director_create_project", "arguments": {"title": "X"}})
        self.assertEqual(r.status_code, 200, r.text[:200])
        payload = r.json()["result"]
        self.assertTrue(payload.get("isError"), payload)
        self.assertIn("forbidden_scope", payload["content"][0]["text"])

    async def test_oauth_token_works_with_pat_disabled(self):
        """M2C-10：PAT_ENABLED=false 但 OAUTH_ENABLED=true → OAuth token 打 /mcp 仍 200。"""
        with mock.patch.dict(os.environ, {"PAT_ENABLED": "false", "OAUTH_ENABLED": "true"}):
            r = await self._post_mcp(3, "tools/list")
            self.assertEqual(r.status_code, 200, r.text[:200])

    async def test_protected_resource_and_as_discovery(self):
        """M2C-11：401 resource_metadata → protected-resource → AS metadata 一路 discovery 成功。"""
        # 無 token 打 /mcp → 401 + WWW-Authenticate resource_metadata
        unauth = await self.http.post(f"{self._base}/mcp",
                                      json={"jsonrpc": "2.0", "id": 1, "method": "tools/list",
                                            "params": {}})
        self.assertEqual(unauth.status_code, 401, unauth.text[:200])
        wwa = unauth.headers.get("www-authenticate", "")
        self.assertIn("resource_metadata", wwa)
        # protected-resource metadata
        pr = await self.http.get("/.well-known/oauth-protected-resource")
        self.assertEqual(pr.status_code, 200)
        body = pr.json()
        self.assertIn("authorization_servers", body)
        self.assertTrue(body["authorization_servers"])
        self.assertIn("scopes_supported", body)
        self.assertIn("resource", body)
        # AS metadata
        am = await self.http.get("/.well-known/oauth-authorization-server")
        self.assertEqual(am.status_code, 200)
        am_body = am.json()
        self.assertIn("issuer", am_body)
        self.assertIn("authorization_endpoint", am_body)
        self.assertIn("token_endpoint", am_body)
        self.assertEqual(am_body["code_challenge_methods_supported"], ["S256"])
        self.assertTrue(am_body.get("authorization_response_iss_parameter_supported"))


class _StubHandler(BaseHTTPRequestHandler):
    stub = None  # 由 _GoogleStub 注入

    def log_message(self, *a):
        pass

    def _send(self, code, payload, headers=None):
        raw = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        s = self.stub
        if self.path.startswith("/.well-known/openid-configuration"):
            self._send(200, {
                "issuer": s.issuer,
                "authorization_endpoint": f"{s.issuer}/auth",
                "token_endpoint": f"{s.issuer}/token",
                "jwks_uri": f"{s.issuer}/jwks",
                "id_token_signing_alg_values_supported": ["RS256"],
            })
        elif self.path.startswith("/auth"):
            q = _qs("http://x" + self.path)
            s.nonce = q.get("nonce", "")
            q2 = urllib.parse.urlencode({"code": "GCODE-STUB", "state": q.get("state", "")})
            self.send_response(302)
            self.send_header("Location", f"{s.issuer_reach}/oauth/callback/google?{q2}")
            self.end_headers()
        elif self.path.startswith("/jwks"):
            self._send(200, s.jwks)
        else:
            self._send(404, {"err": "not found"})

    def do_POST(self):
        s = self.stub
        if self.path.startswith("/token"):
            n = int(self.headers.get("Content-Length", "0"))
            form = urllib.parse.parse_qs(self.rfile.read(n).decode())
            if form.get("code") != ["GCODE-STUB"] or form.get("client_id") != [s.client_id]:
                self._send(400, {"error": "invalid_grant"})
                return
            import time as _t
            import jwt as _pyjwt
            from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
            now = int(_t.time())
            claims = {"iss": s.issuer, "aud": s.client_id, "sub": s.sub,
                      "email": s.email, "email_verified": s.email_verified, "nonce": getattr(s, "nonce", ""),
                      "iat": now, "exp": now + 300}
            for k in getattr(s, "omit", ()):
                claims.pop(k, None)
            idt = _pyjwt.encode(
                claims,
                s.key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()),
                algorithm="RS256", headers={"kid": "stub-1"})
            self._send(200, {"access_token": "gg", "token_type": "Bearer",
                             "id_token": idt})
        else:
            self._send(404, {"err": "not found"})


class _GoogleStub:
    """本機 stub Google OIDC：discovery／auth（302 帶固定 code）／token（回 RS256 id_token）／jwks。"""

    def __init__(self, email: str, client_id: str = "google-app", issuer_reach: str = ISSUER,
                 sub: str = "stub-user", email_verified: bool = True, omit: tuple[str, ...] = ()):
        import time

        from cryptography.hazmat.primitives.asymmetric import rsa
        import jwt as pyjwt

        self.email = email
        self.client_id = client_id
        self.issuer_reach = issuer_reach
        self.sub = sub
        self.email_verified = email_verified
        self.omit = omit
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
        pub = self.key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
        numbers = self.key.public_key().public_numbers()
        import base64 as b64

        def b64u(i: int) -> str:
            return b64.urlsafe_b64encode(i.to_bytes((i.bit_length() + 7) // 8)).decode().rstrip("=")

        self.jwks = {"keys": [{"kty": "RSA", "kid": "stub-1", "use": "sig", "alg": "RS256",
                               "n": b64u(numbers.n), "e": b64u(numbers.e)}]}
        self.issuer = None  # start() 設定並簽 id_token

    def start(self):
        import socket

        handler = type("H", (_StubHandler,), {"stub": self})
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.issuer = f"http://127.0.0.1:{srv.server_address[1]}"
        # id_token 的 iss 在 start 後才填得進去：重簽
        import time

        import jwt as pyjwt
        from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
        now = int(time.time())
        self.id_token = pyjwt.encode(
            {"iss": self.issuer, "aud": self.client_id, "sub": self.sub, "email": self.email,
             "email_verified": self.email_verified, "nonce": "stub-nonce", "iat": now, "exp": now + 300},
            self.key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()),
            algorithm="RS256", headers={"kid": "stub-1"})
        self._srv = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def stop(self):
        self._srv.shutdown()
        self._srv.server_close()


if __name__ == "__main__":
    unittest.main()
