from dataclasses import replace
from typing import Any

import pytest

from revarq.domain.criteria.c02_software_project import SoftwareProjectCriterion
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_evidence import FakeEvidence

_KEYWORDS = [
    "awesome",
    "tutorial",
    "tutorials",
    "course",
    "curated",
    "list",
    "interview",
    "cheatsheet",
    "examples",
]
_DESCRIPTION_PHRASES = [
    "awesome list",
    "curated list",
    "list of",
    "tutorial",
    "tutorials",
    "course",
    "courses",
    "cheat sheet",
    "cheatsheet",
    "interview questions",
    "examples for",
    "learning resources",
]


def _evidence(**overrides: Any) -> FakeEvidence:
    base = FakeEvidence()
    return replace(base, repository_metadata=replace(base.metadata(), **overrides))


def _passes(**overrides: Any) -> bool:
    return SoftwareProjectCriterion().evaluate(_evidence(**overrides)).passed


def test_code() -> None:
    assert SoftwareProjectCriterion().code == "C2"


def test_passes_for_a_regular_project() -> None:
    result = SoftwareProjectCriterion().evaluate(FakeEvidence())

    assert result.passed is True
    assert result.code == "C2"


@pytest.mark.parametrize("flag", ["is_fork", "is_archived", "is_mirror"])
def test_fails_for_fork_archived_or_mirror(flag: str) -> None:
    result = SoftwareProjectCriterion().evaluate(_evidence(**{flag: True}))

    assert result.passed is False
    assert flag in result.detail


def test_fails_without_build_manifest() -> None:
    result = SoftwareProjectCriterion().evaluate(_evidence(has_build_manifest=False))

    assert result.passed is False
    assert "build manifest" in result.detail


@pytest.mark.parametrize("keyword", _KEYWORDS)
def test_fails_when_name_contains_the_keyword_as_a_word(keyword: str) -> None:
    assert _passes(repo_id=RepoId("acme", f"my-{keyword}")) is False


@pytest.mark.parametrize("keyword", _KEYWORDS)
def test_fails_when_a_topic_contains_the_keyword_as_a_word(keyword: str) -> None:
    assert _passes(topics=("http", f"python-{keyword}")) is False


@pytest.mark.parametrize("name", ["awesome-python", "python-lists", "go-courses"])
def test_name_and_topic_tokens_match_with_a_trailing_s_removed(name: str) -> None:
    assert _passes(repo_id=RepoId("acme", name)) is False


def test_topic_tutorials_is_rejected() -> None:
    assert _passes(topics=("tutorials",)) is False


@pytest.mark.parametrize("topic", ["cheat-sheet", "cheat_sheet", "Cheat Sheet"])
def test_cheat_sheet_as_adjacent_tokens_is_rejected(topic: str) -> None:
    assert _passes(topics=(topic,)) is False


def test_cheat_sheet_in_the_name_is_rejected() -> None:
    assert _passes(repo_id=RepoId("acme", "git-cheat-sheet")) is False


def test_cheat_and_sheet_in_different_topics_are_not_adjacent_tokens() -> None:
    assert _passes(topics=("cheat", "sheet")) is True


@pytest.mark.parametrize("phrase", _DESCRIPTION_PHRASES)
def test_fails_when_the_description_contains_an_excluded_phrase(phrase: str) -> None:
    assert _passes(description=f"A {phrase.upper()} for everyone.") is False


def test_description_phrase_is_matched_across_extra_whitespace() -> None:
    assert _passes(description="An  awesome\n list") is False


def test_curated_list_description_is_rejected() -> None:
    assert _passes(description="A curated list of Go libraries") is False


@pytest.mark.parametrize(
    "description",
    [
        "GNU Mailing List Manager",
        "Of course it scales",
        "A fast skip list library",
        "A linked list implementation",
        "Lists and examples are in the docs",
        "An interview with the maintainers",
    ],
)
def test_ordinary_descriptions_with_common_words_are_accepted(description: str) -> None:
    assert _passes(description=description) is True


def test_a_real_course_in_a_description_is_still_rejected_after_of_course_elsewhere() -> None:
    assert _passes(description="Of course, this is a course on Rust") is False


def test_description_phrases_must_be_whole_words() -> None:
    assert _passes(description="coursework and tutorialize") is True


def test_detail_names_the_offending_name_word() -> None:
    result = SoftwareProjectCriterion().evaluate(_evidence(repo_id=RepoId("acme", "awesome-x")))

    assert "awesome" in result.detail


def test_detail_names_the_offending_description_phrase() -> None:
    result = SoftwareProjectCriterion().evaluate(_evidence(description="Awesome  List of tools"))

    assert "awesome list" in result.detail


@pytest.mark.parametrize("name", ["playlist", "listing", "coursework", "exampleservice", "tutor"])
def test_does_not_match_keywords_inside_other_words(name: str) -> None:
    assert _passes(repo_id=RepoId("acme", name)) is True


def test_underscores_and_dots_separate_words() -> None:
    assert _passes(repo_id=RepoId("acme", "my_list.tool")) is False


def test_reports_every_failing_reason() -> None:
    result = SoftwareProjectCriterion().evaluate(
        _evidence(is_fork=True, has_build_manifest=False, description="tutorial")
    )

    assert result.passed is False
    assert "is_fork" in result.detail
    assert "build manifest" in result.detail
    assert "tutorial" in result.detail


def test_empty_description_and_topics_pass() -> None:
    assert _passes(description="", topics=()) is True
