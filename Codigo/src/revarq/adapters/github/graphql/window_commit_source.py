"""Commit do branch padrão no fim de uma janela, pela API GraphQL do GitHub.

A consulta é ``repository.defaultBranchRef.target ... on Commit { history(first:, until:) }``.
Verificado na documentação pública do GitHub: ``Commit.history`` aceita ``first``, ``after``,
``since`` e ``until`` (``GitTimestamp``, ISO 8601) e devolve os commits "ordered as in git log";
cada nó tem ``oid`` e ``committedDate``. A documentação não diz se ``until`` é inclusivo no
instante exato, então a consulta usa ``until = moment + 1 s`` e o adaptador filtra
``committedDate <= moment`` do lado do cliente: o resultado não depende da inclusividade.
"""

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Final

from revarq.adapters.github.graphql.graphql_executor import GraphQLExecutor
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.errors import PermanentError, RepositoryUnavailable
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware, to_utc_iso

__all__ = ["GraphQLWindowCommitSource"]

_PAGE: Final = 10
_QUERY: Final = (
    "query($owner: String!, $name: String!, $until: GitTimestamp!) "
    "{ repository(owner: $owner, name: $name) "
    "{ defaultBranchRef { name target { __typename "
    f"... on Commit {{ history(first: {_PAGE}, until: $until) "
    "{ nodes { oid committedDate } } } "
    "} } } } }"
)
_COMMIT: Final = "Commit"
_SLACK: Final = timedelta(seconds=1)


class GraphQLWindowCommitSource:
    def __init__(self, client: GraphQLExecutor) -> None:
        self._client = client

    def last_commit_until(self, repo: RepoId, moment: datetime) -> CommitPoint | None:
        require_aware(moment, "moment")
        variables = {
            "owner": repo.owner,
            "name": repo.name,
            "until": to_utc_iso(moment + _SLACK),
        }
        data = self._client.execute(_QUERY, variables, repo.value)
        nodes = _history_nodes(data, repo)
        return None if nodes is None else _first_until(nodes, moment, repo)


def _history_nodes(data: Mapping[str, object], repo: RepoId) -> tuple[JsonReader, ...] | None:
    node = JsonReader(data).optional_child("repository")
    if node is None:
        raise RepositoryUnavailable(f"repository not found: {repo.full_name}")
    branch = node.optional_child("defaultBranchRef")
    if branch is None:
        return None  # repositório vazio: nenhum commit em nenhuma janela
    target = branch.child("target")
    kind = target.string("__typename")
    if kind != _COMMIT:
        raise PermanentError(f"{repo.value}: the default branch points to a {kind}, not a commit")
    return target.child("history").children("nodes")


def _first_until(
    nodes: tuple[JsonReader, ...], moment: datetime, repo: RepoId
) -> CommitPoint | None:
    if not nodes:
        return None
    for node in nodes:
        committed_at = node.datetime("committedDate")
        if committed_at <= moment:
            return CommitPoint(Sha(node.string("oid")), committed_at)
    raise PermanentError(
        f"{repo.value}: the {_PAGE} newest commits up to {to_utc_iso(moment + _SLACK)} "
        f"are all after {to_utc_iso(moment)}; cannot pick the window snapshot"
    )
