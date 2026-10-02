"""``linhas_alteradas``: soma de linhas adicionadas e removidas."""

from revarq.domain.models.pull_request import PullRequest

__all__ = ["count_changed_lines"]


def count_changed_lines(pr: PullRequest) -> int:
    return sum(file.changed_lines for file in pr.files)
