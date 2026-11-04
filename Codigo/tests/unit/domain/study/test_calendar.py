from datetime import UTC, datetime, timedelta

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.study.calendar import STUDY_CALENDAR as CAL


def _at(  # noqa: PLR0913, PLR0917 - data e hora por campo
    year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0
) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=UTC)


def test_the_study_period_is_13_windows_of_90_days_plus_41() -> None:
    assert CAL.period_days == 1211  # 3 * 365 + 1 + 115
    assert CAL.count == 13
    assert CAL.count * CAL.days == 1170
    assert CAL.remainder_days == 41
    assert CAL.start == _at(2023, 7, 1)
    assert CAL.cutoff == _at(2026, 10, 24)


def test_window_bounds_match_the_table_of_the_document() -> None:
    assert CAL.bounds(1) == (_at(2023, 7, 1), _at(2023, 9, 29))
    assert CAL.bounds(2) == (_at(2023, 9, 29), _at(2023, 12, 28))
    assert CAL.bounds(6) == (_at(2024, 9, 23), _at(2024, 12, 22))
    assert CAL.bounds(13) == (_at(2026, 6, 15), _at(2026, 9, 13))
    assert CAL.remainder_bounds() == (_at(2026, 9, 13), _at(2026, 10, 24))


def test_windows_are_contiguous_and_half_open() -> None:
    for window in range(1, 13):
        assert CAL.bounds(window)[1] == CAL.bounds(window + 1)[0]
    assert CAL.window_of(_at(2023, 9, 28, 23, 59, 59)) == 1
    assert CAL.window_of(_at(2023, 9, 29)) == 2  # o fim exclui; o início da próxima inclui


def test_the_edge_of_window_13_and_the_remainder() -> None:
    assert CAL.window_of(_at(2026, 9, 12, 23, 59)) == 13
    assert CAL.window_of(_at(2026, 9, 13)) is None  # começa o resto de 41 dias
    assert CAL.window_of(_at(2026, 10, 23, 23, 59)) is None
    assert CAL.window_of(_at(2023, 6, 30, 23, 59)) is None


def test_as_of_includes_the_last_minute_and_excludes_the_cutoff() -> None:
    assert CAL.is_observable(_at(2026, 10, 23, 23, 59))
    assert not CAL.is_observable(_at(2026, 10, 24))
    assert not CAL.is_observable(_at(2026, 10, 24, 0, 0, 1))
    # o fuso não muda o instante: 21:00 em UTC-3 de 23/10 é 00:00Z de 24/10
    local = datetime(2026, 10, 23, 21, tzinfo=UTC) + timedelta(hours=3)
    assert not CAL.is_observable(local)


def test_fourteen_intermediate_snapshots_and_the_final_one() -> None:
    moments = CAL.snapshot_moments()

    assert len(moments) == 14
    assert moments[0] == _at(2023, 7, 1)
    assert moments[13] == _at(2026, 9, 13)
    assert CAL.snapshot_moment(14) == _at(2026, 10, 24)
    with pytest.raises(ContractViolation):
        CAL.snapshot_moment(15)


def test_rq3_has_13_pairs_of_90_days() -> None:
    pairs = CAL.rq3_pairs()

    assert len(pairs) == 13
    assert pairs[0] == (0, 1)
    assert pairs[-1] == (12, 13)


def test_rq4_pairs_need_exposure_and_growth_and_do_not_need_to_be_consecutive() -> None:
    assert CAL.rq4_pairs({1, 3, 5, 7}, {1, 3, 5, 7}) == (1, 3, 5, 7)
    assert CAL.rq4_pairs({1, 2, 3, 4}, {1, 2, 3}) == (1, 2, 3)  # g_5 não definido
    assert CAL.rq4_pairs({1, 2}, {2, 3}) == (2,)


def test_window_13_has_no_outcome_in_the_main_model() -> None:
    assert CAL.rq4_pairs({12, 13}, {12, 13}) == (12,)


def test_unknown_window_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        CAL.bounds(14)
    with pytest.raises(ContractViolation):
        CAL.bounds(0)


def test_the_pr_search_span_is_the_study_period_in_the_open_closed_convention() -> None:
    first, last = CAL.span()

    assert first == CAL.start - timedelta(seconds=1)
    assert last == CAL.cutoff - timedelta(seconds=1)
    # (first, last] contém exatamente [início, corte) com datas de resolução de segundo
    assert first < CAL.start <= last < CAL.cutoff


def test_the_two_year_age_rule_does_not_change_the_global_calendar() -> None:
    # T7 só admite quem foi criado até 2024-10-24; o calendário continua global e com 13 janelas
    assert CAL.count == 13
    assert CAL.window_of(_at(2024, 10, 24)) == 6  # a criação do repositório mais jovem aceito
    assert CAL.bounds(6) == (_at(2024, 9, 23), _at(2024, 12, 22))


def test_the_youngest_eligible_repository_still_has_enough_windows_for_the_rq4() -> None:
    # sem PRs antes de 2024-10-24 só as janelas 6 a 13 têm exposição: 7 pares (6 a 12) >= k_min = 4
    exposure = range(6, 14)
    assert CAL.rq4_pairs(exposure, range(1, 14)) == (6, 7, 8, 9, 10, 11, 12)
    # a janela anterior à criação nunca vira par, mesmo que o crescimento esteja "definido"
    assert not set(CAL.rq4_pairs(exposure, range(1, 14))) & set(range(1, 6))
    # criado em 2026-03-17 (janela 12): só o par 12 existe, abaixo de k_min, e o A2 reprova
    assert len(CAL.rq4_pairs(range(12, 14), range(1, 14))) == 1
