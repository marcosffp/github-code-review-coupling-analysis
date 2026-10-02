from revarq.domain.models.pull_request_type import PullRequestType


def test_type_values_match_data_contract() -> None:
    assert [pr_type.value for pr_type in PullRequestType] == [
        "feat",
        "fix",
        "refactor",
        "chore",
        "other",
    ]
