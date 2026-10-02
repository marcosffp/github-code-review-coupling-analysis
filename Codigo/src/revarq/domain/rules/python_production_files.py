"""Classificador de arquivos de produção Python."""

__all__ = ["PythonProductionFiles", "is_excluded_directory"]

_EXTENSION = ".py"
_EXCLUDED_DIRECTORIES = frozenset({"tests", "test", "testing", "docs", "examples", "benchmarks"})
_EXCLUDED_FILENAMES = frozenset({"conftest.py", "setup.py", "noxfile.py", "tests.py", "test.py"})


def is_excluded_directory(name: str) -> bool:
    """Diz se a pasta é de testes, docs etc., sem diferenciar maiúsculas de minúsculas."""
    return name.lower() in _EXCLUDED_DIRECTORIES


class PythonProductionFiles:
    def is_production(self, path: str) -> bool:
        *directories, filename = path.split("/")
        if not filename.endswith(_EXTENSION):
            return False
        if not _EXCLUDED_DIRECTORIES.isdisjoint(directories):
            return False
        return not _is_excluded_file(filename)


def _is_excluded_file(filename: str) -> bool:
    if filename in _EXCLUDED_FILENAMES:
        return True
    return filename.startswith("test_") or filename.endswith(("_test.py", "_tests.py"))
