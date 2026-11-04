"""Lista de candidatos datada do protocolo (5.7, passo 1): consulta à API e arquivo salvo."""

from collections.abc import Collection, Mapping
from datetime import UTC, datetime

from revarq.application.funnel_v13.evidence import STUDY_END
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.models.candidate_list_entry import (
    CandidateListEntry,
    CandidateQuery,
    candidate_entries,
)
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.ports.candidate_search import CandidateSearch
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["CandidateListBuilder", "candidate_query"]


def candidate_query(
    min_stars: int, max_stars: int | None, thresholds: FunnelV13Thresholds
) -> CandidateQuery:
    """A rodada de descoberta: estrelas só delimitam a população; T5 vira ``pushed:>=``."""
    since = thresholds.pushed_since
    return CandidateQuery(
        min_stars=min_stars,
        max_stars=max_stars,
        created_before=STUDY_END,
        pushed_after=datetime(since.year, since.month, since.day, tzinfo=UTC),
    )


class CandidateListBuilder:
    """Gera a lista de uma data, ou lê a que já foi salva.

    Uma lista salva nunca é consultada de novo: refazer a consulta devolveria outro conjunto
    (repositórios novos, estrelas diferentes) e mudaria o percurso. Os repositórios já usados
    (``excluded``) saem da lista antes de ela ser gravada.
    """

    def __init__(
        self, search: CandidateSearch, excluded: Collection[RepoId], logger: RunLogger
    ) -> None:
        self._search = search
        self._excluded = frozenset(excluded)
        self._logger = logger

    def build(
        self,
        query: CandidateQuery,
        reader: RecordReader[CandidateListEntry],
        writer: RecordWriter[CandidateListEntry],
    ) -> Mapping[Language, tuple[RepoId, ...]]:
        saved = reader.read_all()
        if saved:
            self._logger.info(f"candidate list: reusing the saved one ({len(saved)} entries)")
            return _by_language([entry for entry in saved if entry.repo_id not in self._excluded])
        entries: list[CandidateListEntry] = []
        for language in Language:
            found = self._search.candidates(language, query)
            kept = tuple(repo for repo in found if repo not in self._excluded)
            self._logger.info(
                f"candidate list {language.value}: {len(found)} found, {len(kept)} not used before"
            )
            entries.extend(candidate_entries(language, kept))
        writer.overwrite(entries)
        return _by_language(entries)


def _by_language(entries: list[CandidateListEntry]) -> Mapping[Language, tuple[RepoId, ...]]:
    return {
        language: tuple(entry.repo_id for entry in entries if entry.language is language)
        for language in Language
    }
