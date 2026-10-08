"""Métricas de revisão por PR da população principal: componentes do SAR e os três índices."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.rank_review_activity_scorer import RankSarScorer
from revarq.domain.metrics.review_activity_scorer import ReviewActivityInputs, ReviewActivityScorer
from revarq.domain.metrics.review_metrics import iteration_rate, relative_coverage, review_density
from revarq.domain.metrics.winsorized_review_activity_scorer import WinsorizedSarScorer
from revarq.domain.models.comment_author import counts_as_human_comment
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_record import GHOST_LOGIN, PullRequestRecord
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review_record import ReviewRecord
from revarq.domain.models.review_state import ReviewState

__all__ = ["main_population", "pull_request_sar_metrics"]

type _Key = tuple[str, int]

_SECONDS_PER_HOUR = 3600
_MISSING_LANGUAGE = "repository {repo} has no language in repos; run revarq-consolidate"


def main_population(prs: Iterable[PullRequestRecord]) -> list[PullRequestRecord]:
    """PRs integrados do censo com janela fixa e ao menos um arquivo de produção (decisão 1).

    Os PRs sem revisão ficam; bots e agentes de IA também ficam, marcados, e saem só nos
    conjuntos de sensibilidade. Ordem por ``repo_id`` e ``pr_id``.
    """
    eligible = (pr for pr in prs if pr.fixed_window is not None and pr.production_files >= 1)
    return sorted(eligible, key=_key)


@dataclass(frozen=True, slots=True)
class _Evidence:
    """Linhas filhas dos PRs, agrupadas pela chave ``(repo_id, pr_id)``."""

    reviews: Mapping[_Key, Sequence[ReviewRecord]]
    inline: Mapping[_Key, Sequence[InlineCommentRecord]]
    conversation: Mapping[_Key, Sequence[ConversationCommentRecord]]


@dataclass(frozen=True, slots=True)
class _Measures:
    pull_request: PullRequestRecord
    inputs: ReviewActivityInputs


def pull_request_sar_metrics(
    prs: Sequence[PullRequestRecord],
    reviews: Sequence[ReviewRecord],
    inline_comments: Sequence[InlineCommentRecord],
    conversation_comments: Sequence[ConversationCommentRecord],
    languages: Mapping[RepoId, Language],
) -> tuple[PullRequestSarRecord, ...]:
    """Uma linha por PR da população principal, ordenada por ``repo_id`` e ``pr_id``.

    Os três SAR são ajustados sobre a população inteira, de todas as linguagens juntas: o
    principal por ranks percentis, e o min-max e o winsorizado a 1%/99% como sensibilidade.
    Repositório sem linguagem em ``repos`` é ``ContractViolation``.
    """
    population = main_population(prs)
    if not population:
        return ()
    measures = [_measures(pr) for pr in population]
    rows = [measure.inputs for measure in measures]
    scorers = (
        RankSarScorer.fit(rows),
        ReviewActivityScorer.fit(rows),
        WinsorizedSarScorer.fit(rows),
    )
    evidence = _Evidence(_group(reviews), _group(inline_comments), _group(conversation_comments))
    return tuple(_record(measure, scorers, evidence, languages) for measure in measures)


def _key(
    item: PullRequestRecord | ReviewRecord | InlineCommentRecord | ConversationCommentRecord,
) -> _Key:
    return (item.repo_id.value, item.pr_id)


def _group[T: ReviewRecord | InlineCommentRecord | ConversationCommentRecord](
    rows: Iterable[T],
) -> dict[_Key, list[T]]:
    grouped: dict[_Key, list[T]] = defaultdict(list)
    for row in rows:
        grouped[_key(row)].append(row)
    return grouped


def _measures(pr: PullRequestRecord) -> _Measures:
    inputs = ReviewActivityInputs(
        review_density=review_density(pr.comment_count, pr.production_files),
        iteration_rate=iteration_rate(pr.iteration_count, pr.merge_time_hours),
        relative_coverage=relative_coverage(pr.discussed_files, pr.production_files),
        reviewer_count=pr.reviewer_count,
    )
    return _Measures(pr, inputs)


def _record(
    measure: _Measures,
    scorers: tuple[RankSarScorer, ReviewActivityScorer, WinsorizedSarScorer],
    evidence: _Evidence,
    languages: Mapping[RepoId, Language],
) -> PullRequestSarRecord:
    pr = measure.pull_request
    key = _key(pr)
    language = languages.get(pr.repo_id)
    if language is None or pr.fixed_window is None:
        raise ContractViolation(_MISSING_LANGUAGE.format(repo=pr.repo_id))
    ranks, minmax, winsor = scorers
    reviews = evidence.reviews.get(key, ())
    conversation = evidence.conversation.get(key, ())
    return PullRequestSarRecord(
        repo_id=pr.repo_id,
        pr_id=pr.pr_id,
        language=language,
        fixed_window=pr.fixed_window,
        review_density=measure.inputs.review_density,
        iteration_rate=measure.inputs.iteration_rate,
        relative_coverage=measure.inputs.relative_coverage,
        reviewer_count=pr.reviewer_count,
        approval_count=_human_reviews(reviews, ReviewState.APPROVED),
        changes_requested_count=_human_reviews(reviews, ReviewState.CHANGES_REQUESTED),
        hours_to_first_review=_hours_to_first_review(pr),
        conversation_comment_count=sum(1 for c in conversation if c.counts_as_human_comment),
        author_comment_share=_author_share(evidence.inline.get(key, ()), conversation),
        review_activity_score=ranks.score(measure.inputs),
        sar_minmax=minmax.score(measure.inputs),
        sar_winsor=winsor.score(measure.inputs),
        changed_lines=pr.changed_lines,
        changed_files=pr.changed_files,
        touched_module_count=pr.touched_module_count,
        pr_type=pr.pr_type,
        author_is_bot=pr.author_is_bot,
        author_is_ai_agent=pr.author_is_ai_agent,
        had_human_review=pr.had_human_review,
        creates_or_removes_module=pr.creates_or_removes_module,
        large=pr.large,
    )


def _human_reviews(reviews: Sequence[ReviewRecord], state: ReviewState) -> int:
    """Reviews no ``state`` dados por humanos que não são o autor (nem bot, nem ghost)."""
    return sum(
        1
        for review in reviews
        if review.state is state
        and counts_as_human_comment(
            review.author_login,
            is_bot=review.author_is_bot,
            is_pr_author=review.author_is_pr_author,
        )
    )


def _hours_to_first_review(pr: PullRequestRecord) -> float | None:
    """Horas entre o PR ficar pronto para revisão (ou ser criado) e a primeira revisão humana."""
    if pr.first_review_at is None:
        return None
    start = pr.ready_for_review_at or pr.created_at
    elapsed = pr.first_review_at.astimezone(UTC) - start.astimezone(UTC)
    return max(elapsed.total_seconds(), 0.0) / _SECONDS_PER_HOUR


def _author_share(
    inline: Sequence[InlineCommentRecord], conversation: Sequence[ConversationCommentRecord]
) -> float | None:
    """Fração dos comentários de contas não-bot e não-ghost que é do autor do PR."""
    comments: list[InlineCommentRecord | ConversationCommentRecord] = [*inline, *conversation]
    people = [
        c.author_is_pr_author
        for c in comments
        if not c.author_is_bot and c.author_login != GHOST_LOGIN
    ]
    if not people:
        return None
    return sum(people) / len(people)
