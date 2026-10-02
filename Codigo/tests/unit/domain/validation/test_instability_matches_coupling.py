import pytest

from revarq.domain.validation.instability_matches_coupling import InstabilityMatchesCoupling
from tests.fakes.contract_builders import coupling, dataset


def _keys(*records: object) -> list[str]:
    data = dataset(couplings=tuple(records))
    return [v.key for v in InstabilityMatchesCoupling().check(data)]


def test_code() -> None:
    assert InstabilityMatchesCoupling.code == "instability_matches_coupling"


def test_valid_coupling_has_no_violation() -> None:
    assert _keys(coupling(afferent=1, efferent=3, instability=0.75)) == []


def test_value_within_rounding_tolerance_is_valid() -> None:
    assert _keys(coupling(afferent=2, efferent=1, instability=0.3333)) == []


def test_value_exactly_at_tolerance_is_valid() -> None:
    record = coupling(afferent=19999, efferent=1, instability=0.0001)

    assert _keys(record) == []


def test_value_beyond_tolerance_is_reported_with_file_and_key() -> None:
    record = coupling(1, afferent=2, efferent=1, instability=0.3334, module="core")
    violations = InstabilityMatchesCoupling().check(dataset(couplings=(record,)))

    assert [(v.file, v.key) for v in violations] == [("acoplamento.csv", "o__r:R1:core")]


def test_missing_instability_with_connections_is_reported() -> None:
    assert _keys(coupling(afferent=1, efferent=1, instability=None)) == ["o__r:R0:m"]


def test_isolated_module_must_have_empty_instability() -> None:
    assert _keys(coupling(afferent=0, efferent=0, instability=None)) == []
    assert _keys(coupling(afferent=0, efferent=0, instability=0.0)) == ["o__r:R0:m"]


@pytest.mark.parametrize(("afferent", "efferent", "expected"), [(0, 4, 1.0), (4, 0, 0.0)])
def test_extreme_values(afferent: int, efferent: int, expected: float) -> None:
    assert _keys(coupling(afferent=afferent, efferent=efferent, instability=expected)) == []


def test_all_violations_are_reported_in_deterministic_order() -> None:
    late = coupling(2, afferent=1, efferent=1, instability=0.9, module="a")
    early_b = coupling(0, afferent=1, efferent=1, instability=0.9, module="b")
    early_a = coupling(0, afferent=1, efferent=1, instability=0.9, module="a")

    assert _keys(late, early_b, early_a) == ["o__r:R0:a", "o__r:R0:b", "o__r:R2:a"]


def test_message_formats_both_values_with_four_decimals() -> None:
    record = coupling(afferent=2, efferent=1, instability=0.5)

    message = InstabilityMatchesCoupling().check(dataset(couplings=(record,)))[0].message

    assert message == "instability 0.5000 differs from ce/(ca+ce) = 0.3333"
