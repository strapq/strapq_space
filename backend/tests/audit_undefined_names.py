"""
Star-import-aware undefined-name audit.

Imports every module under routers/ and services/ (so `from x import *` names
are resolved via the real module globals), then walks the AST and reports any
Name loaded that is not: a module global, a builtin, or bound anywhere in the
module (args, assignments, imports, comprehension vars, except-as, etc.).

Usage (from backend/):  python tests/audit_undefined_names.py
Exit code 1 if anything is found.
"""
import ast
import builtins
import importlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PACKAGES = ("routers", "services")


def _bound_names(tree: ast.AST) -> set[str]:
    bound: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bound.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bound.update(node.names)
        elif isinstance(node, ast.MatchAs) and node.name:
            bound.add(node.name)
    return bound


def audit() -> list[str]:
    problems: list[str] = []
    builtin_names = set(dir(builtins)) | {"__file__", "__name__", "__doc__"}
    for pkg in PACKAGES:
        for path in sorted((ROOT / pkg).rglob("*.py")):
            rel = path.relative_to(ROOT)
            modname = ".".join(rel.with_suffix("").parts)
            if modname.endswith("__init__"):
                modname = modname.rsplit(".", 1)[0]
            try:
                mod = importlib.import_module(modname)
            except Exception as e:  # import failure is itself a finding
                problems.append(f"{rel}: IMPORT FAILED: {type(e).__name__}: {e}")
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(rel))
            known = set(vars(mod)) | builtin_names | _bound_names(tree)
            seen: set[tuple[str, int]] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in known:
                    key = (node.id, node.lineno)
                    if key not in seen:
                        seen.add(key)
                        problems.append(f"{rel}:{node.lineno}: undefined name '{node.id}'")
    return problems


if __name__ == "__main__":
    found = audit()
    print("\n".join(found) if found else "OK: no undefined names")
    sys.exit(1 if found else 0)
