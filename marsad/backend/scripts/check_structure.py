from __future__ import annotations

import ast
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"

# app/ holds shared/ (infrastructure, no business rules), features/ (one vertical slice each) and
# the composition root: the files that wire features together.
COMPOSITION_ROOT = {"__init__.py", "main.py", "ticker.py", "cli.py"}
TOP_FOLDERS = {"shared", "features"}
LAYERS = {
    "models",
    "dto",
    "enums",
    "validators",
    "repositories",
    "services",
    "controllers",
    "routes",
    "dependencies",
    "exceptions",
    "jobs",
}
SUB_FEATURES = {"proctoring": {"clips"}, "reporting": {"workspace"}}
# Session calls that read or write rows: they belong in repositories.
QUERY_CALLS = {
    "execute",
    "scalar",
    "scalars",
    "get",
    "add",
    "add_all",
    "delete",
    "flush",
    "merge",
    "refresh",
}
# Ending the transaction belongs to whoever owns the unit of work: a service or a job.
TRANSACTION_CALLS = {"commit", "rollback"}
NO_IO_IMPORTS = ("sqlalchemy", "httpx", "fastapi", "app.shared.database")
# shared/ imports no feature, except these three, and only through a feature's public surface:
# who is calling (principal resolution), what they may see (the scoping query), and the registry
# of every model that Alembic reads.
SHARED_MAY_IMPORT_FEATURES = {
    "app.shared.middleware.authenticate",
    "app.shared.middleware.authorize",
    "app.shared.models_registry",
}

EXEMPT = {
    ("deep import", "app.features.absence_automation.repositories.automation_state_repository"),
}


def module_name(path: Path) -> str:
    parts = list(path.relative_to(APP.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def check_layout(problems: list[str]) -> None:
    for entry in APP.iterdir():
        if entry.name == "__pycache__":
            continue
        if entry.is_dir() and entry.name not in TOP_FOLDERS:
            problems.append(f"app/{entry.name}/: only shared/ and features/ belong here")
        if entry.is_file() and entry.suffix == ".py" and entry.name not in COMPOSITION_ROOT:
            problems.append(f"app/{entry.name}: not part of the composition root")
    for feature in (APP / "features").iterdir():
        if feature.is_dir() and feature.name != "__pycache__":
            check_feature(feature, SUB_FEATURES.get(feature.name, set()), problems)


def check_feature(folder: Path, sub_features: set[str], problems: list[str]) -> None:
    where = folder.relative_to(APP.parent).as_posix()
    if not (folder / "__init__.py").is_file():
        problems.append(f"{where}/: a feature is a package (no __init__.py)")
    for entry in folder.iterdir():
        if entry.name in {"__init__.py", "__pycache__"}:
            continue
        if entry.is_file():
            problems.append(f"{where}/{entry.name}: a loose file at the feature's root")
        elif entry.name in sub_features:
            check_feature(entry, set(), problems)
        elif entry.name not in LAYERS:
            problems.append(f"{where}/{entry.name}/: not a layer folder")
        elif not (entry / "__init__.py").is_file():
            problems.append(f"{where}/{entry.name}/: a layer folder is a package (no __init__.py)")


def is_route_table_statement(node: ast.stmt) -> bool:
    if isinstance(node, ast.Import | ast.ImportFrom):
        return True
    if isinstance(node, ast.AnnAssign | ast.Assign):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if all(isinstance(t, ast.Name) and t.id.isupper() for t in targets):
            return True
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return True
    if isinstance(node, ast.Assign):
        if any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            return True
        value = node.value
        return (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id == "APIRouter"
        )
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Attribute)
        and isinstance(node.value.func.value, ast.Name)
        and node.value.func.attr in {"add_api_route", "add_api_websocket_route", "include_router"}
    )


def session_calls(tree: ast.AST) -> list[tuple[str, int]]:
    """Every `session.<call>(...)`: the call's name and its line."""
    found = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "session"
        ):
            found.append((node.func.attr, node.lineno))
    return found


def select_calls(tree: ast.AST) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "select"
    ]


def check_imports_and_calls(problems: list[str]) -> None:
    for path in sorted(APP.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        module = module_name(path)
        parts = module.split(".")
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

        def breach(kind: str, detail: str, module: str = module) -> None:
            if (kind, module) not in EXEMPT:
                problems.append(f"{module}: {kind}: {detail}")

        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or not node.module:
                continue
            target = node.module
            if module.startswith("app.shared") and target.startswith("app.features"):
                if module not in SHARED_MAY_IMPORT_FEATURES:
                    breach("shared imports a feature", target)
                elif target != ".".join(target.split(".")[:3]):
                    breach("shared imports a feature's internals", target)
            if module.startswith("app.features.") and target.startswith("app.features."):
                other = target.split(".")[2]
                if other != parts[2] and target != f"app.features.{other}":
                    breach("deep import", f"{target} (import from app.features.{other})")
            if "services" in parts and target.split(".")[0] == "fastapi":
                breach("a service imports FastAPI", target)
            if "validators" in parts and target.startswith(NO_IO_IMPORTS):
                breach("a validator does I/O", target)
            if "controllers" in parts and ".repositories" in f"{target}.":
                breach("a controller imports a repository", target)

        if not module.startswith("app.features."):
            continue
        calls = session_calls(tree)
        if "repositories" in parts:
            for call, line in calls:
                if call in TRANSACTION_CALLS:
                    breach(
                        "a repository ends the transaction", f"session.{call}(...) at line {line}"
                    )
            continue
        for line in select_calls(tree):
            breach("query outside a repository", f"select(...) at line {line}")
        for call, line in calls:
            if call in QUERY_CALLS:
                breach("query outside a repository", f"session.{call}(...) at line {line}")
            elif call in TRANSACTION_CALLS and "controllers" in parts:
                breach("a controller ends the transaction", f"session.{call}(...) at line {line}")
        if "routes" in parts:
            for node in tree.body:
                if not is_route_table_statement(node):
                    breach("logic in a route table", f"line {node.lineno}")


def main() -> int:
    problems: list[str] = []
    check_layout(problems)
    check_imports_and_calls(problems)
    for problem in problems:
        print(problem)
    print(f"backend structure: {'OK' if not problems else f'{len(problems)} problem(s)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
