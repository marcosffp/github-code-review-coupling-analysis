"""Dados lidos uma vez e compartilhados pelas análises das RQ1 a RQ4."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["AnalysisInput"]

type _Record = PullRequestMetricsRecord | ReleaseMetricsRecord | PullRequestRecord


@dataclass(frozen=True, slots=True, eq=False)
class AnalysisInput:
    """Métricas, PRs e linguagem de cada repositório; ``None`` como escopo significa geral."""

    language_of: Mapping[RepoId, Language]
    pr_metrics: tuple[PullRequestMetricsRecord, ...]
    release_metrics: tuple[ReleaseMetricsRecord, ...]
    pull_requests: tuple[PullRequestRecord, ...]

    def __post_init__(self) -> None:
        for records in (self.pr_metrics, self.release_metrics, self.pull_requests):
            self._require_known_languages(records)
        _require_unique(self.pr_metrics, lambda record: (record.repo_id.value, record.pr_id))
        _require_unique(
            self.release_metrics,
            lambda record: (record.repo_id.value, record.release_index.position),
        )

    def languages(self) -> tuple[Language, ...]:
        """Linguagens dos repositórios conhecidos, em ordem alfabética."""
        return tuple(sorted(set(self.language_of.values()), key=lambda language: language.value))

    def language_for(self, repo_id: RepoId) -> Language:
        language = self.language_of.get(repo_id)
        if language is None:
            raise ContractViolation(f"no language known for repository {repo_id}")
        return language

    def pr_metrics_of(self, language: Language | None) -> tuple[PullRequestMetricsRecord, ...]:
        """Métricas dos PRs do escopo, ordenadas por repositório e número do PR."""
        selected = (record for record in self.pr_metrics if self._in_scope(record, language))
        return tuple(sorted(selected, key=lambda record: (record.repo_id.value, record.pr_id)))

    def release_metrics_of(self, language: Language | None) -> tuple[ReleaseMetricsRecord, ...]:
        """Métricas das releases do escopo, ordenadas por repositório e índice da release."""
        selected = (record for record in self.release_metrics if self._in_scope(record, language))
        return tuple(
            sorted(
                selected, key=lambda record: (record.repo_id.value, record.release_index.position)
            )
        )

    def _in_scope(
        self,
        record: PullRequestMetricsRecord | ReleaseMetricsRecord,
        language: Language | None,
    ) -> bool:
        return language is None or self.language_for(record.repo_id) is language

    def _require_known_languages(self, records: Iterable[_Record]) -> None:
        for record in records:
            if record.repo_id not in self.language_of:
                raise ContractViolation(f"no language known for repository {record.repo_id}")


def _require_unique[R](records: Iterable[R], key: Callable[[R], tuple[str, int]]) -> None:
    seen: set[tuple[str, int]] = set()
    for record in records:
        record_key = key(record)
        if record_key in seen:
            raise ContractViolation(f"duplicated record {record_key}")
        seen.add(record_key)
