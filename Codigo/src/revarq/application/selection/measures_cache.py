"""Cache das medidas brutas do funil entre execuções: só os limiares mudam o veredito."""

import hashlib
from collections.abc import Iterable

from revarq.domain.criteria.funnel_measures import PrMeasures
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.measures_record import MeasuresRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["MeasuresCache", "measures_cache_key"]


def measures_cache_key(
    grid: FixedWindowGrid,
    bot_logins: Iterable[str],
    ai_agent_logins: Iterable[str],
    low_window_prs: int,
) -> str:
    """A chave de validade: grade, listas de bots e de agentes de IA e o corte de janela fraca.

    O corte de janela fraca entra porque ``low_windows`` é contado já na medição; os demais
    limiares só são aplicados pelos critérios e ficam de fora.
    """
    bots = ",".join(sorted({login.strip().lower() for login in bot_logins}))
    agents = ",".join(sorted({login.strip().lower() for login in ai_agent_logins}))
    digest = hashlib.sha256(f"{bots}|{agents}".encode()).hexdigest()[:12]
    return f"{grid.end.isoformat()}/{grid.days}/{grid.count}/{low_window_prs}/{digest}"


class MeasuresCache:
    """Lê as medidas gravadas uma vez; as de chave diferente da atual valem como inexistentes.

    ``store`` completa o registro do candidato com o que a avaliação mediu a mais e o grava no
    lugar (por chave), então uma chave nova substitui a antiga na primeira reavaliação.
    """

    def __init__(
        self,
        reader: RecordReader[MeasuresRecord],
        writer: RecordWriter[MeasuresRecord],
        key: str,
    ) -> None:
        self._writer = writer
        self._key = key
        self._valid = {
            record.repo_id: record for record in reader.read_all() if record.cache_key == key
        }

    def lookup(self, repo: RepoId) -> MeasuresRecord | None:
        return self._valid.get(repo)

    def measured(
        self,
        repo: RepoId,
        window_prs: int | None,
        measures: PrMeasures | None,
        commits: CommitCounts | None,
    ) -> MeasuresRecord:
        return MeasuresRecord.of(repo, self._key, window_prs, measures, commits)

    def store(self, repo: RepoId, measured: MeasuresRecord) -> None:
        """Grava o medido, somado ao que já havia em cache; sem novidade, não grava."""
        known = self._valid.get(repo)
        merged = measured if known is None else known.merged_with(measured)
        if merged == known or _empty(merged):
            return
        self._writer.replace_matching(lambda item: item.repo_id == repo, [merged])
        self._valid[repo] = merged


def _empty(record: MeasuresRecord) -> bool:
    return record.window_prs is None and record.merged_prs is None and record.commits_total is None
