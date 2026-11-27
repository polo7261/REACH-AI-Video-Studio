"""Phase 1 命令：doctor / project / model / job（皆為既有 REST 端點的薄包裝）。"""
from __future__ import annotations

import re

from .. import __version__
from ..client import CliError, EXIT_USAGE

PID_RE = re.compile(r"[a-f0-9]{10}")
JID_RE = re.compile(r"[a-f0-9]{12}")


def _check_id(value: str, pattern: re.Pattern, label: str) -> str:
    if not pattern.fullmatch(value):
        raise CliError(f"{label} 格式不正確：{value!r}", EXIT_USAGE)
    return value


def doctor(client, args) -> dict:
    cfg = client.get("/api/config")
    providers = cfg.get("providers", [])
    missing = [p["id"] for p in providers if p.get("key_state") == "missing"]
    return {
        "cli_version": __version__,
        "base_url": client.base_url,
        "mode": getattr(client, "mode", None),
        "profile": getattr(client, "profile", None),
        "reachable": True,
        "server_time": cfg.get("server_time"),
        "providers": len(providers),
        "providers_missing_key": missing,
    }


def project_list(client, args) -> dict:
    data = client.get("/api/projects")
    return {"projects": data.get("projects", []), "jobs": len(data.get("jobs", []))}


def project_get(client, args) -> dict:
    pid = _check_id(args.project_id, PID_RE, "project id")
    return client.get(f"/api/projects/{pid}")


def project_create(client, args) -> dict:
    idea = args.idea.strip()
    if not idea:
        raise CliError("--idea 不可為空", EXIT_USAGE)
    body = {"idea": idea, "duration": args.duration, "ratio": args.ratio, "style": args.style}
    if args.title:
        body["title"] = args.title
    if args.dry_run:
        return {"dry_run": True, "would_post": "/api/projects", "body": body}
    return client.post("/api/projects", body)


def model_list(client, args) -> dict:
    cfg = client.get("/api/config")
    rows = []
    for p in cfg.get("providers", []):
        if args.provider and p["id"] != args.provider:
            continue
        rows.append(
            {
                "provider": p["id"],
                "protocol": p.get("kind"),
                "scope": p.get("scope"),
                "key_state": p.get("key_state"),
                "models": p.get("models"),
            }
        )
    return {"providers": rows, "routing": cfg.get("routing")}


def job_get(client, args) -> dict:
    jid = _check_id(args.job_id, JID_RE, "job id")
    return client.get(f"/api/jobs/{jid}")
