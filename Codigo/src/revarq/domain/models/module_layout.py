"""Mapa de raízes de diretório para módulos (D2)."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from revarq.domain.errors import ContractViolation

__all__ = ["ModuleLayout"]

_WILDCARD_ROOT = "."
_WILDCARD_SPECIFICITY = -1


@dataclass(frozen=True, slots=True)
class ModuleLayout:
    roots: Mapping[str, str]

    def __post_init__(self) -> None:
        for root, module in self.roots.items():
            _require_canonical(root, "module root", allow_wildcard=True)
            _require_module_name(module)
        object.__setattr__(self, "roots", MappingProxyType(dict(self.roots)))

    def __hash__(self) -> int:
        return hash(tuple(sorted(self.roots.items())))

    @property
    def modules(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.roots.values())))

    def module_of(self, path: str) -> str | None:
        _require_canonical(path, "file path", allow_wildcard=False)
        matching = [root for root in self.roots if _covers(root, path)]
        if not matching:
            return None
        return self.roots[max(matching, key=_specificity)]


def _require_canonical(value: str, kind: str, *, allow_wildcard: bool) -> None:
    if allow_wildcard and value == _WILDCARD_ROOT:
        return
    segments = value.split("/")
    if "\\" in value or any(segment in {"", ".", ".."} for segment in segments):
        raise ContractViolation(f"{kind} is not canonical (relative, '/'-separated): {value!r}")


def _require_module_name(name: str) -> None:
    if not name.strip():
        raise ContractViolation("module name must not be blank")


def _specificity(root: str) -> int:
    return _WILDCARD_SPECIFICITY if root == _WILDCARD_ROOT else len(root)


def _covers(root: str, path: str) -> bool:
    if root == _WILDCARD_ROOT:
        return True
    return path == root or path.startswith(root + "/")
