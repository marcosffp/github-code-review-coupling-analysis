"""Raiz de composição: monta cada etapa do pipeline a partir da configuração."""

import math
import os
import threading
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from typing import Any, Final, Self

import httpx

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.adapters.analysis.csv_analysis_sink import CsvAnalysisSink
from revarq.adapters.analysis.matplotlib_renderer import MatplotlibChartRenderer
from revarq.adapters.analysis.statsmodels_residuals import StatsmodelsResiduals
from revarq.adapters.extractors.git_commit_diff_lister import GitCommitDiffLister
from revarq.adapters.extractors.git_commit_file_lister import GitCommitFileLister
from revarq.adapters.extractors.git_diff_import_extractor import GitDiffImportExtractor
from revarq.adapters.extractors.git_object_reader import GitObjectReader
from revarq.adapters.extractors.git_rename_resolver import GitRenameResolver
from revarq.adapters.extractors.ts_import_lister import NodeTsImportLister, npx_node_command
from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
from revarq.adapters.github.http.http_metrics import HttpMetrics, HttpMetricsSnapshot
from revarq.adapters.github.http.thread_activity import ThreadActivity
from revarq.adapters.github.http.token_pool import PoolLanes, TokenPool, token_id
from revarq.adapters.github.http.token_report import render_token_report, write_token_report_file
from revarq.adapters.modules.checkout_snapshot_tree import CheckoutSnapshotTree
from revarq.adapters.modules.json_modules_file_store import JsonModulesFileStore
from revarq.adapters.modules.storage_frozen_layout_source import StorageFrozenLayoutSource
from revarq.adapters.modules.storage_snapshot_index import StorageSnapshotIndex
from revarq.adapters.preflight.github_account_probe import GitHubAccountProbe
from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.adapters.qc.csv_collection_qc_store import CsvCollectionQcStore
from revarq.adapters.qc.json_run_metadata_store import JsonRunMetadataStore
from revarq.adapters.run_logging.activity_run_logger import ActivityRunLogger
from revarq.adapters.run_logging.file_run_logger import FileRunLogger
from revarq.adapters.runner.subprocess_bytes_runner import SubprocessBytesRunner
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.adapters.storage.analysis_loader import AnalysisLoader
from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.consolidation_files import consolidation_file
from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.excluded_repos_loader import load_excluded_repos
from revarq.adapters.storage.pull_request_store import StoragePullRequestStore
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.adapters.storage.schemas.candidates_decision import (
    CANDIDATE_DECISION_SCHEMA,
    CANDIDATE_EVALUATION_SCHEMA,
    RAW_EVIDENCE_SCHEMA,
)
from revarq.adapters.storage.schemas.candidates_list import CANDIDATE_LIST_SCHEMA
from revarq.adapters.storage.schemas.coupling import COUPLING_SCHEMA
from revarq.adapters.storage.schemas.deltas import DELTAS_SCHEMA
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.adapters.storage.schemas.edges import EDGES_SCHEMA
from revarq.adapters.storage.schemas.funnel_event import FUNNEL_EVENT_SCHEMA
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_COVERAGE_SCHEMA,
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.adapters.storage.schemas.study_metrics import (
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    RELIABILITY_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
)
from revarq.adapters.storage.snapshot_graph_store import StorageSnapshotGraphStore
from revarq.adapters.storage.study_analysis_loader import StudyAnalysisLoader
from revarq.adapters.storage.study_v13_loader import StudyV13Loader
from revarq.adapters.synchronized import (
    SynchronizedProgressStore,
    SynchronizedRecordReader,
    SynchronizedRecordWriter,
    SynchronizedRunLogger,
)
from revarq.adapters.system.system_clock import SystemClock
from revarq.adapters.system.system_environment_probe import SystemEnvironmentProbe
from revarq.adapters.system.system_sleeper import SystemSleeper
from revarq.adapters.vcs.git.git_cli_checkout import GitCliCheckout
from revarq.adapters.vcs.git.network_gate import NetworkGate
from revarq.adapters.vcs.git.resilient_checkout import ResilientCheckout
from revarq.application.eligibility_chain import eligibility_chain
from revarq.application.funnel_v13.current_decisions import CurrentDecisionReader
from revarq.application.funnel_v13.evaluator import CandidateVerdict, evaluate_candidate
from revarq.application.funnel_v13.evidence import (
    GitHubCandidateEvidence,
    StructuralMeasures,
    structural_from_assessment,
)
from revarq.application.funnel_v13.fail_fast import FailFastGuard
from revarq.application.funnel_v13.freshness import EvidenceFreshness
from revarq.application.funnel_v13.guarded import DiscardGuardEvidence
from revarq.application.funnel_v13.instrumented import InstrumentedEvidence
from revarq.application.funnel_v13.ledger import (
    EvidenceLedger,
    RecordingEvidence,
    recorded_metadata,
    recorded_structures,
)
from revarq.application.funnel_v13.monitoring import MonitoringReport, build_report
from revarq.application.funnel_v13.walk import (
    CandidateLists,
    Evaluate,
    FunnelWalk,
    Split,
    WalkStores,
    walk_plan,
)
from revarq.application.lane_map import LaneMap
from revarq.application.lane_scheduler import LaneScheduler
from revarq.application.preflight.preflight import bots_hash
from revarq.application.pull_request_archive import ArchivingPullRequestSource
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.run_metadata_recorder import RunMetadataRecorder
from revarq.application.run_stamp_builder import build_run_stamp, execution_id_in
from revarq.application.selection.candidate_list import CandidateListBuilder, candidate_query
from revarq.application.selection.candidate_structure import CandidateStructureAssessor
from revarq.application.selection.draw import DrawRepositories
from revarq.application.selection.github_evidence import GitHubEvidence
from revarq.application.selection.intermediate_snapshots import (
    IntermediateSnapshots,
    PairCompleter,
)
from revarq.application.selection.selection_criteria import selection_criteria
from revarq.application.selection.structure_measurer import StructureMeasurer
from revarq.application.selection.toolchain_preflight import check_toolchain
from revarq.application.snapshot_roster import SnapshotRosterReader
from revarq.application.snapshot_source import SnapshotSource
from revarq.application.stages.aggregate_coupling import AggregateCoupling, CouplingInputs
from revarq.application.stages.aggregate_module_windows import (
    AggregateModuleWindows,
    ModuleWindowInputs,
)
from revarq.application.stages.analyze import Analyze, StudySetup
from revarq.application.stages.check_candidate_structure import StructureAssessor
from revarq.application.stages.check_prefix import CheckPrefix
from revarq.application.stages.check_repository import CheckRepository
from revarq.application.stages.collect_pull_requests import CollectPullRequests
from revarq.application.stages.collect_releases import CollectReleases
from revarq.application.stages.collect_snapshots import CollectSnapshots
from revarq.application.stages.compute_delta import ComputeDelta, DeltaInputs
from revarq.application.stages.compute_metrics import (
    ComputeMetrics,
    MetricsInputs,
    MetricsOutputs,
    SarMetricsInputs,
    SarMetricsOutputs,
    SarMetricsSetup,
)
from revarq.application.stages.compute_study_metrics import (
    ComputeStudyMetrics,
    StudyMetricsInputs,
    StudyMetricsOutputs,
    StudyMetricsRules,
)
from revarq.application.stages.consolidate import Consolidate
from revarq.application.stages.define_modules import DefineModules
from revarq.application.stages.export_csv import ExportCsv
from revarq.application.stages.extract_edges import EdgeInputs, ExtractEdges
from revarq.application.stages.extract_pr_edges import ExtractPrEdges
from revarq.application.stages.extract_snapshot_edges import ExtractSnapshotEdges
from revarq.application.stages.select_repositories import EvaluateCandidates, SelectRepositories
from revarq.application.stages.validate_data import ExtractabilityOutput, ValidateData
from revarq.application.stages.validate_diff_local import ValidateDiffLocal
from revarq.application.study_structure import StudyStructureInputs
from revarq.application.unit_of_work import RunSummary
from revarq.config.app_config import AUTO, AppConfig
from revarq.config.data_paths import DataPaths
from revarq.config.selection_config import SelectionMode
from revarq.domain.criteria.criterion import RepositoryCriterion
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.errors import ConfigurationError, RevarqError
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.models.invariants import MAX_JOBS, MIN_JOBS
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.run_metadata import HttpActivity
from revarq.domain.models.run_stamp import UNKNOWN_STAMP, RunStamp
from revarq.domain.models.sha import Sha
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.hash_partition import hash_slot, split_by_hash
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.round_robin import split_round_robin
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.domain.study.calendar import STUDY_CALENDAR
from revarq.domain.validation.default_rules import default_validation_rules
from revarq.factories.export_files import export_files
from revarq.factories.extractor_factory import ExtractorFactory
from revarq.factories.frozen_layout_factory import FrozenLayoutFactory
from revarq.factories.github_http_stack import build_http_client, read_tokens
from revarq.factories.github_source_factory import GitHubSourceFactory
from revarq.factories.member_files import MemberFiles
from revarq.factories.module_layout_factory import ModuleLayoutFactory
from revarq.factories.roster_layout_detector import RosterLayoutDetector
from revarq.factories.storage_factory import StorageFactory
from revarq.factories.validation_files import justifications_reader, report_writer, text_writer
from revarq.ports.candidate_search import CandidateSearch
from revarq.ports.clock import Clock, Sleeper
from revarq.ports.collection_qc_store import CollectionQcStore
from revarq.ports.commit_activity import CommitActivitySource
from revarq.ports.commit_diff_lister import CommitDiffLister
from revarq.ports.commit_file_lister import CommitFileLister
from revarq.ports.consolidation_file import ConsolidationFile
from revarq.ports.contract_source import ContractSource
from revarq.ports.dependency_extractor import DependencyExtractor
from revarq.ports.diff_import_extractor import DiffImportExtractor
from revarq.ports.last_snapshot_index import LastSnapshotIndex
from revarq.ports.merged_count import MergedCountSource
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.progress_store import ProgressStore
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.release_source import ReleaseSource
from revarq.ports.rename_resolver import RenameResolver
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.repository_info import RepositoryInfoSource
from revarq.ports.repository_search import RepositorySearch
from revarq.ports.run_logger import RunLogger
from revarq.ports.run_metadata_store import RunEnvironmentProbe
from revarq.ports.search_tally import SearchTally
from revarq.ports.snapshot_extractor import SnapshotExtractor
from revarq.ports.snapshot_source import WindowCommitSource
from revarq.ports.storage import RecordReader, RecordWriter
from revarq.ports.toolchain_probe import ToolchainProbe

