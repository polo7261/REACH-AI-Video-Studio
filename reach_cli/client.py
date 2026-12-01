"""REST client：stdlib only，逾時、錯誤分類、不記錄任何金鑰。"""
from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request

_REDACTED = "***"

DEFAULT_BASE_URL = "http://127.0.0.1:35350"
DEFAULT_TIMEOUT = 30.0

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_CONNECT, EXIT_NOT_FOUND, EXIT_SERVER, EXIT_TIMEOUT = 0, 1, 2, 3, 4, 5, 6


class CliError(Exception):
    def __init__(self, message: str, code: int = EXIT_ERROR, status: int | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """不跟隨 redirect，避免 Authorization 被帶到其他網域。"""

    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class Client:
    def __init__(self, base_url: str = DEFAULT_BASE_URL, timeout: float = DEFAULT_TIMEOUT, token: str = ""):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._token = token
        self.cookie = ""  # login 後由 Set-Cookie 捕捉（reach token 管理用；不記錄到輸出）

    def request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
        headers = {"Accept": "application/json", "X-Requested-With": "fetch"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if self.cookie:
            headers["Cookie"] = self.cookie
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with _OPENER.open(req, timeout=self.timeout) as resp:
                sc = resp.headers.get("Set-Cookie", "")
                if sc:
                    self.cookie = sc.split(";")[0]
                return self._parse(resp.read())
        except urllib.error.HTTPError as exc:
            try:
                payload = self._parse(exc.read(), strict=False)
            finally:
                exc.close()
            message = self._redact(str(payload.get("error") or f"HTTP {exc.code}"))
            code = EXIT_NOT_FOUND if exc.code == 404 else EXIT_SERVER if exc.code >= 500 else EXIT_ERROR
            raise CliError(message, code, exc.code) from None
        except (ConnectionError, http.client.HTTPException) as exc:
            # 連線建立後被中斷：POST 時無法確定伺服器是否已處理，Agent 應先查詢再決定是否重送
            raise CliError(self._redact(f"連線中斷：{type(exc).__name__}（請求可能已被處理，重送前先查詢狀態）"), EXIT_CONNECT) from None
        except TimeoutError:
            raise CliError(f"請求逾時（{self.timeout:g}s）", EXIT_TIMEOUT) from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise CliError(f"請求逾時（{self.timeout:g}s）", EXIT_TIMEOUT) from None
            raise CliError(self._redact(f"無法連線 {self.base_url}：{exc.reason}"), EXIT_CONNECT) from None

    def _redact(self, text: str) -> str:
        return text.replace(self._token, _REDACTED) if self._token else text

    @staticmethod
    def _parse(raw: bytes, strict: bool = True) -> dict:
        try:
            value = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            if strict:
                raise CliError("伺服器回應不是 JSON", EXIT_SERVER) from None
            return {}
        return value if isinstance(value, dict) else {"data": value}

    def get(self, path: str) -> dict:
        return self.request("GET", path)

    def post(self, path: str, body: dict) -> dict:
        return self.request("POST", path, body)

    def put(self, path: str, body: dict) -> dict:
        return self.request("PUT", path, body)
