"""O roster das etapas de snapshot: só quem entra na análise estrutural (3.7 e 4.7)."""

from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.ports.storage import RecordReader

__all__ = ["SnapshotRosterReader"]


class SnapshotRosterReader:
    """Filtra o roster aos repositórios elegíveis à RQ3 ou à RQ4.

    Os 14 snapshots estruturais só valem para quem passou em S1/S2 e A1 ≥ 30; um aprovado só
    da RQ1 não precisa deles e não deve gastar extração nem travar a medição. Sem nenhuma
    decisão gravada (roster que não veio do funil) vale o roster inteiro, como na checagem do
    prefixo.
    """

    def __init__(
        self,
        roster: RecordReader[RepositoryRecord],
        decisions: RecordReader[FunnelDecisionRecord],
    ) -> None:
        self._roster = roster
        self._decisions = decisions

    def read_all(self) -> list[RepositoryRecord]:
        decisions = self._decisions.read_all()
        if not decisions:
            return self._roster.read_all()
        wanted: set[RepoId] = {
            decision.repo_id
            for decision in decisions
            if Decision.ELEGIVEL in (decision.rq3, decision.rq4)
        }
        return [record for record in self._roster.read_all() if record.repo_id in wanted]
