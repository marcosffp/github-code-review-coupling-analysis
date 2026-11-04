"""Lista de candidatos do protocolo pela API REST de busca, dividida por data de criação.

A busca do GitHub devolve no máximo 1.000 resultados por consulta. Para listar todos os
candidatos, o intervalo de criação é dividido ao meio (``search_intervals``) até cada faixa
caber abaixo do teto; cada faixa é percorrida por inteiro e as repetições nas bordas
(o qualificador ``created:`` é inclusivo) são descartadas.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Final

from revarq.adapters.github.graphql.search_intervals import search_intervals
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.search_mapping import repo_ids_from_search_page
from revarq.adapters.github.rest.rest_client import RestClient
from revarq.domain.models.candidate_list_entry import CandidateQuery
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import to_utc_iso
from revarq.ports.parallel_map import ParallelMap, serial_map
from revarq.ports.run_logger import RunLogger

__all__ = ["RestCandidateSearch"]

_PATH: Final = "/search/repositories"
_PAGE_SIZE: Final = 100
_CAP: Final = 1000
_PAGES_PER_BAND: Final = _CAP // _PAGE_SIZE
_GITHUB_START: Final = datetime(2008, 1, 1, tzinfo=UTC)
_GITHUB_LANGUAGE_NAMES: Final = {
    Language.TYPESCRIPT: "TypeScript",
    Language.PYTHON: "Python",
}


def _scope(language: Language) -> str:
    return f"candidates-{language.value}"


def _base_query(language: Language, query: CandidateQuery) -> str:
    name = _GITHUB_LANGUAGE_NAMES[language]
    stars = (
        f"stars:>={query.min_stars}"
        if query.max_stars is None
        else f"stars:{query.min_stars}..{query.max_stars}"
    )
    return f"language:{name} {stars} fork:false pushed:>={to_utc_iso(query.pushed_after)}"


def _band_query(language: Language, query: CandidateQuery, low: datetime, high: datetime) -> str:
    return f"{_base_query(language, query)} created:{to_utc_iso(low)}..{to_utc_iso(high)}"


class RestCandidateSearch:
    def __init__(
        self, client: RestClient, logger: RunLogger, parallel: ParallelMap | None = None
    ) -> None:
        self._client = client
        self._logger = logger
        self._parallel: ParallelMap = parallel or serial_map

    def candidates(self, language: Language, query: CandidateQuery) -> tuple[RepoId, ...]:
        bands = self._bands(language, query)
        per_band = self._parallel(lambda band: self._band(language, query, band), bands)
        found: dict[RepoId, None] = {}
        for repos in per_band:  # na ordem das faixas: o resultado não depende de quem acabou antes
            for repo in repos:
                found.setdefault(repo)
        return tuple(sorted(found, key=lambda repo: repo.value))

    def _band(
        self, language: Language, query: CandidateQuery, band: tuple[datetime, datetime]
    ) -> tuple[RepoId, ...]:
        """Todas as páginas de uma faixa, em série: a paginação segue o link da página anterior."""
        found: dict[RepoId, None] = {}
        for page in self._pages(_band_query(language, query, *band), language):
            self._collect(page, language, found)
        return tuple(found)

    def _bands(
        self, language: Language, query: CandidateQuery
    ) -> tuple[tuple[datetime, datetime], ...]:
        return search_intervals(
            lambda low, high: self._total(_band_query(language, query, low, high), language),
            _GITHUB_START,
            query.created_before,
            _CAP,
            parallel=self._parallel,
        )

    def _total(self, search: str, language: Language) -> int:
        params = {"q": search, "per_page": "1"}
        return JsonReader(self._client.get_json(_PATH, params, _scope(language))).integer(
            "total_count"
        )

    def _pages(self, search: str, language: Language) -> Iterator[JsonReader]:
        params = {
            "q": search,
            "sort": "stars",
            "order": "desc",
            "per_page": str(_PAGE_SIZE),
        }
        pages = self._client.get_pages(_PATH, params, _scope(language), _PAGES_PER_BAND)
        return (JsonReader(page) for page in pages)

    def _collect(self, page: JsonReader, language: Language, found: dict[RepoId, None]) -> None:
        mapped = repo_ids_from_search_page(page)
        for reason in mapped.skipped:
            self._logger.failure(unit=_scope(language), reason=reason)
        for repo in mapped.items:
            found.setdefault(repo)
