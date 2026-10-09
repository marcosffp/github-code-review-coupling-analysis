import copy
import pickle

import pytest

from revarq.domain.models.member import Member


def test_members_are_p1_to_p6() -> None:
    assert [member.value for member in Member] == ["P1", "P2", "P3", "P4", "P5", "P6"]


def test_default_members_are_interned() -> None:
    assert Member("P3") is Member.P3
    assert next(iter(Member)) is Member.P1


def test_a_member_is_its_name() -> None:
    member = Member("ana")

    assert member == "ana"
    assert member.value == "ana"
    assert f"{member}" == "ana"
    assert hash(member) == hash("ana")
    assert repr(member) == "Member('ana')"
    assert type(member.value) is str


@pytest.mark.parametrize("name", ["", "9a", "a b", "a/b", "x" * 33, "ç"])
def test_invalid_names_are_refused(name: str) -> None:
    with pytest.raises(ValueError, match="not a valid member name"):
        Member(name)


@pytest.mark.parametrize("name", ["a", "P7", "ana-maria", "bia_2", "x" * 32])
def test_valid_names_are_accepted(name: str) -> None:
    assert Member(name).value == name


def test_copy_and_pickle_keep_the_value() -> None:
    member = Member("carla")

    assert copy.deepcopy(member) == member
    assert pickle.loads(pickle.dumps(member)) == member
