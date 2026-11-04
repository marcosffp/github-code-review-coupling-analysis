"""Confere, antes de consolidar, que as máquinas cobrem o prefixo global dos aprovados."""

from collections.abc import Callable, Sequence

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.prefix_coverage import (
    PrefixCoverage,
    check_global_prefix,
    require_same_configuration,
)
from revarq.domain.funnel.records import CRITERION_VERSION, FunnelDecisionRecord
from revarq.domain.models.member import Member
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader

__all__ = ["CheckPrefix"]


class CheckPrefix:
    """Lê as decisões de cada integrante e recusa o conjunto se uma máquina ficou aquém do prefixo.

    Sem decisões do funil (coleta do piloto), não há o que conferir e a etapa não faz nada.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - uma porta ou parâmetro por conferência
        self,
        members: Sequence[Member],
        reader_of: Callable[[Member], RecordReader[FunnelDecisionRecord]],
        target: int,
        logger: RunLogger,
        slice_size: Callable[[Member], int | None] | None = None,
        config_hash: str | None = None,
    ) -> None:
        self._config_hash = config_hash
        self._members = tuple(members)
        self._reader_of = reader_of
        self._target = target
        self._logger = logger
        self._slice_size = slice_size

    def coverage(self) -> PrefixCoverage | None:
        per_member = {m.value: self._reader_of(m).read_all() for m in self._members}
        if not any(per_member.values()):
            return None
        expected = None if self._config_hash is None else (self._config_hash, CRITERION_VERSION)
        require_same_configuration(per_member, expected)
        sizes: dict[str, int] = {}
        if self._slice_size is not None:
            for member in self._members:
                size = self._slice_size(member)
                if size is not None:
                    sizes[member.value] = size
        return check_global_prefix(per_member, self._target, sizes)

    def run(self) -> PrefixCoverage | None:
        """Recusa se uma máquina ficou aquém; devolve a cobertura (``prefix`` é a posição ``K``).

        ``None`` quando não há decisões do funil (coleta do piloto): nada a cortar.
        """
        report = self.coverage()
        if report is None:
            return None
        self._logger.info(report.render())
        if not report.covered:
            raise ContractViolation(
                "the members do not cover the global prefix:\n" + report.render()
            )
        return report
