from revarq.domain.models.search_totals import SearchTotals


def test_plus_adds_every_counter() -> None:
    first = SearchTotals(10, 1, 0, 2)
    second = SearchTotals(5, 0, 1, 3)

    assert first.plus(second) == SearchTotals(15, 1, 1, 5)
    assert first.plus(second) == second.plus(first)
