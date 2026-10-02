"""Detecção de módulos Maven e Gradle (D2 Java)."""

from collections.abc import Collection, Iterable
from pathlib import Path

from revarq.adapters.modules.layout_building import build_layout
from revarq.domain.models.module_layout import ModuleLayout

__all__ = ["MavenGradleLayout"]

_BUILD_FILES = frozenset({"pom.xml", "build.gradle", "build.gradle.kts"})
_GRADLE_SETTINGS = frozenset({"settings.gradle", "settings.gradle.kts"})
_GRADLE_SUFFIXES = (".gradle", ".gradle.kts")
_SETTINGS_PREFIX = "settings."
_BUILD_SRC = "buildSrc"
_JAVA_SOURCES = "src/main/java"
_REPOSITORY_ROOT = "."
_REPOSITORY_MODULE = "<root>"


class MavenGradleLayout:
    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        """Pastas com arquivo de build e código Java em ``src/main/java``."""
        del root
        with_sources = _directories_with_sources(files)
        candidates = _build_directories(files) & with_sources
        modules = sorted(d for d in candidates if not _in_build_src(d))
        return build_layout({d: _module_name(d) for d in modules})


def _split(path: str) -> tuple[str, str]:
    directory, _, name = path.rpartition("/")
    return (directory or _REPOSITORY_ROOT, name)


def _build_directories(files: Collection[str]) -> frozenset[str]:
    custom_names = any(path in _GRADLE_SETTINGS for path in files)
    parts = (_split(path) for path in files)
    return frozenset(
        directory for directory, name in parts if _is_build_file(name, custom_names=custom_names)
    )


def _is_build_file(name: str, *, custom_names: bool) -> bool:
    if name in _BUILD_FILES:
        return True
    return (
        custom_names and not name.startswith(_SETTINGS_PREFIX) and name.endswith(_GRADLE_SUFFIXES)
    )


def _in_build_src(directory: str) -> bool:
    return directory.split("/", 1)[0] == _BUILD_SRC


def _directories_with_sources(files: Iterable[str]) -> frozenset[str]:
    found: set[str] = set()
    for path in files:
        found.update(_source_owners(path))
    return frozenset(found)


def _source_owners(path: str) -> Iterable[str]:
    if path.startswith(f"{_JAVA_SOURCES}/"):
        yield _REPOSITORY_ROOT
    marker = f"/{_JAVA_SOURCES}/"
    start = 0
    while (index := path.find(marker, start)) != -1:
        yield path[:index]
        start = index + 1


def _module_name(directory: str) -> str:
    return _REPOSITORY_MODULE if directory == _REPOSITORY_ROOT else directory
