from dataclasses import replace

import pytest

from revarq.domain.criteria.c01_language import LanguageCriterion
from revarq.domain.models.language import Language
from tests.fakes.fake_evidence import FakeEvidence


def _evidence(primary_language: str | None) -> FakeEvidence:
    base = FakeEvidence()
    return replace(
        base, repository_metadata=replace(base.metadata(), primary_language=primary_language)
    )


def test_code() -> None:
    assert LanguageCriterion(Language.PYTHON).code == "C1"


@pytest.mark.parametrize(
    ("expected", "github_name"),
    [
        (Language.TYPESCRIPT, "TypeScript"),
        (Language.PYTHON, "Python"),
    ],
)
def test_passes_for_the_github_language_name(expected: Language, github_name: str) -> None:
    result = LanguageCriterion(expected).evaluate(_evidence(github_name))

    assert result.passed is True
    assert result.code == "C1"


@pytest.mark.parametrize("name", ["python", "PYTHON", "PyThOn"])
def test_ignores_case(name: str) -> None:
    assert LanguageCriterion(Language.PYTHON).evaluate(_evidence(name)).passed is True


def test_fails_for_a_different_language() -> None:
    result = LanguageCriterion(Language.TYPESCRIPT).evaluate(_evidence("Python"))

    assert result.passed is False
    assert "Python" in result.detail
    assert "typescript" in result.detail


def test_fails_when_the_language_is_unknown() -> None:
    result = LanguageCriterion(Language.TYPESCRIPT).evaluate(_evidence(None))

    assert result.passed is False
    assert "None" in result.detail


@pytest.mark.parametrize("name", ["", " TypeScript", "TypeScript ", "TypeScripts"])
def test_does_not_accept_near_matches(name: str) -> None:
    assert LanguageCriterion(Language.TYPESCRIPT).evaluate(_evidence(name)).passed is False
