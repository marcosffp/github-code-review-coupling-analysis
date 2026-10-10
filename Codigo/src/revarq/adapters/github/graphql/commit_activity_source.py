"""Commits do branch padrão num intervalo, com os que nenhum PR contém, pela API GraphQL.

Cada nó de ``Commit.history`` traz ``associatedPullRequests(first: 1) { totalCount }``; zero
significa um commit que não veio de um PR. ``since`` e ``until`` do GitHub não têm borda
documentada, então a consulta os alarga em 1 s e o adaptador filtra ``(start, end]`` aqui.
"""

from datetime import datetime, timedelta
from typing import Final

from revarq.adapters.github.graphql.graphql_executor import GraphQLExecutor
from revarq.adapters.github.graphql.graphql_pagination import paginate_connection
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import require_aware, to_utc_iso

__all__ = ["GraphQLCommitActivitySource"]

_PAGE: Final = 100
_SLACK: Final = timedelta(seconds=1)
_PATH: Final = ("repository", "defaultBranchRef", "target", "history")
_QUERY: Final = (
    "query($owner: String!, $name: String!, $since: GitTimestamp!, $until: GitTimestamp!, "
    "$after: String) { repository(owner: $owner, name: $name) { defaultBranchRef { target { "
    f"... on Commit {{ history(first: {_PAGE}, since: $since, until: $until, after: $after) "
    "{ nodes { committedDate associatedPullRequests(first: 1) { totalCount } } "
    "pageInfo { hasNextPage endCursor } } } } } } }"
)


class GraphQLCommitActivitySource:
    def __init__(self, client: GraphQLExecutor) -> None:
        self._client = client

    def commit_counts(self, repo: RepoId, start: datetime, end: datetime) -> CommitCounts:
        require_aware(start, "start")
        require_aware(end, "end")
        variables = {
            "owner": repo.owner,
            "name": repo.name,
            "since": to_utc_iso(start - _SLACK),
            "until": to_utc_iso(end + _SLACK),
        }
        nodes = paginate_connection(self._client, _QUERY, variables, repo.value, _PATH)
        total = without = 0
        for node in nodes:
            reader = JsonReader(node)
            if not start < reader.datetime("committedDate") <= end:
                continue
            total += 1
            if reader.child("associatedPullRequests").integer("totalCount") == 0:
                without += 1
        return CommitCounts(total, without)
