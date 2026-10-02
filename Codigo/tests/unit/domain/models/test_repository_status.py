from revarq.domain.models.repository_status import RepositoryStatus


def test_status_values_match_data_contract() -> None:
    assert [status.value for status in RepositoryStatus] == [
        "titular",
        "reserva",
        "rejeitado",
        "falha_extrator",
    ]
