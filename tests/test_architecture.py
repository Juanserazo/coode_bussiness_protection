"""Protect compile-time dependency direction in the portal."""
import ast
from pathlib import Path


def test_core_does_not_import_frameworks_or_infrastructure():
    root = Path(__file__).resolve().parents[1] / "coode_portal"
    framework_modules = {"fastapi", "starlette", "sqlalchemy", "httpx", "dns", "authlib", "reportlab", "pypdf", "pydantic"}
    for layer in ("domain", "application"):
        for path in (root / layer).glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    imports = [node.module or ""] + [alias.name for alias in node.names]
                else:
                    continue
                for module in imports:
                    assert set(module.split(".")).isdisjoint(framework_modules | {"infrastructure"}), (path, module)
                    if layer == "domain":
                        assert "application" not in module.split("."), (path, module)


def test_http_adapter_does_not_import_outbound_adapters():
    root = Path(__file__).resolve().parents[1] / "coode_portal/infrastructure/http"
    outbound = {"sqlalchemy", "authlib", "network", "persistence", "bootstrap", "oidc_provider"}
    for path in root.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""] + [alias.name for alias in node.names]
            else:
                continue
            assert all(set(module.split(".")).isdisjoint(outbound) for module in modules), path
