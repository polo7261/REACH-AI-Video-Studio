"""M2C-09 CIMD 傳輸層回歸：真 TLS 憑證負例 ＋ framing header 硬拒絕（不依賴 PG、一律執行）。

r5 複審要求（提交的測試集原本只有明文 fake TLS）：
1. 真 client/server SSLObject（MemoryBIO）＋臨時 CA／leaf 憑證，只替換 wire socket——
   受信任 CA＋有效 → 接受；自簽／過期／主機名不符 → 在送出 HTTP request 前拒絕
   （驗證仍由 create_default_context 的 OpenSSL 完成，非自行 fake）。
2. Transfer-Encoding 以**欄位存在**拒絕（r5 反例：`chunked` ＋ 重複空 TE 的最後一個
   空值曾蓋掉前者而回 200）；Content-Length 重複且值歧義 → 拒絕。
"""
import datetime as dt
import os
import socket
import ssl
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from reach_video.iam import oauth
from tests.test_m2c_oauth import _FakeScriptedSock, _FakeTLSSock

HOST = "review.test"
IP = "93.184.216.34"


def _certs(root: Path):
    """產生臨時 CA 與四種 leaf（valid／self_signed／expired／hostname_mismatch）。"""
    now = dt.datetime.now(dt.timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Ephemeral CIMD test CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now - dt.timedelta(days=30)).not_valid_after(now + dt.timedelta(days=30))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.KeyUsage(True, False, False, False, False, True, True, False, False), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .sign(ca_key, hashes.SHA256()))
    (root / "ca.pem").write_bytes(ca.public_bytes(serialization.Encoding.PEM))

    out = {}
    for label, hostname, expired, self_signed in (
            ("valid", HOST, False, False),
            ("self_signed", HOST, False, True),
            ("expired", HOST, True, False),
            ("hostname_mismatch", "wrong.test", False, False)):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
        issuer_key, issuer_name = (key, name) if self_signed else (ca_key, ca_name)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(issuer_name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - dt.timedelta(days=10))
                .not_valid_after(now + (dt.timedelta(days=-1) if expired else dt.timedelta(days=10)))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()), critical=False)
                .sign(issuer_key, hashes.SHA256()))
        cert_path, key_path = root / f"{label}.pem", root / f"{label}.key"
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                             serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        out[label] = (cert_path, key_path)
    return out


class _BioServerSocket:
    """wire transport：真 server SSLObject（非 fake TLS），client 端程式碼照常驅動。"""

    def __init__(self, ctx):
        self.incoming, self.outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        self.server = ctx.wrap_bio(self.incoming, self.outgoing, server_side=True)
        self.handshaken = False
        self.request = bytearray()
        self.responded = False

    def settimeout(self, seconds):
        pass

    def sendall(self, data):
        self.incoming.write(data)
        if not self.handshaken:
            try:
                self.server.do_handshake()
                self.handshaken = True
            except ssl.SSLWantReadError:
                return
        while True:
            try:
                plain = self.server.read(16384)
                if not plain:
                    break
                self.request.extend(plain)
            except ssl.SSLWantReadError:
                break
        if b"\r\n\r\n" in self.request and not self.responded:
            self.server.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n"
                              b"Content-Type: application/json\r\n\r\n{}")
            self.responded = True

    def recv(self, size):
        return self.outgoing.read(size)

    def close(self):
        pass


