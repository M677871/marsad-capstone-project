"""A feature's public surface, loaded on first use (PEP 562).

Each feature exposes what other code may use through its package `__init__`
(ARCHITECTURE_STANDARD.md §3). Features use each other in both directions: attendance runs the
absence state machine, and the state machine reads attendance's tables. A surface that imported
everything up front would therefore import itself in a circle. So each name is loaded the first
time somebody asks for it, then cached.
"""

from collections.abc import Callable, MutableMapping
from importlib import import_module
from typing import Any


def lazy_exports(
    namespace: MutableMapping[str, Any], exports: dict[str, str]
) -> Callable[[str], Any]:
    """`exports` maps each public name to "package.module:attribute", or to "package.module" when
    the name is that module itself. Use as `__getattr__ = lazy_exports(globals(), {...})`."""
    package = namespace["__name__"]

    def _lookup(name: str) -> Any:
        try:
            target = exports[name]
        except KeyError:
            raise AttributeError(f"module {package!r} has no attribute {name!r}") from None
        module_name, _, attribute = target.partition(":")
        module = import_module(module_name)
        value = getattr(module, attribute) if attribute else module
        namespace[name] = value
        return value

    return _lookup
