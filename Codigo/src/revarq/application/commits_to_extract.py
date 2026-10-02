"""SHAs que a etapa 5 extrai: releases e commits dos PRs da amostra de ΔI."""

from collections.abc import Iterator, Sequence

from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.sha import Sha

__all__ = ["commits_to_extract"]


def commits_to_extract(
    releases: Sequence[ReleaseRecord], prs: Sequence[PullRequestRecord]
) -> tuple[Sha, ...]:
    """Une os SHAs das releases e os dos PRs da amostra de ΔI, sem repetição.

    A ordem é estável: as releases por índice e depois os PRs por número, cada um
    com ``parent_sha`` antes de ``merge_commit_sha``.
    """
    return tuple(dict.fromkeys(_candidates(releases, prs)))


def _candidates(
    releases: Sequence[ReleaseRecord], prs: Sequence[PullRequestRecord]
) -> Iterator[Sha]:
    for release in sorted(releases, key=lambda record: record.release_index):
        yield release.commit_sha
    for pr in sorted(prs, key=lambda record: record.pr_id):
        if pr.in_delta_sample:
            yield pr.parent_sha
            yield pr.merge_commit_sha
