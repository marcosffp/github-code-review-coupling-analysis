import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation


def test_violation_holds_its_fields() -> None:
    violation = Violation("rule_x", "arestas_P1.csv", "o__r", "bad")

    assert (violation.rule, violation.file, violation.key, violation.message) == (
        "rule_x",
        "arestas_P1.csv",
        "o__r",
        "bad",
    )


@pytest.mark.parametrize("field", ["rule", "file", "key", "message"])
def test_violation_rejects_blank_text(field: str) -> None:
    values = {"rule": "r", "file": "f", "key": "k", "message": "m"}
    values[field] = "  "

    with pytest.raises(ContractViolation, match=field):
        Violation(**values)


def test_dataset_defaults_justified_repos_to_empty() -> None:
    dataset = ContractDataset((), (), (), (), (), ())

    assert dataset.justified_short_repos == frozenset()


def test_dataset_keeps_justified_repos() -> None:
    repo = RepoId.from_full_name("o/r")

    dataset = ContractDataset((), (), (), (), (), (), frozenset({repo}))

    assert dataset.justified_short_repos == frozenset({repo})
