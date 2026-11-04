"""Confere que a evidência que decide o estudo foi obtida depois do corte (coleta antecipada).

A coleta pode começar antes do corte; o que cobre a janela do estudo e foi visto antes dele vence
quando ele passa (``domain.rules.staleness``) e `scripts/complementar.sh` o busca de novo. Quem
esquecer o complemento teria decisões tomadas com dados de uma semana antes: a consolidação
recusa, listando quem precisa rodá-lo.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from revarq.application.funnel_v13.evidence import STUDY_END
from revarq.application.funnel_v13.ledger import TIME_BOUND_RESOURCES
from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.records import FunnelDecisionRecord, RawEvidenceRecord
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.rules.staleness import is_stale
from revarq.ports.storage import RecordReader

__all__ = ["EvidenceFreshness"]


class EvidenceFreshness:
    """Só vale para os repositórios até a posição ``prefix``: os de fora não entram no estudo."""

    def __init__(
        self,
        members: Sequence[Member],
        evidence_of: Callable[[Member], RecordReader[RawEvidenceRecord]],
        decisions_of: Callable[[Member], RecordReader[FunnelDecisionRecord]],
        now: Callable[[], datetime],
    ) -> None:
        self._members = tuple(members)
        self._evidence_of = evidence_of
        self._decisions_of = decisions_of
        self._now = now

    def require(self, prefix: int | None) -> None:
        if prefix is None:
            return
        now = self._now()
        stale: dict[str, int] = {}
        for member in self._members:
            inside = _positions(self._decisions_of(member).read_all(), prefix)
            count = sum(
                1
                for row in self._evidence_of(member).read_all()
                if row.repo_id in inside
                and row.resource in TIME_BOUND_RESOURCES
                and is_stale(STUDY_END, row.observed_at, now)
            )
            if count:
                stale[member.value] = count
        if stale:
            shown = ", ".join(f"{name} ({count})" for name, count in sorted(stale.items()))
            raise ContractViolation(
                "evidence collected before the cutoff is still in the study set: "
                f"{shown}; each of them must run scripts/complementar.sh (after the cutoff) "
                "and deliver the new revarq_<member>.sqlite"
            )


def _positions(decisions: Sequence[FunnelDecisionRecord], prefix: int) -> Mapping[RepoId, int]:
    return {record.repo_id: record.position for record in decisions if record.position <= prefix}
