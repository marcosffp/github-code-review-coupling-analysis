import pytest

from revarq.domain.study.module_sar import module_unit_sars


def test_units_under_three_prs_are_na() -> None:
    result = module_unit_sars([("r", "u1", 0.5), ("r", "u1", 0.7), ("r", "u2", 0.1)] * 1)

    assert result == {}


def test_the_mean_is_simple_and_the_shrunk_value_moves_toward_the_repository_mean() -> None:
    low = [("r", "low", v) for v in (0.1, 0.2, 0.3)]
    high = [("r", "high", v) for v in (0.7, 0.8, 0.9)]
    other = [("r", "mid", v) for v in (0.4, 0.5, 0.6)]

    result = module_unit_sars(low + high + other)

    assert result[("r", "low")].mean == pytest.approx(0.2)
    repo_mean = 0.5
    assert result[("r", "low")].prs == 3
    shrunk = result[("r", "low")].shrunk
    assert shrunk is not None
    assert 0.2 < shrunk < repo_mean  # encolhida para a média do repositório
    assert result[("r", "high")].shrunk is not None
    assert result[("r", "mid")].shrunk == pytest.approx(repo_mean)


def test_shrinking_is_centered_by_repository() -> None:
    # dois repositórios com níveis muito diferentes: sem centrar, tudo seria puxado para 0,5
    r1 = [("r1", u, v) for u, vs in (("a", (0.0, 0.1, 0.2)), ("b", (0.2, 0.3, 0.4))) for v in vs]
    r2 = [("r2", u, v) for u, vs in (("a", (0.6, 0.7, 0.8)), ("b", (0.8, 0.9, 1.0))) for v in vs]

    result = module_unit_sars(r1 + r2)

    for key in (("r1", "a"), ("r1", "b")):
        shrunk = result[key].shrunk
        assert shrunk is not None
        assert shrunk < 0.4  # perto do repositório 1, não da média geral (~0,5)
    shrunk = result[("r2", "a")].shrunk
    assert shrunk is not None
    assert shrunk > 0.6


def test_a_constant_value_has_no_variance_to_shrink() -> None:
    result = module_unit_sars([("r", u, 0.5) for u in ("a", "b") for _ in range(3)])

    assert result[("r", "a")].shrunk == pytest.approx(0.5)
