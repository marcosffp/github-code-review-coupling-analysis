"""Etapa 4: coleta de todos os PRs integrados de cada repositório titular (censo)."""

from dataclasses import replace

from revarq.application.checked_selection import select_checked_starters
from revarq.application.code_snapshot import take_snapshot
from revarq.application.pull_request_bundle_builder import build_pull_request_bundle
from revarq.application.pull_request_census import (
    PlacedPullRequest,
    census_of_pull_requests,
    collection_intervals,
)
from revarq.application.pull_request_record_builder import build_pull_request_record
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation
from revarq.domain.models.collection_qc_record import CollectionQcRecord
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.pull_request_record import GHOST_LOGIN, PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.search_totals import SearchTotals
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.review_activity.review_activity import measure_review_activity
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.production_files import ProductionFileClassifier, production_files_for
from revarq.domain.rules.pull_request_shape import LARGE_PULL_REQUEST_FILES
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.sampling.delta_sample import select_delta_sample
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.ports.collection_qc_store import CollectionQcStore
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.progress_store import ProgressStore
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.pull_request_store import PullRequestStore
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.repository_info import RepositoryInfoSource
from revarq.ports.run_logger import RunLogger
from revarq.ports.search_tally import SearchTally

__all__ = ["CollectPullRequests"]


