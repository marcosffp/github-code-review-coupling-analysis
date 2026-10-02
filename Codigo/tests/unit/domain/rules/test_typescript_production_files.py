import pytest

from revarq.domain.rules.typescript_production_files import TypeScriptProductionFiles


@pytest.mark.parametrize(
    "path",
    ["packages/core/src/index.ts", "src/App.tsx", "src/a.mts", "src/a.cts", "src/attest.ts"],
)
def test_production_paths(path: str) -> None:
    assert TypeScriptProductionFiles().is_production(path)


@pytest.mark.parametrize(
    "path",
    [
        "src/a.test.ts",
        "src/a.spec.tsx",
        "types/x.d.ts",
        "src/__tests__/a.ts",
        "jest.config.ts",
        "src/a.js",
        "package.json",
        "src/__mocks__/a.ts",
        "test/a.ts",
        "tests/a.ts",
        "e2e/a.ts",
        "src/fixtures/a.ts",
        "types/x.d.mts",
        "src/a.test.mts",
    ],
)
def test_non_production_paths(path: str) -> None:
    assert not TypeScriptProductionFiles().is_production(path)
