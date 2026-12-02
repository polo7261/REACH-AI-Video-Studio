"""M2C-05 r4：IAM／OAuth 交易的鎖順序靜態檢查。

契約（與 `reach_video/iam/service.py`、`reach_video/iam/oauth.py` 頂端的鎖順序表一致）：

    users → invitations → password_credentials → sessions
          → oauth_codes → oauth_grants → tokens（access/refresh）

規則：一個交易若同時碰到 `users` 與其他受保護表，則在第一個「鎖／寫」下游表
（FOR UPDATE / UPDATE / DELETE）之前，必須已經取得 `users` 該列的鎖
（`db.lock_user(...)` 或 `SELECT ... FOR UPDATE users`）。反向取得（先鎖下游、
再回頭要 users）會與 change_password × redeem 之類的交錯形成循環死鎖。

本測試以 AST 掃描（不需要資料庫），任何新增／修改交易函式都必須符合。
"""
from __future__ import annotations

import ast
import pathlib
import re
import unittest

IAM_DIR = pathlib.Path(__file__).resolve().parents[1] / "reach_video" / "iam"
MODULES = ("service.py", "oauth.py")

# 受保護表（users 必須最先鎖）
LOCKED_TABLES = (
    "users",
    "invitations",
    "password_credentials",
    "sessions",
    "oauth_codes",
    "oauth_grants",
    "access_tokens",
    "refresh_tokens",
)
# 模組頂端必須寫出這段鎖順序（避免文件與實作脫節）
LOCK_ORDER_DOC = "users → invitations → password_credentials → sessions"


def _sql_of(call: ast.Call) -> str | None:
    """回 `cur.execute(<常數字串>, …)` 的 SQL；不是常數 → None。"""
    if not isinstance(call.func, ast.Attribute) or call.func.attr != "execute":
        return None
    if not call.args:
        return None
    first = call.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def _is_lock_user(call: ast.Call) -> bool:
    name = call.func.id if isinstance(call.func, ast.Name) else getattr(call.func, "attr", "")
    return name == "lock_user"


def _mentions(sql: str, table: str) -> bool:
    return re.search(rf"\b{table}\b", sql, re.IGNORECASE) is not None


def _is_user_lock_sql(sql: str) -> bool:
    """SQL 本身取得／寫入 users：FOR UPDATE（不含 OF 別名）、LOCK TABLE、UPDATE/DELETE/INSERT。"""
    low = sql.lower()
    if not _mentions(sql, "users"):
        return False
    if "lock table" in low:
        return True
    if re.match(r"\s*(update|delete|insert)\b", low):
        return True
    return "for update" in low and not re.search(r"for\s+update\s+of\b", low)


def _is_downstream_lock_sql(sql: str) -> bool:
    """下游表上的鎖或既有列的寫入（UPDATE／DELETE／FOR UPDATE）；INSERT 新列不算。"""
    low = sql.lower()
    if not any(_mentions(sql, t) for t in LOCKED_TABLES if t != "users"):
        return False
    if re.match(r"\s*insert\b", low):
        return False
    return "for update" in low or bool(re.match(r"\s*(update|delete)\b", low))


def _branch_uses_caller_cursor(node: ast.AST, src: str) -> bool:
    """`if cur is not None:` 之類分支 → 該交易由呼叫端負責鎖順序，不列入本函式。"""
    if not isinstance(node, ast.If):
        return False
    return "cur" in (ast.get_source_segment(src, node.test) or "")


def _events(func: ast.FunctionDef, src: str) -> list[tuple[int, str, str]]:
    """回 (行號, 類別, SQL 或說明) 事件序列：user_lock / downstream / other。"""
    events: list[tuple[int, str, str]] = []

    def visit(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.If) and _branch_uses_caller_cursor(child, src):
                continue  # 呼叫端交易（cur 分支）：鎖順序由呼叫端負責
            if isinstance(child, ast.Call):
                if _is_lock_user(child):
                    events.append((child.lineno, "user_lock", "lock_user()"))
                else:
                    sql = _sql_of(child)
                    if sql is not None:
                        kind = ("user_lock" if _is_user_lock_sql(sql)
                                else "downstream" if _is_downstream_lock_sql(sql) else "other")
                        events.append((child.lineno, kind, sql))
                continue
            visit(child)

    visit(func)
    events.sort(key=lambda e: e[0])
    return events


def _is_entry_point(func: ast.FunctionDef) -> bool:
    """自開交易的入口：首參不是 cur（cur 分支＝沿用呼叫端交易）。"""
    args = func.args.args
    return not (args and args[0].arg == "cur")


class LockOrderTest(unittest.TestCase):
    """鎖順序靜態檢查。"""

    def _modules(self) -> dict[str, ast.Module]:
        mods = {}
        for name in MODULES:
            path = IAM_DIR / name
            mods[name] = ast.parse(path.read_text(encoding="utf-8"))
        return mods

    def test_modules_document_lock_order(self):
        """模組頂端必須寫出鎖順序表。"""
        for name in MODULES:
            doc = ast.get_docstring(self._modules()[name]) or ""
            self.assertIn(LOCK_ORDER_DOC, doc, f"{name} 頂端缺少鎖順序表")

    def test_no_downstream_lock_before_user_lock(self):
        """第一個下游鎖／寫之前必須已鎖 users。"""
        problems: list[str] = []
        for name, mod in self._modules().items():
            src = (IAM_DIR / name).read_text(encoding="utf-8")
            for func in mod.body:
                if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if not _is_entry_point(func):
                    continue
                events = _events(func, src)
                if not any(kind == "downstream" for _lineno, kind, _txt in events):
                    continue
                touches_users = any(
                    kind == "user_lock" or _mentions(txt, "users")
                    for _lineno, kind, txt in events
                )
                if not touches_users:
                    continue
                first_down = next((lineno for lineno, kind, _t in events if kind == "downstream"), None)
                first_user = next((lineno for lineno, kind, _t in events if kind == "user_lock"), None)
                if first_user is None or (first_down is not None and first_down < first_user):
                    detail = " ".join(next(txt for lineno, kind, txt in events
                                           if kind == "downstream" and lineno == first_down).split())[:70]
                    problems.append(
                        f"{name}:{func.name} 先鎖/寫下游表（{detail}）"
                        f"才取得 users 鎖（user_lock 行號={first_user}）")
        self.assertEqual(problems, [], "鎖順序違反：\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
