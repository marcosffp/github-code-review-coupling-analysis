import pytest

from revarq.adapters.modules.storage_frozen_layout_source import StorageFrozenLayoutSource
from revarq.domain.errors import PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.repo_id import RepoId
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.module_builders import module_row


def _source() -> StorageFrozenLayoutSource:
    return StorageFrozenLayoutSource(
        InMemoryRecords(
            [
                module_row("core", "o/r", root="src/pkg", rule=ModuleRule.PYTHON_CORE),
                module_row(
                    "pkg.api",
                    "o/r",
                    root="src/pkg/api",
                    rule=ModuleRule.PYTHON_SUBPACKAGE,
                ),
                module_row("other", "o/x", root="lib"),
            ]
        )
    )


def test_the_layout_is_rebuilt_from_the_stored_modules_of_the_repository() -> None:
    layout = _source().layout_of(RepoId.from_full_name("o/r"), Language.PYTHON)

    assert [(m.name, m.root, m.rule) for m in layout.modules] == [
        ("core", "src/pkg", ModuleRule.PYTHON_CORE),
        ("pkg.api", "src/pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
    ]
    assert layout.language is Language.PYTHON


def test_the_owner_is_the_most_specific_root() -> None:
    layout = _source().layout_of(RepoId.from_full_name("o/r"), Language.PYTHON)

    assert layout.module_of("src/pkg/api/views.py") == "pkg.api"
    assert layout.module_of("src/pkg/cli.py") == "core"
    assert layout.module_of("tests/test_cli.py") is None


def test_a_repository_without_a_layout_fails_pointing_to_define_modules() -> None:
    with pytest.raises(PermanentError, match="define-modules"):
        _source().layout_of(RepoId.from_full_name("o/none"), Language.PYTHON)
