from pathlib import Path

from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.application.stages.aggregate_module_windows import AggregateModuleWindows
from revarq.domain.models.member import Member
from revarq.factories.container import CONSOLIDATED_SUFFIX, Container
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository
from tests.fakes.module_window_builders import module_window_row

_MEMBER = Member.P5


def test_the_stage_is_built_by_the_container(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)

    with Container(config, {}) as container:
        assert isinstance(container.aggregate_module_windows(), AggregateModuleWindows)


def test_modulo_janela_is_consolidated_for_the_starters(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    rows = [module_window_row("a", 3), module_window_row("b", 3)]
    with Container(config, {}) as container:
        storage = container.storage
        storage.writer(REPOS_SCHEMA, _MEMBER.value).overwrite([repository("o/r", member=_MEMBER)])
        storage.writer(MODULE_WINDOWS_SCHEMA, _MEMBER.value).overwrite(rows)

        container.consolidate().run()

        assert storage.reader(MODULE_WINDOWS_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == rows
