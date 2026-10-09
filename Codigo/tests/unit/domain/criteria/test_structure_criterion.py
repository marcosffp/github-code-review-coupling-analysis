from typing import Any

import pytest

from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.structure_criterion import STRUCTURE_CODE, StructureCriterion
from revarq.domain.criteria.structure_thresholds import StructureThresholds
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.structure_measures import StructureAssessment
from tests.fakes.structure_builders import FakeStructure, structure_measures


def _evaluate(language: Language = Language.PYTHON, **overrides: Any) -> CriterionResult:
    assessment = StructureAssessment(structure_measures(language, **overrides))
    return StructureCriterion().evaluate(FakeStructure(assessment))


def test_default_measures_pass_in_both_languages() -> None:
    assert _evaluate(Language.PYTHON).passed is True
    assert _evaluate(Language.TYPESCRIPT).passed is True
    assert _evaluate().code == STRUCTURE_CODE


@pytest.mark.parametrize(
    ("overrides", "passes"),
    [
        ({"module_count": 8, "retained_modules": 8}, True),
        ({"module_count": 7, "retained_modules": 7}, False),
        ({"module_count": 60, "retained_modules": 60}, True),
        ({"module_count": 61, "retained_modules": 61}, False),
        ({"largest_module_files": 40}, True),
        ({"largest_module_files": 41}, False),
        ({"cross_edges": 10}, True),
        ({"cross_edges": 9}, False),
        ({"module_count": 10, "retained_modules": 8}, True),
        ({"module_count": 10, "retained_modules": 7}, False),
        ({"extraction_seconds": 60.0}, True),
        ({"extraction_seconds": 60.5}, False),
        ({"diff_matches": 18}, True),
        ({"diff_matches": 17}, False),
        ({"diff_checked": 0, "diff_matches": 0}, False),
        ({"files_with_internal_import": 40, "files_with_out_edge": 36}, True),
        ({"files_with_internal_import": 40, "files_with_out_edge": 35}, False),
        ({"files_with_internal_import": 0, "files_with_out_edge": 0}, True),
    ],
)
def test_each_python_limit_passes_at_the_edge_and_fails_just_beyond(
    overrides: dict[str, Any], passes: bool
) -> None:
    assert _evaluate(Language.PYTHON, **overrides).passed is passes


@pytest.mark.parametrize(
    ("unresolved", "edges", "cross", "passes"),
    [(15, 50, 25, True), (16, 50, 25, False), (0, 10, 5, True), (1, 0, 0, False)],
)
def test_typescript_unresolved_ratio_limit(
    unresolved: int, edges: int, cross: int, passes: bool
) -> None:
    result = _evaluate(
        Language.TYPESCRIPT, unresolved_imports=unresolved, measured_edges=edges, cross_edges=cross
    )

    assert result.passed is passes


def test_typescript_ignores_the_python_edge_coverage_and_vice_versa() -> None:
    low_coverage = {"files_with_internal_import": 40, "files_with_out_edge": 1}
    many_unresolved = {"unresolved_imports": 500}

    assert _evaluate(Language.TYPESCRIPT, **low_coverage).passed is True
    assert _evaluate(Language.PYTHON, **many_unresolved).passed is True


def test_detail_lists_only_the_failed_checks() -> None:
    result = _evaluate(module_count=3, retained_modules=3, extraction_seconds=90.0)

    assert result.passed is False
    assert "module_count=3 < 8" in result.detail
    assert "extraction_seconds=90.0 > 60.0" in result.detail
    assert "diff_agreement" not in result.detail


def test_an_assessment_that_could_not_measure_fails_with_the_reason() -> None:
    result = StructureCriterion().evaluate(FakeStructure(StructureAssessment(None, "git failed")))

    assert (result.passed, result.detail) == (False, "extraction failed: git failed")


def test_thresholds_are_configurable() -> None:
    criterion = StructureCriterion(StructureThresholds(min_modules=12))
    assessment = StructureAssessment(structure_measures())

    assert criterion.evaluate(FakeStructure(assessment)).passed is False


@pytest.mark.parametrize(
    "kwargs",
    [{"min_modules": 61}, {"max_module_share": 1.5}, {"max_extraction_seconds": -1.0}],
)
def test_invalid_thresholds_are_rejected(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ContractViolation):
        StructureThresholds(**kwargs)
