from collections.abc import Callable, MutableMapping
from importlib import import_module
from typing import Any


def lazy_exports(
    namespace: MutableMapping[str, Any], exports: dict[str, str]
) -> Callable[[str], Any]:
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
