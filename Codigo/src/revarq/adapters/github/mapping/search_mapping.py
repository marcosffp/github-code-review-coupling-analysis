"""Mapeamento de ``GET /search/repositories`` para identificadores de repositório."""

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.tag_mapping import MappedItems
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.repo_id import RepoId

__all__ = ["repo_ids_from_search_page"]


def repo_ids_from_search_page(page: JsonReader) -> MappedItems[RepoId]:
    repos: list[RepoId] = []
    skipped: list[str] = []
    for item in page.children("items"):
        result = _repo_id_from_item(item)
        if isinstance(result, str):
            skipped.append(result)
        else:
            repos.append(result)
    return MappedItems(items=tuple(repos), skipped=tuple(skipped))


def _repo_id_from_item(item: JsonReader) -> RepoId | str:
    try:
        return RepoId.from_full_name(item.string("full_name"))
    except (ContractViolation, PermanentError) as error:
        return f"search item: {error}"
