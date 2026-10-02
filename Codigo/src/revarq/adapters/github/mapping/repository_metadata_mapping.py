"""Mapeamento da resposta GraphQL de um repositório para ``RepositoryMetadata``."""

from collections.abc import Mapping

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.errors import PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata

__all__ = ["manifest_query_files", "repository_metadata_from_json"]

type ManifestFiles = Mapping[Language, tuple[str, ...]]

_ALIAS_PREFIX = "manifest_"
_BLOB = "Blob"


def manifest_query_files(manifest_files: ManifestFiles) -> tuple[str, ...]:
    """União ordenada e sem repetição dos arquivos; o índice define o alias ``manifest_<i>``."""
    return tuple(sorted({name for names in manifest_files.values() for name in names}))


def repository_metadata_from_json(
    repo: RepoId, node: JsonReader, manifest_files: ManifestFiles
) -> RepositoryMetadata:
    branch = node.optional_child("defaultBranchRef")
    if branch is None:
        raise PermanentError(
            f"{node.path}.defaultBranchRef: repository has no default branch (empty repository)"
        )
    primary_language = _primary_language(node)
    return RepositoryMetadata(
        repo_id=repo,
        primary_language=primary_language,
        stars=node.integer("stargazerCount"),
        merged_pr_total=node.child("pullRequests").integer("totalCount"),
        last_commit_at=branch.child("target").datetime("committedDate"),
        default_branch=branch.string("name"),
        is_fork=node.boolean("isFork"),
        is_archived=node.boolean("isArchived"),
        is_mirror=node.boolean("isMirror"),
        has_build_manifest=_has_build_manifest(node, primary_language, manifest_files),
        description=node.optional_string("description") or "",
        topics=_topics(node),
    )


def _primary_language(node: JsonReader) -> str | None:
    language = node.optional_child("primaryLanguage")
    return None if language is None else language.string("name")


def _topics(node: JsonReader) -> tuple[str, ...]:
    nodes = node.child("repositoryTopics").children("nodes")
    return tuple(item.child("topic").string("name") for item in nodes)


def _has_build_manifest(
    node: JsonReader, primary_language: str | None, manifest_files: ManifestFiles
) -> bool:
    language = _known_language(primary_language)
    if language is None:
        return False
    query_files = manifest_query_files(manifest_files)
    found = [
        _is_file(node.optional_child(f"{_ALIAS_PREFIX}{query_files.index(name)}"))
        for name in manifest_files.get(language, ())
    ]
    return any(found)


def _is_file(entry: JsonReader | None) -> bool:
    """Um diretório com o nome do manifesto (``Tree``) não conta; só um arquivo (``Blob``)."""
    return entry is not None and entry.string("__typename") == _BLOB


def _known_language(name: str | None) -> Language | None:
    if name is None:
        return None
    return next((language for language in Language if language.value == name.lower()), None)
