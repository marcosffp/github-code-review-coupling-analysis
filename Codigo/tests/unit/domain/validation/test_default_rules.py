from dataclasses import replace

from revarq.domain.validation.child_rows_have_pull_request import ChildRowsHavePullRequest
from revarq.domain.validation.comment_count_matches_rows import CommentCountMatchesRows
from revarq.domain.validation.default_rules import default_validation_rules
from revarq.domain.validation.delta_sample_consistency import DeltaSampleConsistency
from revarq.domain.validation.diff_local_gate import DiffLocalGate
from revarq.domain.validation.edge_commits_are_known import EdgeCommitsAreKnown
from revarq.domain.validation.edge_paths_are_relative import EdgePathsAreRelative
from revarq.domain.validation.extractor_consistent_per_repo import ExtractorConsistentPerRepo
from revarq.domain.validation.file_count_matches_rows import FileCountMatchesRows
from revarq.domain.validation.fixed_window_matches_merge_date import FixedWindowMatchesMergeDate
from revarq.domain.validation.instability_matches_coupling import InstabilityMatchesCoupling
from revarq.domain.validation.minimum_pull_requests import MinimumPullRequests
from revarq.domain.validation.module_window_complete import ModuleWindowComplete
from revarq.domain.validation.modules_cover_the_layout import ModulesCoverTheLayout
from revarq.domain.validation.no_container_module import NoContainerModule
from revarq.domain.validation.pr_edges_consistency import PrEdgesConsistency
from revarq.domain.validation.pr_edges_cover_the_census import PrEdgesCoverTheCensus
from revarq.domain.validation.snapshots_cover_the_grid import SnapshotsCoverTheGrid
from revarq.domain.validation.starter_has_all_releases import StarterHasAllReleases
from revarq.domain.validation.truncation_is_marked import TruncationIsMarked
from revarq.domain.validation.unresolved_ratio_within_limit import UnresolvedRatioWithinLimit
from revarq.domain.validation.validation_report import validate
from revarq.domain.validation.window_matches_releases import WindowMatchesReleases
from tests.fakes.contract_builders import edge, valid_dataset


def test_there_are_twenty_one_rules_in_task_order() -> None:
    kinds = [type(rule) for rule in default_validation_rules()]

    assert kinds == [
        WindowMatchesReleases,
        InstabilityMatchesCoupling,
        EdgeCommitsAreKnown,
        EdgePathsAreRelative,
        ExtractorConsistentPerRepo,
        StarterHasAllReleases,
        MinimumPullRequests,
        DeltaSampleConsistency,
        ChildRowsHavePullRequest,
        CommentCountMatchesRows,
        FileCountMatchesRows,
        TruncationIsMarked,
        SnapshotsCoverTheGrid,
        FixedWindowMatchesMergeDate,
        ModulesCoverTheLayout,
        NoContainerModule,
        UnresolvedRatioWithinLimit,
        PrEdgesCoverTheCensus,
        PrEdgesConsistency,
        ModuleWindowComplete,
        DiffLocalGate,
    ]


def test_codes_are_unique() -> None:
    codes = [rule.code for rule in default_validation_rules()]

    assert len(codes) == len(set(codes)) == 21


def test_each_call_returns_a_tuple() -> None:
    assert isinstance(default_validation_rules(), tuple)


def test_complete_valid_dataset_passes() -> None:
    report = validate(valid_dataset(), default_validation_rules())

    assert report.passed
    assert report.render() == "OK"


def test_invalid_dataset_reports_violations_from_several_rules() -> None:
    bad_edges = (edge(source_file="/abs.py", extractor="other"),)
    data = replace(valid_dataset(), edges=bad_edges, pull_requests=())

    rules = {violation.rule for violation in validate(data, default_validation_rules()).violations}

    assert {
        "edge_paths_are_relative",
        "extractor_consistent_per_repo",
        "minimum_pull_requests",
        "delta_sample_consistency",
    } <= rules


def test_the_diff_local_minimum_comes_from_the_argument() -> None:
    [gate] = [
        rule for rule in default_validation_rules(None, 0.3, 0.8) if rule.code == "diff_local_gate"
    ]

    assert isinstance(gate, DiffLocalGate)
    assert gate._minimum == 0.8
