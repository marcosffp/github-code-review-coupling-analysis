"""Classificação de um arquivo do PR: produção ou o motivo da exclusão (protocolo 6.1 e 7.3).

A decisão olha **segmentos do caminho** (nunca substrings): ``contests/`` não é ``tests/``.
Os motivos têm precedência, do primeiro ao último, e o primeiro que casa vence:

1. ``vendorizado``: pasta de dependências ou código de terceiros (``node_modules``, ``vendor``).
2. ``gerado``: lockfile, declaração ``.d.ts``, artefato minificado, saída de build,
   código gerado (``*_pb2.py``, ``__generated__``).
3. ``ci``: pasta ou arquivo de integração contínua (``.github``, ``.circleci``).
4. ``teste``: pasta de testes, ``test_*.py``, ``*.test.ts``, ``conftest.py``.
5. ``documentacao``: pasta de docs, ``README``, ``.md``/``.rst``.
6. ``exemplo``: pasta de exemplos, amostras ou demos.
7. ``script``: pasta de scripts e benchmarks, arquivos de configuração e de tarefa
   (``setup.py``, ``noxfile.py``, ``*.config.ts``, ``gulpfile.js``).
8. ``nao_codigo``: a extensão não é de código da linguagem do repositório.

Extensões (documento v1.3, 6.2): Python ``.py``; TypeScript ``.ts .tsx .mts .cts``. JavaScript e
``.pyi`` não são código de produção do estudo.
Os classificadores dos extratores (``*_production_files.py``) continuam como estão, e este
módulo nunca admite o que eles excluem (há um teste de alinhamento). Ele só os supera
ao excluir mais (vendorizado, gerado, CI, scripts). Cabeçalhos ``@generated`` e ``DO NOT EDIT``
não são vistos aqui, porque o PR traz só caminhos, sem o conteúdo dos arquivos.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.language import Language

__all__ = ["ExclusionReason", "FileClassification", "classify_file"]


class ExclusionReason(StrEnum):
    """Motivos de exclusão; a ordem dos membros é a ordem de precedência."""

    VENDORED = "vendorizado"
    GENERATED = "gerado"
    CI = "ci"
    TEST = "teste"
    DOCUMENTATION = "documentacao"
    EXAMPLE = "exemplo"
    SCRIPT = "script"
    NOT_CODE = "nao_codigo"


@dataclass(frozen=True, slots=True)
class FileClassification:
    is_production: bool
    exclusion_reason: ExclusionReason | None

    def __post_init__(self) -> None:
        if self.is_production != (self.exclusion_reason is None):
            raise ContractViolation("a production file has no exclusion reason, and only it")


_SOURCE_EXTENSIONS: Mapping[Language, frozenset[str]] = MappingProxyType(
    {
        Language.PYTHON: frozenset({".py"}),
        Language.TYPESCRIPT: frozenset({".ts", ".tsx", ".mts", ".cts"}),
    }
)

_VENDORED_DIRECTORIES = frozenset(
    {
        "node_modules",
        "bower_components",
        "vendor",
        "vendors",
        "vendored",
        "_vendor",
        "third_party",
        "third-party",
        "thirdparty",
        "site-packages",
        "venv",
        ".venv",
        "__pypackages__",
        ".yarn",
        ".pnpm-store",
    }
)
_GENERATED_DIRECTORIES = frozenset(
    {"dist", "build", "generated", "__generated__", "_generated", "__snapshots__", ".next", ".nuxt"}
)
_GENERATED_FILENAMES = frozenset(
    {
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "bun.lockb",
        "bun.lock",
        "poetry.lock",
        "uv.lock",
        "pipfile.lock",
        "pdm.lock",
    }
)
_GENERATED_SUFFIXES = (
    ".d.ts",
    ".d.mts",
    ".d.cts",
    ".min.js",
    ".min.css",
    ".snap",
    ".map",
    "_pb2.py",
    "_pb2_grpc.py",
    "_pb2.pyi",
    ".generated.ts",
    ".generated.js",
)
_CI_DIRECTORIES = frozenset(
    {".github", ".circleci", ".gitlab", ".buildkite", ".azure-pipelines", ".husky"}
)
_CI_FILENAMES = frozenset(
    {".travis.yml", ".gitlab-ci.yml", "azure-pipelines.yml", "appveyor.yml", "jenkinsfile"}
)
_TEST_DIRECTORIES = frozenset(
    {"tests", "test", "testing", "__tests__", "__mocks__", "e2e", "fixtures"}
)
_TEST_FILENAMES = frozenset({"conftest.py", "tests.py", "test.py"})
_TEST_INFIXES = frozenset({"test", "spec"})
_DOCUMENTATION_DIRECTORIES = frozenset({"docs", "doc", "documentation"})
_DOCUMENTATION_EXTENSIONS = frozenset({".md", ".mdx", ".markdown", ".rst", ".adoc"})
_DOCUMENTATION_STEMS = frozenset(
    {"readme", "license", "licence", "notice", "authors", "changelog", "contributing", "copying"}
)
_EXAMPLE_DIRECTORIES = frozenset(
    {"examples", "example", "samples", "sample", "demo", "demos", "playground"}
)
_SCRIPT_DIRECTORIES = frozenset({"scripts", "script", "benchmarks", "benchmark", "bench"})
_SCRIPT_STEMS = frozenset({"setup", "noxfile", "fabfile", "gulpfile", "gruntfile", "jest.setup"})
_CONFIG_STEM_SUFFIX = ".config"


def classify_file(path: str, language: Language) -> FileClassification:
    """Diz se ``path`` é código de produção de ``language`` e, se não, por quê."""
    require_non_blank(path, "path")
    extensions = _SOURCE_EXTENSIONS.get(language)
    if extensions is None:
        raise ContractViolation(f"unsupported language for file classification: {language}")
    *directories, filename = path.lower().split("/")
    reason = _reason(frozenset(directories), filename, extensions)
    return FileClassification(is_production=reason is None, exclusion_reason=reason)


def _reason(
    directories: frozenset[str], filename: str, extensions: frozenset[str]
) -> ExclusionReason | None:
    stem, extension = _split_extension(filename)
    checks = (
        (ExclusionReason.VENDORED, _is_vendored(directories)),
        (ExclusionReason.GENERATED, _is_generated(directories, filename)),
        (ExclusionReason.CI, _is_ci(directories, filename)),
        (ExclusionReason.TEST, _is_test(directories, filename, stem)),
        (ExclusionReason.DOCUMENTATION, _is_documentation(directories, stem, extension)),
        (ExclusionReason.EXAMPLE, not _EXAMPLE_DIRECTORIES.isdisjoint(directories)),
        (ExclusionReason.SCRIPT, _is_script(directories, stem)),
        (ExclusionReason.NOT_CODE, extension not in extensions),
    )
    return next((reason for reason, matches in checks if matches), None)


def _split_extension(filename: str) -> tuple[str, str]:
    stem, dot, extension = filename.rpartition(".")
    if not dot or not stem:
        return filename, ""
    return stem, f".{extension}"


def _is_vendored(directories: frozenset[str]) -> bool:
    return not _VENDORED_DIRECTORIES.isdisjoint(directories)


def _is_generated(directories: frozenset[str], filename: str) -> bool:
    return (
        not _GENERATED_DIRECTORIES.isdisjoint(directories)
        or filename in _GENERATED_FILENAMES
        or filename.endswith(_GENERATED_SUFFIXES)
    )


def _is_ci(directories: frozenset[str], filename: str) -> bool:
    return not _CI_DIRECTORIES.isdisjoint(directories) or filename in _CI_FILENAMES


def _is_test(directories: frozenset[str], filename: str, stem: str) -> bool:
    if not _TEST_DIRECTORIES.isdisjoint(directories) or filename in _TEST_FILENAMES:
        return True
    if filename.startswith("test_") or stem.endswith(("_test", "_tests")):
        return True
    return not _TEST_INFIXES.isdisjoint(stem.split(".")[1:])


def _is_documentation(directories: frozenset[str], stem: str, extension: str) -> bool:
    return (
        not _DOCUMENTATION_DIRECTORIES.isdisjoint(directories)
        or extension in _DOCUMENTATION_EXTENSIONS
        or stem in _DOCUMENTATION_STEMS
    )


def _is_script(directories: frozenset[str], stem: str) -> bool:
    return (
        not _SCRIPT_DIRECTORIES.isdisjoint(directories)
        or stem in _SCRIPT_STEMS
        or stem.endswith(_CONFIG_STEM_SUFFIX)
    )