class CollectPullRequests:
    """Grava todos os PRs integrados de cada titular, de qualquer autor, um PR por vez.

    É um censo (L1, L6, D2): não há amostra por repositório nem filtro de elegibilidade. Bots,
    agentes de IA e PRs sem revisão entram e são marcados. A regra antiga de elegibilidade
    (autor humano, revisor humano e código de produção) só restringe a escolha da amostra de
    ΔI (``delta_sample_size`` PRs por repositório), que alimenta as etapas 5 a 7 até o Plano 10.

    Cada PR é gravado com as suas linhas de detalhe (arquivos, reviews, comentários e commits)
    por ``PullRequestStore.save``, que garante que uma linha em ``pr_dados`` só existe com todos
    os filhos (transação no SQLite; filhos primeiro e a linha do PR por último no CSV). A
    retomada consulta o armazenamento, não o checkpoint: os PRs já gravados não são buscados
    nem montados de novo. Uma falha no meio da unidade deixa gravados os PRs anteriores, marca
    a unidade com falha e a próxima execução continua do que falta. ``--force`` apaga os PRs do
    repositório antes e coleta tudo de novo.

    Com ``grid`` (``[study]``), a busca cobre a união do intervalo das releases e da grade de
    janelas fixas, e cada PR ganha ``janela_fixa`` pela data de merge (vazia fora da grade). A
    ``janela`` por release segue como antes e fica vazia para o PR só da grade; esse PR usa o
    layout da release mais próxima. Sem ``grid`` nada muda em relação ao piloto.

    A marca de amostra de ΔI depende do repositório inteiro, então é calculada no fim, sobre os
    PRs gravados (os de antes e os novos), e só reescreve ``pr_dados`` se alguma marca mudou.

    Ao fim de cada repositório coletado, a etapa grava uma linha de controle de qualidade
    (protocolo 7.12, ``logs/qc_coleta_Pn.csv``): o número de PRs no armazenamento contra a soma
    dos ``issueCount`` das buscas (``search_tally``), buscas no teto de 1000 e PRs truncados. A
    soma não depende de ``known``, porque a retomada refaz as buscas, então uma coleta retomada
    continua comparável com o total gravado (os de antes e os novos). Uma unidade que falha não
    grava linha; a linha de uma execução anterior permanece até a próxima conclusão. Sem
    ``qc_store`` nada é gravado; sem ``search_tally`` a soma fica desconhecida (``NA``) e o
    controle não passa.

    A unidade de trabalho é o repositório titular já checado pela etapa 3 (``module_count``
    preenchido); titular selecionado sem checagem é pulado e registrado. Dado ruim de um repositório
    (``ContractViolation``) falha só a unidade dele.
    """

    STAGE = "collect-pull-requests"

    def __init__(  # noqa: PLR0913 - uma dependência por porta usada pela etapa
        self,
        *,
        roster: RepositoryRoster,
        releases: ReleaseLookup,
        pr_source: PullRequestSource,
        info: RepositoryInfoSource,
        checkout: RepositoryCheckout,
        detector: ModuleLayoutDetector,
        bots: BotDetector,
        ai_agents: AiAgentDetector,
        type_classifier: PullRequestTypeClassifier,
        sampler: SeededSampler,
        delta_sample_size: int,
        store: PullRequestStore,
        progress: ProgressStore,
        logger: RunLogger,
        search_tally: SearchTally | None = None,
        qc_store: CollectionQcStore | None = None,
        grid: FixedWindowGrid | None = None,
        large_pr_files: int = LARGE_PULL_REQUEST_FILES,
    ) -> None:
        self._roster = roster
        self._releases = releases
        self._pr_source = pr_source
        self._info = info
        self._checkout = checkout
        self._detector = detector
        self._bots = bots
        self._ai_agents = ai_agents
        self._type_classifier = type_classifier
        self._sampler = sampler
        self._delta_sample_size = delta_sample_size
        self._store = store
        self._progress = progress
        self._logger = logger
        self._tally = search_tally
        self._qc_store = qc_store
        self._grid = grid
        self._large_pr_files = large_pr_files

    def run(self, options: StageOptions) -> RunSummary:
        """Processa os titulares escolhidos por ``options``, um repositório por unidade."""
        starters = {
            starter.repo_id.value: starter
            for starter in select_checked_starters(self._roster, options, self._logger)
        }
        runner = UnitOfWorkRunner(
            self.STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        # a unidade é o repositório, então cada repositório é o seu próprio grupo
        return runner.run(
            starters, lambda unit: self._collect(unit, starters[unit], force=options.force)
        )

    def _collect(self, unit: str, starter: RepositoryRecord, *, force: bool) -> None:
        with as_unit_error(unit):
            self._collect_missing(starter, force=force)

    def _collect_missing(self, starter: RepositoryRecord, *, force: bool) -> None:
        repo = starter.repo_id
        if force:
            self._store.remove_repository(repo)
        stored = self._store.records_of(repo)
        classifier = production_files_for(starter.language)
        branch = self._info.metadata(repo).default_branch
        census, totals = self._census(repo, branch, frozenset(record.pr_id for record in stored))
        layouts = _LayoutCache(self._checkout, self._detector, classifier, repo)
        for placed in census:
            self._store.save(self._bundle_of(starter, placed, layouts, classifier, branch))
        stored = self._store.records_of(repo)
        self._finish_delta_sample(repo, stored)
        self._record_quality(repo, totals)

    def _record_quality(self, repo: RepoId, totals: SearchTotals | None) -> None:
        """Grava a linha de controle: lê o armazenamento de novo, já com a amostra de ΔI."""
        if self._qc_store is None:
            return
        stored = self._store.records_of(repo)
        truncated = sum(1 for record in stored if record.truncated)
        self._qc_store.save(CollectionQcRecord.from_totals(repo, len(stored), truncated, totals))

    def _census(
        self, repo: RepoId, branch: str, known: frozenset[int]
    ) -> tuple[tuple[PlacedPullRequest, ...], SearchTotals | None]:
        """O censo e a soma dos totais das buscas, uma busca por intervalo a buscar.

        A fonte zera a contabilidade do repositório a cada ``merged_between``, então a soma
        dos intervalos é feita aqui, logo depois de cada chamada.
        """
        assigner = self._releases.assigner(repo)
        releases = self._releases.of(repo)
        span = (releases[0].release_date, releases[-1].release_date)
        prs: list[PullRequest] = []
        totals: SearchTotals | None = None
        for start, end in collection_intervals(span, self._grid):
            prs.extend(self._pr_source.merged_between(repo, branch, start, end, known=known))
            totals = self._add_totals(repo, totals)
        return census_of_pull_requests(prs, assigner, branch, self._grid), totals

    def _add_totals(self, repo: RepoId, so_far: SearchTotals | None) -> SearchTotals | None:
        part = None if self._tally is None else self._tally.totals(repo)
        if part is None:
            return None
        return part if so_far is None else so_far.plus(part)

    def _bundle_of(
        self,
        starter: RepositoryRecord,
        placed: PlacedPullRequest,
        layouts: "_LayoutCache",
        classifier: ProductionFileClassifier,
        branch: str,
    ) -> PullRequestBundle:
        pr, window, fixed_window = placed
        layout = layouts.layout_at(self._layout_release(starter.repo_id, pr, window))
        record = build_pull_request_record(
            pr,
            starter.repo_id,
            starter.member,
            window,
            measure_review_activity(pr, self._bots, classifier),
            self._type_classifier.classify(pr.title, pr.labels),
            layout,
            classifier,
            in_delta_sample=False,
            bots=self._bots,
            ai_agents=self._ai_agents,
            default_branch=branch,
            fixed_window=fixed_window,
            large_threshold=self._large_pr_files,
        )
        return build_pull_request_bundle(record, pr, layout, starter.language, self._bots)

    def _layout_release(self, repo: RepoId, pr: PullRequest, window: WindowIndex | None) -> Sha:
        """SHA da release do layout: a que fecha a janela do PR, ou a mais próxima fora delas."""
        if window is not None:
            return self._releases.at(repo, window.closing_release).commit_sha
        if pr.merged_at is None:
            raise ContractViolation(f"PR {pr.number}: merged_at is required")
        return self._releases.nearest(repo, pr.merged_at).commit_sha

    def _finish_delta_sample(self, repo: RepoId, stored: list[PullRequestRecord]) -> None:
        eligible = _eligible_ids(stored)
        chosen = select_delta_sample(
            [record for record in stored if record.pr_id in eligible],
            self._delta_sample_size,
            self._sampler.derive(f"delta:{repo}"),
        )
        final = [replace(record, in_delta_sample=record.pr_id in chosen) for record in stored]
        if final != stored:
            self._store.update_records(repo, final)
        self._log_if_short(repo, eligible, final)

    def _log_if_short(
        self, repo: RepoId, eligible: frozenset[int], records: list[PullRequestRecord]
    ) -> None:
        count = sum(1 for record in records if record.in_delta_sample)
        if count < self._delta_sample_size:
            self._logger.info(
                f"{repo}: only {count} eligible pull requests for the delta sample "
                f"(expected {self._delta_sample_size}; {len(eligible)} eligible of {len(records)})"
            )


def _eligible_ids(records: list[PullRequestRecord]) -> frozenset[int]:
    """PRs que a regra antiga de elegibilidade aceitaria, lidos da linha gravada.

    Janela por release (o PR só da grade fixa não entra na amostra de ΔI), autor humano (nem bot
    nem conta apagada), pelo menos um revisor humano e pelo menos um arquivo de produção;
    "integrado no branch padrão" o censo já garante.
    """
    return frozenset(
        record.pr_id
        for record in records
        if record.window is not None
        and not record.author_is_bot
        and record.author_login != GHOST_LOGIN
        and record.had_human_review
        and record.production_files >= 1
    )


class _LayoutCache:
    """Layouts de produção de uma unidade por SHA, para fazer cada checkout uma única vez.

    O checkout real mantém uma única pasta por repositório, então guarda-se só o layout,
    que é um dado; a pasta do snapshot pode já ter sido trocada.
    """

    def __init__(
        self,
        checkout: RepositoryCheckout,
        detector: ModuleLayoutDetector,
        classifier: ProductionFileClassifier,
        repo: RepoId,
    ) -> None:
        self._checkout = checkout
        self._detector = detector
        self._classifier = classifier
        self._repo = repo
        self._layouts: dict[Sha, ModuleLayout] = {}

    def layout_at(self, sha: Sha) -> ModuleLayout:
        if sha not in self._layouts:
            snapshot = take_snapshot(
                self._checkout, self._detector, self._classifier, self._repo, sha
            )
            self._layouts[sha] = snapshot.layout
        return self._layouts[sha]
