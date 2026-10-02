"""Classificador de arquivos de produção TypeScript."""

__all__ = ["TypeScriptProductionFiles"]

_EXTENSIONS = (".ts", ".tsx", ".mts", ".cts")
_TEST_INFIXES = frozenset({"test", "spec"})
_EXCLUDED_DIRECTORIES = frozenset({"__tests__", "__mocks__", "test", "tests", "e2e", "fixtures"})
_CONFIG_SUFFIX = ".config"
_DECLARATION_SUFFIX = ".d"


class TypeScriptProductionFiles:
    def is_production(self, path: str) -> bool:
        *directories, filename = path.split("/")
        if not filename.endswith(_EXTENSIONS):
            return False
        if not _EXCLUDED_DIRECTORIES.isdisjoint(directories):
            return False
        return not _is_excluded_file(filename)


def _is_excluded_file(filename: str) -> bool:
    stem, _, _ = filename.rpartition(".")
    if stem.endswith(_DECLARATION_SUFFIX):
        return True
    if stem.endswith(_CONFIG_SUFFIX):
        return True
    return not _TEST_INFIXES.isdisjoint(stem.split(".")[1:])