class CimdTransportTest(unittest.TestCase):
    """全部用例不需要資料庫。"""

    @classmethod
    def setUpClass(cls):
        import tempfile
        cls._tmp = tempfile.TemporaryDirectory(prefix="m2c-cimd-tls-")
        cls.root = Path(cls._tmp.name)
        cls.certs = _certs(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _real_tls_get(self, label):
        """真 TLS（憑證由 create_default_context 驗證）下呼叫產品碼 _pinned_https_get。

        回 (result_or_error, verify_codes, request_sent)。
        """
        cert_path, key_path = self.certs[label]
        server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_ctx.load_cert_chain(cert_path, key_path)
        wire = _BioServerSocket(server_ctx)
        verify_codes: list[int] = []
        real_handshake = oauth._tls_handshake

        def traced(*args):
            try:
                return real_handshake(*args)
            except ssl.SSLCertVerificationError as exc:
                verify_codes.append(exc.verify_code)
                raise

        with mock.patch.dict(os.environ, {"SSL_CERT_FILE": str(self.root / "ca.pem"),
                                          "SSL_CERT_DIR": str(self.root)}), \
                mock.patch.object(oauth.socket, "create_connection", return_value=wire), \
                mock.patch.object(oauth, "_tls_handshake", side_effect=traced):
            try:
                result = oauth._pinned_https_get(IP, HOST, "/", time.monotonic() + 10)
                error = None
            except oauth.OauthError as exc:
                result, error = None, exc
        return result, error, verify_codes, bool(wire.request)

    def test_real_tls_valid_cert_accepted(self):
        result, error, codes, sent = self._real_tls_get("valid")
        self.assertIsNone(error, repr(error))
        self.assertEqual(codes, [])
        self.assertTrue(sent, "成功案例必須真的送出應用層 request")
        self.assertEqual(result, (200, {"content-length": "2", "content-type": "application/json"}, b"{}"))

    def test_real_tls_self_signed_rejected(self):
        result, error, codes, sent = self._real_tls_get("self_signed")
        self.assertIsNone(result)
        self.assertEqual(error.error, "invalid_request")
        self.assertEqual(codes, [18], "必須由 OpenSSL 憑證驗證拒絕（self-signed）")
        self.assertFalse(sent, "憑證負例必須在送出 HTTP request 前失敗")

    def test_real_tls_expired_rejected(self):
        result, error, codes, sent = self._real_tls_get("expired")
        self.assertIsNone(result)
        self.assertEqual(codes, [10], "必須由 OpenSSL 憑證驗證拒絕（expired）")
        self.assertFalse(sent)

    def test_real_tls_hostname_mismatch_rejected(self):
        result, error, codes, sent = self._real_tls_get("hostname_mismatch")
        self.assertIsNone(result)
        self.assertEqual(codes, [62], "必須由 OpenSSL 驗證主機名（check_hostname）")
        self.assertFalse(sent)

    # ---- r5 P3：framing header 硬拒絕（實際 parser ＋ fake TLS transport）----
    def _get_over_fake_tls(self, head: bytes, body: bytes = b"{}"):
        ctx = mock.Mock()
        ctx.wrap_bio.side_effect = lambda i, o, server_hostname=None: _FakeTLSSock(i, o)
        wire = _FakeScriptedSock([(0.0, head), (0.0, body)])
        with mock.patch.object(oauth.ssl, "create_default_context", return_value=ctx), \
                mock.patch.object(oauth.socket, "create_connection", return_value=wire):
            try:
                return oauth._pinned_https_get(IP, HOST, "/"), None
            except oauth.OauthError as exc:
                return None, exc

    def test_duplicate_empty_transfer_encoding_rejected(self):
        """r5 反例：`chunked` ＋ 重複空 TE——最後一個空值曾蓋掉前值而回 200。"""
        head = (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
                b"Transfer-Encoding: \r\nContent-Length: 2\r\n\r\n")
        result, error = self._get_over_fake_tls(head)
        self.assertIsNone(result, "重複空 TE 不得被值判斷放行")
        self.assertEqual(error.error, "invalid_request")
        self.assertEqual(error.status, 400)

    def test_transfer_encoding_presence_rejected(self):
        """單一 TE 欄位（不論值）一律拒絕：metadata 回應不需要任何 TE。"""
        for value in (b"chunked", b"identity", b""):
            head = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: " + value + b"\r\nContent-Length: 2\r\n\r\n"
            result, error = self._get_over_fake_tls(head)
            self.assertIsNone(result, f"TE={value!r} 應被拒")
            self.assertEqual(error.status, 400)

    def test_conflicting_duplicate_content_length_rejected(self):
        result, error = self._get_over_fake_tls(
            b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nContent-Length: 3\r\n\r\n")
        self.assertIsNone(result, "歧義的雙 Content-Length 不得放行")
        self.assertEqual(error.error, "invalid_request")

    def test_duplicate_identical_content_length_accepted(self):
        result, error = self._get_over_fake_tls(
            b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nContent-Length: 2\r\n\r\n")
        self.assertIsNone(error)
        self.assertEqual(result[2], b"{}")


if __name__ == "__main__":
    unittest.main()
