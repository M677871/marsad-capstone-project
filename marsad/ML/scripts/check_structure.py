"""Check that mrsad_ml still follows docs/ML_ARCHITECTURE.md (features with a layer per concern).

    python ML/scripts/check_structure.py        (from marsad/, with the backend's venv)

It reads the source only: nothing is imported or run. Every breach is printed, and the exit code
is 1 if there is any.

1. `mrsad_ml/` holds the public surface (`__init__.py`, `py.typed`), its README and packages only:
   the features (`recognition/`, `proctoring/`, `evaluation/`), `core/` and the composition root
   `runtime/`.
2. A feature (and `core/`) holds `__init__.py` and layer folders only; every layer is a package that
   holds at least one module (no empty placeholder); `infrastructure/` holds layer folders too.
3. No module imports the backend, FastAPI, Starlette, Pydantic or SQLAlchemy.
4. torch, torchvision, facenet-pytorch, Ultralytics, PIL and OpenCV are imported at run time only
   under a feature's `infrastructure/` (an `if TYPE_CHECKING:` import, for annotations, is allowed
   anywhere: it never runs).
5. Dependency direction: `core/` imports no feature; recognition imports no other feature; no
   feature imports `runtime/`; no module imports the root surface; and at run time `config/`,
   `domain/`, `contracts/`, `preprocessing/`, `rules/` and `versioning/` never import
   `infrastructure/`, `pipelines/` or `tracking/`.
6. One responsibility per file: a module defines at most one public class, unless every public
   class in it is a value type (dataclass, `Protocol`, exception) of one result; and
   `preprocessing/` holds functions only. `--inventory` lists what every module holds.
7. Outside the package, the backend's app and scripts import only `from mrsad_ml import ...`; the
   evaluation harness and the backend's tests also `mrsad_ml.evaluation` (the harness's door).
8. Every lazy public name (`_LAZY` in the surface) points at a module that defines it.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ML = Path(__file__).resolve().parents[1]
PACKAGE = ML / "mrsad_ml"
BACKEND = ML.parent / "backend"

FEATURES = {"recognition", "proctoring", "evaluation"}
ROOT_PACKAGES = FEATURES | {"core", "runtime"}
ROOT_FILES = {"__init__.py", "py.typed", "README.md"}
LAYERS = {
    "config",
    "domain",
    "contracts",
    "preprocessing",
    "rules",
    "tracking",
    "versioning",
    "pipelines",
    "infrastructure",
    "metrics",  # evaluation's one layer
    "errors",  # core's one layer
}
INFRASTRUCTURE_LAYERS = {"loading", "inference", "imaging"}
FORBIDDEN = (
    "app",
    "fastapi",
    "starlette",
    "pydantic",
    "pydantic_settings",
    "sqlalchemy",
    "pgvector",
    "asyncpg",
)
ML_LIBRARIES = ("torch", "torchvision", "facenet_pytorch", "ultralytics", "PIL", "cv2")
PURE_LAYERS = {"config", "domain", "contracts", "preprocessing", "rules", "versioning"}
UPSTREAM_ONLY = {"infrastructure", "pipelines", "tracking"}


def rel(path: Path) -> str:
    return path.relative_to(ML).as_posix()


def module_of(path: Path) -> list[str]:
    parts = list(path.relative_to(ML).with_suffix("").parts)
    return parts[:-1] if parts[-1] == "__init__" else parts


def runtime_imports(tree: ast.Module) -> list[tuple[str, int]]:
    """Every imported module, with its line, outside `if TYPE_CHECKING:` blocks."""
    found: list[tuple[str, int]] = []

    def visit(node: ast.AST, type_checking: bool) -> None:
        if (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.Name)
            and node.test.id == "TYPE_CHECKING"
        ):
            for child in node.body:
                visit(child, True)
            for child in node.orelse:
                visit(child, type_checking)
            return
        if not type_checking:
            if isinstance(node, ast.Import):
                found.extend((alias.name, node.lineno) for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                found.append((node.module, node.lineno))
        for child in ast.iter_child_nodes(node):
            visit(child, type_checking)

    visit(tree, False)
    return found


def all_imports(tree: ast.Module) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.extend((alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.append((node.module, node.lineno))
    return out


def top(module: str) -> str:
    return module.split(".")[0]


def check_layout(problems: list[str]) -> None:
    for entry in PACKAGE.iterdir():
        if entry.name == "__pycache__":
            continue
        if entry.is_file() and entry.name not in ROOT_FILES:
            problems.append(f"{rel(entry)}: the package root holds the public surface only")
        if entry.is_dir() and entry.name not in ROOT_PACKAGES:
            problems.append(f"{rel(entry)}/: not a feature, core/ or runtime/")
    for name in ROOT_PACKAGES:
        folder = PACKAGE / name
        if not (folder / "__init__.py").is_file():
            problems.append(f"{rel(folder)}/: a package needs an __init__.py")
            continue
        if name == "runtime":
            continue  # the composition root: one module, like the backend's main.py
        for entry in folder.iterdir():
            if entry.name in {"__init__.py", "__pycache__"}:
                continue
            if entry.is_file():
                problems.append(f"{rel(entry)}: a loose module at the feature's root")
            elif entry.name not in LAYERS:
                problems.append(f"{rel(entry)}/: not a layer folder")
            else:
                check_layer(entry, problems, infrastructure=entry.name == "infrastructure")


def check_layer(folder: Path, problems: list[str], *, infrastructure: bool = False) -> None:
    if not (folder / "__init__.py").is_file():
        problems.append(f"{rel(folder)}/: a layer folder is a package (no __init__.py)")
    contents = [e for e in folder.iterdir() if e.name not in {"__init__.py", "__pycache__"}]
    if not contents:
        problems.append(f"{rel(folder)}/: an empty layer")
    for entry in contents:
        if infrastructure:
            if entry.is_file():
                problems.append(f"{rel(entry)}: infrastructure/ holds its layers, not modules")
            elif entry.name not in INFRASTRUCTURE_LAYERS:
                problems.append(f"{rel(entry)}/: not an infrastructure layer")
            else:
                check_layer(entry, problems)
        elif entry.is_dir():
            problems.append(f"{rel(entry)}/: a folder inside a layer")


def check_modules(problems: list[str], inventory: list[str]) -> None:
    for path in sorted(PACKAGE.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        parts = module_of(path)  # ["mrsad_ml", feature, layer, ...]
        where = rel(path)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        feature = parts[1] if len(parts) > 1 else ""
        layer = parts[2] if len(parts) > 2 else ""

        for module, line in all_imports(tree):
            if top(module) in FORBIDDEN:
                problems.append(
                    f"{where}:{line}: imports {module} (no backend, web or database code)"
                )
            if module == "mrsad_ml" and len(parts) > 1:
                problems.append(
                    f"{where}:{line}: imports the root surface (import the defining module)"
                )
        for module, line in runtime_imports(tree):
            if top(module) in ML_LIBRARIES and layer != "infrastructure":
                problems.append(
                    f"{where}:{line}: imports {module} at run time outside infrastructure/"
                )
            if not module.startswith("mrsad_ml."):
                continue
            target = module.split(".")
            target_feature = target[1]
            if feature == "core" and target_feature in FEATURES | {"runtime"}:
                problems.append(f"{where}:{line}: core imports {module}")
            if feature == "recognition" and target_feature in {
                "proctoring",
                "evaluation",
                "runtime",
            }:
                problems.append(f"{where}:{line}: recognition imports {module}")
            if feature in FEATURES and target_feature == "runtime":
                problems.append(
                    f"{where}:{line}: a feature imports the composition root ({module})"
                )
            if (
                layer in PURE_LAYERS
                and target_feature == feature
                and len(target) > 2
                and target[2] in UPSTREAM_ONLY
            ):
                problems.append(f"{where}:{line}: {layer}/ imports {module} at run time")

        classes = [
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_")
        ]
        functions = [
            node.name
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
        ]
        value_types = [c for c in classes if is_value_type(c)]
        if len(classes) > 1 and len(value_types) != len(classes):
            problems.append(f"{where}: {len(classes)} public classes that are not all value types")
        if layer == "preprocessing" and classes:
            problems.append(
                f"{where}: a class in preprocessing/ ({', '.join(c.name for c in classes)})"
            )
        if path.name != "__init__.py":
            names = [c.name for c in classes] + functions
            inventory.append(
                f"  {where.removeprefix('mrsad_ml/')}: {', '.join(names) or '(constants)'}"
            )


def is_value_type(node: ast.ClassDef) -> bool:
    decorated = any(
        (isinstance(d, ast.Name) and d.id == "dataclass")
        or (isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id == "dataclass")
        for d in node.decorator_list
    )
    bases = {b.id for b in node.bases if isinstance(b, ast.Name)} | {
        b.attr for b in node.bases if isinstance(b, ast.Attribute)
    }
    return (
        decorated or "Protocol" in bases or any(b.endswith(("Error", "Exception")) for b in bases)
    )


def check_callers(problems: list[str]) -> None:
    sources = [p for d in ("app", "scripts", "tests") for p in (BACKEND / d).rglob("*.py")]
    for path in sources:
        if "__pycache__" in path.parts:
            continue
        # The package's tests live in the backend suite; they may use the harness's door too.
        allowed = {"mrsad_ml.evaluation"} if "tests" in path.relative_to(BACKEND).parts else set()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for module, line in all_imports(tree):
            if module.startswith("mrsad_ml.") and module not in allowed:
                problems.append(
                    f"{path.relative_to(BACKEND.parent).as_posix()}:{line}: imports {module} "
                    "(the backend uses `from mrsad_ml import ...` only)"
                )
    for path in (ML / "evaluation").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for module, line in all_imports(tree):
            if module.startswith("mrsad_ml.") and module != "mrsad_ml.evaluation":
                problems.append(
                    f"{rel(path)}:{line}: imports {module} (the surface, or mrsad_ml.evaluation)"
                )


def check_lazy_names(problems: list[str]) -> None:
    tree = ast.parse((PACKAGE / "__init__.py").read_text(encoding="utf-8"))
    lazy = next(
        (
            node.value
            for node in tree.body
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_LAZY"
        ),
        None,
    )
    if not isinstance(lazy, ast.Dict):
        problems.append("mrsad_ml/__init__.py: no _LAZY table")
        return
    for key, value in zip(lazy.keys, lazy.values, strict=True):
        if not isinstance(key, ast.Constant) or not isinstance(value, ast.Tuple):
            problems.append(
                "mrsad_ml/__init__.py: _LAZY holds an entry that is not name -> (module, name)"
            )
            continue
        module, attribute = (element.value for element in value.elts)  # type: ignore[attr-defined]
        path = ML / Path(*module.split(".")).with_suffix(".py")
        if not path.is_file():
            problems.append(f"lazy name {key.value}: no module {module}")
            continue
        defined = set()
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                defined.add(node.name)
            elif isinstance(node, ast.Assign):
                defined |= {t.id for t in node.targets if isinstance(t, ast.Name)}
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                defined.add(node.target.id)
        if attribute not in defined:
            problems.append(f"lazy name {key.value}: {module} defines no {attribute}")


def main() -> int:
    problems: list[str] = []
    inventory: list[str] = []
    check_layout(problems)
    check_modules(problems, inventory)
    check_callers(problems)
    check_lazy_names(problems)
    if "--inventory" in sys.argv:
        print("modules and what each holds:")
        print("\n".join(inventory))
    for line in problems:
        print(line)
    modules = sum(1 for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts)
    verdict = "OK" if not problems else f"{len(problems)} problem(s)"
    print(f"mrsad_ml structure: {verdict} ({modules} modules)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
