"""PostgreSQL 連線與 migration（每次呼叫短連線；單機規模足夠，無連線池相依）。"""
from __future__ import annotations

import functools
import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

MIGRATIONS = Path(__file__).parent / "migrations"


class DbNotConfigured(RuntimeError):
    pass


# STAB-01：資料庫連不上時 5 秒內失敗，避免請求執行緒卡住拖垮全站
CONNECT_TIMEOUT = int(os.environ.get("REACH_DB_CONNECT_TIMEOUT") or 5)


def url() -> str:
    value = os.environ.get("DATABASE_URL", "").strip()
    if not value:
        raise DbNotConfigured("DATABASE_URL 未設定")
    return value


def configured() -> bool:
    return bool(os.environ.get("DATABASE_URL", "").strip())


def lock_user(cur, user_id: int) -> dict | None:
    """鎖 users 該列並回傳（r3 M2C-01/05 統一序列化起點）。

    凡「發放」或「撤銷」某使用者 OAuth 憑證的交易，第一步一律先取此鎖，再碰
    code／pending／grant／token；鎖順序固定 **user → code → grant → token**，
    使 exchange 與 revoke_grant／update_user／create_reset／change_password 全部
    在同一序列化點排隊，不出現 code→user 反向等待（死鎖）。
    """
    cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (user_id,))
    return cur.fetchone()


def holds_user_lock(reason: str):
    """標記：此 helper 只在「呼叫端已持 users 鎖」的交易內執行。

    r5（M2C-05）：鎖順序靜態掃描需要一個**明確**的呼叫端前置條件，不能靠
    「有 cur 參數就跳過」猜。帶此標記的函式會被掃描器略過（但 reason 必填，
    讓契約可被人工審查）；未標記卻寫入帶 users FK 的表者一律視為違規。

    reason 應說明為何呼叫端已持鎖（或該列不涉及既有 users 列）。
    """
    def deco(fn):
        fn.__iam_holds_user_lock__ = reason
        return fn

    return deco



@contextmanager
def tx():
    """交易：正常結束 commit，例外 rollback。"""
    with psycopg.connect(url(), row_factory=dict_row, connect_timeout=CONNECT_TIMEOUT) as conn:
        with conn.cursor() as cur:
            yield cur


RETRYABLE_TX = (psycopg.errors.DeadlockDetected, psycopg.errors.SerializationFailure)
TX_ATTEMPTS = 2  # 首次＋一次有界重試

_TX_ATTEMPT_COUNT: dict[str, int] = {}  # 測試用：函式名 → 交易嘗試次數（含成功那次）


def tx_attempts(name: str) -> int:
    """測試用：某個 retriable_tx 函式目前的交易嘗試次數。

    「不應發生死鎖」的交錯測試可據此斷言嘗試次數 == 1——重試掩蓋過的 deadlock
    會讓次數 > 1（r4 M2C-05）。
    """
    return _TX_ATTEMPT_COUNT.get(name, 0)


def reset_tx_attempts() -> None:
    """測試用：歸零交易嘗試計數。"""
    _TX_ATTEMPT_COUNT.clear()


def retriable_tx(fn):
    """自開交易的頂層入口：PG 死鎖／序列化失敗時重跑一次（M2C-01/05 r3）。

    tx() 每次取新連線，重跑即為全新交易。只重試 serialization 類衝突；其餘例外原樣
    上拋，由 HTTP 層回 503（不得把 DB 例外文字回給前端）。
    僅可用於「自己開 tx()」的函式；接收 cur 沿用呼叫者交易者不得套用（否則會在
    已 abort 的交易內重跑）。
    """

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        for attempt in range(TX_ATTEMPTS):
            _TX_ATTEMPT_COUNT[fn.__name__] = _TX_ATTEMPT_COUNT.get(fn.__name__, 0) + 1
            try:
                return fn(*args, **kwargs)
            except RETRYABLE_TX:
                if attempt + 1 >= TX_ATTEMPTS:
                    raise

    return wrapper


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
