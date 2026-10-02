import pytest

from revarq.adapters.modules.maven_gradle_layout import MavenGradleLayout
from revarq.adapters.modules.python_package_layout import PythonPackageLayout
from revarq.adapters.modules.ts_workspace_layout import TsWorkspaceLayout
from revarq.domain.models.language import Language
from revarq.factories.module_layout_factory import ModuleLayoutFactory

_EXPECTED = {
    Language.JAVA: MavenGradleLayout,
    Language.TYPESCRIPT: TsWorkspaceLayout,
    Language.PYTHON: PythonPackageLayout,
}


@pytest.mark.parametrize("language", list(Language))
def test_each_language_gets_its_layout_detector(language: Language) -> None:
    detector = ModuleLayoutFactory().for_language(language)

    assert type(detector) is _EXPECTED[language]


def test_every_language_is_covered() -> None:
    assert set(_EXPECTED) == set(Language)
