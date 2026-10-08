from pathlib import Path

from revarq.adapters.extractors.git_commit_diff_lister import GitCommitDiffLister
from revarq.adapters.extractors.git_rename_resolver import GitRenameResolver
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.application.stages.validate_diff_local import ValidateDiffLocal
from revarq.config.data_paths import DataPaths
from revarq.domain.models.member import Member
from revarq.factories.container import CONSOLIDATED_SUFFIX, Container
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository
from tests.fakes.diff_local_builders import diff_local_row

_MEMBER = Member.P5


def test_the_stage_is_built_with_the_real_git_diff_lister(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)

    with Container(config, {}) as container:
        stage = container.validate_diff_local()

        assert isinstance(stage, ValidateDiffLocal)
        assert isinstance(container._commit_diff_lister, GitCommitDiffLister)
        assert isinstance(container._rename_resolver, GitRenameResolver)


def test_the_summary_goes_to_the_validation_folder_of_the_member(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)

    paths = DataPaths(config.run.data_dir)

    assert paths.diff_local_summary(_MEMBER) == (
        config.run.data_dir / "validacao" / "diff_local_resumo_P5.csv"
    )


def test_diff_local_is_consolidated_for_the_starters(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    rows = [diff_local_row(1), diff_local_row(2)]
    with Container(config, {}) as container:
        storage = container.storage
        storage.writer(REPOS_SCHEMA, _MEMBER.value).overwrite([repository("o/r", member=_MEMBER)])
        storage.writer(DIFF_LOCAL_SCHEMA, _MEMBER.value).overwrite(rows)

        container.consolidate().run()

        assert storage.reader(DIFF_LOCAL_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == rows
