"""連線 profile：單機版（本機）與 Server 版（內網）共用同一個 CLI。

設定檔只存 URL 與「token 的環境變數名稱」，不存任何金鑰明文。
解析順序：--base-url > REACH_BASE_URL > --profile / 現用 profile > 單機預設。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

from .client import CliError, DEFAULT_BASE_URL, EXIT_USAGE

NAME_RE = re.compile(r"[A-Za-z0-9_-]{1,32}")
ENV_RE = re.compile(r"[A-Z_][A-Z0-9_]*")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def config_path() -> Path:
    override = os.environ.get("REACH_CLI_CONFIG")
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "reach-video" / "config.json"


def load() -> dict:
    try:
        data = json.loads(config_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"active": None, "profiles": {}}
    except (ValueError, OSError) as exc:
        raise CliError(f"設定檔無法讀取：{exc}", EXIT_USAGE) from None
    if not isinstance(data, dict) or not isinstance(data.get("profiles", {}), dict):
        raise CliError("設定檔格式不正確（需為含 profiles 物件的 JSON）", EXIT_USAGE)
    data.setdefault("profiles", {})
    return data


def save(data: dict) -> None:
    path = config_path()
    tmp = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        raise CliError(f"設定檔無法寫入：{exc}", EXIT_USAGE) from None


def check_url(url: str) -> str:
    """只接受 http(s)://host[:port][/path]；不得含帳密、query、fragment（避免把秘密存進設定或輸出）。"""
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        raise CliError(f"URL 不正確：{url!r}", EXIT_USAGE) from None
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise CliError(f"URL 不正確：{url!r}", EXIT_USAGE)
    if parsed.username or parsed.password or parsed.query or parsed.fragment or port == 0:
        raise CliError("URL 不可含帳密、query 或 fragment；token 請用 --token-env 指定的環境變數", EXIT_USAGE)
    return url


def mode_for(url: str) -> str:
    return "local" if (urlparse(url).hostname or "") in LOOPBACK else "server"


def resolve(flag_url: str | None, profile_name: str | None) -> dict:
    """回傳 {base_url, token_env, profile, mode}。"""
    if flag_url:
        check_url(flag_url)
        return {"base_url": flag_url, "token_env": "REACH_TOKEN", "profile": None, "mode": mode_for(flag_url)}
    env_url = os.environ.get("REACH_BASE_URL")
    if env_url:
        check_url(env_url)
        return {"base_url": env_url, "token_env": "REACH_TOKEN", "profile": None, "mode": mode_for(env_url)}
    cfg = load()
    name = profile_name or os.environ.get("REACH_PROFILE") or cfg.get("active")
    if name:
        prof = cfg["profiles"].get(name)
        if not prof:
            raise CliError(f"找不到 profile：{name}", EXIT_USAGE)
        check_url(prof.get("url", ""))
        return {
            "base_url": prof["url"],
            "token_env": prof.get("token_env") or "REACH_TOKEN",
            "profile": name,
            "mode": mode_for(prof["url"]),
        }
    return {"base_url": DEFAULT_BASE_URL, "token_env": "REACH_TOKEN", "profile": None, "mode": "local"}


def add(name: str, url: str, token_env: str) -> dict:
    if not NAME_RE.fullmatch(name):
        raise CliError("profile 名稱僅限英數、底線、連字號（≤32）", EXIT_USAGE)
    check_url(url)
    if not ENV_RE.fullmatch(token_env):
        raise CliError("--token-env 必須是環境變數名稱（例如 REACH_TOKEN），不要直接貼金鑰", EXIT_USAGE)
    cfg = load()
    cfg["profiles"][name] = {"url": url.rstrip("/"), "token_env": token_env}
    cfg["active"] = cfg.get("active") or name
    save(cfg)
    return {"profile": name, "url": url.rstrip("/"), "mode": mode_for(url), "active": cfg["active"]}


def use(name: str) -> dict:
    cfg = load()
    if name not in cfg["profiles"]:
        raise CliError(f"找不到 profile：{name}", EXIT_USAGE)
    cfg["active"] = name
    save(cfg)
    return {"active": name}


def remove(name: str) -> dict:
    cfg = load()
    if cfg["profiles"].pop(name, None) is None:
        raise CliError(f"找不到 profile：{name}", EXIT_USAGE)
    if cfg.get("active") == name:
        cfg["active"] = None
    save(cfg)
    return {"removed": name, "active": cfg["active"]}


def listing() -> dict:
    cfg = load()
    rows = [
        {"profile": n, "url": p["url"], "mode": mode_for(p["url"]), "token_env": p.get("token_env"), "active": n == cfg.get("active")}
        for n, p in sorted(cfg["profiles"].items())
    ]
    return {"profiles": rows, "default": DEFAULT_BASE_URL, "config_path": str(config_path())}
