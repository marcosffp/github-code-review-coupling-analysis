from revarq.domain.models.calculation_status import CalculationStatus


def test_status_values_match_data_contract() -> None:
    assert [status.value for status in CalculationStatus] == ["ok", "falha"]
