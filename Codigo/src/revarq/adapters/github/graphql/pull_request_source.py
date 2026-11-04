"""Fonte de PRs integrados via busca GraphQL."""

from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from revarq.adapters.github.graphql.connection_completion import (
    REPAIR_PAGE_SIZE,
    complete_pull_request,
)
from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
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
from revarq.ports.search_tally import SearchTally

__all__ = ["GraphQLPullRequestSource"]

_SEARCH_CAP: Final = 1000
_MAX_PAGE_SIZE: Final = 100
_FULL_PAGE: Final = 100


class GraphQLPullRequestSource:
    """Busca os PRs integrados e registra em ``tally`` o que as buscas informaram.

    Um subintervalo com exatamente ``_SEARCH_CAP`` resultados também é dividido, para que
    nenhuma busca fique no teto (o protocolo 7.12 exige zero buscas no teto). Sem ``tally``, a
    fonte guarda a contabilidade para si.
    """

    def __init__(
        self,
        client: GraphQLClient,
        logger: RunLogger,
        page_size: int,
        tally: SearchTally | None = None,
    ) -> None:
        if not 1 <= page_size <= _MAX_PAGE_SIZE:
            raise ContractViolation(
                f"page_size must be between 1 and {_MAX_PAGE_SIZE}, got {page_size}"
            )
        self._client = client
        self._logger = logger
        self._page_size = page_size
        self._tally: SearchTally = tally if tally is not None else InMemorySearchTally()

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
        self._tally.begin(repo)
        intervals = search_intervals(
            lambda low, high: fetch_issue_count(
                self._client, search_query(repo, base_branch, low, high), scope
            ),
            start,
            end,
            _SEARCH_CAP - 1,
        )
        boundaries = frozenset(moment for interval in intervals for moment in interval)
        collector = _Collector(
            _Context(self._client, self._logger, self._tally, repo, start, end),
            frozenset(known),
            boundaries,
        )
        for low, high in intervals:
            collector.add_all(self._nodes(repo, search_query(repo, base_branch, low, high)))
        return collector.result()

    def _nodes(self, repo: RepoId, query: str) -> Iterator[JsonObject]:
        scope = repo.value
        cursor: str | None = None
        seen: set[str] = set()
        while True:
            page = fetch_search_page(self._client, query, self._page_size, cursor, scope)
            if cursor is None:
                self._tally.record_search(
                    repo, page.issue_count, at_cap=page.issue_count >= _SEARCH_CAP
                )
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


@dataclass(frozen=True, slots=True)
class _Context:
    """O contexto de uma coleta: quem busca, quem registra, de que repositório e que janela."""

    client: GraphQLClient
    logger: RunLogger
    tally: SearchTally
    repo: RepoId
    start: datetime
    end: datetime


class _Collector:
    """Acumula os PRs de todos os intervalos: filtra, completa, mapeia e remove repetidos.

    Também separa o que a contabilidade das buscas precisa: um PR repetido numa borda de
    subintervalo, ou integrado exatamente no início do período, é uma sobreposição esperada
    do qualificador ``merged:`` (inclusivo nas duas pontas); qualquer outro PR fora da janela
    ou repetido, e todo PR descartado, é anomalia.
    """

    def __init__(
        self, context: _Context, known: frozenset[int], boundaries: frozenset[datetime]
    ) -> None:
        self._client = context.client
        self._logger = context.logger
        self._tally = context.tally
        self._repo = context.repo
        self._start = context.start
        self._end = context.end
        self._known = known
        self._boundaries = boundaries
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
            self._count_outside_window(merged_at)
            return True
        number = _lenient_number(raw)
        if number is None:
            return False
        if number in self._seen:
            self._count_repeat(merged_at)
            return True
        self._seen.add(number)
        return number in self._known

    def _count_outside_window(self, merged_at: datetime) -> None:
        if merged_at == self._start:
            self._tally.record_edge_overlap(self._repo)
        else:
            self._tally.record_anomaly(self._repo)

    def _count_repeat(self, merged_at: datetime | None) -> None:
        if merged_at in self._boundaries:
            self._tally.record_edge_overlap(self._repo)
        else:
            self._tally.record_anomaly(self._repo)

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
        """Completa e mapeia o PR; se a completação falhar, repara antes de descartar (F-11).

        1. completar as conexões com páginas menores;
        2. rebuscar o PR por um intervalo de ``merged`` de um segundo, com uma página de um PR.

        Defeito do dado (falha ao mapear) não é reparável: rebuscar devolveria o mesmo nó.
        """
        try:
            completed = self._complete(raw)
        except PermanentError as error:
            repaired = self._repair(raw)
            if repaired is None:
                self._fail(raw, str(error))
                return None
            completed = repaired
        try:
            return pull_request_from_node(JsonReader(completed))
        except (PermanentError, ContractViolation) as error:
            self._fail(raw, str(error))
            return None

    def _complete(self, raw: JsonObject, page_size: int = _FULL_PAGE) -> JsonObject:
        return complete_pull_request(self._client, raw, self._repo.value, page_size)

    def _repair(self, raw: JsonObject) -> JsonObject | None:
        try:
            return self._complete(raw, REPAIR_PAGE_SIZE)
        except PermanentError:
            pass
        try:
            narrow = self._refetch_narrow(raw)
            return None if narrow is None else self._complete(narrow, REPAIR_PAGE_SIZE)
        except PermanentError:
            return None

    def _refetch_narrow(self, raw: JsonObject) -> JsonObject | None:
        number = _lenient_number(raw)
        merged_at = _lenient_datetime(raw.get("mergedAt"))
        base = raw.get("baseRefName")
        if number is None or merged_at is None or not isinstance(base, str):
            return None
        query = search_query(self._repo, base, merged_at, merged_at)
        page = fetch_search_page(self._client, query, 1, None, self._repo.value)
        return next((n for n in page.nodes if _lenient_number(n) == number), None)

    def _is_in_window(self, merged_at: datetime) -> bool:
        return self._start < merged_at <= self._end

    def _fail(self, raw: JsonObject, reason: str) -> None:
        self._tally.record_anomaly(self._repo)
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
