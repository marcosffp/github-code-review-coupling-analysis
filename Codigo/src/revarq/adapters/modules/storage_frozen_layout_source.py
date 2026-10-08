"""Layout congelado lido da tabela ``modulos`` (tarefa 404)."""

from revarq.domain.errors import PermanentError
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.repo_id import RepoId
from revarq.ports.storage import RecordReader

__all__ = ["StorageFrozenLayoutSource"]


class StorageFrozenLayoutSource:
    """Refaz o ``FrozenLayout`` das linhas de ``modulos`` do repositório.

    A tabela não guarda o escopo das regras (pacotes raiz, ``src/``), mas o dono de um arquivo
    só depende das raízes dos módulos, então o layout refeito dá o mesmo ``module_of`` do que a
    etapa ``define-modules`` construiu.
    """

    def __init__(self, modules: RecordReader[ModuleRecord]) -> None:
        self._modules = modules

    def layout_of(self, repo: RepoId, language: Language) -> FrozenLayout:
        records = [record for record in self._modules.read_all() if record.repo_id == repo]
        if not records:
            raise PermanentError(
                f"{repo.value}: no frozen module layout recorded; run revarq-define-modules"
            )
        modules = tuple(FrozenModule(record.module, record.root, record.rule) for record in records)
        return FrozenLayout(language, (), modules)
