"""Contagem de PRs integrados pela busca REST (`GET /search/issues`): a segunda estratégia do T6."""

from datetime import datetime
from typing import Final

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.rest.rest_client import RestClient
from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import require_aware, to_utc_iso

__all__ = ["RestMergedCount"]

_PATH: Final = "/search/issues"


class RestMergedCount:
    """Mesma consulta da contagem GraphQL, lida de ``total_count`` (documento v1.3, 3.9)."""

    def __init__(self, client: RestClient) -> None:
        self._client = client

    def merged_count_between(
        self, repo: RepoId, start: datetime, end: datetime, base_branch: str | None = None
    ) -> int:
        require_aware(start, "start")
        require_aware(end, "end")
        if base_branch is not None and '"' in base_branch:
            raise ContractViolation(f"invalid branch name for a search query: {base_branch!r}")
        base = "" if base_branch is None else f' base:"{base_branch}"'
        query = (
            f"repo:{repo.full_name} is:pr is:merged{base} "
            f"merged:{to_utc_iso(start)}..{to_utc_iso(end)}"
        )
        body = self._client.get_json(_PATH, {"q": query, "per_page": "1"}, repo.value)
        return JsonReader(body).integer("total_count")
