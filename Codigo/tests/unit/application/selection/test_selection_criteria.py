from dataclasses import replace

from revarq.application.selection.selection_criteria import selection_criteria
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import RepositoryCriterion
from revarq.domain.models.language import Language
from tests.fakes.fake_evidence import FakeEvidence


def _result(criteria: tuple[RepositoryCriterion, ...], code: str, evidence: FakeEvidence) -> bool:
    criterion = next(item for item in criteria if item.code == code)
    return criterion.evaluate(evidence).passed


def test_codes_are_c1_to_c10_in_order() -> None:
    criteria = selection_criteria(AcceptanceThresholds(), Language.PYTHON)

    assert [criterion.code for criterion in criteria] == [f"C{n}" for n in range(1, 11)]


def test_c1_uses_the_language_of_the_search() -> None:
    typescript = selection_criteria(AcceptanceThresholds(), Language.TYPESCRIPT)
    python = selection_criteria(AcceptanceThresholds(), Language.PYTHON)
    evidence = FakeEvidence()  # linguagem principal "Python"

    assert _result(typescript, "C1", evidence) is False
    assert _result(python, "C1", evidence) is True


def test_thresholds_are_passed_to_the_criteria() -> None:
    evidence = FakeEvidence(stable_releases=3)
    strict = selection_criteria(AcceptanceThresholds(), Language.PYTHON)
    lenient = selection_criteria(
        replace(AcceptanceThresholds(), min_stable_releases=3), Language.PYTHON
    )

    assert _result(strict, "C5", evidence) is False
    assert _result(lenient, "C5", evidence) is True
