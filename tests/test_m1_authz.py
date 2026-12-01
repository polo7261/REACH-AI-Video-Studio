"""M1-2：Application Service 授權層（authz）與「services 只經 authz.authorize」掃描。"""
import ast
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class AuthzUnitTest(unittest.TestCase):
    """authz.authorize 單元（mock workspace.authorize，不需 DB）。"""

    def test_allowlist_excludes_workspace_returns_404(self):
        from reach_video import workspace
        from reach_video.services import authz
        p = authz.Principal(user_id=1, workspace_allowlist=frozenset({"w_a"}))
        with self.assertRaises(workspace.AuthzError) as cm:
            authz.authorize(p, "read", "w_b")
        self.assertEqual(cm.exception.status, 404)

    def test_allowlist_none_delegates_to_workspace(self):
        from reach_video import workspace
        from reach_video.services import authz
        p = authz.Principal(user_id=1)
        with mock.patch.object(workspace, "authorize") as m:
            authz.authorize(p, "read", "w_x")
        m.assert_called_once_with("read", "w_x", 1)

    def test_allowlist_contains_workspace_delegates(self):
        from reach_video import workspace
        from reach_video.services import authz
        p = authz.Principal(user_id=7, workspace_allowlist=frozenset({"w_x"}))
        with mock.patch.object(workspace, "authorize") as m:
            authz.authorize(p, "write", "w_x")
        m.assert_called_once_with("write", "w_x", 7)

    def test_principal_from_user_has_none_allowlist(self):
        from reach_video.services import authz
        p = authz.principal_from_user({"id": 42})
        self.assertEqual(p.user_id, 42)
        self.assertIsNone(p.workspace_allowlist)
        self.assertIsNone(p.token_id)


def _service_sources():
    root = ROOT / "reach_video" / "services"
    return [p for p in sorted(root.glob("*.py")) if p.name != "authz.py"]


def _workspace_aliases(source: str) -> set[str]:
    tree = ast.parse(source)
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "reach_video":
            for a in node.names:
                if a.name == "workspace":
                    out.add(a.asname or a.name)
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "reach_video.workspace":
                    out.add(a.asname or a.name)
    return out


def _calls_authorize(source: str, aliases: set[str]) -> bool:
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "authorize":
            if isinstance(node.value, ast.Name) and node.value.id in aliases:
                return True
    return False


class ServicesAuthorizeScanTest(unittest.TestCase):
    """§5.1：services/ 內除 authz.py 外不得直接呼叫 workspace.authorize。"""

    def test_services_only_use_authz_authorize(self):
        for path in _service_sources():
            src = path.read_text(encoding="utf-8")
            aliases = _workspace_aliases(src)
            self.assertFalse(
                _calls_authorize(src, aliases),
                f"{path.name} 直接呼叫 workspace.authorize，須經 services.authz.authorize")


if __name__ == "__main__":
    unittest.main()
