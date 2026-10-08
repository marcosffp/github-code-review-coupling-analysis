from pathlib import Path

from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.application.stages.define_modules import DefineModules
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.factories.container import CONSOLIDATED_SUFFIX, Container, ContainerOverrides
from revarq.ports.last_snapshot_index import LastSnapshot
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository, snapshot_row
from tests.fakes.module_builders import consistent_modules

_MEMBER = Member.P5


class _Index:
    def last_snapshot(self, repo: RepoId) -> LastSnapshot | None:
        return LastSnapshot(1, Sha("a" * 40))


def test_define_modules_is_built_with_the_snapshot_index_override(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)

    with Container(config, {}, ContainerOverrides(snapshot_index=_Index())) as container:
        assert isinstance(container.define_modules(), DefineModules)


def test_without_an_override_the_index_reads_the_stored_snapshots(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    repo = RepoId.from_full_name("o/r")

    with Container(config, {}) as container:
        rows = [
            snapshot_row(1, "o/r", "a"),
            snapshot_row(2, "o/r", "b"),
            snapshot_row(3, "o/r", None),
        ]
        container.storage.writer(SNAPSHOTS_SCHEMA, _MEMBER.value).overwrite(rows)

        last = container._snapshot_index.last_snapshot(repo)

    assert last == LastSnapshot(2, Sha("b" * 40))


def test_the_module_tables_are_consolidated_for_the_starters(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    modules, summaries = consistent_modules("o/r")
    with Container(config, {}) as container:
        storage = container.storage
        storage.writer(REPOS_SCHEMA, _MEMBER.value).overwrite([repository("o/r", member=_MEMBER)])
        storage.writer(MODULES_SCHEMA, _MEMBER.value).overwrite(modules)
        storage.writer(MODULE_SUMMARIES_SCHEMA, _MEMBER.value).overwrite(summaries)

        container.consolidate().run()

        assert storage.reader(MODULES_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == list(modules)
        assert storage.reader(MODULE_SUMMARIES_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == list(
            summaries
        )
