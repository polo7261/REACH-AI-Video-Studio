"""PostgreSQL 連線與 migration（每次呼叫短連線；單機規模足夠，無連線池相依）。"""
from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

MIGRATIONS = Path(__file__).parent / "migrations"


class DbNotConfigured(RuntimeError):
    pass


def url() -> str:
    value = os.environ.get("DATABASE_URL", "").strip()
    if not value:
        raise DbNotConfigured("DATABASE_URL 未設定")
    return value


def configured() -> bool:
    return bool(os.environ.get("DATABASE_URL", "").strip())


@contextmanager
def tx():
    """交易：正常結束 commit，例外 rollback。"""
    with psycopg.connect(url(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            yield cur


def migrate() -> list[str]:
    """依檔名順序套用尚未執行的 migration，回傳本次套用清單。"""
    applied: list[str] = []
    with psycopg.connect(url(), row_factory=dict_row) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.name in done:
                continue
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            applied.append(path.name)
    return applied
