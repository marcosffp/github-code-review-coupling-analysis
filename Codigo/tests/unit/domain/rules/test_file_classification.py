from typing import cast

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.rules.file_classification import (
    ExclusionReason,
    FileClassification,
    classify_file,
)
from revarq.domain.rules.production_files import production_files_for

_PY = Language.PYTHON
_TS = Language.TYPESCRIPT
_VENDOR = ExclusionReason.VENDORED
_GENERATED = ExclusionReason.GENERATED
_CI = ExclusionReason.CI
_TEST = ExclusionReason.TEST
_DOCS = ExclusionReason.DOCUMENTATION
_EXAMPLE = ExclusionReason.EXAMPLE
_SCRIPT = ExclusionReason.SCRIPT
_NOT_CODE = ExclusionReason.NOT_CODE

# (caminho, linguagem, motivo esperado; None = produção)
_CASES: list[tuple[str, Language, ExclusionReason | None]] = [
    # Python: produção
    ("src/requests/api.py", _PY, None),
    ("requests/__init__.py", _PY, None),
    ("src/pkg/contests/runner.py", _PY, None),
    ("src/pkg/latest.py", _PY, None),
    ("src/pkg/contest.py", _PY, None),
    ("django/db/models/query.py", _PY, None),
    ("src/pkg/testing_utils/core.py", _PY, None),
    ("src/pkg/testimony.py", _PY, None),
    # Python: exclusões
    ("tests/test_api.py", _PY, _TEST),
    ("pkg/tests/helpers.py", _PY, _TEST),
    ("pkg/test/helpers.py", _PY, _TEST),
    ("pkg/testing/helpers.py", _PY, _TEST),
    ("Tests/helpers.py", _PY, _TEST),
    ("src/pkg/test_x.py", _PY, _TEST),
    ("pkg/x_test.py", _PY, _TEST),
    ("pkg/x_tests.py", _PY, _TEST),
    ("conftest.py", _PY, _TEST),
    ("pkg/tests.py", _PY, _TEST),
    ("docs/conf.py", _PY, _DOCS),
    ("doc/source/conf.py", _PY, _DOCS),
    ("examples/demo.py", _PY, _EXAMPLE),
    ("samples/basic/app.py", _PY, _EXAMPLE),
    ("setup.py", _PY, _SCRIPT),
    ("noxfile.py", _PY, _SCRIPT),
    ("scripts/release.py", _PY, _SCRIPT),
    ("benchmarks/bench_sort.py", _PY, _SCRIPT),
    ("tools/vendor/six.py", _PY, _VENDOR),
    ("src/pkg/_vendor/packaging/version.py", _PY, _VENDOR),
    ("third_party/foo/foo.py", _PY, _VENDOR),
    ("venv/lib/site-packages/x.py", _PY, _VENDOR),
    ("src/pkg/service_pb2.py", _PY, _GENERATED),
    ("src/pkg/service_pb2_grpc.py", _PY, _GENERATED),
    ("poetry.lock", _PY, _GENERATED),
    ("uv.lock", _PY, _GENERATED),
    ("Pipfile.lock", _PY, _GENERATED),
    ("dist/pkg/a.py", _PY, _GENERATED),
    ("packages/spec/src/index.ts", _TS, None),
    (".github/scripts/check.py", _PY, _CI),
    (".github/workflows/ci.yml", _PY, _CI),
    (".circleci/config.yml", _PY, _CI),
    ("README.md", _PY, _DOCS),
    ("CHANGELOG.rst", _PY, _DOCS),
    ("LICENSE", _PY, _DOCS),
    ("pyproject.toml", _PY, _NOT_CODE),
    ("src/pkg/data.json", _PY, _NOT_CODE),
    ("src/pkg/a.js", _PY, _NOT_CODE),
    ("src/pkg/_typing.pyi", _PY, _NOT_CODE),
    ("src/legacy/util.js", _TS, _NOT_CODE),
    ("src/Button.jsx", _TS, _NOT_CODE),
    ("lib/index.mjs", _TS, _NOT_CODE),
    ("lib/index.cjs", _TS, _NOT_CODE),
    ("build/lib/pkg/a.py", _PY, _GENERATED),
    ("packages/build/src/index.ts", _TS, _GENERATED),
    ("Makefile", _PY, _NOT_CODE),
    # TypeScript: produção
    ("packages/core/src/index.ts", _TS, None),
    ("src/App.tsx", _TS, None),
    ("src/a.mts", _TS, None),
    ("src/a.cts", _TS, None),
    ("src/attest.ts", _TS, None),
    ("packages/contests/src/index.ts", _TS, None),
    ("packages/ui/src/latest.ts", _TS, None),
    # TypeScript: exclusões
    ("src/a.test.ts", _TS, _TEST),
    ("src/a.spec.tsx", _TS, _TEST),
    ("src/a.test.mts", _TS, _TEST),
    ("src/__tests__/a.ts", _TS, _TEST),
    ("src/__mocks__/a.ts", _TS, _TEST),
    ("test/a.ts", _TS, _TEST),
    ("packages/x/tests/a.ts", _TS, _TEST),
    ("e2e/login.ts", _TS, _TEST),
    ("src/fixtures/a.ts", _TS, _TEST),
    ("types/x.d.ts", _TS, _GENERATED),
    ("types/x.d.mts", _TS, _GENERATED),
    ("package-lock.json", _TS, _GENERATED),
    ("yarn.lock", _TS, _GENERATED),
    ("pnpm-lock.yaml", _TS, _GENERATED),
    ("dist/index.js", _TS, _GENERATED),
    ("packages/a/dist/index.d.ts", _TS, _GENERATED),
    ("public/app.min.js", _TS, _GENERATED),
    ("src/__generated__/graphql.ts", _TS, _GENERATED),
    ("node_modules/left-pad/index.js", _TS, _VENDOR),
    ("packages/a/node_modules/b/index.ts", _TS, _VENDOR),
    ("vendor/lib.js", _TS, _VENDOR),
    (".yarn/releases/yarn-3.cjs", _TS, _VENDOR),
    ("jest.config.ts", _TS, _SCRIPT),
    ("vite.config.mts", _TS, _SCRIPT),
    ("scripts/build.ts", _TS, _SCRIPT),
    ("gulpfile.js", _TS, _SCRIPT),
    ("docs/examples/a.ts", _TS, _DOCS),
    ("website/docs/intro.mdx", _TS, _DOCS),
    ("examples/basic/index.ts", _TS, _EXAMPLE),
    ("playground/main.ts", _TS, _EXAMPLE),
    (".github/actions/setup/index.js", _TS, _CI),
    ("package.json", _TS, _NOT_CODE),
    ("tsconfig.json", _TS, _NOT_CODE),
    ("src/styles.css", _TS, _NOT_CODE),
    ("src/a.py", _TS, _NOT_CODE),
    # precedência
    ("node_modules/pkg/dist/index.js", _TS, _VENDOR),
    ("vendor/tests/a.py", _PY, _VENDOR),
    ("tests/dist/a.py", _PY, _GENERATED),
    (".github/tests/a.py", _PY, _CI),
    ("tests/docs/a.py", _PY, _TEST),
    ("docs/examples/a.py", _PY, _DOCS),
    ("examples/scripts/a.py", _PY, _EXAMPLE),
    ("scripts/data.json", _PY, _SCRIPT),
]


