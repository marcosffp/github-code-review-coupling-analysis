from collections.abc import Iterable

from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.rules.diff_local_comparison import EdgeComparison, compare_extractions

_LAYOUT = FrozenLayout(
    Language.PYTHON,
    ("src/pkg",),
    (
        FrozenModule("pkg.api", "src/pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
        FrozenModule("pkg.db", "src/pkg/db", ModuleRule.PYTHON_SUBPACKAGE),
    ),
)
_VIEWS = "src/pkg/api/views.py"
_MODELS = "src/pkg/db/models.py"
_HELPERS = "src/pkg/db/helpers.py"
_ORPHAN = "src/pkg/loose.py"  # produção sem módulo: a aresta fica ignorada


def _edges(*pairs: tuple[str, str]) -> list[FileEdge]:
    return [FileEdge(source, target) for source, target in pairs]


def _compare(  # noqa: PLR0913 - um argumento por conjunto comparado
    *,
    local_before: Iterable[FileEdge] = (),
    local_after: Iterable[FileEdge] = (),
    full_before: Iterable[FileEdge] = (),
    full_after: Iterable[FileEdge] = (),
    changed_before: tuple[str, ...] = (_VIEWS,),
    changed_after: tuple[str, ...] = (_VIEWS,),
) -> EdgeComparison:
    return compare_extractions(
        _LAYOUT,
        local_before=local_before,
        local_after=local_after,
        full_before=full_before,
        full_after=full_after,
        changed_before=changed_before,
        changed_after=changed_after,
    )


def test_a_pull_request_without_edges_agrees_totally() -> None:
    result = _compare()

    assert result == EdgeComparison(0, 0, 0, 0, 1.0, 0, 0, 0)


def test_equal_sets_agree_totally() -> None:
    added = _edges((_VIEWS, _MODELS))

    result = _compare(local_after=added, full_after=added)

    assert result == EdgeComparison(1, 1, 0, 0, 1.0, 1, 1, 0)


def test_edges_unchanged_by_the_pull_request_count_on_both_sides() -> None:
    kept = _edges((_VIEWS, _MODELS))

    result = _compare(local_before=kept, local_after=kept, full_before=kept, full_after=kept)

    assert (result.local_edges, result.full_edges, result.agreement) == (2, 2, 1.0)
    assert (result.local_churn, result.full_churn) == (0, 0)


def test_partial_agreement_counts_the_edges_of_one_side_only() -> None:
    both = _edges((_VIEWS, _MODELS))
    local_extra = _edges((_VIEWS, _HELPERS))
    full_extra = _edges((_VIEWS, "src/pkg/api/other.py"))

    result = _compare(
        local_after=[*both, *local_extra],
        full_after=[*both, *full_extra],
        changed_after=(_VIEWS,),
    )

    assert (result.local_edges, result.full_edges) == (2, 2)
    assert (result.only_local, result.only_full) == (1, 1)
    assert result.agreement == round(1 / 3, 4)


def test_the_same_edge_on_different_sides_is_a_disagreement() -> None:
    edge = _edges((_VIEWS, _MODELS))

    result = _compare(local_after=edge, full_before=edge)

    assert (result.only_local, result.only_full, result.agreement) == (1, 1, 0.0)


def test_full_edges_from_unchanged_sources_are_left_out_of_the_comparison() -> None:
    unrelated = _edges((_HELPERS, _MODELS))
    touched = _edges((_VIEWS, _MODELS))

    result = _compare(local_after=touched, full_after=[*touched, *unrelated])

    assert result.agreement == 1.0
    assert result.full_edges == 1


def test_a_changed_full_edge_from_an_unchanged_source_is_outside_the_diff() -> None:
    # o PR remove models.py: a aresta de helpers.py (não alterado) para ele deixa de existir
    lost = _edges((_HELPERS, _MODELS))

    result = _compare(full_before=lost, full_after=[], changed_before=(_MODELS,), changed_after=())

    assert result.outside_diff_edges == 1
    assert result.agreement == 1.0


def test_an_unchanged_edge_from_an_unchanged_source_is_not_a_change() -> None:
    steady = _edges((_HELPERS, _MODELS))

    result = _compare(full_before=steady, full_after=steady)

    assert result.outside_diff_edges == 0


def test_a_changed_edge_from_a_changed_source_is_inside_the_diff() -> None:
    result = _compare(full_after=_edges((_VIEWS, _MODELS)), local_after=_edges((_VIEWS, _MODELS)))

    assert result.outside_diff_edges == 0


def test_an_edge_with_an_end_outside_every_module_is_ignored_on_all_four_sets() -> None:
    ignored = _edges((_VIEWS, _ORPHAN))

    result = _compare(
        local_after=ignored, full_after=ignored, full_before=_edges((_HELPERS, _ORPHAN))
    )

    assert result == EdgeComparison(0, 0, 0, 0, 1.0, 0, 0, 0)


def test_a_rename_is_a_removal_at_the_old_path_and_an_addition_at_the_new_one() -> None:
    old, new = _VIEWS, "src/pkg/api/pages.py"
    before = _edges((old, _MODELS))
    after = _edges((new, _MODELS))

    result = _compare(
        local_before=before,
        local_after=after,
        full_before=before,
        full_after=after,
        changed_before=(old,),
        changed_after=(new,),
    )

    assert (result.local_churn, result.full_churn, result.agreement) == (2, 2, 1.0)
    assert result.outside_diff_edges == 0
