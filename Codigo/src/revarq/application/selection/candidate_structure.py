"""Avaliação estrutural de um candidato: clone, layout congelado, extração e conferência do diff."""

from collections.abc import Callable
from pathlib import Path

from revarq.application.selection.structure_probe import PilotPullRequest, StructureProbe
from revarq.application.selection.toolchain_failure import as_toolchain_failure
from revarq.domain.errors import PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_extraction import SnapshotExtraction
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.domain.rules.structure_measurement import PilotTimings, measure_structure
from revarq.ports.clock import Clock
from revarq.ports.commit_diff_lister import CommitDiffLister
from revarq.ports.frozen_layout_builder import FrozenLayoutBuilder
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.snapshot_extractor import SnapshotExtractor

__all__ = ["CandidateStructureAssessor", "production_lines"]


def production_lines(root: Path, paths: list[str]) -> int | None:
    """Linhas físicas dos arquivos (contagem de ``\\n`` mais a última linha sem quebra).

    ``None`` se algum arquivo não pôde ser lido: um total parcial passaria por completo.
    """
    total = 0
    for path in paths:
        try:
            data = (root / path).read_bytes()
        except OSError:
            return None
        total += data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
    return total


class CandidateStructureAssessor:
    """Mede a estrutura de módulos e a extratibilidade de um candidato (protocolo 5.5 e 5.6).

    Passos: checkout do último e do primeiro snapshot; layout congelado do último; extração
    completa dos dois (o maior tempo vale como "tempo por commit", medido com o relógio
    injetado); e, para cada PR do piloto, ``git diff --name-only pai merge`` contra a lista de
    arquivos do PR. O clone, a rede e as novas tentativas ficam no ``RepositoryCheckout``.

    Um ``PermanentError`` de clone, layout ou extração vira ``StructureAssessment`` com ``failure``
    (o candidato reprova, não a execução). Um PR do piloto que não pôde ser comparado conta como
    divergente. ``ConfigurationError`` e ``TransientError`` esgotado sobem para a etapa, e o
    mesmo vale para o ``PermanentError`` que vem do ambiente (ver ``as_toolchain_failure``): falha
    de ferramenta nunca é veredito, e o candidato fica sem registro para ser reavaliado.
    """

    def __init__(
        self,
        *,
        checkout: RepositoryCheckout,
        layouts: Callable[[Language], FrozenLayoutBuilder],
        extractors: Callable[[Language], SnapshotExtractor],
        diff_lister: CommitDiffLister,
        clock: Clock,
    ) -> None:
        self._checkout = checkout
        self._layouts = layouts
        self._extractors = extractors
        self._diff_lister = diff_lister
        self._clock = clock

    def assess(self, probe: StructureProbe) -> StructureAssessment:
        try:
            return self._measure(probe)
        except PermanentError as error:
            environment = as_toolchain_failure(error)
            if environment is not None:
                raise environment from error
            return StructureAssessment(None, str(error))

    def _measure(self, probe: StructureProbe) -> StructureAssessment:
        extractor = self._extractors(probe.language)
        root = self._checkout.checkout(probe.repo, probe.last_sha)
        last_files = self._checkout.tracked_files(root)
        layout = self._layouts(probe.language).build(root, last_files)
        # as linhas se contam já: o clone é um só, e os checkouts abaixo trocam a árvore (o do
        # primeiro snapshot e os dos PRs do piloto), então depois deles o que se lê não é o último
        loc = production_lines(root, [path for path in last_files if layout.module_of(path)])
        last_seconds, last = self._timed(extractor, root, last_files)
        first_root = self._checkout.checkout(probe.repo, probe.first_sha)
        first_files = self._checkout.tracked_files(first_root)
        first_seconds, _ = self._timed(extractor, first_root, first_files)
        matches = sum(self._diff_matches(root, probe.repo, pr) for pr in probe.pull_requests)
        pilot = PilotTimings(max(last_seconds, first_seconds), len(probe.pull_requests), matches)
        measures = measure_structure(
            probe.repo, layout, last_files, first_files, last, pilot, production_loc=loc
        )
        return StructureAssessment(measures)

    def _timed(
        self, extractor: SnapshotExtractor, root: Path, files: tuple[str, ...]
    ) -> tuple[float, SnapshotExtraction]:
        """Extrai o commit já em ``root`` e devolve o tempo gasto (o checkout fica fora)."""
        started = self._clock.now()
        extraction = extractor.extract(root, files)
        return (self._clock.now() - started).total_seconds(), extraction

    def _diff_matches(self, root: Path, repo: RepoId, pull_request: PilotPullRequest) -> bool:
        try:
            for sha in (pull_request.parent, pull_request.merge):
                self._checkout.checkout(repo, sha)
            diff = self._diff_lister.changed_paths(
                root, pull_request.parent.value, pull_request.merge.value
            )
        except PermanentError:
            return False
        return diff == pull_request.listed_paths
