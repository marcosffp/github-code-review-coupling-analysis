"""Etapa 4: coleta de todos os PRs integrados de cada repositório titular (censo)."""

from dataclasses import replace

from revarq.application.checked_selection import select_checked_starters
from revarq.application.code_snapshot import take_snapshot
from revarq.application.eligibility_chain import eligibility_chain
from revarq.application.pull_request_census import census_of_pull_requests
from revarq.application.pull_request_record_builder import build_pull_request_record
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.review_activity.review_activity import measure_review_activity
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import ProductionFileClassifier, production_files_for
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.sampling.delta_sample import select_delta_sample
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.progress_store import ProgressStore
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.repository_info import RepositoryInfoSource
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordWriter

__all__ = ["CollectPullRequests"]


class CollectPullRequests:
    """Grava em ``pr_dados_Pn.csv`` todos os PRs integrados de cada titular, de qualquer autor.

    É um censo (L1, L6, D2): não há amostra por repositório nem filtro de elegibilidade. Bots,
    agentes de IA e PRs sem revisão entram e são marcados. A regra antiga de elegibilidade
    (autor humano, revisor humano e código de produção) só restringe a escolha da amostra de
    ΔI (``delta_sample_size`` PRs por repositório), que alimenta as etapas 5 a 7 até o Plano 10.

    A unidade de trabalho é o repositório titular já checado pela etapa 3 (``module_count``
    preenchido); titular selecionado sem checagem é pulado e registrado. Dado ruim de um repositório
    (``ContractViolation``) falha só a unidade dele, e nada é gravado dele.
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
        records: RecordWriter[PullRequestRecord],
        progress: ProgressStore,
        logger: RunLogger,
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
        self._records = records
        self._progress = progress
        self._logger = logger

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
        return runner.run(starters, lambda unit: self._collect(unit, starters[unit]))

    def _collect(self, unit: str, starter: RepositoryRecord) -> None:
        with as_unit_error(unit):
            records = self._records_of(starter)
        self._records.replace_matching(lambda record: record.repo_id == starter.repo_id, records)

    def _records_of(self, starter: RepositoryRecord) -> list[PullRequestRecord]:
        repo = starter.repo_id
        classifier = production_files_for(starter.language)
        branch = self._info.metadata(repo).default_branch
        census = self._census(repo, branch)
        layouts = _LayoutCache(self._checkout, self._detector, classifier, repo)
        drafts = [
            self._record_of(starter, pr, window, layouts, classifier) for pr, window in census
        ]
        eligible = _eligible_ids(census, eligibility_chain(branch, self._bots, classifier))
        final = self._with_delta_sample(repo, drafts, eligible)
        self._log_if_short(repo, eligible, final)
        return final

    def _census(self, repo: RepoId, branch: str) -> tuple[tuple[PullRequest, WindowIndex], ...]:
        assigner = self._releases.assigner(repo)
        releases = self._releases.of(repo)
        prs = self._pr_source.merged_between(
            repo, branch, releases[0].release_date, releases[-1].release_date
        )
        return census_of_pull_requests(prs, assigner, branch)

    def _record_of(
        self,
        starter: RepositoryRecord,
        pr: PullRequest,
        window: WindowIndex,
        layouts: "_LayoutCache",
        classifier: ProductionFileClassifier,
    ) -> PullRequestRecord:
        closing = self._releases.at(starter.repo_id, window.closing_release)
        return build_pull_request_record(
            pr,
            starter.repo_id,
            starter.member,
            window,
            measure_review_activity(pr, self._bots, classifier),
            self._type_classifier.classify(pr.title, pr.labels),
            layouts.layout_at(closing.commit_sha),
            classifier,
            in_delta_sample=False,
            bots=self._bots,
            ai_agents=self._ai_agents,
        )

    def _with_delta_sample(
        self, repo: RepoId, drafts: list[PullRequestRecord], eligible: frozenset[int]
    ) -> list[PullRequestRecord]:
        candidates = [draft for draft in drafts if draft.pr_id in eligible]
        chosen = select_delta_sample(
            candidates, self._delta_sample_size, self._sampler.derive(f"delta:{repo}")
        )
        return [replace(draft, in_delta_sample=draft.pr_id in chosen) for draft in drafts]

    def _log_if_short(
        self, repo: RepoId, eligible: frozenset[int], records: list[PullRequestRecord]
    ) -> None:
        count = sum(1 for record in records if record.in_delta_sample)
        if count < self._delta_sample_size:
            self._logger.info(
                f"{repo}: only {count} eligible pull requests for the delta sample "
                f"(expected {self._delta_sample_size}; {len(eligible)} eligible of {len(records)})"
            )


def _eligible_ids(
    census: tuple[tuple[PullRequest, WindowIndex], ...], eligibility: PullRequestEligibility
) -> frozenset[int]:
    return frozenset(pr.number for pr, _ in census if eligibility.is_eligible(pr))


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
