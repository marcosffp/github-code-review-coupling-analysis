"""Extração de imports local ao diff: só os arquivos alterados, lidos direto do git.

Para cada commit pedido, o extrator lista a árvore (``git ls-tree -r``), lê os blobs dos
arquivos pedidos e dos poucos arquivos de configuração do TypeScript (``package.json``,
``tsconfig*.json``) e resolve os imports **contra a árvore daquele commit**, sem checkout.
Python usa ``ast`` (``PythonImportResolver``); TypeScript usa a ferramenta Node para listar os
especificadores e o ``TsImportResolver`` (Python puro) para resolvê-los. As duas resoluções
são as mesmas que a extração por snapshot reutiliza, então os resultados são comparáveis.

Os blobs de todos os commits do pedido são lidos num único lote (ids repetidos entre o commit
pai e o de merge são lidos uma vez), e a ferramenta Node roda uma vez por pedido. Veja
``git_object_reader`` para como a rede é usada em clones parciais.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from revarq.adapters.extractors.git_object_reader import BlobBatch, GitObjectReader
from revarq.adapters.extractors.ts_import_lister import ImportLister
from revarq.domain.models.import_edges import OutEdges
from revarq.domain.rules.python_import_resolver import PythonImportResolver
from revarq.domain.rules.ts_import_resolver import TsImportResolver, config_paths

__all__ = ["DEFAULT_MAX_BLOB_BYTES", "GitDiffImportExtractor"]

DEFAULT_MAX_BLOB_BYTES = 2 * 1024 * 1024
_PYTHON_SUFFIX = ".py"
_TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")


@dataclass(frozen=True, slots=True)
class _CommitPlan:
    tree: Mapping[str, str]
    python: tuple[str, ...]
    typescript: tuple[str, ...]
    configs: tuple[str, ...]

    def blob_ids(self) -> set[str]:
        paths = (*self.python, *self.typescript, *self.configs)
        return {self.tree[path] for path in paths}


class GitDiffImportExtractor:
    def __init__(
        self,
        reader: GitObjectReader,
        lister: ImportLister,
        *,
        max_blob_bytes: int = DEFAULT_MAX_BLOB_BYTES,
    ) -> None:
        self._reader = reader
        self._lister = lister
        self._max_blob_bytes = max_blob_bytes

    def extract(self, repo_dir: Path, commit: str, paths: Sequence[str]) -> dict[str, OutEdges]:
        return self.extract_many(repo_dir, {commit: paths})[commit]

    def extract_many(
        self, repo_dir: Path, requests: Mapping[str, Sequence[str]]
    ) -> dict[str, dict[str, OutEdges]]:
        commits = sorted(requests)
        self._reader.ensure_commits(repo_dir, commits)
        plans = {commit: self._plan(repo_dir, commit, requests[commit]) for commit in commits}
        wanted = {oid for plan in plans.values() for oid in plan.blob_ids()}
        blobs = self._reader.read_blobs(repo_dir, wanted, self._max_blob_bytes)
        imports = self._typescript_imports(plans, blobs)
        return {commit: _commit_edges(plan, blobs, imports) for commit, plan in plans.items()}

    def _plan(self, repo_dir: Path, commit: str, paths: Sequence[str]) -> _CommitPlan:
        tree = self._reader.tree(repo_dir, commit)
        present = sorted({path for path in paths if path in tree})
        python = tuple(path for path in present if path.endswith(_PYTHON_SUFFIX))
        typescript = tuple(path for path in present if path.endswith(_TS_SUFFIXES))
        configs = config_paths(tree) if typescript else ()
        return _CommitPlan(tree, python, typescript, configs)

    def _typescript_imports(
        self, plans: Mapping[str, _CommitPlan], blobs: BlobBatch
    ) -> Mapping[str, tuple[str, ...]]:
        texts = {
            oid: _decode(blobs.contents[oid])
            for plan in plans.values()
            for oid in (plan.tree[path] for path in plan.typescript)
            if oid in blobs.contents
        }
        return self._lister.list_imports(texts)


def _commit_edges(
    plan: _CommitPlan, blobs: BlobBatch, imports: Mapping[str, tuple[str, ...]]
) -> dict[str, OutEdges]:
    results: dict[str, OutEdges] = {}
    if plan.python:
        python = PythonImportResolver(plan.tree.keys())
        for path in plan.python:
            results[path] = _python_edges(python, path, plan.tree[path], blobs)
    if plan.typescript:
        configs = _config_texts(plan, blobs)
        typescript = TsImportResolver(plan.tree.keys(), configs)
        for path in plan.typescript:
            results[path] = _typescript_edges(typescript, path, plan.tree[path], blobs, imports)
    return dict(sorted(results.items()))


def _python_edges(
    resolver: PythonImportResolver, path: str, oid: str, blobs: BlobBatch
) -> OutEdges:
    skipped = blobs.skipped.get(oid)
    if skipped is not None:
        return OutEdges(path, (), (), skipped)
    return resolver.out_edges(path, blobs.contents[oid])


def _typescript_edges(
    resolver: TsImportResolver,
    path: str,
    oid: str,
    blobs: BlobBatch,
    imports: Mapping[str, tuple[str, ...]],
) -> OutEdges:
    skipped = blobs.skipped.get(oid)
    if skipped is not None:
        return OutEdges(path, (), (), skipped)
    return resolver.resolve_all(path, imports[oid])


def _config_texts(plan: _CommitPlan, blobs: BlobBatch) -> dict[str, str]:
    return {
        path: _decode(blobs.contents[plan.tree[path]])
        for path in plan.configs
        if plan.tree[path] in blobs.contents
    }


def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace").removeprefix("﻿")
