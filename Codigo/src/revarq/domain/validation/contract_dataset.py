"""Conjunto de dados de um integrante, sobre o qual as regras da 3.9 rodam."""

from dataclasses import dataclass

from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.diff_local_record import DiffLocalRecord
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_summary_record import ModuleSummaryRecord
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pull_request_commit_record import PullRequestCommitRecord
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.review_record import ReviewRecord
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeRecord
from revarq.domain.models.snapshot_module_record import SnapshotModuleRecord
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.models.unresolved_import_record import UnresolvedImportRecord

__all__ = ["ContractDataset"]


@dataclass(frozen=True, slots=True)
class ContractDataset:
    repositories: tuple[RepositoryRecord, ...]
    releases: tuple[ReleaseRecord, ...]
    pull_requests: tuple[PullRequestRecord, ...]
    edges: tuple[EdgeRecord, ...]
    couplings: tuple[CouplingRecord, ...]
    deltas: tuple[DeltaRecord, ...]
    justified_short_repos: frozenset[RepoId] = frozenset()
    files: tuple[PullRequestFileRecord, ...] = ()
    reviews: tuple[ReviewRecord, ...] = ()
    inline_comments: tuple[InlineCommentRecord, ...] = ()
    conversation_comments: tuple[ConversationCommentRecord, ...] = ()
    commits: tuple[PullRequestCommitRecord, ...] = ()
    snapshots: tuple[SnapshotRecord, ...] = ()
    modules: tuple[ModuleRecord, ...] = ()
    module_summaries: tuple[ModuleSummaryRecord, ...] = ()
    snapshot_edges: tuple[SnapshotEdgeRecord, ...] = ()
    unresolved_imports: tuple[UnresolvedImportRecord, ...] = ()
    snapshot_modules: tuple[SnapshotModuleRecord, ...] = ()
    pr_edges: tuple[PullRequestEdgeRecord, ...] = ()
    module_windows: tuple[ModuleWindowRecord, ...] = ()
    diff_local: tuple[DiffLocalRecord, ...] = ()
