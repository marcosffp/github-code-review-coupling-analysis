"""Layout de módulos congelado: dono único por arquivo (protocolo 6.1, D4)."""

from dataclasses import dataclass, field

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_blank, require_relative_path
from revarq.domain.models.language import Language
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.rules.file_classification import classify_file

__all__ = ["FrozenLayout", "FrozenModule"]


@dataclass(frozen=True, slots=True)
class FrozenModule:
    name: str
    root: str
    rule: ModuleRule

    def __post_init__(self) -> None:
        require_non_blank(self.name, "module name")
        require_relative_path(self.root, "module root")


@dataclass(frozen=True)
class FrozenLayout:
    """Módulos fixados no último snapshot e aplicados por caminho a qualquer commit.

    ``scope`` são as pastas em que as regras de módulo valem (pacotes raiz Python, pacotes de
    workspace, ``src/``); um arquivo de produção fora delas não tem módulo e não conta como
    "arquivo de produção" do layout. O dono de um caminho é o módulo de raiz mais específica, de
    modo que um módulo que contém outros só possui o que os submódulos não possuem. Arquivo que
    não é de produção (teste, documentação, exemplo, CI, script, vendorizado, gerado) não tem
    módulo.
    """

    language: Language
    scope: tuple[str, ...]
    modules: tuple[FrozenModule, ...]
    _owners: ModuleLayout = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        for folder in self.scope:
            require_relative_path(folder, "scope folder")
        ordered = tuple(sorted(self.modules, key=lambda module: module.name))
        _require_unique(ordered)
        object.__setattr__(self, "modules", ordered)
        object.__setattr__(self, "scope", tuple(sorted(set(self.scope))))
        owners = ModuleLayout({module.root: module.name for module in ordered})
        object.__setattr__(self, "_owners", owners)

    def module_of(self, path: str) -> str | None:
        """Módulo dono do arquivo, ou ``None`` se ele não é de produção ou não tem dono."""
        if not classify_file(path, self.language).is_production:
            return None
        return self._owners.module_of(path)

    def in_scope(self, path: str) -> bool:
        return any(path == folder or path.startswith(f"{folder}/") for folder in self.scope)


def _require_unique(modules: tuple[FrozenModule, ...]) -> None:
    names = [module.name for module in modules]
    roots = [module.root for module in modules]
    if len(set(names)) != len(names):
        raise ContractViolation(f"duplicated module name in the layout: {names}")
    if len(set(roots)) != len(roots):
        raise ContractViolation(f"duplicated module root in the layout: {roots}")
