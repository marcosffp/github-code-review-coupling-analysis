"""Metadados e contagens de um repositório pela API GraphQL do GitHub."""

from collections.abc import Mapping
from datetime import datetime
from typing import Final

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.repository_metadata_mapping import (
    manifest_query_files,
    repository_metadata_from_json,
)
from revarq.domain.errors import ContractViolation, RepositoryUnavailable
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.timestamps import require_aware, to_utc_iso

__all__ = ["GraphQLRepositoryInfoSource"]

_FIXED_FIELDS: Final = (
    "stargazerCount",
    "isFork",
    "isArchived",
    "isMirror",
    "description",
    "primaryLanguage { name }",
    "defaultBranchRef { name target { ... on Commit { committedDate } } }",
    "pullRequests(states: MERGED) { totalCount }",
    "repositoryTopics(first: 20) { nodes { topic { name } } }",
    "createdAt",
    "pushedAt",
    "databaseId",
    "isTemplate",
    "diskUsage",
    "licenseInfo { spdxId }",
    "languages(first: 20, orderBy: {field: SIZE, direction: DESC}) "
    "{ totalSize edges { size node { name } } }",
    'gitmodules: object(expression: "HEAD:.gitmodules") { __typename }',
    'rootTree: object(expression: "HEAD:") { ... on Tree { entries { name } } }',
    'vendorTree: object(expression: "HEAD:vendor") { ... on Tree { entries { name } } }',
    'thirdPartyTree: object(expression: "HEAD:third_party") { ... on Tree { entries { name } } }',
    'workflowsTree: object(expression: "HEAD:.github/workflows") '
    "{ ... on Tree { entries { name } } }",
)


_MERGED_COUNT_QUERY: Final = (
    "query($query: String!) { search(query: $query, type: ISSUE) { issueCount } }"
)


def _merged_search(repo: RepoId, since: datetime) -> str:
    return f"repo:{repo.full_name} is:pr is:merged merged:>={to_utc_iso(since)}"


def _merged_between_search(
    repo: RepoId, start: datetime, end: datetime, base_branch: str | None
) -> str:
    base = "" if base_branch is None else f' base:"{base_branch}"'
    return (
        f"repo:{repo.full_name} is:pr is:merged{base} merged:{to_utc_iso(start)}..{to_utc_iso(end)}"
    )


def _manifest_alias(index: int) -> str:
    return f"manifest_{index}: object(expression: $manifest_{index}) {{ __typename }}"


def _manifest_variables(manifest_files: tuple[str, ...]) -> dict[str, object]:
    return {f"manifest_{index}": f"HEAD:{name}" for index, name in enumerate(manifest_files)}


def _metadata_query(manifest_count: int) -> str:
    declarations = ", ".join(
        ["$owner: String!", "$name: String!"]
        + [f"$manifest_{index}: String!" for index in range(manifest_count)]
    )
    aliases = tuple(_manifest_alias(index) for index in range(manifest_count))
    fields = " ".join((*_FIXED_FIELDS, *aliases))
    return f"query({declarations}) {{ repository(owner: $owner, name: $name) {{ {fields} }} }}"


def _repository_node(data: Mapping[str, object], repo: RepoId) -> JsonReader:
    node = JsonReader(data).optional_child("repository")
    if node is None:
        raise RepositoryUnavailable(f"repository not found: {repo.full_name}")
    return node


class GraphQLRepositoryInfoSource:
    def __init__(
        self, client: GraphQLClient, manifest_files: Mapping[Language, tuple[str, ...]]
    ) -> None:
        self._client = client
        self._manifest_files = manifest_files

    def metadata(self, repo: RepoId) -> RepositoryMetadata:
        files = manifest_query_files(self._manifest_files)
        variables = {"owner": repo.owner, "name": repo.name, **_manifest_variables(files)}
        data = self._client.execute(_metadata_query(len(files)), variables, repo.value)
        node = _repository_node(data, repo)
        return repository_metadata_from_json(repo, node, self._manifest_files)

    def merged_pull_request_count(self, repo: RepoId, since: datetime) -> int:
        require_aware(since, "since")
        variables = {"query": _merged_search(repo, since)}
        data = self._client.execute(_MERGED_COUNT_QUERY, variables, repo.value)
        return JsonReader(data).child("search").integer("issueCount")

    def merged_count_between(
        self, repo: RepoId, start: datetime, end: datetime, base_branch: str | None = None
    ) -> int:
        """PRs integrados em ``[start, end]`` (o qualificador ``merged:`` é inclusivo).

        Com ``base_branch``, só os PRs cuja base é essa branch.
        """
        require_aware(start, "start")
        require_aware(end, "end")
        if base_branch is not None and '"' in base_branch:
            raise ContractViolation(f"invalid branch name for a search query: {base_branch!r}")
        variables = {"query": _merged_between_search(repo, start, end, base_branch)}
        data = self._client.execute(_MERGED_COUNT_QUERY, variables, repo.value)
        return JsonReader(data).child("search").integer("issueCount")
