import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.github.graphql.candidate_prefetch import (
    GraphQLCandidatePrefetch,
    batch_count_query,
    batch_metadata_query,
)
from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.repository_info import GraphQLRepositoryInfoSource
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.domain.errors import ContractViolation, RepositoryUnavailable, TransientError
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "repository_metadata.json"
_MANIFESTS: dict[Language, tuple[str, ...]] = {
    Language.TYPESCRIPT: ("package.json",),
    Language.PYTHON: ("pyproject.toml",),
}
_SPAN = (datetime(2024, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC))


class _Api:
    """Responde como o GitHub: um ``repository`` por apelido e uma contagem por busca."""

    def __init__(self, missing: frozenset[str] = frozenset(), fail_counts: bool = False) -> None:
        self.requests: list[HttpRequest] = []
        self._missing = missing
        self._fail_counts = fail_counts
        self._node = json.loads(_FIXTURE.read_text(encoding="utf-8"))

    def send(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        body = request.json_body or {}
        variables = body["variables"]
        assert isinstance(variables, dict)
        query = str(body["query"])
        if " r0: repository" in query or "{ r0: repository" in query:
            return self._metadata(variables)
        if self._fail_counts:
            return _reply({"errors": [{"type": "RATE_LIMITED", "message": "slow down"}]})
        data = {}
        for key, search in variables.items():
            assert key.startswith("q")
            data[f"c{key[1:]}"] = {"issueCount": 1000 + len(search)}
        return _reply({"data": data})

    def _metadata(self, variables: dict[str, object]) -> HttpResponse:
        data: dict[str, object] = {}
        errors = []
        for key, owner in variables.items():
            if not key.startswith("o"):
                continue
            index = key[1:]
            if f"{owner}/{variables['n' + index]}" in self._missing:
                data[f"r{index}"] = None
                errors.append({"type": "NOT_FOUND", "path": [f"r{index}"], "message": "gone"})
            else:
                data[f"r{index}"] = self._node
        return _reply({"data": data, **({"errors": errors} if errors else {})})


def _reply(body: object) -> HttpResponse:
    return HttpResponse(status=200, headers={}, body=json.dumps(body).encode())


def _prefetch(api: _Api, batch: int = 20) -> GraphQLCandidatePrefetch:
    return GraphQLCandidatePrefetch(
        GraphQLClient(api, "https://api.github.com/graphql"),
        _MANIFESTS,
        _SPAN,
        batch,
    )


def _repos(count: int) -> list[RepoId]:
    return [RepoId("acme", f"r{index}") for index in range(count)]


def test_one_metadata_query_and_one_count_query_serve_the_whole_batch() -> None:
    api = _Api()

    found = _prefetch(api).prefetch(_repos(3))

    assert len(api.requests) == 2
    assert all(item.error is None and item.metadata is not None for item in found.values())
    assert all(item.window_pr_count is not None for item in found.values())


def test_the_batched_result_equals_the_individual_calls() -> None:
    api = _Api()
    repo = _repos(1)[0]
    batched = _prefetch(api).prefetch([repo])[repo]

    single = GraphQLRepositoryInfoSource(
        GraphQLClient(_Single(api), "https://api.github.com/graphql"),
        _MANIFESTS,
    )

    assert batched.metadata == single.metadata(repo)
    assert batched.window_pr_count == single.merged_count_between(repo, *_SPAN)


class _Single:
    """Traduz a consulta individual (``$owner``, ``$query``) para o formato do lote."""

    def __init__(self, api: _Api) -> None:
        self._api = api

    def send(self, request: HttpRequest) -> HttpResponse:
        body: dict[str, Any] = dict(request.json_body or {})
        variables: dict[str, Any] = dict(body["variables"])
        query = str(body["query"])
        if "$owner" in query:
            variables["o0"], variables["n0"] = variables.pop("owner"), variables.pop("name")
            body = {"query": "{ r0: repository", "variables": variables}
            response = self._api.send(
                HttpRequest("POST", request.url, request.scope, json_body=body)
            )
            payload = json.loads(response.body)
            payload["data"] = {"repository": payload["data"]["r0"]}
            return _reply(payload)
        body = {"query": "c0", "variables": {"q0": variables["query"]}}
        response = self._api.send(HttpRequest("POST", request.url, request.scope, json_body=body))
        payload = json.loads(response.body)
        return _reply({"data": {"search": payload["data"]["c0"]}})


def test_a_missing_repository_is_isolated_and_skips_its_count() -> None:
    api = _Api(missing=frozenset({"acme/r1"}))

    found = _prefetch(api).prefetch(_repos(3))

    gone = found[RepoId("acme", "r1")]
    assert isinstance(gone.error, RepositoryUnavailable)
    assert gone.window_pr_count is None
    assert found[RepoId("acme", "r0")].error is None
    assert found[RepoId("acme", "r2")].window_pr_count is not None
    counts = api.requests[1].json_body
    assert counts is not None
    variables: Any = counts["variables"]
    assert set(variables) == {"q0", "q1"}


def test_the_batch_is_split_by_the_configured_size() -> None:
    api = _Api()

    found = _prefetch(api, batch=2).prefetch(_repos(5))

    assert len(found) == 5
    assert len(api.requests) == 6  # 3 lotes, duas consultas cada


def test_a_transient_failure_of_the_count_query_propagates() -> None:
    with pytest.raises(TransientError):
        _prefetch(_Api(fail_counts=True)).prefetch(_repos(2))


def test_batch_size_must_be_positive() -> None:
    with pytest.raises(ContractViolation):
        _prefetch(_Api(), batch=0)


@pytest.mark.parametrize("size", [1, 3, 20])
def test_the_batch_queries_are_balanced(size: int) -> None:
    for query in (batch_metadata_query(size, 2), batch_count_query(size)):
        for opening, closing in (("{", "}"), ("(", ")")):
            assert query.count(opening) == query.count(closing)
    assert f"r{size - 1}: repository(owner: $o{size - 1}, name: $n{size - 1})" in (
        batch_metadata_query(size, 2)
    )
