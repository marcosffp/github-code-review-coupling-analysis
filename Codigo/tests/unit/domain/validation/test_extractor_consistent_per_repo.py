from revarq.domain.validation.extractor_consistent_per_repo import ExtractorConsistentPerRepo
from tests.fakes.contract_builders import coupling, dataset, edge


def _result(**fields: object) -> list[tuple[str, str]]:
    violations = ExtractorConsistentPerRepo().check(dataset(**fields))
    return [(v.file, v.key) for v in violations]


def test_code() -> None:
    assert ExtractorConsistentPerRepo.code == "extractor_consistent_per_repo"


def test_single_extractor_everywhere_is_valid() -> None:
    assert _result(edges=(edge(), edge(source_file="x")), couplings=(coupling(), coupling(1))) == []


def test_empty_dataset_is_valid() -> None:
    assert _result() == []


def test_edges_only_repository_is_valid() -> None:
    assert _result(edges=(edge(),)) == []


def test_mixed_extractors_within_edges_are_reported() -> None:
    edges = (edge(), edge(extractor="tool-2"))

    assert _result(edges=edges) == [("arestas.csv", "o__r")]


def test_mixed_extractors_within_couplings_are_reported() -> None:
    couplings = (coupling(0), coupling(1, extractor="tool-2"))

    assert _result(couplings=couplings) == [("acoplamento.csv", "o__r")]


def test_edge_and_coupling_disagreement_is_reported_for_both_files() -> None:
    result = _result(edges=(edge(),), couplings=(coupling(extractor="tool-2"),))

    assert result == [("arestas.csv,acoplamento.csv", "o__r")]


def test_message_lists_extractors_in_sorted_order() -> None:
    violations = ExtractorConsistentPerRepo().check(
        dataset(edges=(edge(extractor="b"), edge(extractor="a")))
    )

    assert violations[0].message == "repository has several extractors: 'a', 'b'"


def test_every_repository_is_reported_in_deterministic_order() -> None:
    edges = (
        edge("o/r", extractor="x"),
        edge("o/r", extractor="y"),
        edge("a/b", extractor="x"),
        edge("a/b", extractor="y"),
        edge("c/d", extractor="x"),
    )

    assert [key for _, key in _result(edges=edges)] == ["a__b", "o__r"]


def test_extractors_are_compared_per_repository() -> None:
    edges = (edge("o/r", extractor="x"), edge("a/b", extractor="y"))

    assert _result(edges=edges) == []


def test_blank_extractor_in_edges_is_reported() -> None:
    result = ExtractorConsistentPerRepo().check(dataset(edges=(edge(extractor=""),)))

    assert [(v.file, v.key) for v in result] == [("arestas.csv", "o__r")]
    assert "blank" in result[0].message


def test_whitespace_extractor_in_couplings_is_reported() -> None:
    result = _result(couplings=(coupling(extractor="  "),))

    assert result == [("acoplamento.csv", "o__r")]


def test_blank_extractor_in_both_files_is_reported_for_each() -> None:
    result = _result(edges=(edge(extractor=""),), couplings=(coupling(extractor=""),))

    assert result == [("arestas.csv", "o__r"), ("acoplamento.csv", "o__r")]


def test_blank_extractor_is_not_also_reported_as_a_conflict() -> None:
    result = _result(edges=(edge(extractor=""),), couplings=(coupling(extractor="a"),))

    assert result == [("arestas.csv", "o__r")]


def test_files_for_conflict_inside_edges_only_even_with_matching_couplings() -> None:
    edges = (edge(extractor="a"), edge(extractor="b"))

    assert _result(edges=edges, couplings=(coupling(extractor="a"),)) == [("arestas.csv", "o__r")]


def test_files_for_conflict_inside_couplings_only_even_with_matching_edges() -> None:
    couplings = (coupling(0, extractor="a"), coupling(1, extractor="b"))

    assert _result(edges=(edge(extractor="a"),), couplings=couplings) == [
        ("acoplamento.csv", "o__r")
    ]


def test_files_for_disjoint_singletons_name_both_files() -> None:
    result = _result(edges=(edge(extractor="a"),), couplings=(coupling(extractor="b"),))

    assert result == [("arestas.csv,acoplamento.csv", "o__r")]


def test_files_for_conflicts_in_both_files_name_both_files() -> None:
    edges = (edge(extractor="a"), edge(extractor="b"))
    couplings = (coupling(0, extractor="a"), coupling(1, extractor="c"))

    assert _result(edges=edges, couplings=couplings) == [("arestas.csv,acoplamento.csv", "o__r")]
