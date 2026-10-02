from dataclasses import replace

from revarq.application.stages.validate_data import ValidateData
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.default_rules import default_validation_rules
from revarq.domain.validation.minimum_pull_requests import MinimumPullRequests
from revarq.domain.validation.violation import Violation
from revarq.ports.contract_source import LoadedContract
from tests.fakes.contract_builders import (
    dataset,
    pull_request_record,
    repo,
    repository,
    valid_dataset,
)


class _FakeSource:
    def __init__(self, data: ContractDataset, violations: tuple[Violation, ...] = ()) -> None:
        self._data = data
        self._violations = violations
        self.calls: list[tuple[Member, frozenset[RepoId]]] = []

    def load(self, member: Member, justified: frozenset[RepoId]) -> LoadedContract:
        self.calls.append((member, justified))
        data = replace(self._data, justified_short_repos=justified)
        return LoadedContract(data, self._violations)


class _Sink:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def __call__(self, text: str) -> None:
        self.texts.append(text)


def test_valid_data_passes_and_writes_ok() -> None:
    sink = _Sink()
    stage = ValidateData(
        _FakeSource(valid_dataset()), default_validation_rules(), sink, frozenset, Member.P1
    )

    report = stage.run()

    assert report.passed
    assert sink.texts == ["OK"]


def test_load_violations_are_joined_with_rule_violations() -> None:
    duplicate = Violation("duplicate_key", "pr_dados_P1.csv", "o__r,1", "key appears 2 times")
    short = dataset(repositories=(repository(),), pull_requests=(pull_request_record(1),))
    sink = _Sink()
    stage = ValidateData(
        _FakeSource(short, (duplicate,)), (MinimumPullRequests(),), sink, frozenset, Member.P1
    )

    report = stage.run()

    assert not report.passed
    assert [v.rule for v in report.violations] == ["duplicate_key", "minimum_pull_requests"]
    assert sink.texts == [report.render()]
    assert "[duplicate_key] pr_dados_P1.csv o__r,1" in sink.texts[0]


def test_a_justification_releases_the_short_repository() -> None:
    short = dataset(repositories=(repository(),), pull_requests=(pull_request_record(1),))
    justified = frozenset({repo()})
    source = _FakeSource(short)
    stage = ValidateData(source, (MinimumPullRequests(),), _Sink(), lambda: justified, Member.P2)

    assert stage.run().passed
    assert source.calls == [(Member.P2, justified)]