__all__ = ["CONSOLIDATED_SUFFIX", "FINAL_SUFFIX", "Container", "ContainerOverrides"]

_MAX_LOCAL_WORKERS: Final = 4
_RESERVED_CORES: Final = 2
_CODE_ROOT: Final = Path(__file__).resolve().parents[3]
CONSOLIDATED_SUFFIX: Final = "consolidado"
FINAL_SUFFIX: Final = "final"

_CONSOLIDATED_SCHEMAS: Final[tuple[Schema[Any], ...]] = (
    RELEASES_SCHEMA,
    SNAPSHOTS_SCHEMA,
    PULL_REQUESTS_SCHEMA,
    PULL_REQUEST_FILES_SCHEMA,
    REVIEWS_SCHEMA,
    INLINE_COMMENTS_SCHEMA,
    CONVERSATION_COMMENTS_SCHEMA,
    PULL_REQUEST_COMMITS_SCHEMA,
    EDGES_SCHEMA,
    COUPLING_SCHEMA,
    DELTAS_SCHEMA,
    MODULES_SCHEMA,
    MODULE_SUMMARIES_SCHEMA,
    SNAPSHOT_COVERAGE_SCHEMA,
    SNAPSHOT_EDGES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    PR_EDGES_SCHEMA,
    MODULE_WINDOWS_SCHEMA,
    DIFF_LOCAL_SCHEMA,
)
_NO_REASON: Final = "no reason recorded"
_ALREADY_CSV_NOTICE: Final = (
    'note: storage.adapter is "csv", so the data in {data} is already CSV; '
    "exporting canonical copies"
)

type _LanguageChoice[T] = Callable[[Language], T]


@dataclass(frozen=True, slots=True)
class ContainerOverrides:
    """Peças que os testes trocam por fakes; ``None`` mantém a implementação real."""

    clock: Clock | None = None
    sleeper: Sleeper | None = None
    transport: httpx.BaseTransport | None = None
    search: RepositorySearch | None = None
    info: RepositoryInfoSource | None = None
    releases: ReleaseSource | None = None
    pull_requests: PullRequestSource | None = None
    window_commits: WindowCommitSource | None = None
    candidate_search: CandidateSearch | None = None
    merged_counts: MergedCountSource | None = None
    commit_activity: CommitActivitySource | None = None
    checkout: RepositoryCheckout | None = None
    diff_extractor: DiffImportExtractor | None = None
    commit_files: CommitFileLister | None = None
    commit_diff: CommitDiffLister | None = None
    rename_resolver: RenameResolver | None = None
    extractors: _LanguageChoice[DependencyExtractor] | None = None
    snapshot_extractors: _LanguageChoice[SnapshotExtractor] | None = None
    detectors: _LanguageChoice[ModuleLayoutDetector] | None = None
    search_tally: SearchTally | None = None
    snapshot_index: LastSnapshotIndex | None = None
    environment: RunEnvironmentProbe | None = None
    structure_assessor: StructureAssessor | None = None
    pair_completer: PairCompleter | None = None
    accounts: Mapping[str, str] | None = None
    toolchain: ToolchainProbe | None = None


def _synchronized_reader[R](reader: RecordReader[R]) -> RecordReader[R]:
    return SynchronizedRecordReader(reader)


def _synchronized_writer[R](writer: RecordWriter[R]) -> RecordWriter[R]:
    return SynchronizedRecordWriter(writer)


def _chosen[T](override: T | None, build: Callable[[], T]) -> T:
    return override if override is not None else build()


def _known_hash(digest: str) -> str | None:
    """O hash da configuração atual, ou ``None`` se o ``AppConfig`` não veio de um arquivo."""
    return None if digest == UNKNOWN_STAMP.config_hash else digest


