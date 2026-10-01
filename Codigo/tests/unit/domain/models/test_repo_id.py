import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId


def test_from_full_name_lowercases_and_uses_contract_separator() -> None:
    repo_id = RepoId.from_full_name("Spring-Projects/Spring_Boot")

    assert repo_id.value == "spring-projects__spring_boot"
    assert repo_id.full_name == "spring-projects/spring_boot"
    assert str(repo_id) == "spring-projects__spring_boot"


def test_parse_round_trips_contract_value() -> None:
    assert RepoId.parse("psf__requests") == RepoId("psf", "requests")


def test_parse_splits_on_first_separator_only() -> None:
    assert RepoId.parse("owner__my__repo").name == "my__repo"


@pytest.mark.parametrize("raw", ["no-separator", "owner__", "__name"])
def test_parse_rejects_invalid_values(raw: str) -> None:
    with pytest.raises(ContractViolation):
        RepoId.parse(raw)


@pytest.mark.parametrize("raw", ["no-slash", "owner/", "/name"])
def test_from_full_name_rejects_invalid_values(raw: str) -> None:
    with pytest.raises(ContractViolation):
        RepoId.from_full_name(raw)


@pytest.mark.parametrize("owner", ["a_", "a b", " a", "a.b"])
def test_constructor_rejects_invalid_owner(owner: str) -> None:
    with pytest.raises(ContractViolation):
        RepoId(owner, "b")


@pytest.mark.parametrize("raw", ["a/b/c", " a/b", "a b/c"])
def test_from_full_name_rejects_malformed_names(raw: str) -> None:
    with pytest.raises(ContractViolation):
        RepoId.from_full_name(raw)
