from pathlib import Path

import pytest

from revarq.adapters.modules.maven_gradle_layout import MavenGradleLayout
from revarq.domain.errors import PermanentError


def _detect(*files: str) -> dict[str, str]:
    return dict(MavenGradleLayout().detect(Path("/nonexistent"), tuple(files)).roots)


def test_maven_multi_module() -> None:
    roots = _detect(
        "pom.xml",
        "core/pom.xml",
        "core/src/main/java/a/A.java",
        "web/pom.xml",
        "web/src/main/java/b/B.java",
    )

    assert roots == {"core": "core", "web": "web"}


def test_gradle_kts_module() -> None:
    roots = _detect("app/build.gradle.kts", "app/src/main/java/A.java")

    assert roots == {"app": "app"}


def test_gradle_groovy_module() -> None:
    roots = _detect("lib/build.gradle", "lib/src/main/java/A.java")

    assert roots == {"lib": "lib"}


def test_aggregator_without_code_is_left_out() -> None:
    roots = _detect("pom.xml", "core/pom.xml", "core/src/main/java/A.java")

    assert roots == {"core": "core"}


def test_nested_modules_resolve_to_the_most_specific() -> None:
    files = (
        "parent/pom.xml",
        "parent/src/main/java/P.java",
        "parent/child/pom.xml",
        "parent/child/src/main/java/C.java",
    )

    layout = MavenGradleLayout().detect(Path("/nonexistent"), files)

    assert dict(layout.roots) == {"parent": "parent", "parent/child": "parent/child"}
    assert layout.module_of("parent/child/src/main/java/C.java") == "parent/child"
    assert layout.module_of("parent/src/main/java/P.java") == "parent"


def test_single_module_project_is_named_root() -> None:
    roots = _detect("pom.xml", "src/main/java/A.java")

    assert roots == {".": "<root>"}


def test_build_file_without_sources_gives_empty_layout() -> None:
    assert _detect("pom.xml", "README.md") == {}


def test_sources_without_build_file_are_ignored() -> None:
    assert _detect("core/src/main/java/A.java") == {}


def test_main_java_directory_name_must_match_exactly() -> None:
    assert _detect("core/pom.xml", "core/src/main/javascript/a.js") == {}


def test_custom_gradle_file_names_count_when_settings_exist() -> None:
    roots = _detect(
        "settings.gradle",
        "spring-core/spring-core.gradle",
        "spring-core/src/main/java/A.java",
        "spring-web/spring-web.gradle.kts",
        "spring-web/src/main/java/B.java",
    )

    assert roots == {"spring-core": "spring-core", "spring-web": "spring-web"}


def test_custom_gradle_file_names_count_with_kts_settings() -> None:
    roots = _detect("settings.gradle.kts", "a/a.gradle", "a/src/main/java/A.java")

    assert roots == {"a": "a"}


def test_custom_gradle_file_names_are_ignored_without_settings() -> None:
    assert _detect("a/a.gradle", "a/src/main/java/A.java") == {}


def test_settings_files_are_not_build_files() -> None:
    assert _detect("settings.gradle", "src/main/java/A.java") == {}


def test_build_src_is_never_a_module() -> None:
    roots = _detect(
        "pom.xml",
        "src/main/java/A.java",
        "buildSrc/build.gradle",
        "buildSrc/src/main/java/B.java",
        "buildSrc/nested/pom.xml",
        "buildSrc/nested/src/main/java/C.java",
    )

    assert roots == {".": "<root>"}


def test_build_src_deeper_in_the_tree_is_a_module() -> None:
    roots = _detect("x/buildSrc/pom.xml", "x/buildSrc/src/main/java/A.java")

    assert roots == {"x/buildSrc": "x/buildSrc"}


def test_invalid_path_is_a_permanent_error() -> None:
    with pytest.raises(PermanentError, match="module layout"):
        _detect("a\\b/pom.xml", "a\\b/src/main/java/A.java")
