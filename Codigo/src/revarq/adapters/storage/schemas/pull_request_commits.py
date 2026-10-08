"""Schema de ``commits_pr_Pn`` (protocolo 7.7): um commit de PR por linha."""

from typing import Final

from revarq.adapters.storage.codecs.shared import INTEGER, REPO_ID, SHA, TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.pull_request_commit_record import PullRequestCommitRecord

__all__ = ["PULL_REQUEST_COMMITS_SCHEMA"]

PULL_REQUEST_COMMITS_SCHEMA: Final = Schema(
    name="commits_pr",
    folder="dados",
    record_type=PullRequestCommitRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("sha", "sha", SHA),
        Column("posicao", "position", INTEGER),
        Column("commit_em", "committed_at", UTC_DATETIME),
        Column("autor_login", "author_login", TEXT, optional=True),
    ),
    key=("repo_id", "pr_id", "sha"),
)
