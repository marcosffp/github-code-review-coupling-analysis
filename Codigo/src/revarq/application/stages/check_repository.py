"""Checagem de um repositório na última release: módulos (C11) e extrator (C12)."""

import threading
from collections.abc import Callable
from dataclasses import dataclass, replace

from revarq.application.code_snapshot import CodeSnapshot, take_snapshot
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.skip_policy import SkipNothing
from revarq.application.snapshot_coupling import production_edges
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.rules.production_files import ProductionFileClassifier
from revarq.domain.rules.reserve_promotion import promote_next_reserve
from revarq.ports.dependency_extractor import DependencyExtractor
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.progress_store import ProgressStore
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = [
    "EXTRACTOR_CRITERION",
    "MODULES_CRITERION",
    "STAGE",
    "CheckRepository",
    "RepositoryCheck",
    "check_repository",
]

MODULES_CRITERION = "C11"
EXTRACTOR_CRITERION = "C12"
STAGE = "check-repository"

_STATUS_BY_CRITERION = {
    MODULES_CRITERION: RepositoryStatus.REJECTED,
    EXTRACTOR_CRITERION: RepositoryStatus.EXTRACTOR_FAILURE,
}


@dataclass(frozen=True, slots=True)
class RepositoryCheck:
    """Resultado de C11 e C12: módulos de produção e o primeiro critério reprovado.

    ``failed`` é ``None`` quando o repositório passa; senão traz o critério (``C11``
    ou ``C12``) e ``reason`` explica a reprovação.
    """

    module_count: int
    failed: str | None
    reason: str | None


def check_repository(  # noqa: PLR0913, PLR0917 - a checagem precisa das portas e dos limiares
    repo: RepoId,
    language: Language,
    releases: ReleaseLookup,
    checkout: RepositoryCheckout,
    detector_for: Callable[[Language], ModuleLayoutDetector],
    extractor_for: Callable[[Language], DependencyExtractor],
    classifier_for: Callable[[Language], ProductionFileClassifier],
    thresholds: AcceptanceThresholds,
) -> RepositoryCheck:
    """Tira o snapshot da última release e confere C11 e depois C12.

    C11 exige ao menos ``min_modules`` módulos de produção. Se reprova, o extrator nem
    roda (só o primeiro critério reprovado conta). Em C12, qualquer ``PermanentError``
    do extrator reprova o critério e o motivo é mantido. Um ``PermanentError`` do checkout
    ou do detector de módulos também reprova C12, pois o repositório não pôde ser analisado;
    nesse caso ``module_count`` é 0.
    """
    classifier = classifier_for(language)
    latest = _latest(releases, repo)
    try:
        snapshot = take_snapshot(
            checkout, detector_for(language), classifier, repo, latest.commit_sha
        )
    except PermanentError as error:
        return RepositoryCheck(0, EXTRACTOR_CRITERION, str(error))
    modules = len(snapshot.layout.modules)
    if modules < thresholds.min_modules:
        reason = f"{modules} production modules, need {thresholds.min_modules}"
        return RepositoryCheck(modules, MODULES_CRITERION, reason)
    return _check_extractor(snapshot, extractor_for(language), classifier, modules)


def _latest(releases: ReleaseLookup, repo: RepoId) -> ReleaseRecord:
    """Release de maior índice; ``ReleaseLookup.of`` já as devolve ordenadas."""
    return releases.of(repo)[-1]


def _check_extractor(
    snapshot: CodeSnapshot,
    extractor: DependencyExtractor,
    classifier: ProductionFileClassifier,
    modules: int,
) -> RepositoryCheck:
    """C12: o extrator precisa processar o snapshot sem ``PermanentError``."""
    try:
        production_edges(snapshot, extractor, classifier)
    except PermanentError as error:
        return RepositoryCheck(modules, EXTRACTOR_CRITERION, str(error))
    return RepositoryCheck(modules, None, None)


