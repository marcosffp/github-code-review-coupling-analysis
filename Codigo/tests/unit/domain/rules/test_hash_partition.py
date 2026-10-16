import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.rules.hash_partition import hash_slot, split_by_hash

_REPOS = [f"owner{i}/repo{i}" for i in range(1000)]
_MEMBERS = list(Member)[:5]


def test_union_is_the_list_and_intersection_is_empty() -> None:
    shares = split_by_hash(_REPOS, _MEMBERS, "salt", lambda repo: repo)

    assert list(shares) == _MEMBERS
    flat = [repo for share in shares.values() for repo in share]
    assert sorted(flat) == sorted(_REPOS)
    assert len(set(flat)) == len(flat)


def test_every_slice_is_used_and_balanced() -> None:
    shares = split_by_hash(_REPOS, _MEMBERS, "salt", lambda repo: repo)

    assert all(150 < len(share) < 250 for share in shares.values())


def test_a_repository_slice_does_not_depend_on_the_rest_of_the_list() -> None:
    small = split_by_hash(_REPOS[:100], _MEMBERS, "salt", lambda repo: repo)
    large = split_by_hash(_REPOS, _MEMBERS, "salt", lambda repo: repo)

    for member in _MEMBERS:
        assert set(small[member]) <= set(large[member])


def test_the_split_is_deterministic_and_the_salt_matters() -> None:
    first = split_by_hash(_REPOS, _MEMBERS, "salt", lambda repo: repo)

    assert first == split_by_hash(_REPOS, _MEMBERS, "salt", lambda repo: repo)
    assert first != split_by_hash(_REPOS, _MEMBERS, "other", lambda repo: repo)


def test_the_slot_is_in_range() -> None:
    assert all(0 <= hash_slot("s", repo, 5) < 5 for repo in _REPOS)


def test_invalid_arguments_are_contract_violations() -> None:
    with pytest.raises(ContractViolation):
        split_by_hash(["a"], [], "s", lambda r: r)
    with pytest.raises(ContractViolation):
        split_by_hash(["a"], [Member.P1, Member.P1], "s", lambda r: r)
    with pytest.raises(ContractViolation):
        split_by_hash(["a"], [Member.P1], "", lambda r: r)
    with pytest.raises(ContractViolation):
        hash_slot("s", "a", 0)
