"""Classificador de arquivos de produção Java."""

from itertools import pairwise

__all__ = ["JavaProductionFiles"]

_EXTENSION = ".java"
_SOURCE_ROOT = "src"
_TEST_SOURCE_SETS = frozenset(
    {"test", "it", "integrationTest", "testFixtures", "androidTest", "jmh"}
)
_TEST_ROOT_DIRECTORIES = frozenset({"test", "tests", "buildSrc"})
_TEST_SUFFIXES = ("Test.java", "Tests.java", "TestCase.java")
_INTEGRATION_SUFFIX = "IT.java"


class JavaProductionFiles:
    def is_production(self, path: str) -> bool:
        *directories, filename = path.split("/")
        if not filename.endswith(_EXTENSION):
            return False
        if filename.endswith(_TEST_SUFFIXES) or _is_integration_test(filename):
            return False
        return not _in_test_directory(directories)


def _in_test_directory(directories: list[str]) -> bool:
    if directories and directories[0] in _TEST_ROOT_DIRECTORIES:
        return True
    return any(
        parent == _SOURCE_ROOT and child in _TEST_SOURCE_SETS
        for parent, child in pairwise(directories)
    )


def _is_integration_test(filename: str) -> bool:
    if not filename.endswith(_INTEGRATION_SUFFIX):
        return False
    before = filename.removesuffix(_INTEGRATION_SUFFIX)
    return bool(before) and not before[-1].isupper()
