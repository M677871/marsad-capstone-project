"""Check that the backend still follows docs/ARCHITECTURE_STANDARD.md (the layered features).

    python scripts/check_structure.py        (run from marsad/backend)

It reads the source only: nothing is imported, run or connected to. Every breach is printed, and
the exit code is 1 if there is any.

1. `app/` holds the composition root only, beside `core/` and `features/`.
2. A feature (and a sub-feature) holds `__init__.py` and layer folders only, each a package.
3. Core never imports a feature.
4. A feature reaches another feature only through that feature's package (`app.features.x`).
5. Routes run no queries. A route may still commit or roll back: the transaction boundary
   stayed where it was.
6. Services do not import FastAPI, validators do no I/O, and repositories never commit.

The only exemptions are the frozen pieces (ARCHITECTURE_STANDARD.md §7), listed in EXEMPT.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"

COMPOSITION_ROOT = {"__init__.py", "main.py", "router.py", "models.py", "ticker.py", "cli.py"}
LAYERS = {
    "models",
    "dto",
    "validators",
    "repositories",
    "services",
    "routes",
    "dependencies",
    "exceptions",
    "jobs",
}
SUB_FEATURES = {"proctoring": {"clips"}, "reporting": {"workspace"}}
QUERY_CALLS = {"execute", "scalar", "scalars", "get", "add", "add_all", "delete", "flush", "merge"}
NO_IO_IMPORTS = ("sqlalchemy", "httpx", "fastapi", "app.core.database")

#: Frozen pieces keep what they did (ARCHITECTURE_STANDARD.md §7).
EXEMPT = {
    # The absence state machine imports two features' tables directly.
    ("deep import", "app.features.absence_automation.services.state_machine"),
    # The WebSocket authentication path looks up the session or exam it binds to.
    ("query in route", "app.features.realtime.routes.websocket_routes"),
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
        if entry.is_dir() and entry.name not in {"core", "features"}:
            problems.append(f"app/{entry.name}/: only core/ and features/ belong here")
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
            if module.startswith("app.core") and target.startswith("app.features"):
                breach("core imports a feature", target)
            if module.startswith("app.features.") and target.startswith("app.features."):
                other = target.split(".")[2]
                if other != parts[2] and target != f"app.features.{other}":
                    breach("deep import", f"{target} (import from app.features.{other})")
            if "services" in parts and target.split(".")[0] == "fastapi":
                breach("a service imports FastAPI", target)
            if "validators" in parts and target.startswith(NO_IO_IMPORTS):
                breach("a validator does I/O", target)

        if "routes" in parts:
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                if isinstance(node.func, ast.Name) and node.func.id == "select":
                    breach("query in route", f"select(...) at line {node.lineno}")
                if (
                    isinstance(node.func, ast.Attribute)
                    and node.func.attr in QUERY_CALLS
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "session"
                ):
                    breach("query in route", f"session.{node.func.attr}(...) at line {node.lineno}")
        if "repositories" in parts:
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"commit", "rollback"}
                ):
                    breach("a repository ends the transaction", f"line {node.lineno}")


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
