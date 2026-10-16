"""Arquivo dos PRs do funil v1.3: o dado bruto de cada PR é gravado na hora em que é buscado."""

import threading
from collections.abc import Callable, Collection
from datetime import datetime

from revarq.application.pull_request_bundle_builder import build_pull_request_bundle
from revarq.application.pull_request_record_builder import build_pull_request_record
from revarq.domain.errors import ContractViolation
from revarq.domain.models.collection_qc_record import CollectionQcRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.repo_id import RepoId
from revarq.domain.review_activity.review_activity import measure_review_activity
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.pull_request_shape import LARGE_PULL_REQUEST_FILES
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.ports.collection_qc_store import CollectionQcStore
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.pull_request_store import PullRequestStore
from revarq.ports.repository_info import RepositoryInfoSource
from revarq.ports.run_logger import RunLogger
from revarq.ports.search_tally import SearchTally

__all__ = ["ArchivingPullRequestSource"]

_NO_MODULES = ModuleLayout({})


class ArchivingPullRequestSource:
    """Decora uma ``PullRequestSource``: tudo o que ela devolve também vai para o armazenamento.

    O funil v1.3 precisa só de contagens para decidir, mas as métricas precisam do PR inteiro
    (reviews, comentários, commits, arquivos e datas). Gravar aqui evita buscar o mesmo PR duas
    vezes, o que gastaria a cota duas vezes: o ramo Q (seção 3.7) é a única passagem pela API.

    A linha de ``pr_dados`` não depende de release nem de clone: ``janela`` fica vazia, os
    módulos ficam vazios (a atribuição de módulo vem do layout congelado do snapshot final, em
    ``extract-pr-edges``) e ``janela_fixa`` vem de ``window_of``
    (o calendário v1.3: 13 janelas de 90 dias, vazia no resto de 41 dias). Nenhuma filtragem de
    autor ou de revisão acontece: bot, agente de IA e PR sem revisão ficam, marcados.

    Gravar é idempotente (``save`` troca o PR e as linhas filhas), então repetir um candidato
    depois de uma queda não duplica nada. Um PR que não pode virar linha (sem SHA de merge ou de
    pai) é registrado como descarte e não derruba os demais. Ao fim de cada coleta completa o
    controle de qualidade do protocolo 7.12 é gravado.
    """

    def __init__(  # noqa: PLR0913 - uma dependência por porta usada
        self,
        inner: PullRequestSource,
        *,
        store: PullRequestStore,
        info: RepositoryInfoSource,
        member: Member,
        bots: BotDetector,
        ai_agents: AiAgentDetector,
        type_classifier: PullRequestTypeClassifier,
        logger: RunLogger,
        tally: SearchTally | None = None,
        qc_store: CollectionQcStore | None = None,
        window_of: Callable[[datetime], int | None] | None = None,
        large_pr_files: int = LARGE_PULL_REQUEST_FILES,
    ) -> None:
        self._inner = inner
        self._store = store
        self._info = info
        self._member = member
        self._bots = bots
        self._ai_agents = ai_agents
        self._type_classifier = type_classifier
        self._logger = logger
        self._tally = tally
        self._qc_store = qc_store
        self._window_of = window_of
        self._large_pr_files = large_pr_files
        self._qc_lock = threading.Lock()

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        prs = self._inner.merged_between(repo, base_branch, start, end, known=known)
        if prs:
            self._archive(repo, base_branch, prs)
        if not known:
            self._record_quality(repo)
        return prs

    def _archive(self, repo: RepoId, branch: str, prs: tuple[PullRequest, ...]) -> None:
        language = _language_of(self._info.metadata(repo).primary_language)
        for pr in prs:
            try:
                self._store.save(self._bundle(repo, branch, language, pr))
            except ContractViolation as error:
                self._logger.failure(repo.value, f"PR #{pr.number}: cannot archive: {error}")

    def _bundle(
        self, repo: RepoId, branch: str, language: Language, pr: PullRequest
    ) -> PullRequestBundle:
        classifier = production_files_for(language)
        record = build_pull_request_record(
            pr,
            repo,
            self._member,
            None,
            measure_review_activity(pr, self._bots, classifier),
            self._type_classifier.classify(pr.title, pr.labels),
            _NO_MODULES,
            classifier,
            in_delta_sample=False,
            bots=self._bots,
            ai_agents=self._ai_agents,
            default_branch=branch,
            fixed_window=self._fixed_window(pr),
            large_threshold=self._large_pr_files,
        )
        return build_pull_request_bundle(record, pr, _NO_MODULES, language, self._bots)

    def _fixed_window(self, pr: PullRequest) -> int | None:
        if self._window_of is None or pr.merged_at is None:
            return None
        return self._window_of(pr.merged_at)

    def _record_quality(self, repo: RepoId) -> None:
        if self._qc_store is None:
            return
        stored = self._store.records_of(repo)
        truncated = sum(1 for record in stored if record.truncated)
        totals = None if self._tally is None else self._tally.totals(repo)
        with self._qc_lock:
            self._qc_store.save(
                CollectionQcRecord.from_totals(repo, len(stored), truncated, totals)
            )


def _language_of(name: str | None) -> Language:
    try:
        return Language((name or "").lower())
    except ValueError as error:
        raise ContractViolation(f"cannot archive pull requests of language {name!r}") from error
