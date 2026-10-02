"""Mapa de raízes de diretório para módulos (D2)."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_relative_path

__all__ = ["ModuleLayout"]

_WILDCARD_ROOT = "."
_WILDCARD_SPECIFICITY = -1


@dataclass(frozen=True, slots=True)
class ModuleLayout:
    roots: Mapping[str, str]

    def __post_init__(self) -> None:
        for root, module in self.roots.items():
            _require_root(root)
            _require_module_name(module)
        object.__setattr__(self, "roots", MappingProxyType(dict(self.roots)))

    def __hash__(self) -> int:
        return hash(tuple(sorted(self.roots.items())))

    @property
    def modules(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.roots.values())))

    def module_of(self, path: str) -> str | None:
        require_relative_path(path, "file path")
        matching = [root for root in self.roots if _covers(root, path)]
        if not matching:
            return None
        return self.roots[max(matching, key=_specificity)]


def _require_root(root: str) -> None:
    if root != _WILDCARD_ROOT:
        require_relative_path(root, "module root")


def _require_module_name(name: str) -> None:
    if not name.strip():
        raise ContractViolation("module name must not be blank")


def _specificity(root: str) -> int:
    return _WILDCARD_SPECIFICITY if root == _WILDCARD_ROOT else len(root)


def _covers(root: str, path: str) -> bool:
    if root == _WILDCARD_ROOT:
        return True
    return path == root or path.startswith(root + "/")
