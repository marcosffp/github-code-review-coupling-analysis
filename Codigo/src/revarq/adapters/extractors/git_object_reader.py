"""Leitura de commits, árvores e blobs de um repositório git, sem checkout.

Em um clone parcial (``--filter=blob:none``) os blobs não estão no disco. Um
``git cat-file --batch`` comum busca cada blob ausente na rede **separadamente** (um
``upload-pack`` por blob: medido, 12 blobs = 12 conexões). Aqui a leitura é planejada:

1. ``cat-file --batch-check`` com ``--no-lazy-fetch`` diz o que falta localmente (e o tamanho).
2. O que falta é buscado de uma vez, por ``git fetch origin <oid> <oid> ...`` (em lotes de
   ``FETCH_BATCH`` ids): uma conexão por lote, sem objetos extras. Os commits ausentes são
   buscados do mesmo jeito.
3. Um único processo ``cat-file --batch`` lê todos os blobs do lote.

Toda operação de rede passa pelo ``NetworkGate`` (limite de concorrência e repetição do
Plano 8) e roda com o ambiente do git que ignora o gitconfig do usuário. Se o servidor
recusar a busca por id, a leitura cai para o ``cat-file --batch`` com busca sob demanda
(correto, porém uma conexão por blob), também dentro do portão.
"""

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from revarq.adapters.vcs.git.git_environment import NON_INTERACTIVE_GIT_ENV
from revarq.adapters.vcs.git.network_gate import NetworkGate
from revarq.domain.errors import PermanentError
from revarq.ports.bytes_command_runner import BytesCommandRunner
from revarq.ports.command_runner import CommandRunner

__all__ = ["FETCH_BATCH", "BlobBatch", "GitObjectReader", "parse_batch_output"]

FETCH_BATCH = 256
_BLOB_MODES_SKIPPED = frozenset({"160000"})


@dataclass(frozen=True, slots=True)
class BlobBatch:
    """Conteúdo dos blobs lidos e, para os que não foram, o motivo."""

    contents: dict[str, bytes] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)