class Container:
    """Cria as etapas com as dependências da configuração, uma peça por vez e só se pedida.

    Usado como gerenciador de contexto: ele é dono do ``httpx.Client`` e o fecha na saída. O
    cliente e os tokens só existem quando uma etapa que usa o GitHub é pedida. Cada método de
    etapa lê os arquivos de entrada no momento da chamada, então uma etapa criada depois de
    outra rodar enxerga o que a anterior gravou.

    Tudo o que as etapas dividem entre threads (progresso, log, leitores e escritores) sai em
    decoradores com trava (``adapters.synchronized``). Nada é criado pela primeira vez dentro de
    uma thread de trabalho: as peças preguiçosas (``cached_property``) são montadas antes do
    despacho (ver ``_evidence_factory``).
    """

    def __init__(
        self,
        config: AppConfig,
        environ: Mapping[str, str] = os.environ,
        overrides: ContainerOverrides | None = None,
    ) -> None:
        self._config = config
        self._environ = environ
        self._overrides = overrides or ContainerOverrides()
        self._http: httpx.Client | None = None
        self._metrics: HttpMetrics | None = None
        self._pool: TokenPool | None = None
        self.listing_jobs = 1
        """Threads da listagem de candidatos; o comando a ajusta (1 = série, como antes)."""

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exception: object) -> None:
        self.close()

    def close(self) -> None:
        """Compacta o checkpoint, se foi usado, e fecha o cliente HTTP e o armazenamento.

        Tudo é fechado mesmo que uma etapa falhe; o primeiro erro é relançado no fim.
        """
        errors: list[Exception] = []
        for closer in (
            self._write_token_report,
            self._close_progress,
            self._close_http,
            self._close_storage,
        ):
            try:
                closer()
            except Exception as error:
                errors.append(error)
        if errors:
            raise errors[0]

    def _write_token_report(self) -> None:
        """Grava ``logs/tokens_<Pn>.json`` (sem tokens) para a retomada e a auditoria."""
        if self._pool is None:
            return
        path = self.paths.logs / f"tokens_{self._config.run.member.value}.json"
        write_token_report_file(path, self._pool.snapshots(self.clock.now()), self.clock.now())

    def _close_progress(self) -> None:
        progress = self.__dict__.get("progress")
        if progress is not None:
            progress.close()

    def _close_http(self) -> None:
        http, self._http = self._http, None
        if http is not None:
            http.close()

    def _close_storage(self) -> None:
        close_storage = getattr(self.__dict__.get("storage"), "close", None)
        if close_storage is not None:
            close_storage()

    @cached_property
    def paths(self) -> DataPaths:
        return DataPaths(self._config.run.data_dir)

    @cached_property
    def storage(self) -> StorageBackend:
        return StorageFactory().create(self._config.storage.adapter, self._config.run.data_dir)

    @cached_property
    def clock(self) -> Clock:
        return _chosen(self._overrides.clock, SystemClock)

    @cached_property
    def logger(self) -> RunLogger:
        return SynchronizedRunLogger(
            FileRunLogger(self.paths.log_file(self._config.run.member), self.clock)
        )

    @cached_property
    def progress(self) -> ProgressStore:
        files = self._files
        store = RecordProgressStore(
            files.reader(PROGRESS_SCHEMA), files.writer(PROGRESS_SCHEMA), self.clock
        )
        return SynchronizedProgressStore(store)

    @cached_property
    def github(self) -> GitHubSourceFactory:
        """As fontes do GitHub; só aqui os tokens são lidos e o cliente HTTP é aberto."""
        github = self._config.github
        tokens = read_tokens(self._environ, github.tokens_env)
        self._metrics = HttpMetrics()
        self._pool = TokenPool(
            tokens,
            self._token_accounts(tokens),
            disabled_ids=github.disabled_tokens,
            notify=self.logger.info,
        )
        if not self._pool.any_live():
            raise ConfigurationError("every token in the environment is disabled by configuration")
        client = build_http_client(
            github,
            tokens,
            self.paths.raw,
            self.clock,
            self._sleeper,
            client=self._open_http(),
            metrics=self._metrics,
            accounts=None,
            activity=self.activity,
            notify=self.logger.info,
            pool=self._pool,
        )
        return GitHubSourceFactory(
            github,
            client,
            ActivityRunLogger(self.logger, self.activity.count_discard),
            self.search_tally,
        )

    @cached_property
    def search_tally(self) -> SearchTally:
        """Onde a fonte de PRs registra as buscas; a coleta lê os totais daqui."""
        return _chosen(self._overrides.search_tally, InMemorySearchTally)

    def http_metrics(self) -> HttpMetricsSnapshot | None:
        """Contadores do cliente HTTP até agora; ``None`` se o GitHub não foi usado."""
        return None if self._metrics is None else self._metrics.snapshot()

    @cached_property
    def checkout(self) -> RepositoryCheckout:
        extractors = self._config.extractors
        return _chosen(
            self._overrides.checkout,
            lambda: ResilientCheckout(
                GitCliCheckout(
                    self._runner,
                    self.paths.work,
                    extractors.git_executable,
                    extractors.clone_timeout_seconds,
                ),
                self._sleeper,
                concurrency=extractors.git_concurrency,
                max_attempts=extractors.git_retries,
            ),
        )

    @cached_property
    def extractors(self) -> _LanguageChoice[DependencyExtractor]:
        return _chosen(
            self._overrides.extractors,
            lambda: ExtractorFactory(self._config.extractors, self._runner).for_language,
        )

    @cached_property
    def snapshot_extractors(self) -> _LanguageChoice[SnapshotExtractor]:
        return _chosen(
            self._overrides.snapshot_extractors,
            lambda: ExtractorFactory(self._config.extractors, self._runner).snapshot_for_language,
        )

    @cached_property
    def detectors(self) -> _LanguageChoice[ModuleLayoutDetector]:
        return _chosen(self._overrides.detectors, lambda: ModuleLayoutFactory().for_language)

    def failure_reasons(self, stage: str) -> dict[str, str]:
        """Motivo registrado no checkpoint de cada unidade da etapa que está em falha."""
        records = self._files.reader(PROGRESS_SCHEMA).read_all()
        return {
            record.unit: record.reason or _NO_REASON
            for record in records
            if record.stage == stage and record.status is ProgressStatus.FAILURE
        }

    def select_repositories(self) -> SelectRepositories | FunnelWalk:
        """O percurso do protocolo (modo ``protocol``) ou o sorteio do piloto (modo ``pilot``)."""
        if self._selection_mode() is SelectionMode.PROTOCOL:
            return self._shuffled_walk()
        return SelectRepositories(
            self._evaluate_candidates(), self.draw_repositories(), self.progress, self.logger
        )

    def auto_jobs(self) -> int:
        """Threads quando ``[run] jobs = 0``: ``threads_per_token`` por token habilitado.

        Cada token tem a sua thread dedicada (veja ``LaneScheduler``); a CPU local é limitada à
        parte por ``local_workers``. Sem tokens no ambiente (etapas que não usam a API), vale só
        o trabalho local. Tokens da mesma conta contam aqui, mas o coordenador usa uma pista por
        conta, porque eles dividem a cota.
        """
        try:
            tokens = read_tokens(self._environ, self._config.github.tokens_env)
        except ConfigurationError:
            return max(MIN_JOBS, min(MAX_JOBS, self.local_workers))
        disabled = set(self._config.github.disabled_tokens)
        enabled = sum(1 for token in tokens if token_id(token) not in disabled)
        return max(MIN_JOBS, min(MAX_JOBS, enabled * self._config.run.threads_per_token))

    def _lane_scheduler(self, jobs: int) -> LaneScheduler | None:
        """O coordenador de pistas, ou ``None`` (um só trabalhador, ou sem tokens reais)."""
        pool = self._pool
        if jobs == 1 or pool is None:
            return None
        per = self._config.run.threads_per_token
        cap = max(1, jobs // per)
        if self._config.github.max_lanes:
            cap = min(cap, self._config.github.max_lanes)
        return LaneScheduler(
            PoolLanes(pool),
            self.clock,
            self._sleeper,
            self.logger,
            max_lanes=cap,
            threads_per_lane=per,
        )

    def token_report(self) -> str:
        """Uma linha por token (sem o token): estado, pedidos, cota conhecida, erros e trabalho."""
        if self._pool is None:
            return ""
        return render_token_report(self._pool.snapshots(self.clock.now()))

    @property
    def local_workers(self) -> int:
        """Quantas extrações locais (clone, parse) rodam ao mesmo tempo: ``min(núcleos - 2, 4)``."""
        configured = self._config.run.local_workers
        if configured != AUTO:
            return configured
        return max(1, min(_MAX_LOCAL_WORKERS, (os.cpu_count() or 1) - _RESERVED_CORES))

    @cached_property
    def _structure_slots(self) -> threading.BoundedSemaphore:
        return threading.BoundedSemaphore(self.local_workers)

    def _selection_mode(self) -> SelectionMode:
        study_configured = self._config.study.window_end is not None
        return self._config.selection.resolved_mode(study_configured)

    def _shuffled_walk(self) -> FunnelWalk:
        config = self._config
        grid = config.study.grid()  # a configuração é conferida antes dos tokens
        self._check_toolchain()
        stores = WalkStores(
            decisions=self._writer(CANDIDATE_DECISION_SCHEMA),
            decision_reader=CurrentDecisionReader(self._reader(CANDIDATE_DECISION_SCHEMA)),
            evaluations=self._writer(CANDIDATE_EVALUATION_SCHEMA),
            events=self._writer(FUNNEL_EVENT_SCHEMA),
            event_reader=self._reader(FUNNEL_EVENT_SCHEMA),
            repositories={
                member: _synchronized_writer(self.storage.writer(REPOS_SCHEMA, member.value))
                for member in config.run.members
            },
        )
        return FunnelWalk(
            self._candidate_lists(),
            self._funnel_evaluator(grid),
            stores,
            self.progress,
            self.logger,
            seed=config.run.seed,
            target=self._walk_target(),
            members=config.run.members,
            now=self.clock.now,
            guard=self._guard,
            stamp=self.stamp,
            split=self._split(),
            owns=self._own_partition(),
            lane_scheduler=self._lane_scheduler,
            token_report=self.token_report,
            batch_floor=config.selection.walk_batch_floor,
        )

    def _own_partition(self) -> Callable[[RepoId], bool] | None:
        """Só os candidatos da fatia deste integrante, se ``own_partition``; senão todos."""
        selection = self._config.selection
        members = self._config.run.members
        if not selection.own_partition:
            return None
        # a configuração já exige que ``run.member`` esteja em ``run.members``
        index = members.index(self._config.run.member)
        salt, count = selection.partition_salt, len(members)
        return lambda repo: hash_slot(salt, repo.value, count) == index

    def _walk_target(self) -> int:
        """A meta do percurso: a global, ou a fatia dela com margem se a lista é particionada."""
        selection = self._config.selection
        if not selection.own_partition:
            return selection.target_approved
        share = selection.target_approved / len(self._config.run.members)
        return max(1, math.ceil(share * (1 + selection.partition_margin)))

    def _split(self) -> Split:
        selection = self._config.selection
        if selection.split == "hash":
            salt = selection.partition_salt
            return lambda items, members: split_by_hash(
                items, members, salt, lambda record: record.repo_id.value
            )
        return split_round_robin

    def _check_toolchain(self) -> None:
        """Verificação prévia: sem ferramentas utilizáveis, nenhum candidato é avaliado.

        Pulada quando o avaliador de estrutura foi trocado (testes) sem trocar a sonda.
        """
        overrides = self._overrides
        if overrides.toolchain is None and overrides.structure_assessor is not None:
            return
        probe = overrides.toolchain or self._environment_probe_system
        check_toolchain(probe, Language, self._config.extractors.dependency_cruiser_version)

    def _candidate_lists(self) -> CandidateLists:
        selection = self._config.selection
        builder = CandidateListBuilder(
            self._candidate_search,
            load_excluded_repos(selection.excluded_repos_file),
            self.logger,
        )

        def lists() -> list[Mapping[Language, tuple[RepoId, ...]]]:
            query = candidate_query(
                selection.list_min_stars, selection.list_max_stars, selection.thresholds
            )
            versions: list[Mapping[Language, tuple[RepoId, ...]]] = []
            for day in selection.list_dates or (self.clock.now().date(),):
                suffix = day.isoformat()
                reader = self.storage.reader(CANDIDATE_LIST_SCHEMA, suffix)
                writer = self.storage.writer(CANDIDATE_LIST_SCHEMA, suffix)
                versions.append(builder.build(query, reader, writer))
            return versions

        return lists

    def funnel_evaluator(self) -> Evaluate:
        """O avaliador do funil de um candidato, o mesmo que o percurso usa (para validar à mão)."""
        return self._funnel_evaluator(self._config.study.grid())

    def _funnel_evaluator(self, grid: FixedWindowGrid) -> Evaluate:
        """Avalia um candidato pelo funil; as fontes são resolvidas aqui, antes das threads."""
        selection = self._config.selection
        info, counts = self._info_source, self._merged_counts
        pull_requests = self._archiving_pull_requests(info)
        thresholds = selection.thresholds
        assessor = self._structure_assessor
        window_commits = self._window_commit_source
        bots_digest = bots_hash([*self._ai_agents.logins, *self._config.bots.extra_logins])
        ledger = EvidenceLedger(
            self._reader(RAW_EVIDENCE_SCHEMA), self._writer(RAW_EVIDENCE_SCHEMA)
        )

        slots = self._structure_slots

        intermediates = _chosen(
            self._overrides.pair_completer,
            lambda: IntermediateSnapshots(
                commits=window_commits,
                checkout=self.checkout,
                layouts=FrozenLayoutFactory().for_language,
                extractors=self.snapshot_extractors,
                thresholds=thresholds,
                bots=self._bots,
                ai_agents=self._ai_agents,
            ),
        )

        def measure_locally(
            measurer: StructureMeasurer,
            prs: tuple[PullRequest, ...],
            repo: RepoId,
            language: Language,
        ) -> StructuralMeasures:
            # clone e parse gastam disco e CPU: poucos por vez, qualquer que seja o nº de threads
            with slots:
                final = structural_from_assessment(measurer.measure(prs))
                return intermediates.complete(repo, language, final, prs)

        def evaluate(repo: RepoId, language: Language) -> CandidateVerdict:
            measurer = StructureMeasurer(
                repo, language, grid, window_commits, assessor.assess, selection.pilot_prs
            )
            evidence = GitHubCandidateEvidence(
                repo,
                info,
                counts,
                pull_requests,
                self._bots,
                self._ai_agents,
                lambda prs: measure_locally(measurer, prs, repo, language),
            )
            guarded = DiscardGuardEvidence(evidence, repo, self.activity, self._guard)
            recording = RecordingEvidence(
                guarded, repo, ledger, self.clock.now, self.stamp, bots_digest
            )
            measured = InstrumentedEvidence(recording, self.activity, self.clock.now)
            verdict = evaluate_candidate(measured, thresholds)
            return replace(verdict, costs=measured.costs)

        return evaluate

    def _archiving_pull_requests(self, info: RepositoryInfoSource) -> PullRequestSource:
        """A fonte de PRs do funil, que também grava cada PR buscado (uma só passagem pela API)."""
        study = self._config.study
        return ArchivingPullRequestSource(
            self._pull_request_source,
            store=StoragePullRequestStore(self.storage, self._config.run.member.value),
            info=info,
            member=self._config.run.member,
            bots=self._bots,
            ai_agents=self._ai_agents,
            type_classifier=PullRequestTypeClassifier(self._config.pr_type_table),
            logger=ActivityRunLogger(self.logger, self.activity.count_discard),
            tally=self.search_tally,
            qc_store=self._qc_store,
            window_of=STUDY_CALENDAR.window_of,
            large_pr_files=study.large_pr_files,
        )

    @property
    def _structure_assessor(self) -> StructureAssessor:
        return _chosen(
            self._overrides.structure_assessor,
            lambda: CandidateStructureAssessor(
                checkout=self.checkout,
                layouts=FrozenLayoutFactory().for_language,
                extractors=self.snapshot_extractors,
                diff_lister=self._commit_diff_lister,
                clock=self.clock,
            ),
        )

    def collect_releases(self) -> CollectReleases:
        count = self._config.selection.releases_per_repo
        return CollectReleases(
            roster_reader=self._reader(REPOS_SCHEMA),
            release_source=self._release_source,
            selector=ReleaseSelector(StableTagPolicy(), count),
            release_count=count,
            writer=self._writer(RELEASES_SCHEMA),
            progress=self.progress,
            logger=self.logger,
        )

    def _snapshot_roster(self) -> SnapshotRosterReader:
        return SnapshotRosterReader(
            self._reader(REPOS_SCHEMA),
            CurrentDecisionReader(self._reader(CANDIDATE_DECISION_SCHEMA)),
        )

    def collect_snapshots(self) -> CollectSnapshots:
        plan = self._config.study.snapshot_plan()  # a configuração é conferida antes dos tokens
        return CollectSnapshots(
            roster_reader=self._snapshot_roster(),
            source=self._window_commit_source,
            grid=plan,
            writer=self._writer(SNAPSHOTS_SCHEMA),
            progress=self.progress,
            logger=self.logger,
        )

    def check_repository(self) -> CheckRepository:
        return CheckRepository(
            roster_reader=self._reader(REPOS_SCHEMA),
            roster_writer=self._writer(REPOS_SCHEMA),
            release_reader=self._reader(RELEASES_SCHEMA),
            checkout=self.checkout,
            detector_for=self.detectors,
            extractor_for=self.extractors,
            classifier_for=production_files_for,
            thresholds=self._config.criteria,
            member=self._config.run.member,
            logger=self.logger,
            progress=self.progress,
        )

    def collect_pull_requests(self) -> CollectPullRequests:
        roster = self._roster()
        selection = self._config.selection
        study = self._config.study
        return CollectPullRequests(
            roster=roster,
            releases=self._release_lookup(),
            pr_source=self._pull_request_source,
            info=self._info_source,
            checkout=self.checkout,
            detector=RosterLayoutDetector(roster.starters(), self.detectors),
            bots=self._bots,
            type_classifier=PullRequestTypeClassifier(self._config.pr_type_table),
            ai_agents=self._ai_agents,
            sampler=SeededSampler(self._config.run.seed),
            delta_sample_size=selection.delta_sample_size,
            store=StoragePullRequestStore(self.storage, self._config.run.member.value),
            progress=self.progress,
            logger=self.logger,
            search_tally=self.search_tally,
            qc_store=self._qc_store,
            grid=study.collection_windows(),
            large_pr_files=study.large_pr_files,
        )

    def extract_edges(self) -> ExtractEdges:
        inputs = EdgeInputs(
            self._roster(), self._release_lookup(), self._reader(PULL_REQUESTS_SCHEMA)
        )
        return ExtractEdges(
            inputs,
            self._writer(EDGES_SCHEMA),
            self._snapshots(),
            self.extractors,
            progress=self.progress,
            logger=self.logger,
        )

    def aggregate_coupling(self) -> AggregateCoupling:
        inputs = CouplingInputs(self._roster(), self._release_lookup(), self._reader(EDGES_SCHEMA))
        return AggregateCoupling(
            inputs,
            self._writer(COUPLING_SCHEMA),
            self._snapshots(),
            progress=self.progress,
            logger=self.logger,
        )

    def compute_delta(self) -> ComputeDelta:
        inputs = DeltaInputs(
            self._roster(),
            self._reader(PULL_REQUESTS_SCHEMA),
            self._reader(EDGES_SCHEMA),
        )
        return ComputeDelta(
            inputs,
            self._writer(DELTAS_SCHEMA),
            self._snapshots(),
            progress=self.progress,
            logger=self.logger,
        )

    def define_modules(self) -> DefineModules:
        return DefineModules(
            roster_reader=self._snapshot_roster(),
            snapshot_trees=CheckoutSnapshotTree(self._snapshot_index, self.checkout),
            builder_for=FrozenLayoutFactory().for_language,
            modules_writer=self._writer(MODULES_SCHEMA),
            summary_writer=self._writer(MODULE_SUMMARIES_SCHEMA),
            modules_files=JsonModulesFileStore(self.paths.modules),
            progress=self.progress,
            logger=self.logger,
        )

    def extract_snapshot_edges(self) -> ExtractSnapshotEdges:
        return ExtractSnapshotEdges(
            roster_reader=self._snapshot_roster(),
            snapshots_reader=self._reader(SNAPSHOTS_SCHEMA),
            layouts=StorageFrozenLayoutSource(self._reader(MODULES_SCHEMA)),
            checkout=self.checkout,
            extractors=self.snapshot_extractors,
            store=StorageSnapshotGraphStore(self.storage, self._config.run.member.value),
            progress=self.progress,
            logger=self.logger,
            module_summaries=self._reader(MODULE_SUMMARIES_SCHEMA),
        )

    def aggregate_module_windows(self) -> AggregateModuleWindows:
        inputs = ModuleWindowInputs(
            roster=self._reader(REPOS_SCHEMA),
            snapshots=self._reader(SNAPSHOTS_SCHEMA),
            modules=self._reader(MODULES_SCHEMA),
            module_counts=self._reader(SNAPSHOT_MODULES_SCHEMA),
            edges=self._reader(SNAPSHOT_EDGES_SCHEMA),
            pull_requests=self._reader(PULL_REQUESTS_SCHEMA),
            pr_edges=self._reader(PR_EDGES_SCHEMA),
        )
        return AggregateModuleWindows(
            inputs,
            self._writer(MODULE_WINDOWS_SCHEMA),
            progress=self.progress,
            logger=self.logger,
            # no calendário v1.3 o snapshot w é o S_{w-1}: fim da janela de PRs w - 1
            pr_window_offset=1 if self._config.study.snapshot_grid == "calendar" else 0,
        )

    def extract_pr_edges(self) -> ExtractPrEdges:
        return ExtractPrEdges(
            roster_reader=self._reader(REPOS_SCHEMA),
            pull_request_reader=self._reader(PULL_REQUESTS_SCHEMA),
            file_reader=self._reader(PULL_REQUEST_FILES_SCHEMA),
            snapshot_trees=CheckoutSnapshotTree(self._snapshot_index, self.checkout),
            builder_for=FrozenLayoutFactory().for_language,
            extractor=self._diff_extractor,
            commit_files=self._commit_files,
            rename_resolver=self._rename_resolver,
            edges_writer=self._writer(PR_EDGES_SCHEMA),
            pull_request_writer=self._writer(PULL_REQUESTS_SCHEMA),
            progress=self.progress,
            logger=self.logger,
        )

    def validate_diff_local(self) -> ValidateDiffLocal:
        return ValidateDiffLocal(
            roster_reader=self._reader(REPOS_SCHEMA),
            pull_request_reader=self._reader(PULL_REQUESTS_SCHEMA),
            file_reader=self._reader(PULL_REQUEST_FILES_SCHEMA),
            edge_reader=self._reader(PR_EDGES_SCHEMA),
            layouts=StorageFrozenLayoutSource(self._reader(MODULES_SCHEMA)),
            checkout=self.checkout,
            extractors=self.snapshot_extractors,
            local_extractor=self._diff_extractor,
            diff_lister=self._commit_diff_lister,
            rename_resolver=self._rename_resolver,
            rows_reader=self._reader(DIFF_LOCAL_SCHEMA),
            rows_writer=self._writer(DIFF_LOCAL_SCHEMA),
            progress=self.progress,
            logger=self.logger,
            sampler=SeededSampler(self._config.run.seed),
            size=self._config.study.diff_local_gate_prs,
            summary_writer=text_writer(self.paths.diff_local_summary(self._config.run.member)),
        )

    def validate_data(self) -> ValidateData:
        member = self._config.run.member
        return ValidateData(
            self._contract_source(),
            default_validation_rules(
                self._config.study.configured_grid(),
                self._config.study.unresolved_ratio_max,
                self._config.study.diff_local_min_agreement,
                self._config.study.configured_snapshot_plan(),
                self._config.study.pr_windows(),
            ),
            report_writer(self.paths.validation_report(member)),
            justifications_reader(self.paths.justifications(member)),
            member,
            quality=self._qc_store,
            extractability=ExtractabilityOutput(
                text_writer(self.paths.extractability(member)),
                self._config.study.unresolved_ratio_max,
            ),
        )

    def consolidate(self) -> Consolidate:
        return Consolidate(
            [self._consolidation(schema) for schema in _CONSOLIDATED_SCHEMAS],
            self._consolidation(REPOS_SCHEMA),
            self.storage.writer(REPOS_SCHEMA, FINAL_SUFFIX),
            self._config.run.members,
            guard=self.check_prefix().run,
            freshness=EvidenceFreshness(
                self._config.run.members,
                lambda member: self.storage.reader(RAW_EVIDENCE_SCHEMA, member.value),
                lambda member: CurrentDecisionReader(
                    self.storage.reader(CANDIDATE_DECISION_SCHEMA, member.value)
                ),
                self.clock.now,
            ).require,
        )

    def check_prefix(self) -> CheckPrefix:
        """A conferência do prefixo global (4.5): cada máquina tem de cobrir até o aprovado K."""
        return CheckPrefix(
            self._config.run.members,
            lambda member: CurrentDecisionReader(
                self.storage.reader(CANDIDATE_DECISION_SCHEMA, member.value)
            ),
            self._config.selection.target_approved,
            self.logger,
            self._slice_size,
            config_hash=_known_hash(self._config.config_hash),
        )

    def _slice_size(self, member: Member) -> int | None:
        """Candidatos da fatia do integrante nas listas gravadas; ``None`` sem partição própria."""
        selection = self._config.selection
        if not selection.own_partition:
            return None
        members = self._config.run.members
        index = members.index(member)
        plan = walk_plan(self._config.run.seed, self._saved_lists())
        return sum(
            1
            for repo, _, _ in plan
            if hash_slot(selection.partition_salt, repo.value, len(members)) == index
        )

    def compute_metrics(self) -> ComputeMetrics:
        storage = self.storage
        inputs = MetricsInputs(
            pull_requests=_synchronized_reader(
                storage.reader(PULL_REQUESTS_SCHEMA, CONSOLIDATED_SUFFIX)
            ),
            deltas=_synchronized_reader(storage.reader(DELTAS_SCHEMA, CONSOLIDATED_SUFFIX)),
            couplings=_synchronized_reader(storage.reader(COUPLING_SCHEMA, CONSOLIDATED_SUFFIX)),
            releases=_synchronized_reader(storage.reader(RELEASES_SCHEMA, CONSOLIDATED_SUFFIX)),
        )
        outputs = MetricsOutputs(
            pull_request_metrics=_synchronized_writer(
                storage.writer(PULL_REQUEST_METRICS_SCHEMA, CONSOLIDATED_SUFFIX)
            ),
            release_metrics=_synchronized_writer(
                storage.writer(RELEASE_METRICS_SCHEMA, CONSOLIDATED_SUFFIX)
            ),
        )
        return ComputeMetrics(inputs, outputs, self._sar_setup())

    def compute_study_metrics(self) -> ComputeStudyMetrics:
        """As métricas v1.3 (DR, TI, AR, NR, SAR ponderado, ``x_k``, confiabilidade)."""
        config = self._config

        def reader[R](schema: Schema[R]) -> RecordReader[R]:
            return _synchronized_reader(self.storage.reader(schema, CONSOLIDATED_SUFFIX))

        def writer[R](schema: Schema[R]) -> RecordWriter[R]:
            return _synchronized_writer(self.storage.writer(schema, CONSOLIDATED_SUFFIX))

        def decisions() -> list[FunnelDecisionRecord]:
            return [
                record
                for member in config.run.members
                for record in CurrentDecisionReader(
                    self.storage.reader(CANDIDATE_DECISION_SCHEMA, member.value)
                ).read_all()
            ]

        def renames(repo: RepoId, before: Sha, after: Sha) -> dict[str, str]:
            """Caminho antigo -> novo entre dois snapshots, pelo ``git diff -M`` do clone."""
            root = self.checkout.checkout(repo, after)
            found = self._rename_resolver.renames(root, before.value, after.value)
            return {old: new for new, old in found.items()}

        def metadata() -> dict[RepoId, RepositoryMetadata]:
            rows = [
                row
                for member in config.run.members
                for row in self.storage.reader(RAW_EVIDENCE_SCHEMA, member.value).read_all()
            ]
            return recorded_metadata(rows)

        def structures() -> dict[RepoId, StructuralMeasures]:
            rows = [
                row
                for member in config.run.members
                for row in self.storage.reader(RAW_EVIDENCE_SCHEMA, member.value).read_all()
            ]
            return recorded_structures(rows)

        return ComputeStudyMetrics(
            StudyMetricsInputs(
                repositories=reader(REPOS_SCHEMA),
                pull_requests=reader(PULL_REQUESTS_SCHEMA),
                files=reader(PULL_REQUEST_FILES_SCHEMA),
                reviews=reader(REVIEWS_SCHEMA),
                inline_comments=reader(INLINE_COMMENTS_SCHEMA),
                conversation_comments=reader(CONVERSATION_COMMENTS_SCHEMA),
                commits=reader(PULL_REQUEST_COMMITS_SCHEMA),
                decisions=decisions,
                structures=structures,
                snapshots=StudyStructureInputs(
                    snapshots=reader(SNAPSHOTS_SCHEMA),
                    edges=reader(SNAPSHOT_EDGES_SCHEMA),
                    modules=reader(SNAPSHOT_MODULES_SCHEMA),
                    coverage=reader(SNAPSHOT_COVERAGE_SCHEMA),
                    renames=renames,
                ),
                layouts=StorageFrozenLayoutSource(reader(MODULES_SCHEMA)),
                metadata=metadata,
            ),
            StudyMetricsOutputs(
                repositories=writer(REPOSITORY_REVIEW_SCHEMA),
                pull_requests=writer(STUDY_PULL_REQUEST_SCHEMA),
                windows=writer(REPOSITORY_WINDOW_SCHEMA),
                reliability=writer(RELIABILITY_SCHEMA),
                module_pairs=writer(MODULE_PAIR_SCHEMA),
                module_totals=writer(MODULE_TOTAL_SCHEMA),
            ),
            StudyMetricsRules(
                calendar=STUDY_CALENDAR,
                weights=config.study.sar_weights,
                n_min=config.selection.thresholds.n_min,
                bots=self._bots,
                ai_agents=self._ai_agents,
                min_parsed_ratio=config.selection.thresholds.min_parsed_ratio,
            ),
            StatsmodelsResiduals(),
            self.logger,
        )

    def _sar_setup(self) -> SarMetricsSetup | None:
        """A parte nova do ``compute-metrics``; sem ``[study].window_end`` ela é pulada."""
        if self._config.study.window_end is None:
            self.logger.info(
                "warning: metricas_pr_sar and metricas_modulo_janela skipped: "
                "study.window_end is not set in [study]"
            )
            return None
        storage = self.storage

        def reader[R](schema: Schema[R]) -> RecordReader[R]:
            return _synchronized_reader(storage.reader(schema, CONSOLIDATED_SUFFIX))

        def writer[R](schema: Schema[R]) -> RecordWriter[R]:
            return _synchronized_writer(storage.writer(schema, CONSOLIDATED_SUFFIX))

        return SarMetricsSetup(
            SarMetricsInputs(
                repositories=reader(REPOS_SCHEMA),
                reviews=reader(REVIEWS_SCHEMA),
                inline_comments=reader(INLINE_COMMENTS_SCHEMA),
                conversation_comments=reader(CONVERSATION_COMMENTS_SCHEMA),
                pr_edges=reader(PR_EDGES_SCHEMA),
                module_windows=reader(MODULE_WINDOWS_SCHEMA),
            ),
            SarMetricsOutputs(
                pull_request_sar=writer(PULL_REQUEST_SAR_SCHEMA),
                module_window_sar=writer(MODULE_WINDOW_SAR_SCHEMA),
            ),
            StatsmodelsResiduals(),
            self.logger,
        )

    def export_csv(self) -> ExportCsv:
        files = export_files(
            self.storage,
            self.paths.export,
            self._config.run.member,
            consolidated=CONSOLIDATED_SUFFIX,
            final=FINAL_SUFFIX,
            members=self._config.run.members,
        )
        already_csv = self._config.storage.adapter == "csv"
        notice = _ALREADY_CSV_NOTICE.format(data=self.paths.data) if already_csv else None
        return ExportCsv(files, self.logger, notice)

    def analyze(self) -> Analyze:
        paths = self.paths
        statistics = AnalysisStatistics()
        return Analyze(
            AnalysisLoader(self.storage, CONSOLIDATED_SUFFIX),
            statistics,
            MatplotlibChartRenderer(),
            CsvAnalysisSink(paths.analysis, paths.charts),
            self.logger,
            self._study_setup(statistics),
        )

    def _study_setup(self, statistics: AnalysisStatistics) -> StudySetup | None:
        """As análises do protocolo só rodam com ``[study].window_end``, como as tabelas delas."""
        if self._config.study.window_end is None:
            return None
        loader = StudyAnalysisLoader(self.storage, CONSOLIDATED_SUFFIX)
        return StudySetup(
            loader,
            statistics,
            self._config.analysis,
            self._config.run.seed,
            StudyV13Loader(self.storage, CONSOLIDATED_SUFFIX),
            legacy=self._config.study.snapshot_grid != "calendar",
        )

    def record_run_metadata(self, stage: str, summary: RunSummary) -> None:
        """Grava em ``logs/metadados_Pn.json`` o resultado da execução da etapa (protocolo 7.11)."""
        config = self._config
        recorder = RunMetadataRecorder(
            JsonRunMetadataStore(self.paths.run_metadata(config.run.member)),
            self.clock,
            self._environment_probe,
            seed=config.run.seed,
            token_env=config.github.tokens_env,
        )
        reasons = self.failure_reasons(stage) if summary.has_failures else {}
        recorder.record(stage, summary, reasons, self._http_activity())

    def _http_activity(self) -> HttpActivity | None:
        snapshot = self.http_metrics()
        if snapshot is None:
            return None
        return HttpActivity(
            snapshot.requests,
            snapshot.network_requests,
            snapshot.retry_waits,
            snapshot.rate_limit_waits,
            snapshot.rate_limit_wait_seconds,
        )

    @cached_property
    def _snapshot_index(self) -> LastSnapshotIndex:
        """Índice dos snapshots, lido da tabela ``snapshots`` da etapa ``collect-snapshots``.

        O último snapshot de cada repositório é o da maior janela que tem commit.
        """
        override = self._overrides.snapshot_index
        if override is not None:
            return override
        return StorageSnapshotIndex(self._reader(SNAPSHOTS_SCHEMA))

    @cached_property
    def _object_reader(self) -> GitObjectReader:
        """Leitor de objetos do git; divide com o checkout o portão de rede (limite e repetição)."""
        extractors = self._config.extractors
        network = getattr(self.checkout, "network", None)
        return GitObjectReader(
            self._runner,
            SubprocessBytesRunner(),
            extractors.git_executable,
            extractors.clone_timeout_seconds,
            network=network if isinstance(network, NetworkGate) else None,
        )

    @cached_property
    def _diff_extractor(self) -> DiffImportExtractor:
        extractors = self._config.extractors
        return _chosen(
            self._overrides.diff_extractor,
            lambda: GitDiffImportExtractor(
                self._object_reader,
                NodeTsImportLister(
                    self._runner,
                    npx_node_command(extractors.npx_executable, extractors.typescript_version),
                    extractors.command_timeout_seconds,
                ),
            ),
        )

    @cached_property
    def _commit_files(self) -> CommitFileLister:
        return _chosen(
            self._overrides.commit_files, lambda: GitCommitFileLister(self._object_reader)
        )

    @cached_property
    def _rename_resolver(self) -> RenameResolver:
        extractors = self._config.extractors
        return _chosen(
            self._overrides.rename_resolver,
            lambda: GitRenameResolver(
                self._runner,
                self._object_reader,
                extractors.git_executable,
                extractors.command_timeout_seconds,
            ),
        )

    @cached_property
    def _commit_diff_lister(self) -> CommitDiffLister:
        extractors = self._config.extractors
        return _chosen(
            self._overrides.commit_diff,
            lambda: GitCommitDiffLister(
                self._runner, extractors.git_executable, extractors.command_timeout_seconds
            ),
        )

    @cached_property
    def _qc_store(self) -> CollectionQcStore:
        return CsvCollectionQcStore(self.paths.collection_qc(self._config.run.member))

    @cached_property
    def _environment_probe_system(self) -> SystemEnvironmentProbe:
        extractors = self._config.extractors
        return SystemEnvironmentProbe(
            self._runner,
            code_root=Path(__file__).resolve().parent,
            git_executable=extractors.git_executable,
            node_executable="node",
            dependency_cruiser_version=extractors.dependency_cruiser_version,
            typescript_version=extractors.typescript_version,
        )

    @cached_property
    def _environment_probe(self) -> RunEnvironmentProbe:
        return _chosen(self._overrides.environment, lambda: self._environment_probe_system)

    @cached_property
    def _files(self) -> MemberFiles:
        return MemberFiles(self.storage, self._config.run.member)

    @cached_property
    def _sleeper(self) -> Sleeper:
        return _chosen(self._overrides.sleeper, SystemSleeper)

    @cached_property
    def _runner(self) -> SubprocessRunner:
        return SubprocessRunner()

    @cached_property
    def _bots(self) -> BotDetector:
        # um agente de IA também é uma conta automatizada, então conta como bot nas métricas
        logins = (*self._config.bots.extra_logins, *self._ai_agents.logins)
        return BotDetector(logins)

    @cached_property
    def _ai_agents(self) -> AiAgentDetector:
        return AiAgentDetector(self._config.bots.ai_agent_logins)

    @cached_property
    def _candidate_search(self) -> CandidateSearch:
        override = self._overrides.candidate_search
        if override is not None:
            return override
        # a listagem usa as pistas só se o comando pediu mais de uma thread (``listing_jobs``)
        return self.github.candidate_search(
            LaneMap(lambda: self._lane_scheduler(self.listing_jobs))
        )

    @cached_property
    def _merged_counts(self) -> MergedCountSource:
        override = self._overrides.merged_counts
        return override if override is not None else self.github.merged_counts()

    @cached_property
    def _commit_activity(self) -> CommitActivitySource:
        override = self._overrides.commit_activity
        return override if override is not None else self.github.commit_activity()

    @cached_property
    def _search_source(self) -> RepositorySearch:
        override = self._overrides.search
        return override if override is not None else self.github.repository_search()

    @cached_property
    def _info_source(self) -> RepositoryInfoSource:
        override = self._overrides.info
        return override if override is not None else self.github.repository_info()

    @cached_property
    def _release_source(self) -> ReleaseSource:
        override = self._overrides.releases
        return override if override is not None else self.github.releases()

    def _token_accounts(self, tokens: tuple[str, ...]) -> Mapping[str, str] | None:
        """Token → conta, para dividir a cota por conta (decisão 8). Um token só não precisa."""
        if self._overrides.accounts is not None:
            return self._overrides.accounts
        if len(tokens) < 2:  # noqa: PLR2004 - com um token a conta não muda nada
            return None
        github = self._config.github
        probe = GitHubAccountProbe(self._open_http(), tokens, github.api_url, github.graphql_url)
        try:
            identities = probe.identify()
        except RevarqError as error:
            # sem saber a conta de cada token, tokens da mesma conta contariam cotas separadas e
            # a coleta esgotaria a de verdade (decisão 8): não segue com o orçamento por token
            raise ConfigurationError(
                f"cannot tell which account each token belongs to: {error}"
            ) from error
        return {
            token: identity.account_id for token, identity in zip(tokens, identities, strict=True)
        }

    @cached_property
    def run_id(self) -> str:
        """Identifica esta execução em cada evento do funil."""
        return uuid.uuid4().hex

    @cached_property
    def stamp(self) -> RunStamp:
        """O carimbo de cada linha que o funil grava: coleta, execução, código e configuração."""
        config = self._config
        return build_run_stamp(
            self._runner,
            _CODE_ROOT,
            config.extractors.git_executable,
            config.config_hash,
            execution_id_in(self.paths.logs / "execucao_id.txt"),
            self.run_id,
        )

    @cached_property
    def _guard(self) -> FailFastGuard:
        return FailFastGuard()

    @cached_property
    def activity(self) -> ThreadActivity:
        """Pedidos, esperas e descartes de cada thread, que o funil atribui ao candidato."""
        return ThreadActivity()

    def monitoring_report(self, hours_left: float | None = None) -> MonitoringReport:
        """O relatório de monitoramento a partir do que já está gravado (não chama a rede)."""
        decisions = CurrentDecisionReader(self._reader(CANDIDATE_DECISION_SCHEMA)).read_all()
        events = self._reader(FUNNEL_EVENT_SCHEMA).read_all()
        discovered = len(walk_plan(self._config.run.seed, self._saved_lists()))
        return build_report(
            events,
            decisions,
            discovered,
            self._config.selection.target_approved,
            self.clock.now(),
            hours_left,
        )

    def _saved_lists(self) -> list[Mapping[Language, tuple[RepoId, ...]]]:
        """As listas de candidatos já gravadas; nunca consulta a API (o monitor não usa a rede)."""
        selection = self._config.selection
        excluded = frozenset(load_excluded_repos(selection.excluded_repos_file))
        versions: list[Mapping[Language, tuple[RepoId, ...]]] = []
        for day in selection.list_dates or (self.clock.now().date(),):
            entries = self.storage.reader(CANDIDATE_LIST_SCHEMA, day.isoformat()).read_all()
            versions.append(
                {
                    language: tuple(
                        e.repo_id
                        for e in entries
                        if e.language is language and e.repo_id not in excluded
                    )
                    for language in Language
                }
            )
        return versions

    def smoke_sources(self) -> tuple[RepositoryInfoSource, PullRequestSource]:
        """As fontes de metadados e de PRs reais, para o teste de fumaça do Preflight."""
        return self._info_source, self._pull_request_source

    @cached_property
    def _pull_request_source(self) -> PullRequestSource:
        override = self._overrides.pull_requests
        return override if override is not None else self.github.pull_requests()

    @cached_property
    def _window_commit_source(self) -> WindowCommitSource:
        override = self._overrides.window_commits
        return override if override is not None else self.github.window_commits()

    def _open_http(self) -> httpx.Client:
        if self._http is None:
            timeout = self._config.github.timeout_seconds
            self._http = httpx.Client(timeout=timeout, transport=self._overrides.transport)
        return self._http

    def _reader[R](self, schema: Schema[R]) -> RecordReader[R]:
        """Leitor do arquivo do integrante, com trava; um novo a cada chamada."""
        return _synchronized_reader(self._files.reader(schema))

    def _writer[R](self, schema: Schema[R]) -> RecordWriter[R]:
        """Escritor do arquivo do integrante, com trava; um novo a cada chamada."""
        return _synchronized_writer(self._files.writer(schema))

    def _roster(self) -> RepositoryRoster:
        return RepositoryRoster(self._reader(REPOS_SCHEMA).read_all())

    def _release_lookup(self) -> ReleaseLookup:
        return ReleaseLookup(self._reader(RELEASES_SCHEMA).read_all())

    def _snapshots(self) -> SnapshotSource:
        return SnapshotSource(self.checkout, self.detectors)

    def _evaluate_candidates(self) -> EvaluateCandidates:
        return EvaluateCandidates(
            self._search_source,
            self._evidence_factory(),
            self._criteria_of,
            self._writer(CANDIDATES_SCHEMA),
            self.progress,
            self.logger,
            self._config.criteria.min_stars,
            self._config.selection.search_limit,
            self._config.selection.starters_per_language,
            self._config.selection.reserves_per_language,
            self._config.selection.stop_when_ready,
            self._reader(CANDIDATES_SCHEMA),
        )

    def draw_repositories(self) -> DrawRepositories:
        selection = self._config.selection
        return DrawRepositories(
            self._reader(CANDIDATES_SCHEMA),
            {
                member: _synchronized_writer(self.storage.writer(REPOS_SCHEMA, member.value))
                for member in Member
            },
            SeededSampler(self._config.run.seed),
            self.progress,
            self.logger,
            selection.starters_per_language,
            selection.reserves_per_language,
        )

    def _evidence_factory(self) -> Callable[[RepoId, Language], RepositoryEvidence]:
        """Fábrica de evidências de um candidato.

        As peças preguiçosas (fontes do GitHub, detector de bots) são resolvidas aqui, antes do
        despacho às threads, e não na primeira avaliação, que já rodaria dentro de uma thread.
        """
        info = self._info_source
        releases = self._release_source
        pull_requests = self._pull_request_source
        bots = self._bots

        def evidence_of(repo: RepoId, language: Language) -> RepositoryEvidence:
            branch = info.metadata(repo).default_branch
            return GitHubEvidence(
                repo=repo,
                info=info,
                releases=releases,
                pull_requests=pull_requests,
                clock=self.clock,
                bots=bots,
                tag_policy=StableTagPolicy(),
                release_count=self._config.selection.releases_per_repo,
                eligibility=eligibility_chain(branch, bots, production_files_for(language)),
                thresholds=self._config.criteria,
            )

        return evidence_of

    def _criteria_of(self, language: Language) -> tuple[RepositoryCriterion, ...]:
        return selection_criteria(self._config.criteria, language)

    def _contract_source(self) -> ContractSource:
        return CsvContractLoader(self.storage)

    def _consolidation[R](self, schema: Schema[R]) -> ConsolidationFile[R]:
        return consolidation_file(self.storage, schema, CONSOLIDATED_SUFFIX)
