import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.rules.round_robin import split_round_robin


@pytest.mark.parametrize(
    ("count", "members", "sizes"),
    [
        (25, 2, [13, 12]),
        (25, 3, [9, 8, 8]),
        (25, 6, [5, 4, 4, 4, 4, 4]),
        (2, 6, [1, 1, 0, 0, 0, 0]),
        (0, 3, [0, 0, 0]),
    ],
)
def test_items_are_dealt_one_by_one(count: int, members: int, sizes: list[int]) -> None:
    group = list(Member)[:members]

    shares = split_round_robin(list(range(count)), group)

    assert list(shares) == group
    assert [len(shares[member]) for member in group] == sizes


def test_the_order_of_the_walk_is_kept_inside_each_share() -> None:
    shares = split_round_robin(["a", "b", "c", "d", "e"], [Member.P1, Member.P2])

    assert shares == {Member.P1: ["a", "c", "e"], Member.P2: ["b", "d"]}


def test_custom_member_names_work() -> None:
    ana, bia = Member("ana"), Member("bia")

    assert split_round_robin([1, 2, 3], [ana, bia]) == {ana: [1, 3], bia: [2]}


def test_members_are_required_and_must_not_repeat() -> None:
    with pytest.raises(ContractViolation):
        split_round_robin([1], [])
    with pytest.raises(ContractViolation):
        split_round_robin([1], [Member.P1, Member.P1])
