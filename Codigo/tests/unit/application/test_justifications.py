import pytest

from revarq.application.justifications import parse_justifications
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.repo_id import RepoId

_A = RepoId("octo", "alpha")
_B = RepoId("octo", "beta")


def test_reads_the_repositories_of_valid_lines() -> None:
    text = "octo__alpha: poucos PRs com revisão\nocto__beta: projeto jovem\n"

    assert parse_justifications(text) == frozenset({_A, _B})


def test_ignores_blank_lines_and_comments() -> None:
    text = "# justificativas de P1\n\n   \nocto__alpha: motivo\n  # outro comentário\n"

    assert parse_justifications(text) == frozenset({_A})


def test_the_reason_may_contain_colons() -> None:
    assert parse_justifications("octo__alpha: veja: issue 12") == frozenset({_A})


def test_empty_text_has_no_justifications() -> None:
    assert parse_justifications("") == frozenset()


@pytest.mark.parametrize(
    "line",
    [
        "octo__alpha sem separador",
        "octo/alpha: motivo",
        ": motivo",
        "octo__alpha:",
        "octo__alpha:   ",
    ],
)
def test_a_malformed_line_is_rejected_with_its_number(line: str) -> None:
    text = f"# cabeçalho\nocto__beta: ok\n{line}\n"

    with pytest.raises(ConfigurationError, match="line 3"):
        parse_justifications(text)
