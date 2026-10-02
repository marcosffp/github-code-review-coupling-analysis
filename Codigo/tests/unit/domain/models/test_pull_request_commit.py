from datetime import datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.sha import Sha


def test_rejects_naive_committed_at() -> None:
    with pytest.raises(ContractViolation):
        PullRequestCommit(Sha("c" * 40), datetime(2024, 1, 2))  # noqa: DTZ001
