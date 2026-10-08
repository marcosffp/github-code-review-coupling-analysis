"""Regra: ``n_comentarios`` do PR é o número de linhas de comentário que contam (L5)."""

from collections import Counter

from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["CommentCountMatchesRows"]

_FILE = "pr_dados.csv"

type _PullRequestKey = tuple[RepoId, int]


class CommentCountMatchesRows:
    """Conta as linhas inline e de conversa de humanos que não são o autor do PR (nem bot nem
    conta apagada) e compara com ``n_comentarios``."""

    code = "comment_count_matches_rows"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        counted: Counter[_PullRequestKey] = Counter()
        rows: list[InlineCommentRecord | ConversationCommentRecord] = [
            *dataset.inline_comments,
            *dataset.conversation_comments,
        ]
        for row in rows:
            if row.counts_as_human_comment:
                counted[(row.repo_id, row.pr_id)] += 1
        return [
            Violation(
                self.code,
                _FILE,
                f"{pr.repo_id.value}#{pr.pr_id}",
                f"n_comentarios is {pr.comment_count} but "
                f"{counted[(pr.repo_id, pr.pr_id)]} comment row(s) count",
            )
            for pr in sorted(dataset.pull_requests, key=lambda pr: (pr.repo_id.value, pr.pr_id))
            if counted[(pr.repo_id, pr.pr_id)] != pr.comment_count
        ]
