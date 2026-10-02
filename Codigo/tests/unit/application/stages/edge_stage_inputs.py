"""Entradas das etapas 5 a 7 derivadas do ``Scenario``, só com fakes."""

import re
from collections.abc import Mapping
from pathlib import Path

from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.sha import Sha
from tests.fakes.contract_builders import pull_request_record, repository
from tests.fakes.fake_local_code import FakeExtractor
from tests.fakes.scenario import MODULES, Scenario

__all__ = [
    "extractor_for",
    "pull_request_records",
    "release_lookup",
    "release_records",
    "root_of",
    "roster_of",
]

_STABLE_TAG = re.compile(r"v1\.\d+\.0")


def roster_of(scenario: Scenario, unchecked: tuple[str, ...] = ()) -> RepositoryRoster:
    """Titular checado do cenário, mais os titulares ``unchecked`` ainda sem ``n_modulos``."""
    checked = repository(scenario.repo_id.full_name, module_count=len(MODULES))
    return RepositoryRoster([checked, *(repository(name) for name in unchecked)])


def release_records(scenario: Scenario) -> list[ReleaseRecord]:
    stable = [tag for tag in scenario.tags if _STABLE_TAG.fullmatch(tag.name)]
    return [
        ReleaseRecord(
            scenario.repo_id, ReleaseIndex(position), tag.name, tag.commit_sha, tag.committed_at
        )
        for position, tag in enumerate(sorted(stable, key=lambda tag: tag.committed_at))
    ]


def release_lookup(scenario: Scenario) -> ReleaseLookup:
    return ReleaseLookup(release_records(scenario))


def pull_request_records(
    scenario: Scenario, numbers: tuple[int, ...], touched: tuple[str, ...] = ("core",)
) -> list[PullRequestRecord]:
    by_number = {pr.number: pr for pr in scenario.pull_requests}
    return [
        pull_request_record(
            number,
            scenario.repo_id.full_name,
            parent_sha=_present(by_number[number].parent_sha),
            merge_commit_sha=_present(by_number[number].merge_commit_sha),
            touched_modules=touched,
            touched_module_count=len(touched),
            in_delta_sample=True,
        )
        for number in numbers
    ]


def root_of(scenario: Scenario, sha: Sha) -> Path:
    return Path(f"/fake/{scenario.repo_id}/{sha}")


def extractor_for(
    scenario: Scenario, failures: Mapping[Path, Exception] | None = None
) -> FakeExtractor:
    edges = {root_of(scenario, sha): found for sha, found in scenario.edges_by_sha.items()}
    return FakeExtractor(edges, failures=failures)


def _present(sha: Sha | None) -> Sha:
    if sha is None:
        raise AssertionError("scenario pull request without a commit")
    return sha
