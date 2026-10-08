import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.candidate_record import DATA_ERROR, UNAVAILABLE, CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

_REPO = RepoId("acme", "widgets")


def test_accepted_candidate_has_no_failed_criterion() -> None:
    record = CandidateRecord(
        _REPO,
        Language.PYTHON,
        accepted=True,
        failed_criterion=None,
        stable_release_count=6,
        merged_pr_total=2000,
        reviewed_pr_ratio=0.9,
        bot_pr_ratio=0.1,
    )

    assert record.accepted
    assert record.failed_criterion is None


def test_rejected_candidate_names_the_failed_criterion() -> None:
    record = CandidateRecord(
        _REPO,
        Language.TYPESCRIPT,
        accepted=False,
        failed_criterion="C3",
        stable_release_count=None,
        merged_pr_total=100,
        reviewed_pr_ratio=None,
        bot_pr_ratio=None,
    )

    assert record.failed_criterion == "C3"


@pytest.mark.parametrize("code", [UNAVAILABLE, DATA_ERROR])
def test_terminal_outcomes_are_valid_rejections_outside_the_criteria(code: str) -> None:
    record = CandidateRecord(_REPO, Language.TYPESCRIPT, False, code, None, None, None, None)

    assert record.failed_criterion == code


@pytest.mark.parametrize("code", ["C0", "C11", "c3", "ALGO", " "])
def test_unknown_failed_criterion_is_rejected(code: str) -> None:
    with pytest.raises(ContractViolation, match="failed_criterion"):
        CandidateRecord(_REPO, Language.TYPESCRIPT, False, code, None, None, None, None)


def test_accepted_candidate_cannot_carry_a_failed_criterion() -> None:
    with pytest.raises(ContractViolation, match="accepted"):
        CandidateRecord(_REPO, Language.TYPESCRIPT, True, "C3", None, None, None, None)


def test_rejected_candidate_must_carry_a_failed_criterion() -> None:
    with pytest.raises(ContractViolation, match="rejected"):
        CandidateRecord(_REPO, Language.TYPESCRIPT, False, None, None, None, None, None)


def test_ratios_must_be_within_the_unit_interval() -> None:
    with pytest.raises(ContractViolation, match="reviewed_pr_ratio"):
        CandidateRecord(_REPO, Language.TYPESCRIPT, True, None, None, None, 1.5, None)
