"""M2C-05 r5：IAM／OAuth 交易的鎖順序靜態掃描（全部 `reach_video/iam/*.py`）。

契約（與 `reach_video/iam/service.py`、`oauth.py` 頂端的鎖順序表一致）：

    users → invitations → password_credentials → sessions
          → oauth_codes → oauth_grants → tokens（access/refresh）

規則：

1. 寫入「帶 users FK 的表」（audit_logs、sessions、access_tokens、refresh_tokens、
   oauth_codes、oauth_grants、oauth_pending、user_identities、invitations、
   password_credentials、workspaces、workspace_members）或鎖住這些表列，
   之前必須先取得 `users` 該列的鎖（`db.lock_user(...)` 或鎖 users 的 SQL）。
2. 反向取得（先鎖下游表、再回頭要 users）→ 違規。
3. 呼叫端已持鎖的 helper，必須以 `@db.holds_user_lock("理由")` **明確宣告**
   （reason 必填）；掃描器據此略過該 helper，不再靠「有 cur 參數就跳過」猜。
4. 動態 SQL（非常數）無法靜態驗證 → 必須以同一標記宣告契約，否則視為違規。

本測試以 AST 掃描（不需要資料庫）。
"""
from __future__ import annotations

import ast
import pathlib
import re
import unittest

IAM_DIR = pathlib.Path(__file__).resolve().parents[1] / "reach_video" / "iam"
MODULES = sorted(p.name for p in IAM_DIR.glob("*.py") if p.name != "__init__.py")

# 模組頂端必須寫出這段鎖順序（避免文件與實作脫節）
LOCK_ORDER_DOC = "users → invitations → password_credentials → sessions"

# 帶 users FK 的表：寫入／鎖定這些表會牽涉 users（FK 鎖或行鎖）
USERS_FK_TABLES = (
    "audit_logs",
    "sessions",
    "access_tokens",
    "refresh_tokens",
    "oauth_codes",
    "oauth_grants",
    "oauth_pending",
    "user_identities",
    "invitations",
    "password_credentials",
    "workspaces",
    "workspace_members",
)

# 明確例外（附理由）：非使用者資料的交易
EXEMPT = {
    ("db.py", "migrate"): "migration DDL／schema 版本記錄，不涉及使用者資料",
}

MARK_ATTR = "__iam_holds_user_lock__"


def _mentions(sql: str, table: str) -> bool:
    return re.search(rf"\b{table}\b", sql, re.IGNORECASE) is not None


def _users_aliases(sql: str) -> set[str]:
    """FROM/JOIN users 的別名（FOR ... OF <alias> 判斷用）。"""
    aliases = {"users"}
    for m in re.finditer(r"\b(?:from|join)\s+users\s+(?:as\s+)?(\w+)", sql, re.IGNORECASE):
        aliases.add(m.group(1).lower())
    return aliases


def _locking_clause(sql: str) -> tuple[str, set[str]] | None:
    """回 ('for update'|'for share'|'for key share', OF 的別名集合)；無鎖子句 → None。"""
    low = sql.lower()
    m = re.search(r"for\s+(update|share|key\s+share)\s*(?:of\s+([\w,\s]+?))?(?:\s|$|;)", low)
    if not m:
        return None
    of = m.group(2) or ""
    names = {a for a in re.split(r"[,\s]+", of) if a}
    return m.group(1), names


def _is_users_lock_sql(sql: str) -> bool:
    """SQL 是否取得 users 的列鎖（FOR UPDATE/SHARE/KEY SHARE、LOCK TABLE users）。"""
    low = sql.lower()
    if not _mentions(sql, "users"):
        return False
    if "lock table" in low:
        return True
    clause = _locking_clause(sql)
    if clause is None:
        return False
    _kind, names = clause
    if not names:
        return True  # 無 OF → 鎖所有表（含 users）
    return bool(names & _users_aliases(sql))


def _is_downstream_sql(sql: str) -> bool:
    """寫入或鎖住「帶 users FK 的表」（users 本身不算下游）。"""
    low = sql.lower()
    if re.match(r"\s*(insert|update|delete)\b", low):
        return any(_mentions(sql, t) for t in USERS_FK_TABLES)
    clause = _locking_clause(sql)
    if clause is None:
        return False
    if _is_users_lock_sql(sql):
        return False
    return any(_mentions(sql, t) for t in USERS_FK_TABLES)


class FuncInfo:
    """單一函式的掃描結果。"""

    def __init__(self, module: str, func: ast.FunctionDef, src: str):
        self.module = module
        self.name = func.name
        self.lineno = func.lineno
        self.marked_reason: str | None = None
        self.has_dynamic_sql = False
        self.own_downstream: list[tuple[int, str]] = []   # (行號, SQL 摘要)
        self.own_user_lock: list[int] = []                # 行號
        self.calls: set[str] = set()
        self._scan(func, src)

    # -- 掃描 --
    def _scan(self, func: ast.FunctionDef, src: str) -> None:
        for dec in func.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            name = getattr(target, "attr", getattr(target, "id", ""))
            if name == "holds_user_lock":
                reason = ""
                if isinstance(dec, ast.Call) and dec.args:
                    arg = dec.args[0]
                    reason = arg.value if isinstance(arg, ast.Constant) else ""
                self.marked_reason = reason if isinstance(reason, str) else ""
        for node in ast.walk(func):
            if not isinstance(node, ast.Call):
                continue
            fname = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if fname == "execute":
                sql = self._sql_of(node)
                if sql is None:
                    self.has_dynamic_sql = True
                    continue
                if _is_users_lock_sql(sql):
                    self.own_user_lock.append(node.lineno)
                elif _is_downstream_sql(sql):
                    self.own_downstream.append((node.lineno, " ".join(sql.split())[:70]))
            elif fname == "lock_user":
                self.own_user_lock.append(node.lineno)
            elif fname:
                self.calls.add(fname)

    @staticmethod
    def _sql_of(call: ast.Call) -> str | None:
        if not call.args:
            return None
        first = call.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            return first.value
        return None


