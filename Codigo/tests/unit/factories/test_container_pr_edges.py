from pathlib import Path

from revarq.adapters.extractors.git_commit_file_lister import GitCommitFileLister
from revarq.adapters.extractors.git_diff_import_extractor import GitDiffImportExtractor
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.vcs.git.network_gate import NetworkGate
from revarq.application.stages.extract_pr_edges import ExtractPrEdges
from revarq.domain.models.member import Member
from revarq.factories.container import CONSOLIDATED_SUFFIX, Container, ContainerOverrides
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository
from tests.fakes.pr_edge_builders import pr_edge_row
from tests.fakes.pr_edge_harness import real_extractor
from tests.fakes.regex_import_lister import RegexImportLister

_MEMBER = Member.P5


def test_the_stage_is_built_with_the_real_extractor_sharing_the_checkout_network(
    tmp_path: Path,
) -> None:
    config = build_app_config(tmp_path, _MEMBER)

    with Container(config, {}) as container:
        stage = container.extract_pr_edges()

        extractor = container._diff_extractor
        network = container.checkout.network  # type: ignore[attr-defined]
        reader = container._object_reader

    assert isinstance(stage, ExtractPrEdges)
    assert isinstance(extractor, GitDiffImportExtractor)
    assert isinstance(container._commit_files, GitCommitFileLister)
    assert container._rename_resolver._reader is reader  # type: ignore[attr-defined]
    assert isinstance(network, NetworkGate)
    assert reader._network is network


def test_overriding_the_checkout_does_not_require_a_network_gate(tmp_path: Path) -> None:
    class _Checkout:
        def checkout(self, *_: object) -> Path:
            return tmp_path

        def tracked_files(self, _path: Path) -> tuple[str, ...]:
            return ()

    config = build_app_config(tmp_path, _MEMBER)
    overrides = ContainerOverrides(checkout=_Checkout())

    with Container(config, {}, overrides) as container:
        assert isinstance(container.extract_pr_edges(), ExtractPrEdges)
        assert container._object_reader._network is None


def test_the_extractor_and_the_file_lister_can_be_overridden(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    extractor, lister = real_extractor(RegexImportLister())
    overrides = ContainerOverrides(diff_extractor=extractor, commit_files=lister)

    with Container(config, {}, overrides) as container:
        assert container._diff_extractor is extractor
        assert container._commit_files is lister


def test_pr_arestas_is_consolidated_for_the_starters(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    rows = [pr_edge_row(1), pr_edge_row(2)]
    with Container(config, {}) as container:
        storage = container.storage
        storage.writer(REPOS_SCHEMA, _MEMBER.value).overwrite([repository("o/r", member=_MEMBER)])
        storage.writer(PR_EDGES_SCHEMA, _MEMBER.value).overwrite(rows)

        container.consolidate().run()

        assert storage.reader(PR_EDGES_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == rows
