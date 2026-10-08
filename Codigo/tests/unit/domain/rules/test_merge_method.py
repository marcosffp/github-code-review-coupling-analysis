import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.rules.merge_method import (
    MergeMethod,
    cited_pull_request_number,
    infer_merge_method,
)


@pytest.mark.parametrize(
    ("parents", "commits", "subject", "number", "expected"),
    [
        # dois ou mais pais: merge commit, qualquer que seja o assunto
        (2, 3, "Merge pull request #7 from a/b", 7, MergeMethod.MERGE),
        (2, 1, "qualquer coisa", 7, MergeMethod.MERGE),
        (3, 4, "Octopus", 7, MergeMethod.MERGE),
        # um pai com (#N) do próprio PR no fim do assunto: squash
        (1, 1, "Fix parser (#7)", 7, MergeMethod.SQUASH),
        (1, 5, "Fix parser (#7)", 7, MergeMethod.SQUASH),
        (1, 5, "Fix parser (#7)  ", 7, MergeMethod.SQUASH),
        (1, 2, "Revert (#3) (#7)", 7, MergeMethod.SQUASH),
        (1, 1, "feat: x (#1234)", 1234, MergeMethod.SQUASH),
        # um pai sem a referência do PR: ambíguo, nunca chuta
        (1, 1, "Fix parser", 7, MergeMethod.UNKNOWN),
        (1, 4, "Fix parser", 7, MergeMethod.UNKNOWN),
        (1, 1, "Fix parser (#8)", 7, MergeMethod.UNKNOWN),
        (1, 1, "Fix (#7) parser", 7, MergeMethod.UNKNOWN),
        (1, 1, "Fix parser (#70)", 7, MergeMethod.UNKNOWN),
        (1, 1, "Fix parser (# 7)", 7, MergeMethod.UNKNOWN),
        (1, 1, "", 7, MergeMethod.UNKNOWN),
        (1, 1, None, 7, MergeMethod.UNKNOWN),
        # sem pais conhecidos
        (0, 1, "Fix parser (#7)", 7, MergeMethod.UNKNOWN),
    ],
)
def test_inference_table(
    parents: int, commits: int, subject: str | None, number: int, expected: MergeMethod
) -> None:
    assert infer_merge_method(parents, commits, subject, number) is expected


def test_rebase_is_never_inferred_from_these_inputs() -> None:
    inferred = {
        infer_merge_method(parents, commits, subject, 7)
        for parents in range(4)
        for commits in range(1, 4)
        for subject in (None, "", "x", "x (#7)", "x (#8)")
    }

    assert MergeMethod.REBASE not in inferred


def test_values() -> None:
    assert [method.value for method in MergeMethod] == ["merge", "squash", "rebase", "unknown"]


@pytest.mark.parametrize(("parents", "commits", "number"), [(-1, 1, 1), (1, -1, 1), (1, 1, 0)])
def test_rejects_invalid_arguments(parents: int, commits: int, number: int) -> None:
    with pytest.raises(ContractViolation):
        infer_merge_method(parents, commits, "x", number)


@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        ("Fix parser (#7)", 7),
        ("Fix parser (#7)  ", 7),
        ("Revert (#3) (#7)", 7),
        ("Merge pull request #12 from acme/topic", 12),
        ("Fix (#7) parser", None),
        ("Fix parser (# 7)", None),
        ("Fix parser", None),
        ("", None),
        (None, None),
    ],
)
def test_cited_pull_request_number_reads_the_subject(
    subject: str | None, expected: int | None
) -> None:
    assert cited_pull_request_number(subject) == expected
