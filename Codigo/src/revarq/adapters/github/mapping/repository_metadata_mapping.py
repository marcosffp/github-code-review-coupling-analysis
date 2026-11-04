"""Mapeamento da resposta GraphQL de um repositório para ``RepositoryMetadata``."""

from collections.abc import Mapping
from datetime import datetime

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
        created_at=_optional_datetime(node, "createdAt"),
        license_spdx=_license(node),
        primary_language_share=_language_share(node, primary_language),
        has_gitmodules=_present(node, "gitmodules"),
        vendored_ratio=_vendored_ratio(node),
        pushed_at=_optional_datetime(node, "pushedAt"),
        database_id=node.optional_integer("databaseId") if node.has("databaseId") else None,
        is_template=node.boolean("isTemplate") if node.has("isTemplate") else False,
        disk_usage_kb=node.optional_integer("diskUsage") if node.has("diskUsage") else None,
        has_ci=_has_ci(node),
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


def _present(node: JsonReader, key: str) -> bool:
    return node.has(key) and node.optional_child(key) is not None


def _optional_datetime(node: JsonReader, key: str) -> datetime | None:
    return node.optional_datetime(key) if node.has(key) else None


def _license(node: JsonReader) -> str | None:
    info = node.optional_child("licenseInfo") if node.has("licenseInfo") else None
    return None if info is None else info.optional_string("spdxId")


def _language_share(node: JsonReader, primary: str | None) -> float | None:
    """Fração, em bytes, da linguagem principal; ``None`` se a resposta não traz os tamanhos."""
    languages = node.optional_child("languages") if node.has("languages") else None
    if languages is None or primary is None:
        return None
    total = languages.integer("totalSize")
    sizes = {
        edge.child("node").string("name"): edge.integer("size")
        for edge in languages.children("edges")
    }
    return sizes.get(primary, 0) / total if total else None


def _vendored_ratio(node: JsonReader) -> float:
    """Aproximação: entradas de ``vendor/`` e ``third_party/`` sobre as da raiz e dessas pastas.

    A API não lista a árvore inteira, então só a raiz e o primeiro nível das duas pastas contam.
    """
    vendored = _entries(node, "vendorTree") + _entries(node, "thirdPartyTree")
    total = _entries(node, "rootTree") + vendored
    return vendored / total if total else 0.0


_CI_ROOT_ENTRIES = frozenset(
    {
        ".circleci",
        ".travis.yml",
        ".gitlab-ci.yml",
        ".buildkite",
        ".drone.yml",
        "azure-pipelines.yml",
        "appveyor.yml",
        "bitbucket-pipelines.yml",
        "jenkinsfile",
    }
)


def _has_ci(node: JsonReader) -> bool | None:
    """Presença de integração contínua na raiz (RQ1, seção 6.3): sem pedido extra.

    Vale um workflow do GitHub Actions ou um arquivo/pasta de CI conhecido na raiz. ``None`` se a
    resposta não traz a raiz (não dá para afirmar nem que há nem que não há).
    """
    if not node.has("rootTree") or node.optional_child("rootTree") is None:
        return None
    if _entries(node, "workflowsTree") > 0:
        return True
    root = node.child("rootTree")
    names = {entry.string("name").lower() for entry in root.children("entries")}
    return bool(names & _CI_ROOT_ENTRIES)


def _entries(node: JsonReader, key: str) -> int:
    tree = node.optional_child(key) if node.has(key) else None
    if tree is None or not tree.has("entries"):
        return 0
    return len(tree.children("entries"))
