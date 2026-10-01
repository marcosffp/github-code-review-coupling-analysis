from revarq.domain.models.member import Member


def test_members_are_p1_to_p6() -> None:
    assert [member.value for member in Member] == ["P1", "P2", "P3", "P4", "P5", "P6"]