class GitObjectReader:
    def __init__(
        self,
        runner: CommandRunner,
        bytes_runner: BytesCommandRunner,
        git: str,
        timeout_seconds: float,
        network: NetworkGate | None = None,
    ) -> None:
        self._runner = runner
        self._bytes_runner = bytes_runner
        self._git = git
        self._timeout_seconds = timeout_seconds
        self._network = network

    def ensure_commits(self, repo_dir: Path, commits: Sequence[str]) -> None:
        """Garante os commits (e suas árvores) no clone, buscando de uma vez os que faltam."""
        known = self._batch_check(repo_dir, commits)
        missing = sorted({sha for sha in commits if sha not in known})
        for chunk in _chunks(missing):
            self._fetch_through_network(repo_dir, chunk)

    def tree(self, repo_dir: Path, commit: str) -> dict[str, str]:
        """Arquivos do commit: caminho -> id do blob (sem submódulos)."""
        args = [self._git, "--no-lazy-fetch", "-C", str(repo_dir), "ls-tree", "-r", "-z", commit]
        result = self._runner.run(args, repo_dir, self._timeout_seconds, NON_INTERACTIVE_GIT_ENV)
        entries = (entry for entry in result.stdout.split("\0") if entry)
        tree: dict[str, str] = {}
        for entry in entries:
            meta, _, path = entry.partition("\t")
            mode, _, rest = meta.partition(" ")
            if mode not in _BLOB_MODES_SKIPPED:
                tree[path] = rest.split(" ")[1]
        return tree

    def read_blobs(self, repo_dir: Path, oids: Collection[str], max_bytes: int) -> BlobBatch:
        """Lê os blobs com no máximo ``max_bytes`` (os maiores ficam em ``skipped``)."""
        wanted = sorted(set(oids))
        if not wanted:
            return BlobBatch()
        sizes = self._sizes_after_prefetch(repo_dir, wanted)
        batch = BlobBatch()
        readable: list[str] = []
        for oid in wanted:
            size = sizes.get(oid)
            if size is None:
                batch.skipped[oid] = "blob not found in the repository"
            elif size > max_bytes:
                batch.skipped[oid] = f"blob of {size} bytes is larger than {max_bytes} bytes"
            else:
                readable.append(oid)
        batch.contents.update(self._cat_file(repo_dir, readable, lazy=False))
        return batch

    def _sizes_after_prefetch(self, repo_dir: Path, oids: list[str]) -> dict[str, int]:
        sizes = self._batch_check(repo_dir, oids)
        missing = [oid for oid in oids if oid not in sizes]
        if not missing:
            return sizes
        try:
            for chunk in _chunks(missing):
                self._fetch_through_network(repo_dir, chunk)
        except PermanentError:
            return self._sizes_lazily(repo_dir, oids)
        return self._batch_check(repo_dir, oids)

    def _sizes_lazily(self, repo_dir: Path, oids: list[str]) -> dict[str, int]:
        """Último recurso: deixa o git buscar cada blob ausente, um por vez, dentro do portão."""
        self._through_network(lambda: self._cat_file(repo_dir, oids, lazy=True))
        return self._batch_check(repo_dir, oids)

    def _batch_check(self, repo_dir: Path, ids: Collection[str]) -> dict[str, int]:
        """Tamanho dos objetos presentes localmente; os ausentes ficam de fora."""
        if not ids:
            return {}
        stdin = "".join(f"{oid}\n" for oid in sorted(set(ids))).encode()
        args = [self._git, "--no-lazy-fetch", "-C", str(repo_dir), "cat-file", "--batch-check"]
        output = self._bytes_runner.run(
            args, repo_dir, self._timeout_seconds, stdin, NON_INTERACTIVE_GIT_ENV
        )
        sizes: dict[str, int] = {}
        for line in output.decode("utf-8", errors="replace").splitlines():
            fields = line.split(" ")
            if len(fields) == 3 and fields[2].isdigit():  # noqa: PLR2004 - "<id> <tipo> <tamanho>"
                sizes[fields[0]] = int(fields[2])
        return sizes

    def _cat_file(self, repo_dir: Path, oids: Sequence[str], *, lazy: bool) -> dict[str, bytes]:
        if not oids:
            return {}
        options = [] if lazy else ["--no-lazy-fetch"]
        args = [self._git, *options, "-C", str(repo_dir), "cat-file", "--batch"]
        stdin = "".join(f"{oid}\n" for oid in oids).encode()
        output = self._bytes_runner.run(
            args, repo_dir, self._timeout_seconds, stdin, NON_INTERACTIVE_GIT_ENV
        )
        return {oid: data for oid, data in parse_batch_output(output).items() if data is not None}

    def _fetch_through_network(self, repo_dir: Path, ids: Sequence[str]) -> None:
        self._through_network(lambda: self._fetch(repo_dir, ids))

    def _fetch(self, repo_dir: Path, ids: Sequence[str]) -> None:
        args = [
            self._git,
            "-C",
            str(repo_dir),
            "fetch",
            "--quiet",
            "--no-tags",
            "--no-write-fetch-head",
            "origin",
            *ids,
        ]
        self._runner.run(args, repo_dir, self._timeout_seconds, NON_INTERACTIVE_GIT_ENV)

    def _through_network[T](self, operation: Callable[[], T]) -> T:
        return operation() if self._network is None else self._network.run(operation)


def parse_batch_output(output: bytes) -> dict[str, bytes | None]:
    """Interpreta a saída de ``cat-file --batch``: ``None`` para objeto ausente.

    Cada registro é ``<id> <tipo> <tamanho>\\n<conteúdo>\\n`` (tamanho em bytes) ou
    ``<id> missing\\n``.
    """
    parsed: dict[str, bytes | None] = {}
    position = 0
    while position < len(output):
        end = output.find(b"\n", position)
        if end < 0:
            raise PermanentError("malformed cat-file output: header without a line end")
        fields = output[position:end].decode("ascii", errors="replace").split(" ")
        position = end + 1
        if len(fields) == 2 and fields[1] == "missing":  # noqa: PLR2004
            parsed[fields[0]] = None
            continue
        if len(fields) != 3 or not fields[2].isdigit():  # noqa: PLR2004
            raise PermanentError(f"malformed cat-file output: {fields!r}")
        size = int(fields[2])
        if position + size > len(output):
            raise PermanentError("truncated cat-file output: blob shorter than its header")
        parsed[fields[0]] = output[position : position + size]
        position += size + 1
    return parsed


def _chunks(ids: Sequence[str]) -> list[Sequence[str]]:
    return [ids[start : start + FETCH_BATCH] for start in range(0, len(ids), FETCH_BATCH)]
