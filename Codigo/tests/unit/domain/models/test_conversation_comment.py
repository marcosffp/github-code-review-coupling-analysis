from datetime import datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account
from revarq.domain.models.conversation_comment import ConversationComment


def test_rejects_naive_created_at() -> None:
    with pytest.raises(ContractViolation):
        ConversationComment(Account("bob"), datetime(2024, 1, 2))  # noqa: DTZ001
