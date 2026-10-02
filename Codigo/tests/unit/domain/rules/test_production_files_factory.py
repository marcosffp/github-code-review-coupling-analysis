import pytest

from revarq.domain.models.language import Language
from revarq.domain.rules.java_production_files import JavaProductionFiles
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.python_production_files import PythonProductionFiles
from revarq.domain.rules.typescript_production_files import TypeScriptProductionFiles


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        (Language.JAVA, JavaProductionFiles),
        (Language.TYPESCRIPT, TypeScriptProductionFiles),
        (Language.PYTHON, PythonProductionFiles),
    ],
)
def test_returns_classifier_for_language(language: Language, expected: type) -> None:
    assert isinstance(production_files_for(language), expected)


@pytest.mark.parametrize("language", list(Language))
def test_every_language_is_covered(language: Language) -> None:
    assert production_files_for(language).is_production("x") in {True, False}
