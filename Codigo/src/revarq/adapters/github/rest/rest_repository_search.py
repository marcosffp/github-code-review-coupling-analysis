"""Busca de repositórios candidatos pela API REST de busca do GitHub."""

from collections.abc import Iterator
from typing import Final

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.search_mapping import repo_ids_from_search_page
from revarq.adapters.github.rest.rest_client import RestClient
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.ports.run_logger import RunLogger

__all__ = ["RestRepositorySearch"]

_PATH: Final = "/search/repositories"
_PAGE_SIZE: Final = 100
_MAX_LIMIT: Final = 1000
_GITHUB_LANGUAGE_NAMES: Final = {
    Language.JAVA: "Java",
    Language.TYPESCRIPT: "TypeScript",
    Language.PYTHON: "Python",
}


def _scope(language: Language) -> str:
    return f"search-{language.value}"


def _query(language: Language, min_stars: int) -> str:
    name = _GITHUB_LANGUAGE_NAMES[language]
    return f"language:{name} stars:>={min_stars} fork:false archived:false"


def _max_pages(limit: int) -> int:
    return -(-limit // _PAGE_SIZE)


class RestRepositorySearch:
    def __init__(self, client: RestClient, logger: RunLogger) -> None:
        self._client = client
        self._logger = logger

    def search(self, language: Language, min_stars: int, limit: int) -> tuple[RepoId, ...]:
        if not 1 <= limit <= _MAX_LIMIT:
            raise ContractViolation(f"limit must be within 1..{_MAX_LIMIT}, got {limit}")
        found: dict[RepoId, None] = {}
        for page in self._pages(language, min_stars, limit):
            self._collect(page, language, found)
            if len(found) >= limit:
                break
        return tuple(found)[:limit]

    def _pages(self, language: Language, min_stars: int, limit: int) -> Iterator[JsonReader]:
        params = {
            "q": _query(language, min_stars),
            "sort": "stars",
            "order": "desc",
            "per_page": str(_PAGE_SIZE),
        }
        pages = self._client.get_pages(_PATH, params, _scope(language), _max_pages(limit))
        return (JsonReader(page) for page in pages)

    def _collect(self, page: JsonReader, language: Language, found: dict[RepoId, None]) -> None:
        mapped = repo_ids_from_search_page(page)
        for reason in mapped.skipped:
            self._logger.failure(unit=_scope(language), reason=reason)
        for repo in mapped.items:
            found.setdefault(repo)
