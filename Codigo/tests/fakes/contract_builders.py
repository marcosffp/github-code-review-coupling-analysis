"""Fábricas de registros do contrato e de datasets de validação para os testes."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.merge_method import MergeMethod
from revarq.domain.validation.contract_dataset import ContractDataset
from tests.fakes.detail_builders import (
    commit_row,
    conversation_row,
    file_row,
    inline_row,
    review_row,
)

__all__ = [
    "BASE_DATE",
    "bundle",
    "coupling",
    "dataset",
    "delta",
    "edge",
    "pull_request_detail_fields",
    "pull_request_record",
    "release",
    "release_date",
    "releases",
    "repo",
    "repository",
    "sha",
    "snapshot_row",
    "valid_dataset",
]

BASE_DATE = datetime(2024, 1, 1, tzinfo=UTC)
_RELEASE_SPACING = timedelta(days=30)
_RELEASE_COUNT = 6
_PULL_REQUEST_COUNT = 20
_SAMPLE_SIZE = 3


def repo(full_name: str = "o/r") -> RepoId:
    return RepoId.from_full_name(full_name)


def sha(char: str = "a") -> Sha:
    return Sha(char * 40)


def release_date(position: int) -> datetime:
    return BASE_DATE + _RELEASE_SPACING * position


def release(position: int, full_name: str = "o/r", commit_char: str | None = None) -> ReleaseRecord:
    return ReleaseRecord(
        repo_id=repo(full_name),
        release_index=ReleaseIndex(position),
        tag=f"v{position}",
        commit_sha=sha(commit_char or "abcdef"[position % 6]),
        release_date=release_date(position),
    )


def releases(count: int = 6, full_name: str = "o/r") -> tuple[ReleaseRecord, ...]:
    return tuple(release(position, full_name) for position in range(count))


def pull_request_detail_fields() -> dict[str, Any]:
    """Os campos de ``pr_dados`` do protocolo 7.2 (título, rótulos, merge, forma), válidos."""
    return {
        "title": "fix: parser",
        "labels": ("bug",),
        "author_association": "MEMBER",
        "ready_for_review_at": release_date(0),
        "first_review_at": release_date(0) + timedelta(days=1),
        "merged_by": "carol",
        "merge_parents": (sha("2"),),
        "merge_method": MergeMethod.SQUASH,
        "base_ref": "main",
        "additions": 10,
        "deletions": 2,
        "total_changed_files": 2,
        "commit_count": 3,
        "truncated": False,
        "stacked": False,
        "large": False,
        "merge_subject_pr_number": 1,
        "creates_or_removes_module": None,
    }


def pull_request_record(
    pr_id: int = 1, full_name: str = "o/r", **overrides: Any
) -> PullRequestRecord:
    default = PullRequestRecord(
        **pull_request_detail_fields(),
        repo_id=repo(full_name),
        pr_id=pr_id,
        member=Member.P1,
        window=WindowIndex(1),
        created_at=release_date(0) + timedelta(days=1),
        merged_at=release_date(0) + timedelta(days=2),
        merge_commit_sha=sha("1"),
        parent_sha=sha("2"),
        author_login="alice",
        author_is_bot=False,
        author_is_ai_agent=False,
        reviewer_count=1,
        had_human_review=True,
        comment_count=1,
        iteration_count=1,
        merge_time_hours=24.0,
        changed_files=2,
        production_files=2,
        discussed_files=1,
        changed_lines=10,
        pr_type=PullRequestType.FEAT,
        touched_modules=("m",),
        touched_module_count=1,
        total_modules=3,
        in_delta_sample=False,
    )
    return replace(default, **overrides)


def bundle(pr_id: int = 1, full_name: str = "o/r", **overrides: Any) -> PullRequestBundle:
    """Um PR com um registro de cada tabela filha, todos coerentes entre si."""
    default = PullRequestBundle(
        pull_request=pull_request_record(pr_id, full_name),
        files=(file_row(pr_id, full_name=full_name),),
        reviews=(review_row(pr_id, full_name=full_name),),
        inline_comments=(inline_row(pr_id, full_name=full_name),),
        conversation_comments=(conversation_row(pr_id, full_name=full_name),),
        commits=(commit_row(pr_id, full_name=full_name),),
    )
    return replace(default, **overrides)


def edge(full_name: str = "o/r", **overrides: Any) -> EdgeRecord:
    default = EdgeRecord(
        repo_id=repo(full_name),
        commit_sha=release(0, full_name).commit_sha,
        source_file="src/a.py",
        target_file="src/b.py",
        extractor="tool-1",
    )
    return replace(default, **overrides)


def coupling(position: int = 0, full_name: str = "o/r", **overrides: Any) -> CouplingRecord:
    default = CouplingRecord(
        repo_id=repo(full_name),
        release_index=ReleaseIndex(position),
        commit_sha=release(position, full_name).commit_sha,
        module="m",
        afferent=1,
        efferent=3,
        instability=0.75,
        extractor="tool-1",
    )
    return replace(default, **overrides)


def delta(pr_id: int = 1, full_name: str = "o/r", **overrides: Any) -> DeltaRecord:
    default = DeltaRecord(
        repo_id=repo(full_name),
        pr_id=pr_id,
        sha_pre=sha("3"),
        sha_pos=sha("4"),
        status=CalculationStatus.OK,
        asi_pre=0.5,
        asi_pos=0.6,
        delta_i=0.1,
        delta_relative=0.2,
    )
    return replace(default, **overrides)


def repository(full_name: str = "o/r", **overrides: Any) -> RepositoryRecord:
    default = RepositoryRecord(
        repo_id=repo(full_name),
        member=Member.P1,
        language=Language.PYTHON,
        status=RepositoryStatus.STARTER,
    )
    return replace(default, **overrides)


def dataset(**overrides: Any) -> ContractDataset:
    """Dataset vazio, com os campos informados substituídos."""
    default = ContractDataset((), (), (), (), (), ())
    return replace(default, **overrides)


def valid_dataset() -> ContractDataset:
    """Dataset completo que satisfaz todas as regras padrão (um titular de 20 PRs)."""
    pull_requests = tuple(
        pull_request_record(number, in_delta_sample=number <= _SAMPLE_SIZE)
        for number in range(1, _PULL_REQUEST_COUNT + 1)
    )
    return ContractDataset(
        repositories=(repository(),),
        releases=releases(),
        pull_requests=pull_requests,
        edges=(edge(), edge(commit_sha=sha("3"), source_file="src/c.py")),
        couplings=tuple(coupling(position) for position in range(_RELEASE_COUNT)),
        deltas=tuple(delta(number) for number in range(1, _SAMPLE_SIZE + 1)),
        files=tuple(
            file_row(number, path)
            for number in range(1, _PULL_REQUEST_COUNT + 1)
            for path in ("src/a.py", "src/b.py")
        ),
        inline_comments=tuple(inline_row(number) for number in range(1, _PULL_REQUEST_COUNT + 1)),
        commits=tuple(
            commit_row(number, char, position)
            for number in range(1, _PULL_REQUEST_COUNT + 1)
            for position, char in enumerate("123", start=1)
        ),
    )


def snapshot_row(
    window: int = 1, full_name: str = "o/r", char: str | None = "a", **overrides: Any
) -> SnapshotRecord:
    """Snapshot da janela ``window`` num fim de janela diário (dias a partir de 2024-01-01)."""
    end = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=30 * window)
    default = SnapshotRecord(
        repo_id=repo(full_name),
        window=window,
        window_end=end,
        sha=None if char is None else sha(char),
        committed_at=None if char is None else end - timedelta(days=1),
        reason="no commit yet" if char is None else None,
    )
    return replace(default, **overrides)
