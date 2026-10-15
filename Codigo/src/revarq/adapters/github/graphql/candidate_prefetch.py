"""Pré-carga em lote: metadados e contagem da janela de vários candidatos em poucas consultas."""

from collections.abc import Mapping, Sequence
from datetime import datetime

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.repository_info import (
    manifest_declarations,
    manifest_variables,
    merged_between_search,
    metadata_fields,
)
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.repository_metadata_mapping import (
    manifest_query_files,
    repository_metadata_from_json,
)
from revarq.domain.errors import ContractViolation, PermanentError, RepositoryUnavailable
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.ports.candidate_prefetch import PrefetchedCandidate

__all__ = ["GraphQLCandidatePrefetch", "batch_count_query", "batch_metadata_query"]


def batch_metadata_query(size: int, manifest_count: int) -> str:
    """``r0: repository(owner: $o0, name: $n0) { ... }`` para ``size`` candidatos."""
    declarations = ", ".join(
        [f"$o{i}: String!, $n{i}: String!" for i in range(size)]
        + manifest_declarations(manifest_count)
    )
    fields = metadata_fields(manifest_count)
    body = " ".join(
        f"r{i}: repository(owner: $o{i}, name: $n{i}) {{ {fields} }}" for i in range(size)
    )
    return f"query({declarations}) {{ {body} }}"


def batch_count_query(size: int) -> str:
    """``c0: search(query: $q0, type: ISSUE) { issueCount }`` para ``size`` candidatos."""
    declarations = ", ".join(f"$q{i}: String!" for i in range(size))
    body = " ".join(
        f"c{i}: search(query: $q{i}, type: ISSUE) {{ issueCount }}" for i in range(size)
    )
    return f"query({declarations}) {{ {body} }}"


class GraphQLCandidatePrefetch:
    """Implementa ``CandidatePrefetch``: uma consulta de metadados e uma de contagens por lote.

    O resultado de cada candidato é o mesmo da chamada individual (``metadata`` e
    ``merged_count_between`` sobre ``span``); o erro de um candidato não afeta os outros.
    """

    def __init__(
        self,
        client: GraphQLClient,
        manifest_files: Mapping[Language, tuple[str, ...]],
        span: tuple[datetime, datetime],
        batch_size: int = 20,
    ) -> None:
        if batch_size < 1:
            raise ContractViolation(f"batch_size must be at least 1, got {batch_size}")
        self._client = client
        self._manifest_files = manifest_files
        self._span = span
        self._batch_size = batch_size

    def prefetch(self, repos: Sequence[RepoId]) -> dict[RepoId, PrefetchedCandidate]:
        found: dict[RepoId, PrefetchedCandidate] = {}
        unique = tuple(dict.fromkeys(repos))
        for offset in range(0, len(unique), self._batch_size):
            found.update(self._chunk(unique[offset : offset + self._batch_size]))
        return found

    def _chunk(self, repos: tuple[RepoId, ...]) -> dict[RepoId, PrefetchedCandidate]:
        metadata = self._metadata(repos)
        usable = tuple(repo for repo in repos if metadata[repo].error is None)
        counts = self._counts(usable) if usable else {}
        return {
            repo: (
                metadata[repo]
                if repo not in counts
                else PrefetchedCandidate(metadata[repo].metadata, counts[repo])
            )
            for repo in repos
        }

    def _metadata(self, repos: tuple[RepoId, ...]) -> dict[RepoId, PrefetchedCandidate]:
        files = manifest_query_files(self._manifest_files)
        variables: dict[str, object] = manifest_variables(files)
        for index, repo in enumerate(repos):
            variables[f"o{index}"] = repo.owner
            variables[f"n{index}"] = repo.name
        query = batch_metadata_query(len(repos), len(files))
        data, missing = self._client.execute_by_alias(query, variables, repos[0].value)
        return {
            repo: self._one(repo, f"r{index}", data, missing) for index, repo in enumerate(repos)
        }

    def _one(
        self, repo: RepoId, alias: str, data: Mapping[str, object], missing: Mapping[str, str]
    ) -> PrefetchedCandidate:
        node = JsonReader(data).optional_child(alias)
        if node is None:
            reason = missing.get(alias, "no data")
            return PrefetchedCandidate(
                error=RepositoryUnavailable(f"repository not found: {repo.full_name} ({reason})")
            )
        try:
            parsed = repository_metadata_from_json(repo, node, self._manifest_files)
        except (PermanentError, ContractViolation) as error:
            return PrefetchedCandidate(error=error)
        return PrefetchedCandidate(parsed)

    def _counts(self, repos: tuple[RepoId, ...]) -> dict[RepoId, int]:
        start, end = self._span
        variables: dict[str, object] = {
            f"q{index}": merged_between_search(repo, start, end) for index, repo in enumerate(repos)
        }
        data = self._client.execute(batch_count_query(len(repos)), variables, repos[0].value)
        reader = JsonReader(data)
        return {
            repo: reader.child(f"c{index}").integer("issueCount")
            for index, repo in enumerate(repos)
        }
