from dataclasses import replace

from revarq.application.stages.validate_data import ExtractabilityOutput, ValidateData
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.default_rules import default_validation_rules
from revarq.domain.validation.unresolved_ratio_within_limit import UnresolvedRatioWithinLimit
from revarq.ports.contract_source import LoadedContract
from tests.fakes.contract_builders import dataset, repository, valid_dataset
from tests.fakes.snapshot_edge_builders import edge_row, full_log, module_count_row


class _Source:
    def __init__(self, data: ContractDataset) -> None:
        self._data = data

    def load(self, member: Member, justified: frozenset[RepoId]) -> LoadedContract:
        return LoadedContract(replace(self._data, justified_short_repos=frozenset()), ())


class _Sink:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def __call__(self, text: str) -> None:
        self.texts.append(text)


def _with_snapshot_graph(*, workspace: int = 0, alias: int = 0) -> ContractDataset:
    return replace(
        valid_dataset(),
        snapshot_edges=tuple(edge_row(f"src/pkg/a{i}.py") for i in range(4)),
        unresolved_imports=full_log(workspace=workspace, alias=alias),
        snapshot_modules=(module_count_row(),),
    )


def _stage(data: ContractDataset, report: _Sink, extractability: _Sink | None) -> ValidateData:
    return ValidateData(
        _Source(data),
        (UnresolvedRatioWithinLimit(0.3),),
        report,
        frozenset,
        Member.P1,
        extractability=None
        if extractability is None
        else ExtractabilityOutput(extractability, 0.3),
    )


def test_the_report_is_written_with_the_ratio_of_each_repository() -> None:
    out = _Sink()

    result = _stage(_with_snapshot_graph(workspace=1), _Sink(), out).run()

    assert result.passed
    [text] = out.texts
    lines = text.splitlines()
    assert lines[0].startswith("repo_id,linguagem,snapshots,arestas_medidas")
    assert lines[1] == "o__r,python,1,4,1,0,0,1,0.2500,0.3,1"


def test_a_repository_above_the_limit_fails_the_validation_and_is_flagged_in_the_report() -> None:
    out = _Sink()

    result = _stage(_with_snapshot_graph(workspace=2, alias=1), _Sink(), out).run()

    assert not result.passed
    assert [v.rule for v in result.violations] == ["unresolved_ratio_within_limit"]
    assert out.texts[0].splitlines()[1].endswith(",0.7500,0.3,0")


def test_without_snapshot_data_no_report_is_written() -> None:
    out = _Sink()

    _stage(valid_dataset(), _Sink(), out).run()

    assert out.texts == []


def test_without_an_output_the_stage_still_validates() -> None:
    result = _stage(_with_snapshot_graph(workspace=3), _Sink(), None).run()

    assert not result.passed


def test_the_default_rules_take_the_study_limit() -> None:
    rules = default_validation_rules(None, 0.05)

    ratio = next(rule for rule in rules if isinstance(rule, UnresolvedRatioWithinLimit))
    violations = ratio.check(
        replace(
            dataset(repositories=(repository(),)),
            snapshot_edges=tuple(edge_row(f"src/pkg/a{i}.py") for i in range(10)),
            unresolved_imports=full_log(workspace=1),
            snapshot_modules=(module_count_row(),),
        )
    )
    assert len(violations) == 1
