from pathlib import Path

from revarq.adapters.extractors.python_snapshot_extractor import PythonSnapshotExtractor
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.application.stages.extract_snapshot_edges import ExtractSnapshotEdges
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.factories.container import CONSOLIDATED_SUFFIX, Container, ContainerOverrides
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository
from tests.fakes.snapshot_edge_builders import edge_row, full_log, module_count_row

_MEMBER = Member.P5


def test_the_stage_is_built(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)

    with Container(config, {}) as container:
        assert isinstance(container.extract_snapshot_edges(), ExtractSnapshotEdges)
        extractor = container.snapshot_extractors(Language.PYTHON)

    assert isinstance(extractor, PythonSnapshotExtractor)


def test_the_override_replaces_the_snapshot_extractors(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    marker = object()
    overrides = ContainerOverrides(snapshot_extractors=lambda _language: marker)  # type: ignore[arg-type,return-value]

    with Container(config, {}, overrides) as container:
        assert container.snapshot_extractors(Language.PYTHON) is marker


def test_the_snapshot_graph_tables_are_consolidated(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    edges, log, modules = [edge_row()], full_log(workspace=1), [module_count_row()]
    with Container(config, {}) as container:
        storage = container.storage
        storage.writer(REPOS_SCHEMA, _MEMBER.value).overwrite([repository("o/r", member=_MEMBER)])
        storage.writer(SNAPSHOT_EDGES_SCHEMA, _MEMBER.value).overwrite(edges)
        storage.writer(UNRESOLVED_IMPORTS_SCHEMA, _MEMBER.value).overwrite(log)
        storage.writer(SNAPSHOT_MODULES_SCHEMA, _MEMBER.value).overwrite(modules)

        container.consolidate().run()

        assert storage.reader(SNAPSHOT_EDGES_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == edges
        assert len(storage.reader(UNRESOLVED_IMPORTS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()) == 3
        assert storage.reader(SNAPSHOT_MODULES_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == modules
