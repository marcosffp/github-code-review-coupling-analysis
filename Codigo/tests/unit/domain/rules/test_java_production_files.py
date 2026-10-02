import pytest

from revarq.domain.rules.java_production_files import JavaProductionFiles


@pytest.mark.parametrize(
    "path",
    [
        "core/src/main/java/a/B.java",
        "B.java",
        "src/main/java/Contest.java",
        "src/main/java/org/x/boot/test/Foo.java",
        "src/main/java/org/x/tests/Foo.java",
        "src/main/java/org/x/it/Foo.java",
        "src/main/java/a/LIMIT.java",
        "module/tests/X.java",
        "module/testFixtures/X.java",
    ],
)
def test_production_paths(path: str) -> None:
    assert JavaProductionFiles().is_production(path)


@pytest.mark.parametrize(
    "path",
    [
        "src/test/java/BTest.java",
        "core/src/main/java/BTest.java",
        "README.md",
        "pom.xml",
        "build.gradle",
        "src/it/java/X.java",
        "core/src/main/java/BTests.java",
        "core/src/main/java/FooIT.java",
        "core/src/main/java/BTestCase.java",
        "test/X.java",
        "tests/X.java",
        "buildSrc/X.java",
        "core/src/integrationTest/java/X.java",
        "core/src/testFixtures/java/X.java",
        "app/src/androidTest/java/X.java",
        "core/src/jmh/java/X.java",
    ],
)
def test_non_production_paths(path: str) -> None:
    assert not JavaProductionFiles().is_production(path)
