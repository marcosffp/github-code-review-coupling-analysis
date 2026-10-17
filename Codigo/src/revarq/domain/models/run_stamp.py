"""Carimbo de execução: o que identifica a origem de cada linha gravada (documento v1.3, 8.2)."""

from dataclasses import dataclass
from typing import Final, TypedDict

from revarq.domain.models.invariants import require_non_blank

__all__ = ["UNKNOWN_STAMP", "RunStamp", "StampFields"]

UNKNOWN: Final = "desconhecida"


class StampFields(TypedDict):
    """Os campos do carimbo, com os nomes dos registros que o levam."""

    execution_id: str
    run_id: str
    commit_revarq: str
    tree_clean: bool
    config_hash: str


@dataclass(frozen=True, slots=True)
class RunStamp:
    """``execution_id`` identifica a coleta inteira (sobrevive a reinícios); ``run_id``, este
    processo. ``commit_revarq`` e ``tree_clean`` dizem qual código rodou e se havia alteração
    fora do commit; ``config_hash`` é o SHA-256 dos parâmetros científicos do ``revarq.toml``
    (``config.fingerprint``)."""

    execution_id: str = UNKNOWN
    run_id: str = UNKNOWN
    commit_revarq: str = UNKNOWN
    tree_clean: bool = False
    config_hash: str = UNKNOWN

    def __post_init__(self) -> None:
        for name in ("execution_id", "run_id", "commit_revarq", "config_hash"):
            require_non_blank(getattr(self, name), name)

    def fields(self) -> StampFields:
        """Os campos para construir um registro que leva o carimbo."""
        return StampFields(
            execution_id=self.execution_id,
            run_id=self.run_id,
            commit_revarq=self.commit_revarq,
            tree_clean=self.tree_clean,
            config_hash=self.config_hash,
        )


UNKNOWN_STAMP: Final = RunStamp()
