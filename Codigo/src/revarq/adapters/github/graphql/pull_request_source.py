"""Fonte de PRs integrados via busca GraphQL."""

from collections.abc import Collection, Iterable, Iterator
from datetime import datetime
from typing import Final

from revarq.adapters.github.graphql.connection_completion import complete_pull_request
from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.pull_request_query import (
    fetch_issue_count,
    fetch_search_page,
    search_query,
)
from revarq.adapters.github.graphql.search_intervals import search_intervals
from revarq.adapters.github.mapping.json_reader import JsonObject, JsonReader
from revarq.adapters.github.mapping.pull_request_mapping import pull_request_from_node
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import parse_utc_iso
from revarq.ports.run_logger import RunLogger

__all__ = ["GraphQLPullRequestSource"]

_SEARCH_CAP: Final = 1000
_MAX_PAGE_SIZE: Final = 100


class GraphQLPullRequestSource:
    def __init__(self, client: GraphQLClient, logger: RunLogger, page_size: int) -> None:
        if not 1 <= page_size <= _MAX_PAGE_SIZE:
            raise ContractViolation(
                f"page_size must be between 1 and {_MAX_PAGE_SIZE}, got {page_size}"
            )
        self._client = client
        self._logger = logger
        self._page_size = page_size

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        scope = repo.value
        intervals = search_intervals(
            lambda low, high: fetch_issue_count(
                self._client, search_query(repo, base_branch, low, high), scope
            ),
            start,
            end,
            _SEARCH_CAP,
        )
        collector = _Collector(self._client, self._logger, repo, start, end, frozenset(known))
        for low, high in intervals:
            collector.add_all(self._nodes(search_query(repo, base_branch, low, high), scope))
        return collector.result()

    def _nodes(self, query: str, scope: str) -> Iterator[JsonObject]:
        cursor: str | None = None
        seen: set[str] = set()
        while True:
            page = fetch_search_page(self._client, query, self._page_size, cursor, scope)
            if page.issue_count > _SEARCH_CAP:
                raise PermanentError(
                    f"search results grew above the cap ({page.issue_count} > {_SEARCH_CAP}); "
                    "results would be truncated"
                )
            yield from page.nodes
            if page.end_cursor is None:
                return
            if page.end_cursor in seen:
                raise PermanentError("search cursor repeated; pagination is not advancing")
            seen.add(page.end_cursor)
            cursor = page.end_cursor


class _Collector:
    """Acumula os PRs de todos os intervalos: filtra, completa, mapeia e remove repetidos."""

    def __init__(  # noqa: PLR0913, PLR0917 - o contexto de uma busca
        self,
        client: GraphQLClient,
        logger: RunLogger,
        repo: RepoId,
        start: datetime,
        end: datetime,
        known: frozenset[int],
    ) -> None:
        self._client = client
        self._logger = logger
        self._repo = repo
        self._start = start
        self._end = end
        self._known = known
        self._seen: set[int] = set()
        self._by_number: dict[int, PullRequest] = {}

    def add_all(self, nodes: Iterable[JsonObject]) -> None:
        for raw in nodes:
            if not self._should_skip(raw):
                self._add(raw)

    def result(self) -> tuple[PullRequest, ...]:
        return tuple(sorted(self._by_number.values(), key=lambda pr: pr.number))

    def _should_skip(self, raw: JsonObject) -> bool:
        """Descarta sem completar nem registrar: fora da janela, já visto ou já gravado."""
        merged_at = _lenient_datetime(raw.get("mergedAt"))
        if merged_at is not None and not self._is_in_window(merged_at):
            return True
        number = _lenient_number(raw)
        if number is None:
            return False
        if number in self._seen or number in self._known:
            return True
        self._seen.add(number)
        return False

    def _add(self, raw: JsonObject) -> None:
        pull_request = self._map(raw)
        if pull_request is None:
            return
        merged_at = pull_request.merged_at
        if merged_at is None:
            self._fail(raw, "merged pull request has no mergedAt")
        elif self._is_in_window(merged_at):
            self._by_number.setdefault(pull_request.number, pull_request)

    def _map(self, raw: JsonObject) -> PullRequest | None:
        try:
            completed = complete_pull_request(self._client, raw, self._repo.value)
            return pull_request_from_node(JsonReader(completed))
        except (PermanentError, ContractViolation) as error:
            self._fail(raw, str(error))
            return None

    def _is_in_window(self, merged_at: datetime) -> bool:
        return self._start < merged_at <= self._end

    def _fail(self, raw: JsonObject, reason: str) -> None:
        number = _lenient_number(raw)
        self._logger.failure(self._repo.value, f"PR #{'?' if number is None else number}: {reason}")


def _lenient_number(raw: JsonObject) -> int | None:
    number = raw.get("number")
    return number if isinstance(number, int) and not isinstance(number, bool) else None


def _lenient_datetime(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return parse_utc_iso(value)
    except ContractViolation:
        return None