class CheckRepository:
    """Etapa 3: aplica C11 e C12 aos titulares do integrante e promove reservas.

    Um titular sem ``module_count`` ainda não foi checado. Quem reprova vira ``rejeitado``
    (C11) ou ``falha_extrator`` (C12) e a próxima reserva do integrante assume o lugar. O
    laço segue com os promovidos até não restar titular sem checagem.

    A chave de retomada é o próprio roster (``module_count`` vazio), então a política de
    pular unidades do checkpoint nunca é usada: o checkpoint só registra o resultado. ``only``
    seleciona as unidades de partida; uma reserva promovida por elas é checada na mesma
    execução, mesmo fora de ``only``.

    A próxima reserva é a de menor ``draw_position`` do integrante, a ordem do sorteio; reserva
    sem posição é ``ContractViolation``, sem recorrer à ordem do arquivo.

    Com ``jobs`` > 1 as verificações pendentes de cada passada rodam em paralelo (o checkout e o
    extrator, que são o trabalho caro, ficam fora de qualquer trava). A atualização do roster
    (ler, aplicar o resultado, promover a reserva e regravar) é uma região crítica própria da
    etapa, de modo que duas reprovações simultâneas promovem duas reservas distintas. A reserva
    promovida é sempre a de menor posição no sorteio, qualquer que seja a ordem de término, e
    por isso o roster final não depende de ``jobs``.
    """

    def __init__(  # noqa: PLR0913 - uma porta ou regra por dependência da etapa
        self,
        *,
        roster_reader: RecordReader[RepositoryRecord],
        roster_writer: RecordWriter[RepositoryRecord],
        release_reader: RecordReader[ReleaseRecord],
        checkout: RepositoryCheckout,
        detector_for: Callable[[Language], ModuleLayoutDetector],
        extractor_for: Callable[[Language], DependencyExtractor],
        classifier_for: Callable[[Language], ProductionFileClassifier],
        thresholds: AcceptanceThresholds,
        member: Member,
        logger: RunLogger,
        progress: ProgressStore,
    ) -> None:
        self._roster_reader = roster_reader
        self._roster_writer = roster_writer
        self._release_reader = release_reader
        self._checkout = checkout
        self._detector_for = detector_for
        self._extractor_for = extractor_for
        self._classifier_for = classifier_for
        self._thresholds = thresholds
        self._member = member
        self._logger = logger
        self._progress = progress
        self._roster_lock = threading.Lock()

    def run(self, options: StageOptions) -> RunSummary:
        """Checa os titulares do integrante até não restar nenhum sem checagem.

        Com ``force``, a primeira rodada refaz também os já checados.
        """
        runner = UnitOfWorkRunner(
            STAGE, self._progress, SkipNothing(), self._logger, max_workers=options.jobs
        )
        attempted: set[str] = set()
        followed: set[str] = set()
        summary = RunSummary((), (), ())
        units = self._pending_units(options, followed, attempted, recheck=options.force)
        while units:
            before = self._starter_ids()
            attempted.update(units)
            summary = _merge(summary, runner.run(units, self._check_unit))
            followed |= self._starter_ids() - before
            units = self._pending_units(options, followed, attempted, recheck=False)
        return summary

    def _starter_ids(self) -> frozenset[str]:
        """Titulares do integrante no roster atual."""
        return frozenset(record.repo_id.value for record in self._member_starters())

    def _member_starters(self) -> list[RepositoryRecord]:
        roster = RepositoryRoster(self._roster_reader.read_all())
        return [record for record in roster.starters() if record.member is self._member]

    def _pending_units(
        self, options: StageOptions, followed: set[str], attempted: set[str], *, recheck: bool
    ) -> list[str]:
        """Titulares a processar: selecionados ou promovidos, sem repetir unidade tentada."""
        wanted = [
            record.repo_id.value
            for record in self._member_starters()
            if (recheck or record.module_count is None)
            and (options.selects(record.repo_id) or record.repo_id.value in followed)
        ]
        return [unit for unit in wanted if unit not in attempted]

    def _check_unit(self, unit: str) -> None:
        """Checa um repositório, grava o resultado, promove se reprovou e regrava o roster."""
        with as_unit_error(unit):
            repo = RepoId.parse(unit)
            record = RepositoryRoster(self._roster_reader.read_all()).get(repo)
            result = self._run_check(record)
        self._record_result(unit, repo, result)

    def _record_result(self, unit: str, repo: RepoId, result: RepositoryCheck) -> None:
        """Lê o roster atual, aplica o resultado e regrava, tudo sob a trava do roster.

        O roster é lido de novo aqui, e não antes da checagem, porque outra unidade pode tê-lo
        mudado enquanto esta checava (por exemplo, promovendo uma reserva).
        """
        with self._roster_lock:
            records = self._roster_reader.read_all()
            with as_unit_error(unit):
                current = RepositoryRoster(records).get(repo)
            updated = _with_result(records, _apply_result(current, result))
            if result.failed is not None:
                updated = self._replace_failed(unit, result, updated)
            self._roster_writer.overwrite(updated)

    def _run_check(self, record: RepositoryRecord) -> RepositoryCheck:
        releases = _require_releases(self._release_reader.read_all(), record.repo_id)
        return check_repository(
            record.repo_id,
            record.language,
            releases,
            self._checkout,
            self._detector_for,
            self._extractor_for,
            self._classifier_for,
            self._thresholds,
        )

    def _replace_failed(
        self, unit: str, result: RepositoryCheck, records: list[RepositoryRecord]
    ) -> list[RepositoryRecord]:
        """Registra o motivo e troca o reprovado pela próxima reserva, se houver."""
        self._logger.failure(unit, f"{result.failed}: {result.reason}")
        promoted = list(promote_next_reserve(records, RepoId.parse(unit)))
        if promoted == records:
            self._logger.failure(
                unit, f"{result.failed} (no reserve left): {self._member} cannot replace {unit}"
            )
        else:
            self._logger.info(f"{self._member}: reserve promoted to replace {unit}")
        return promoted


def _require_releases(records: list[ReleaseRecord], repo: RepoId) -> ReleaseLookup:
    """Índice de releases; sem as do repositório, a etapa 2 ainda não rodou para ele."""
    releases = ReleaseLookup(records)
    try:
        releases.of(repo)
    except ContractViolation as violation:
        raise PermanentError(f"run revarq-collect-releases first: {violation}") from violation
    return releases


def _apply_result(record: RepositoryRecord, result: RepositoryCheck) -> RepositoryRecord:
    """Grava ``module_count`` e, se reprovou, o status e o critério reprovado."""
    if result.failed is None:
        return replace(record, module_count=result.module_count, failed_criteria=())
    return replace(
        record,
        module_count=result.module_count,
        status=_STATUS_BY_CRITERION[result.failed],
        failed_criteria=(result.failed,),
    )


def _with_result(
    records: list[RepositoryRecord], checked: RepositoryRecord
) -> list[RepositoryRecord]:
    return [checked if record.repo_id == checked.repo_id else record for record in records]


def _merge(first: RunSummary, second: RunSummary) -> RunSummary:
    return RunSummary(
        first.completed + second.completed,
        first.skipped + second.skipped,
        first.failed + second.failed,
    )