def test_has_enough_real_world_cases() -> None:
    assert len(_CASES) >= 60


@pytest.mark.parametrize(("path", "language", "reason"), _CASES)
def test_classification(path: str, language: Language, reason: ExclusionReason | None) -> None:
    result = classify_file(path, language)

    assert result == FileClassification(is_production=reason is None, exclusion_reason=reason)


def test_reason_values_are_the_protocol_words_in_precedence_order() -> None:
    assert [reason.value for reason in ExclusionReason] == [
        "vendorizado",
        "gerado",
        "ci",
        "teste",
        "documentacao",
        "exemplo",
        "script",
        "nao_codigo",
    ]


def test_contests_directory_is_not_tests() -> None:
    assert classify_file("contests/a.py", _PY).is_production
    assert not classify_file("tests/a.py", _PY).is_production


def test_directory_names_are_matched_by_segment_not_by_substring() -> None:
    for path in (
        "src/testsuite/a.py",
        "src/mytests/a.py",
        "src/vendored_ok/a.py",
        "src/docsy/a.py",
    ):
        assert classify_file(path, _PY).is_production, path


def test_unsupported_language_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="language"):
        classify_file("a.java", cast(Language, "java"))


@pytest.mark.parametrize("path", ["", " "])
def test_blank_path_is_rejected(path: str) -> None:
    with pytest.raises(ContractViolation):
        classify_file(path, _PY)


@pytest.mark.parametrize(("path", "language"), [(p, lang) for p, lang, _ in _CASES])
def test_never_admits_what_the_extractor_filters_exclude(path: str, language: Language) -> None:
    """Alinhamento: ``is_production`` novo implica o classificador atual dos extratores."""
    if classify_file(path, language).is_production:
        extension_ok = path.endswith((".py", ".ts", ".tsx", ".mts", ".cts"))
        if extension_ok:
            assert production_files_for(language).is_production(path), path