def _analyze(path: pathlib.Path) -> dict[str, FuncInfo]:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    out: dict[str, FuncInfo] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            out[node.name] = FuncInfo(path.name, node, src)
    return out


def _acquires_user_lock(name: str, funcs: dict[str, FuncInfo], seen: set[str] | None = None) -> bool:
    """函式（含其呼叫的 helper）是否會取得 users 鎖。"""
    seen = seen or set()
    if name in seen or name not in funcs:
        return False
    seen.add(name)
    info = funcs[name]
    if info.own_user_lock:
        return True
    return any(_acquires_user_lock(c, funcs, seen) for c in info.calls)


def _violations(module: str, funcs: dict[str, FuncInfo]) -> list[str]:
    """回該模組的鎖順序違規清單。"""
    problems: list[str] = []
    for name, info in funcs.items():
        if (module, name) in EXEMPT:
            continue
        if info.marked_reason is not None:
            if not info.marked_reason.strip():
                problems.append(f"{module}:{name} 的 @db.holds_user_lock 缺少理由")
            continue  # 明確宣告「呼叫端已持鎖」→ 略過（契約由人審）
        # 使用者鎖：自身取得，或經由 helper 取得
        user_lock_lines = list(info.own_user_lock)
        for c in info.calls:
            if c in funcs and _acquires_user_lock(c, funcs):
                user_lock_lines.append(info.lineno)
        if info.has_dynamic_sql:
            problems.append(
                f"{module}:{name} 使用動態 SQL，無法靜態驗證鎖順序"
                "（須以 @db.holds_user_lock 宣告契約）")
        if not info.own_downstream:
            continue
        first_down = min(lineno for lineno, _ in info.own_downstream)
        if not user_lock_lines:
            detail = next(t for lineno, t in info.own_downstream if lineno == first_down)
            problems.append(
                f"{module}:{name} 未先鎖 users 即寫入／鎖定帶 users FK 的表（{detail}）")
        elif min(user_lock_lines) > first_down:
            detail = next(t for lineno, t in info.own_downstream if lineno == first_down)
            problems.append(
                f"{module}:{name} 先寫入／鎖定下游表（{detail}）才取得 users 鎖"
                f"（users 鎖行號={min(user_lock_lines)}）")
    return problems


class LockOrderTest(unittest.TestCase):
    """鎖順序靜態檢查（全部 reach_video/iam/*.py）。"""

    def test_modules_document_lock_order(self):
        """service.py／oauth.py 頂端必須寫出鎖順序表。"""
        for name in ("service.py", "oauth.py"):
            doc = ast.get_docstring(ast.parse((IAM_DIR / name).read_text(encoding="utf-8"))) or ""
            self.assertIn(LOCK_ORDER_DOC, doc, f"{name} 頂端缺少鎖順序表")

    def test_no_downstream_lock_before_user_lock(self):
        """所有 iam 模組：寫入帶 users FK 的表前必須先鎖 users（或有明確契約標記）。"""
        problems: list[str] = []
        for name in MODULES:
            funcs = _analyze(IAM_DIR / name)
            problems.extend(_violations(name, funcs))
        self.assertEqual(problems, [], "鎖順序違反：\n" + "\n".join(problems))

    def test_scanner_catches_reverse_order(self):
        """反例：掃描器確實能攔截「先鎖下游表才鎖 users」。"""
        src = (
            "def bad(cur, user_id):\n"
            "    cur.execute('SELECT * FROM oauth_codes WHERE id = %s FOR UPDATE')\n"
            "    cur.execute('UPDATE access_tokens SET revoked_at = now()')\n"
            "    db.lock_user(cur, user_id)\n"
        )
        tree = ast.parse(src)
        funcs = {"bad": FuncInfo("synthetic.py", tree.body[0], src)}
        problems = _violations("synthetic.py", funcs)
        self.assertTrue(problems, "掃描器未攔截反向鎖順序")
        self.assertIn("bad", problems[0])

    def test_scanner_catches_missing_user_lock(self):
        """反例：掃描器能攔截「完全沒有 users 鎖就寫入帶 users FK 的表」。"""
        src = (
            "def worse(cur):\n"
            "    cur.execute('DELETE FROM sessions WHERE id = %s')\n"
        )
        tree = ast.parse(src)
        funcs = {"worse": FuncInfo("synthetic.py", tree.body[0], src)}
        problems = _violations("synthetic.py", funcs)
        self.assertTrue(problems, "掃描器未攔截缺少 users 鎖")
        self.assertIn("sessions", problems[0])

    def test_scanner_catches_dynamic_sql_without_contract(self):
        """反例：動態 SQL 未宣告契約 → 視為違規。"""
        src = (
            "def dyn(cur, sql):\n"
            "    cur.execute(sql)\n"
        )
        tree = ast.parse(src)
        funcs = {"dyn": FuncInfo("synthetic.py", tree.body[0], src)}
        problems = _violations("synthetic.py", funcs)
        self.assertTrue(problems, "掃描器未攔截未宣告契約的動態 SQL")
        self.assertIn("動態 SQL", problems[0])


if __name__ == "__main__":
    unittest.main()
