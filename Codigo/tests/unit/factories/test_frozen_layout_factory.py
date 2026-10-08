import pytest

from revarq.adapters.modules.python_frozen_layout import PythonFrozenLayout
from revarq.adapters.modules.ts_frozen_layout import TsFrozenLayout
from revarq.domain.models.language import Language
from revarq.factories.frozen_layout_factory import FrozenLayoutFactory

_EXPECTED = {
    Language.TYPESCRIPT: TsFrozenLayout,
    Language.PYTHON: PythonFrozenLayout,
}


@pytest.mark.parametrize("language", list(Language))
def test_each_language_gets_its_frozen_layout_builder(language: Language) -> None:
    assert type(FrozenLayoutFactory().for_language(language)) is _EXPECTED[language]


def test_every_language_is_covered() -> None:
    assert set(_EXPECTED) == set(Language)
