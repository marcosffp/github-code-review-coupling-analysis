# Plano 1: Fundação — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Criar a base do pacote `revarq`: projeto, CI, guarda de arquitetura, modelos de domínio do contrato de dados, porta de storage com o adapter CSV, factory de storage, relógio, logger, progresso, executor idempotente de unidades de trabalho e leitura da config.

**Architecture:** Arquitetura hexagonal. `domain` tem tipos puros, `ports` tem Protocols, `adapters` implementa as portas, `factories` escolhe as implementações (strategy + factory) e `application` orquestra. A porta de storage é genérica no tipo do registro. Cada arquivo do contrato tem um `Schema` declarativo, e um único adapter CSV serve para todos.

**Tech Stack:** Python 3.12, uv, pytest, pytest-cov, mypy (strict), ruff, GitHub Actions.

---

## Convenções (valem para todas as tarefas)

- Todos os comandos rodam a partir de `Codigo/`, exceto quando indicado.
- **Código em inglês, documentação em português.** Público sem prefixo, privado com `_`. `__all__` ordenado em todo módulo. Funções pequenas com responsabilidade única. Sem parâmetro booleano que mude comportamento: use strategy.
- Imports sempre absolutos (`from revarq.domain...`). Imports relativos são proibidos pelo ruff.
- Todo diretório de teste novo recebe um `__init__.py` vazio.
- **Mensagens de commit:** Conventional Commits, **sem trailer `Co-Authored-By`**.

### Procedimento padrão de cada tarefa (stacked PR)

Cada tarefa é um PR. A branch da tarefa sai da branch da tarefa anterior (o campo **Base**).

1. Criar a branch: `git checkout -b <Branch>`, estando na **Base**.
2. Seguir os passos TDD da tarefa.
3. Rodar a verificação completa e esperar tudo verde:
   ```bash
   uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
   ```
4. Commit com o **Título** da tarefa como mensagem.
5. Publicar:
   ```bash
   git push -u origin <Branch>
   gh pr create --base <Base> --head <Branch> --title "<Título>" --body "$(cat <<'BODY'
   ## Contexto
   <Resumo da tarefa>

   ## Como testar
   cd Codigo && uv run pytest

   Stack: <NNN> · base: <Base>

   🤖 Generated with [Claude Code](https://claude.com/claude-code)
   BODY
   )"
   ```

Pré-requisito único (antes da Tarefa 001): `git push -u origin feat/pipeline` e abrir o PR 000 (`pipeline/000-design-spec` → `feat/pipeline`).

---

### Task 001: Scaffold do projeto

Branch `pipeline/001-scaffold` · Base `pipeline/000-design-spec` · Título `chore: scaffold revarq package with uv`
Resumo: cria o `pyproject.toml`, o pacote `revarq` vazio e um teste de fumaça.

**Files:**
- Create: `Codigo/pyproject.toml`, `Codigo/.python-version`, `Codigo/.gitignore`
- Create: `Codigo/src/revarq/__init__.py`, `Codigo/src/revarq/py.typed`
- Create: `Codigo/tests/__init__.py`, `Codigo/tests/unit/__init__.py`, `Codigo/tests/unit/test_package.py`
- Generated: `Codigo/uv.lock`

- [ ] **Step 1: Instalar o uv e o Python 3.12** (só se `uv --version` falhar)

```bash
brew install uv
uv python install 3.12
```

- [ ] **Step 2: Criar `Codigo/pyproject.toml`**

```toml
[project]
name = "revarq"
version = "0.1.0"
description = "Pipeline de coleta e análise: atividade de revisão de código x acoplamento entre módulos"
readme = "README.md"
requires-python = ">=3.12"
dependencies = []

[project.optional-dependencies]
dev = [
    "mypy>=1.13",
    "pytest>=8.3",
    "pytest-cov>=6.0",
    "ruff>=0.8",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/revarq"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
addopts = ["--strict-markers"]
```

- [ ] **Step 3: Criar os arquivos auxiliares**

`Codigo/.python-version`:
```
3.12
```

`Codigo/.gitignore`:
```
.venv/
__pycache__/
.mypy_cache/
.ruff_cache/
.pytest_cache/
.coverage
coverage.xml
revarq.toml
```

`Codigo/src/revarq/__init__.py`:
```python
"""Pipeline de coleta e análise do estudo de revisão de código x acoplamento."""

__all__: list[str] = []
```

`Codigo/src/revarq/py.typed`: arquivo vazio.
`Codigo/tests/__init__.py` e `Codigo/tests/unit/__init__.py`: arquivos vazios.

- [ ] **Step 4: Escrever o teste de fumaça** `Codigo/tests/unit/test_package.py`

```python
import revarq


def test_package_is_importable() -> None:
    assert revarq.__name__ == "revarq"
```

- [ ] **Step 5: Instalar e rodar**

```bash
uv sync --extra dev
uv run pytest
```
Expected: `1 passed`.

- [ ] **Step 6: Commit e publicação** (procedimento padrão, sem a etapa 3, porque ruff e mypy ainda não estão configurados)

```bash
git add Codigo/pyproject.toml Codigo/.python-version Codigo/.gitignore Codigo/uv.lock Codigo/src Codigo/tests
git commit -m "chore: scaffold revarq package with uv"
```

---

### Task 002: Configurar ruff

Branch `pipeline/002-ruff` · Base `pipeline/001-scaffold` · Título `chore: configure ruff lint and format`
Resumo: adiciona as regras do ruff (lint + format) usadas em todo o projeto.

**Files:**
- Modify: `Codigo/pyproject.toml` (append)

- [ ] **Step 1: Adicionar ao final do `pyproject.toml`**

```toml
[tool.ruff]
line-length = 100
target-version = "py312"
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "W", "F", "I", "N", "UP", "B", "SIM", "RUF", "PT", "PL", "TID", "C4", "RET", "PTH", "DTZ"]
ignore = ["N818"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["PLR2004"]

[tool.ruff.lint.flake8-tidy-imports]
ban-relative-imports = "all"

[tool.ruff.lint.isort]
known-first-party = ["revarq", "tests"]
```

- [ ] **Step 2: Rodar**

```bash
uv run ruff check . && uv run ruff format --check .
```
Expected: `All checks passed!` e `3 files already formatted` (ou o número atual).

- [ ] **Step 3: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/pyproject.toml
git commit -m "chore: configure ruff lint and format"
```

---

### Task 003: Configurar mypy strict

Branch `pipeline/003-mypy` · Base `pipeline/002-ruff` · Título `chore: configure strict mypy`
Resumo: tipagem estrita para `src` e `tests`.

**Files:**
- Modify: `Codigo/pyproject.toml` (append)

- [ ] **Step 1: Adicionar ao final do `pyproject.toml`**

```toml
[tool.mypy]
python_version = "3.12"
strict = true
files = ["src", "tests"]
mypy_path = ["src"]
explicit_package_bases = true
```

- [ ] **Step 2: Rodar**

```bash
uv run mypy
```
Expected: `Success: no issues found in 4 source files`.

- [ ] **Step 3: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/pyproject.toml
git commit -m "chore: configure strict mypy"
```

---

### Task 004: CI no GitHub Actions

Branch `pipeline/004-ci` · Base `pipeline/003-mypy` · Título `ci: run lint, types and tests on every pull request`
Resumo: workflow que roda ruff, mypy e pytest com cobertura mínima de 90% em todo PR.

**Files:**
- Create: `.github/workflows/ci.yml` (na **raiz** do repositório)

- [ ] **Step 1: Criar o workflow**

```yaml
name: CI

on:
  pull_request:
  push:
    branches: [master, feat/pipeline]

jobs:
  checks:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: Codigo
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - name: Install
        run: uv sync --extra dev --locked
      - name: Lint
        run: uv run ruff check .
      - name: Format
        run: uv run ruff format --check .
      - name: Types
        run: uv run mypy
      - name: Tests
        run: uv run pytest --cov=revarq --cov-report=term-missing --cov-fail-under=90
```

- [ ] **Step 2: Rodar localmente o mesmo comando de testes**

```bash
uv run pytest --cov=revarq --cov-report=term-missing --cov-fail-under=90
```
Expected: `1 passed` e `Required test coverage of 90% reached`.

- [ ] **Step 3: Commit e publicação** (procedimento padrão)

```bash
git add .github/workflows/ci.yml
git commit -m "ci: run lint, types and tests on every pull request"
```

---

### Task 005: Camadas e teste de arquitetura

Branch `pipeline/005-architecture` · Base `pipeline/004-ci` · Título `test: enforce hexagonal layer dependency rules`
Resumo: cria os pacotes das camadas e um teste que barra imports proibidos entre elas.

**Files:**
- Create: `Codigo/src/revarq/{domain,ports,application,adapters,factories,config,cli}/__init__.py`
- Test: `Codigo/tests/unit/test_architecture.py`

- [ ] **Step 1: Escrever o teste**

```python
import ast
from pathlib import Path

import pytest

_SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src" / "revarq"

_LAYERS = ("domain", "ports", "application", "adapters", "factories", "config", "cli")

_FORBIDDEN_IMPORTS: dict[str, tuple[str, ...]] = {
    "domain": (
        "revarq.ports",
        "revarq.application",
        "revarq.adapters",
        "revarq.factories",
        "revarq.config",
        "revarq.cli",
    ),
    "ports": (
        "revarq.application",
        "revarq.adapters",
        "revarq.factories",
        "revarq.config",
        "revarq.cli",
    ),
    "application": ("revarq.adapters", "revarq.factories", "revarq.config", "revarq.cli"),
    "adapters": ("revarq.application", "revarq.factories", "revarq.cli"),
}


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
    return modules


def _violations(layer: str, forbidden: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for path in sorted((_SOURCE_ROOT / layer).rglob("*.py")):
        for module in sorted(_imported_modules(path)):
            if module.startswith(forbidden):
                found.append(f"{path.relative_to(_SOURCE_ROOT)} imports {module}")
    return found


@pytest.mark.parametrize("layer", _LAYERS)
def test_every_layer_is_a_package(layer: str) -> None:
    assert (_SOURCE_ROOT / layer / "__init__.py").is_file()


@pytest.mark.parametrize(("layer", "forbidden"), sorted(_FORBIDDEN_IMPORTS.items()))
def test_layer_respects_dependency_rule(layer: str, forbidden: tuple[str, ...]) -> None:
    assert _violations(layer, forbidden) == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/unit/test_architecture.py -v`
Expected: FAIL em `test_every_layer_is_a_package[...]` (pacotes inexistentes).

- [ ] **Step 3: Criar os 7 pacotes**, cada `__init__.py` com:

```python
__all__: list[str] = []
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/unit/test_architecture.py -v`
Expected: 11 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq Codigo/tests/unit/test_architecture.py
git commit -m "test: enforce hexagonal layer dependency rules"
```

---

### Task 006: Hierarquia de erros do domínio

Branch `pipeline/006-domain-errors` · Base `pipeline/005-architecture` · Título `feat(domain): add pipeline error hierarchy`
Resumo: erros transitório, permanente, de contrato e de configuração, base do isolamento de falhas.

**Files:**
- Create: `Codigo/src/revarq/domain/errors.py`
- Test: `Codigo/tests/unit/domain/__init__.py` (vazio), `Codigo/tests/unit/domain/test_errors.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.domain.errors import (
    ConfigurationError,
    ContractViolation,
    PermanentError,
    RevarqError,
    TransientError,
)


@pytest.mark.parametrize(
    "error_type", [TransientError, PermanentError, ContractViolation, ConfigurationError]
)
def test_every_pipeline_error_derives_from_base(error_type: type[RevarqError]) -> None:
    assert issubclass(error_type, RevarqError)


def test_transient_and_permanent_errors_are_independent() -> None:
    assert not issubclass(TransientError, PermanentError)
    assert not issubclass(PermanentError, TransientError)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/unit/domain/test_errors.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'revarq.domain.errors'`.

- [ ] **Step 3: Implementar** `Codigo/src/revarq/domain/errors.py`

```python
"""Erros do pipeline, classificados pelo tratamento que recebem."""

__all__ = [
    "ConfigurationError",
    "ContractViolation",
    "PermanentError",
    "RevarqError",
    "TransientError",
]


class RevarqError(Exception):
    """Base de todos os erros do pipeline."""


class TransientError(RevarqError):
    """Falha temporária que pode dar certo se repetida (rede, rate limit)."""


class PermanentError(RevarqError):
    """Falha de uma unidade de trabalho que não muda se repetida."""


class ContractViolation(RevarqError):
    """Dado que quebra o contrato de dados; a etapa deve abortar."""


class ConfigurationError(RevarqError):
    """Configuração inválida ou ausente."""
```

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/unit/domain/test_errors.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/errors.py Codigo/tests/unit/domain
git commit -m "feat(domain): add pipeline error hierarchy"
```

---

### Task 007: `Language`

Branch `pipeline/007-language` · Base `pipeline/006-domain-errors` · Título `feat(domain): add Language enum`
Resumo: linguagens do estudo, com os valores exatos do contrato.

**Files:**
- Create: `Codigo/src/revarq/domain/models/__init__.py` (`__all__: list[str] = []`), `Codigo/src/revarq/domain/models/language.py`
- Test: `Codigo/tests/unit/domain/models/__init__.py` (vazio), `Codigo/tests/unit/domain/models/test_language.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.language import Language


def test_language_values_match_data_contract() -> None:
    assert [language.value for language in Language] == ["java", "typescript", "python"]
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/unit/domain/models/test_language.py -v`
Expected: FAIL com `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linguagens de programação incluídas no estudo."""

from enum import StrEnum

__all__ = ["Language"]


class Language(StrEnum):
    JAVA = "java"
    TYPESCRIPT = "typescript"
    PYTHON = "python"
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models Codigo/tests/unit/domain/models
git commit -m "feat(domain): add Language enum"
```

---

### Task 008: `Member`

Branch `pipeline/008-member` · Base `pipeline/007-language` · Título `feat(domain): add Member enum`
Resumo: integrantes P1 a P6, usados nos sufixos dos arquivos `_Pn`.

**Files:**
- Create: `Codigo/src/revarq/domain/models/member.py`
- Test: `Codigo/tests/unit/domain/models/test_member.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.member import Member


def test_members_are_p1_to_p6() -> None:
    assert [member.value for member in Member] == ["P1", "P2", "P3", "P4", "P5", "P6"]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Integrantes do grupo, donos dos arquivos ``_Pn``."""

from enum import StrEnum

__all__ = ["Member"]


class Member(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"
    P5 = "P5"
    P6 = "P6"
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/member.py Codigo/tests/unit/domain/models/test_member.py
git commit -m "feat(domain): add Member enum"
```

---

### Task 009: `RepoId`

Branch `pipeline/009-repo-id` · Base `pipeline/008-member` · Título `feat(domain): add RepoId value object`
Resumo: identificador `owner__name` em minúsculas, convertido de e para o `owner/name` do GitHub.

**Files:**
- Create: `Codigo/src/revarq/domain/models/repo_id.py`
- Test: `Codigo/tests/unit/domain/models/test_repo_id.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId


def test_from_full_name_lowercases_and_uses_contract_separator() -> None:
    repo_id = RepoId.from_full_name("Spring-Projects/Spring_Boot")

    assert repo_id.value == "spring-projects__spring_boot"
    assert repo_id.full_name == "spring-projects/spring_boot"
    assert str(repo_id) == "spring-projects__spring_boot"


def test_parse_round_trips_contract_value() -> None:
    assert RepoId.parse("psf__requests") == RepoId("psf", "requests")


def test_parse_splits_on_first_separator_only() -> None:
    assert RepoId.parse("owner__my__repo").name == "my__repo"


@pytest.mark.parametrize("raw", ["no-separator", "owner__", "__name"])
def test_parse_rejects_invalid_values(raw: str) -> None:
    with pytest.raises(ContractViolation):
        RepoId.parse(raw)


@pytest.mark.parametrize("raw", ["no-slash", "owner/", "/name"])
def test_from_full_name_rejects_invalid_values(raw: str) -> None:
    with pytest.raises(ContractViolation):
        RepoId.from_full_name(raw)
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Identificador de repositório no contrato de dados (``owner__name``)."""

from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation

__all__ = ["RepoId"]

_CONTRACT_SEPARATOR = "__"
_GITHUB_SEPARATOR = "/"


@dataclass(frozen=True, slots=True)
class RepoId:
    owner: str
    name: str

    def __post_init__(self) -> None:
        if not self.owner or not self.name:
            raise ContractViolation("repository owner and name must be non-empty")
        object.__setattr__(self, "owner", self.owner.lower())
        object.__setattr__(self, "name", self.name.lower())

    @classmethod
    def from_full_name(cls, full_name: str) -> Self:
        return cls._split(full_name, _GITHUB_SEPARATOR)

    @classmethod
    def parse(cls, value: str) -> Self:
        return cls._split(value, _CONTRACT_SEPARATOR)

    @property
    def value(self) -> str:
        return f"{self.owner}{_CONTRACT_SEPARATOR}{self.name}"

    @property
    def full_name(self) -> str:
        return f"{self.owner}{_GITHUB_SEPARATOR}{self.name}"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def _split(cls, raw: str, separator: str) -> Self:
        owner, found, name = raw.partition(separator)
        if not found:
            raise ContractViolation(f"invalid repository identifier: {raw!r}")
        return cls(owner, name)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 9 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/repo_id.py Codigo/tests/unit/domain/models/test_repo_id.py
git commit -m "feat(domain): add RepoId value object"
```

---

### Task 010: `Sha`

Branch `pipeline/010-sha` · Base `pipeline/009-repo-id` · Título `feat(domain): add Sha value object`
Resumo: SHA de commit com 40 caracteres hexadecimais, normalizado para minúsculas.

**Files:**
- Create: `Codigo/src/revarq/domain/models/sha.py`
- Test: `Codigo/tests/unit/domain/models/test_sha.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.sha import Sha

_VALID = "a" * 40


def test_accepts_forty_hex_characters_and_lowercases() -> None:
    sha = Sha("ABCDEF0123" * 4)

    assert sha.value == "abcdef0123" * 4
    assert str(sha) == sha.value


@pytest.mark.parametrize("raw", ["a" * 39, "a" * 41, "g" * 40, ""])
def test_rejects_invalid_sha(raw: str) -> None:
    with pytest.raises(ContractViolation):
        Sha(raw)


def test_equal_values_are_equal() -> None:
    assert Sha(_VALID) == Sha(_VALID.upper())
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""SHA de commit (40 caracteres hexadecimais)."""

import re
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation

__all__ = ["Sha"]

_SHA_PATTERN = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True, slots=True)
class Sha:
    value: str

    def __post_init__(self) -> None:
        normalized = self.value.lower()
        if _SHA_PATTERN.fullmatch(normalized) is None:
            raise ContractViolation(f"invalid commit SHA: {self.value!r}")
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 6 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/sha.py Codigo/tests/unit/domain/models/test_sha.py
git commit -m "feat(domain): add Sha value object"
```

---

### Task 011: `ReleaseIndex`

Branch `pipeline/011-release-index` · Base `pipeline/010-sha` · Título `feat(domain): add ReleaseIndex value object`
Resumo: índice de release `R0`…`Rn`, ordenável, com acesso à release anterior.

**Files:**
- Create: `Codigo/src/revarq/domain/models/release_index.py`
- Test: `Codigo/tests/unit/domain/models/test_release_index.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex


def test_parse_and_label_round_trip() -> None:
    index = ReleaseIndex.parse("R3")

    assert index.position == 3
    assert index.label == "R3"
    assert str(index) == "R3"


@pytest.mark.parametrize("raw", ["3", "W3", "R-1", "r3", "R"])
def test_parse_rejects_invalid_labels(raw: str) -> None:
    with pytest.raises(ContractViolation):
        ReleaseIndex.parse(raw)


def test_negative_position_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        ReleaseIndex(-1)


def test_indexes_are_ordered_by_position() -> None:
    assert sorted([ReleaseIndex(2), ReleaseIndex(0), ReleaseIndex(1)]) == [
        ReleaseIndex(0),
        ReleaseIndex(1),
        ReleaseIndex(2),
    ]


def test_previous_returns_prior_release() -> None:
    assert ReleaseIndex(4).previous() == ReleaseIndex(3)


def test_first_release_has_no_previous() -> None:
    with pytest.raises(ContractViolation):
        ReleaseIndex(0).previous()
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Índice de release estável (``R0`` é a mais antiga)."""

import re
from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation

__all__ = ["ReleaseIndex"]

_LABEL_PATTERN = re.compile(r"R(\d+)")


@dataclass(frozen=True, slots=True, order=True)
class ReleaseIndex:
    position: int

    def __post_init__(self) -> None:
        if self.position < 0:
            raise ContractViolation(f"release position must be >= 0, got {self.position}")

    @classmethod
    def parse(cls, label: str) -> Self:
        match = _LABEL_PATTERN.fullmatch(label)
        if match is None:
            raise ContractViolation(f"invalid release index: {label!r}")
        return cls(int(match.group(1)))

    @property
    def label(self) -> str:
        return f"R{self.position}"

    def previous(self) -> Self:
        if self.position == 0:
            raise ContractViolation("R0 has no previous release")
        return type(self)(self.position - 1)

    def __str__(self) -> str:
        return self.label
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 10 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/release_index.py Codigo/tests/unit/domain/models/test_release_index.py
git commit -m "feat(domain): add ReleaseIndex value object"
```

---

### Task 012: `WindowIndex`

Branch `pipeline/012-window-index` · Base `pipeline/011-release-index` · Título `feat(domain): add WindowIndex value object`
Resumo: janela `W1`…`Wn` entre `R(w−1)` e `R(w)`.

**Files:**
- Create: `Codigo/src/revarq/domain/models/window_index.py`
- Test: `Codigo/tests/unit/domain/models/test_window_index.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.window_index import WindowIndex


def test_parse_and_label_round_trip() -> None:
    window = WindowIndex.parse("W2")

    assert window.number == 2
    assert window.label == "W2"
    assert str(window) == "W2"


@pytest.mark.parametrize("raw", ["W0", "R1", "2", "w2"])
def test_parse_rejects_invalid_labels(raw: str) -> None:
    with pytest.raises(ContractViolation):
        WindowIndex.parse(raw)


def test_window_is_bounded_by_previous_and_closing_release() -> None:
    window = WindowIndex(3)

    assert window.opening_release == ReleaseIndex(2)
    assert window.closing_release == ReleaseIndex(3)


def test_closing_at_maps_release_to_its_window() -> None:
    assert WindowIndex.closing_at(ReleaseIndex(5)) == WindowIndex(5)


def test_first_release_closes_no_window() -> None:
    with pytest.raises(ContractViolation):
        WindowIndex.closing_at(ReleaseIndex(0))
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Janela de PRs ``Ww``: de ``R(w-1)`` (exclusivo) até ``R(w)`` (inclusivo)."""

import re
from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex

__all__ = ["WindowIndex"]

_LABEL_PATTERN = re.compile(r"W(\d+)")


@dataclass(frozen=True, slots=True, order=True)
class WindowIndex:
    number: int

    def __post_init__(self) -> None:
        if self.number < 1:
            raise ContractViolation(f"window number must be >= 1, got {self.number}")

    @classmethod
    def parse(cls, label: str) -> Self:
        match = _LABEL_PATTERN.fullmatch(label)
        if match is None:
            raise ContractViolation(f"invalid window index: {label!r}")
        return cls(int(match.group(1)))

    @classmethod
    def closing_at(cls, release: ReleaseIndex) -> Self:
        return cls(release.position)

    @property
    def label(self) -> str:
        return f"W{self.number}"

    @property
    def opening_release(self) -> ReleaseIndex:
        return ReleaseIndex(self.number - 1)

    @property
    def closing_release(self) -> ReleaseIndex:
        return ReleaseIndex(self.number)

    def __str__(self) -> str:
        return self.label
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 8 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/window_index.py Codigo/tests/unit/domain/models/test_window_index.py
git commit -m "feat(domain): add WindowIndex value object"
```

---

### Task 013: Utilitários de timestamp UTC

Branch `pipeline/013-timestamps` · Base `pipeline/012-window-index` · Título `feat(domain): add UTC timestamp helpers`
Resumo: valida datetimes com fuso e converte de e para o formato `2025-03-14T18:22:05Z` do contrato.

**Files:**
- Create: `Codigo/src/revarq/domain/models/timestamps.py`
- Test: `Codigo/tests/unit/domain/models/test_timestamps.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime, timedelta, timezone

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.timestamps import parse_utc_iso, require_aware, to_utc_iso


def test_to_utc_iso_converts_offset_to_utc() -> None:
    brasilia = timezone(timedelta(hours=-3))

    assert to_utc_iso(datetime(2025, 3, 14, 15, 22, 5, tzinfo=brasilia)) == "2025-03-14T18:22:05Z"


def test_parse_utc_iso_returns_aware_datetime() -> None:
    assert parse_utc_iso("2025-03-14T18:22:05Z") == datetime(2025, 3, 14, 18, 22, 5, tzinfo=UTC)


@pytest.mark.parametrize("raw", ["2025-03-14", "2025-03-14T18:22:05", "2025-03-14 18:22:05Z"])
def test_parse_utc_iso_rejects_other_formats(raw: str) -> None:
    with pytest.raises(ContractViolation):
        parse_utc_iso(raw)


def test_require_aware_rejects_naive_datetime() -> None:
    with pytest.raises(ContractViolation, match="merged_at"):
        require_aware(datetime(2025, 1, 1), "merged_at")  # noqa: DTZ001


def test_to_utc_iso_rejects_naive_datetime() -> None:
    with pytest.raises(ContractViolation):
        to_utc_iso(datetime(2025, 1, 1))  # noqa: DTZ001
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Datas do contrato: sempre UTC, ISO 8601 com sufixo ``Z``."""

from datetime import UTC, datetime

from revarq.domain.errors import ContractViolation

__all__ = ["parse_utc_iso", "require_aware", "to_utc_iso"]

_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ContractViolation(f"{field_name} must be timezone-aware")


def to_utc_iso(value: datetime) -> str:
    require_aware(value, "timestamp")
    return value.astimezone(UTC).strftime(_UTC_FORMAT)


def parse_utc_iso(raw: str) -> datetime:
    try:
        parsed = datetime.strptime(raw, _UTC_FORMAT)  # noqa: DTZ007
    except ValueError as error:
        raise ContractViolation(f"invalid UTC timestamp: {raw!r}") from error
    return parsed.replace(tzinfo=UTC)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 7 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/timestamps.py Codigo/tests/unit/domain/models/test_timestamps.py
git commit -m "feat(domain): add UTC timestamp helpers"
```

---

### Task 014: `RepositoryStatus`

Branch `pipeline/014-repository-status` · Base `pipeline/013-timestamps` · Título `feat(domain): add RepositoryStatus enum`
Resumo: status do repositório na seleção (`titular`, `reserva`, `rejeitado`, `falha_extrator`).

**Files:**
- Create: `Codigo/src/revarq/domain/models/repository_status.py`
- Test: `Codigo/tests/unit/domain/models/test_repository_status.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.repository_status import RepositoryStatus


def test_status_values_match_data_contract() -> None:
    assert [status.value for status in RepositoryStatus] == [
        "titular",
        "reserva",
        "rejeitado",
        "falha_extrator",
    ]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Situação de um repositório no processo de seleção."""

from enum import StrEnum

__all__ = ["RepositoryStatus"]


class RepositoryStatus(StrEnum):
    STARTER = "titular"
    RESERVE = "reserva"
    REJECTED = "rejeitado"
    EXTRACTOR_FAILURE = "falha_extrator"
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/repository_status.py Codigo/tests/unit/domain/models/test_repository_status.py
git commit -m "feat(domain): add RepositoryStatus enum"
```

---

### Task 015: `PullRequestType`

Branch `pipeline/015-pull-request-type` · Base `pipeline/014-repository-status` · Título `feat(domain): add PullRequestType enum`
Resumo: tipos de PR da D5 (`feat`, `fix`, `refactor`, `chore`, `other`).

**Files:**
- Create: `Codigo/src/revarq/domain/models/pull_request_type.py`
- Test: `Codigo/tests/unit/domain/models/test_pull_request_type.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.pull_request_type import PullRequestType


def test_type_values_match_data_contract() -> None:
    assert [pr_type.value for pr_type in PullRequestType] == [
        "feat",
        "fix",
        "refactor",
        "chore",
        "other",
    ]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Tipo de PR (decisão D5)."""

from enum import StrEnum

__all__ = ["PullRequestType"]


class PullRequestType(StrEnum):
    FEAT = "feat"
    FIX = "fix"
    REFACTOR = "refactor"
    CHORE = "chore"
    OTHER = "other"
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/pull_request_type.py Codigo/tests/unit/domain/models/test_pull_request_type.py
git commit -m "feat(domain): add PullRequestType enum"
```

---

### Task 016: `CalculationStatus`

Branch `pipeline/016-calculation-status` · Base `pipeline/015-pull-request-type` · Título `feat(domain): add CalculationStatus enum`
Resumo: resultado do cálculo de ΔI por PR (`ok`, `falha`).

**Files:**
- Create: `Codigo/src/revarq/domain/models/calculation_status.py`
- Test: `Codigo/tests/unit/domain/models/test_calculation_status.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.calculation_status import CalculationStatus


def test_status_values_match_data_contract() -> None:
    assert [status.value for status in CalculationStatus] == ["ok", "falha"]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Resultado do cálculo de ΔI de um PR."""

from enum import StrEnum

__all__ = ["CalculationStatus"]


class CalculationStatus(StrEnum):
    OK = "ok"
    FAILURE = "falha"
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/calculation_status.py Codigo/tests/unit/domain/models/test_calculation_status.py
git commit -m "feat(domain): add CalculationStatus enum"
```

---

### Task 017: `ProgressStatus`

Branch `pipeline/017-progress-status` · Base `pipeline/016-calculation-status` · Título `feat(domain): add ProgressStatus enum`
Resumo: status de uma unidade de trabalho no checkpoint (`ok`, `falha`).

**Files:**
- Create: `Codigo/src/revarq/domain/models/progress_status.py`
- Test: `Codigo/tests/unit/domain/models/test_progress_status.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.progress_status import ProgressStatus


def test_status_values() -> None:
    assert [status.value for status in ProgressStatus] == ["ok", "falha"]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Status de uma unidade de trabalho registrada no checkpoint."""

from enum import StrEnum

__all__ = ["ProgressStatus"]


class ProgressStatus(StrEnum):
    OK = "ok"
    FAILURE = "falha"
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/progress_status.py Codigo/tests/unit/domain/models/test_progress_status.py
git commit -m "feat(domain): add ProgressStatus enum"
```

---

### Task 018: `RepositoryRecord`

Branch `pipeline/018-repository-record` · Base `pipeline/017-progress-status` · Título `feat(domain): add RepositoryRecord`
Resumo: linha de `repos_Pn.csv`. As métricas são opcionais porque a avaliação dos critérios para no primeiro que reprova.

**Files:**
- Create: `Codigo/src/revarq/domain/models/repository_record.py`
- Test: `Codigo/tests/unit/domain/models/test_repository_record.py`

- [ ] **Step 1: Escrever o teste**

```python
import dataclasses

import pytest

from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus


def _record(status: RepositoryStatus) -> RepositoryRecord:
    return RepositoryRecord(
        repo_id=RepoId("psf", "requests"),
        member=Member.P5,
        language=Language.PYTHON,
        status=status,
    )


def test_optional_metrics_default_to_missing() -> None:
    record = _record(RepositoryStatus.REJECTED)

    assert record.stable_release_count is None
    assert record.failed_criteria == ()


@pytest.mark.parametrize(
    ("status", "accepted"),
    [
        (RepositoryStatus.STARTER, True),
        (RepositoryStatus.RESERVE, True),
        (RepositoryStatus.REJECTED, False),
        (RepositoryStatus.EXTRACTOR_FAILURE, False),
    ],
)
def test_is_accepted_only_for_starters_and_reserves(
    status: RepositoryStatus, accepted: bool
) -> None:
    assert _record(status).is_accepted is accepted


def test_record_is_immutable() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        _record(RepositoryStatus.STARTER).status = RepositoryStatus.REJECTED  # type: ignore[misc]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha de ``repos_Pn.csv``."""

from dataclasses import dataclass

from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_status import RepositoryStatus

__all__ = ["RepositoryRecord"]

_ACCEPTED_STATUSES = frozenset({RepositoryStatus.STARTER, RepositoryStatus.RESERVE})


@dataclass(frozen=True, slots=True)
class RepositoryRecord:
    repo_id: RepoId
    member: Member
    language: Language
    status: RepositoryStatus
    stable_release_count: int | None = None
    merged_pr_total: int | None = None
    reviewed_pr_ratio: float | None = None
    bot_pr_ratio: float | None = None
    module_count: int | None = None
    failed_criteria: tuple[str, ...] = ()

    @property
    def is_accepted(self) -> bool:
        return self.status in _ACCEPTED_STATUSES
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 6 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/repository_record.py Codigo/tests/unit/domain/models/test_repository_record.py
git commit -m "feat(domain): add RepositoryRecord"
```

---

### Task 019: `ReleaseRecord`

Branch `pipeline/019-release-record` · Base `pipeline/018-repository-record` · Título `feat(domain): add ReleaseRecord`
Resumo: linha de `releases_Pn.csv`, com data de release obrigatoriamente com fuso.

**Files:**
- Create: `Codigo/src/revarq/domain/models/release_record.py`
- Test: `Codigo/tests/unit/domain/models/test_release_record.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _release(release_date: datetime) -> ReleaseRecord:
    return ReleaseRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(0),
        tag="v2.31.0",
        commit_sha=Sha("a" * 40),
        release_date=release_date,
    )


def test_accepts_aware_release_date() -> None:
    release = _release(datetime(2024, 5, 1, tzinfo=UTC))

    assert release.tag == "v2.31.0"


def test_rejects_naive_release_date() -> None:
    with pytest.raises(ContractViolation, match="release_date"):
        _release(datetime(2024, 5, 1))  # noqa: DTZ001
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha de ``releases_Pn.csv``."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["ReleaseRecord"]


@dataclass(frozen=True, slots=True)
class ReleaseRecord:
    repo_id: RepoId
    release_index: ReleaseIndex
    tag: str
    commit_sha: Sha
    release_date: datetime

    def __post_init__(self) -> None:
        require_aware(self.release_date, "release_date")
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/release_record.py Codigo/tests/unit/domain/models/test_release_record.py
git commit -m "feat(domain): add ReleaseRecord"
```

---

### Task 020: `PullRequestRecord`

Branch `pipeline/020-pull-request-record` · Base `pipeline/019-release-record` · Título `feat(domain): add PullRequestRecord`
Resumo: linha de `pr_dados_Pn.csv`, com as invariantes do contrato (datas, arquivos discutidos ≤ alterados, contagem de módulos).

**Files:**
- Create: `Codigo/src/revarq/domain/models/pull_request_record.py`
- Test: `Codigo/tests/unit/domain/models/test_pull_request_record.py`

- [ ] **Step 1: Escrever o teste**

```python
import dataclasses
from datetime import UTC, datetime
from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex


def _valid_fields() -> dict[str, Any]:
    return {
        "repo_id": RepoId("psf", "requests"),
        "pr_id": 42,
        "member": Member.P5,
        "window": WindowIndex(1),
        "created_at": datetime(2024, 1, 1, tzinfo=UTC),
        "merged_at": datetime(2024, 1, 3, tzinfo=UTC),
        "merge_commit_sha": Sha("a" * 40),
        "parent_sha": Sha("b" * 40),
        "reviewer_count": 2,
        "comment_count": 5,
        "iteration_count": 1,
        "merge_time_hours": 48.0,
        "changed_files": 4,
        "discussed_files": 2,
        "changed_lines": 120,
        "pr_type": PullRequestType.FIX,
        "touched_modules": ("core", "api"),
        "touched_module_count": 2,
        "total_modules": 7,
        "in_delta_sample": False,
    }


def test_valid_record_is_created() -> None:
    record = PullRequestRecord(**_valid_fields())

    assert record.touched_module_count == 2


def test_rejects_merge_before_creation() -> None:
    fields = _valid_fields() | {"merged_at": datetime(2023, 12, 31, tzinfo=UTC)}

    with pytest.raises(ContractViolation, match="merged_at"):
        PullRequestRecord(**fields)


def test_rejects_more_discussed_than_changed_files() -> None:
    fields = _valid_fields() | {"discussed_files": 5}

    with pytest.raises(ContractViolation, match="discussed_files"):
        PullRequestRecord(**fields)


def test_rejects_inconsistent_module_count() -> None:
    fields = _valid_fields() | {"touched_module_count": 3}

    with pytest.raises(ContractViolation, match="touched_module_count"):
        PullRequestRecord(**fields)


def test_rejects_naive_dates() -> None:
    fields = _valid_fields() | {"created_at": datetime(2024, 1, 1)}  # noqa: DTZ001

    with pytest.raises(ContractViolation, match="created_at"):
        PullRequestRecord(**fields)


def test_marking_delta_sample_returns_new_record() -> None:
    record = PullRequestRecord(**_valid_fields())

    sampled = dataclasses.replace(record, in_delta_sample=True)

    assert sampled.in_delta_sample is True
    assert record.in_delta_sample is False
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha de ``pr_dados_Pn.csv``."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware
from revarq.domain.models.window_index import WindowIndex

__all__ = ["PullRequestRecord"]


@dataclass(frozen=True, slots=True)
class PullRequestRecord:
    repo_id: RepoId
    pr_id: int
    member: Member
    window: WindowIndex
    created_at: datetime
    merged_at: datetime
    merge_commit_sha: Sha
    parent_sha: Sha
    reviewer_count: int
    comment_count: int
    iteration_count: int
    merge_time_hours: float
    changed_files: int
    discussed_files: int
    changed_lines: int
    pr_type: PullRequestType
    touched_modules: tuple[str, ...]
    touched_module_count: int
    total_modules: int
    in_delta_sample: bool

    def __post_init__(self) -> None:
        require_aware(self.created_at, "created_at")
        require_aware(self.merged_at, "merged_at")
        self._require_merge_after_creation()
        self._require_discussed_within_changed()
        self._require_consistent_module_count()

    def _require_merge_after_creation(self) -> None:
        if self.merged_at < self.created_at:
            raise ContractViolation(f"PR {self.pr_id}: merged_at is before created_at")

    def _require_discussed_within_changed(self) -> None:
        if self.discussed_files > self.changed_files:
            raise ContractViolation(f"PR {self.pr_id}: discussed_files exceeds changed_files")

    def _require_consistent_module_count(self) -> None:
        if self.touched_module_count != len(self.touched_modules):
            raise ContractViolation(
                f"PR {self.pr_id}: touched_module_count differs from touched_modules"
            )
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 6 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/pull_request_record.py Codigo/tests/unit/domain/models/test_pull_request_record.py
git commit -m "feat(domain): add PullRequestRecord"
```

---

### Task 021: `EdgeRecord`

Branch `pipeline/021-edge-record` · Base `pipeline/020-pull-request-record` · Título `feat(domain): add EdgeRecord`
Resumo: linha de `arestas_Pn.csv` (arquivo que importa → arquivo importado num commit).

**Files:**
- Create: `Codigo/src/revarq/domain/models/edge_record.py`
- Test: `Codigo/tests/unit/domain/models/test_edge_record.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _edge(source: str, target: str) -> EdgeRecord:
    return EdgeRecord(
        repo_id=RepoId("psf", "requests"),
        commit_sha=Sha("a" * 40),
        source_file=source,
        target_file=target,
        extractor="grimp 3.5",
    )


def test_equal_edges_are_deduplicated_in_sets() -> None:
    edges = {_edge("a.py", "b.py"), _edge("a.py", "b.py"), _edge("b.py", "a.py")}

    assert len(edges) == 2
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha de ``arestas_Pn.csv``: dependência entre dois arquivos de produção."""

from dataclasses import dataclass

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["EdgeRecord"]


@dataclass(frozen=True, slots=True)
class EdgeRecord:
    repo_id: RepoId
    commit_sha: Sha
    source_file: str
    target_file: str
    extractor: str
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/edge_record.py Codigo/tests/unit/domain/models/test_edge_record.py
git commit -m "feat(domain): add EdgeRecord"
```

---

### Task 022: `CouplingRecord`

Branch `pipeline/022-coupling-record` · Base `pipeline/021-edge-record` · Título `feat(domain): add CouplingRecord`
Resumo: linha de `acoplamento_Pn.csv` (Ca, Ce e I por módulo e release), com I restrito a [0, 1].

**Files:**
- Create: `Codigo/src/revarq/domain/models/coupling_record.py`
- Test: `Codigo/tests/unit/domain/models/test_coupling_record.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _coupling(instability: float | None) -> CouplingRecord:
    return CouplingRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(1),
        commit_sha=Sha("a" * 40),
        module="core",
        afferent=1,
        efferent=3,
        instability=instability,
        extractor="grimp 3.5",
    )


@pytest.mark.parametrize("instability", [0.0, 0.75, 1.0, None])
def test_accepts_instability_in_unit_interval_or_missing(instability: float | None) -> None:
    assert _coupling(instability).instability == instability


@pytest.mark.parametrize("instability", [-0.01, 1.01])
def test_rejects_instability_out_of_range(instability: float) -> None:
    with pytest.raises(ContractViolation, match="instability"):
        _coupling(instability)
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha de ``acoplamento_Pn.csv``."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["CouplingRecord"]


@dataclass(frozen=True, slots=True)
class CouplingRecord:
    repo_id: RepoId
    release_index: ReleaseIndex
    commit_sha: Sha
    module: str
    afferent: int
    efferent: int
    instability: float | None
    extractor: str

    def __post_init__(self) -> None:
        if self.instability is not None and not 0.0 <= self.instability <= 1.0:
            raise ContractViolation(
                f"module {self.module!r}: instability {self.instability} outside [0, 1]"
            )
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 6 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/coupling_record.py Codigo/tests/unit/domain/models/test_coupling_record.py
git commit -m "feat(domain): add CouplingRecord"
```

---

### Task 023: `DeltaRecord`

Branch `pipeline/023-delta-record` · Base `pipeline/022-coupling-record` · Título `feat(domain): add DeltaRecord`
Resumo: linha de `delta_pr_Pn.csv`. Os valores ficam vazios quando o cálculo falha.

**Files:**
- Create: `Codigo/src/revarq/domain/models/delta_record.py`
- Test: `Codigo/tests/unit/domain/models/test_delta_record.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_failed_calculation_keeps_values_missing() -> None:
    record = DeltaRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=7,
        sha_pre=Sha("a" * 40),
        sha_pos=Sha("b" * 40),
        status=CalculationStatus.FAILURE,
    )

    assert (record.asi_pre, record.asi_pos, record.delta_i, record.delta_relative) == (
        None,
        None,
        None,
        None,
    )
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha de ``delta_pr_Pn.csv``."""

from dataclasses import dataclass

from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["DeltaRecord"]


@dataclass(frozen=True, slots=True)
class DeltaRecord:
    repo_id: RepoId
    pr_id: int
    sha_pre: Sha
    sha_pos: Sha
    status: CalculationStatus
    asi_pre: float | None = None
    asi_pos: float | None = None
    delta_i: float | None = None
    delta_relative: float | None = None
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/delta_record.py Codigo/tests/unit/domain/models/test_delta_record.py
git commit -m "feat(domain): add DeltaRecord"
```

---

### Task 024: `PullRequestMetricsRecord`

Branch `pipeline/024-pr-metrics-record` · Base `pipeline/023-delta-record` · Título `feat(domain): add PullRequestMetricsRecord`
Resumo: linha de `metricas_pr.csv` (DR, TI, AR, SAR e controles).

**Files:**
- Create: `Codigo/src/revarq/domain/models/pull_request_metrics_record.py`
- Test: `Codigo/tests/unit/domain/models/test_pull_request_metrics_record.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId


def test_delta_values_are_missing_outside_delta_sample() -> None:
    record = PullRequestMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=7,
        review_density=1.25,
        iteration_rate=0.5,
        relative_coverage=0.5,
        review_activity_score=0.41,
        changed_lines=80,
        modules_ratio=0.2,
        pr_type=PullRequestType.FEAT,
    )

    assert record.delta_i is None
    assert record.delta_relative is None
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha de ``metricas_pr.csv``."""

from dataclasses import dataclass

from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId

__all__ = ["PullRequestMetricsRecord"]


@dataclass(frozen=True, slots=True)
class PullRequestMetricsRecord:
    repo_id: RepoId
    pr_id: int
    review_density: float
    iteration_rate: float
    relative_coverage: float
    review_activity_score: float
    changed_lines: int
    modules_ratio: float
    pr_type: PullRequestType
    delta_i: float | None = None
    delta_relative: float | None = None
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/pull_request_metrics_record.py Codigo/tests/unit/domain/models/test_pull_request_metrics_record.py
git commit -m "feat(domain): add PullRequestMetricsRecord"
```

---

### Task 025: `ReleaseMetricsRecord`

Branch `pipeline/025-release-metrics-record` · Base `pipeline/024-pr-metrics-record` · Título `feat(domain): add ReleaseMetricsRecord`
Resumo: linha de `metricas_release.csv` (ASI, ΔI da release e SAR médio do período).

**Files:**
- Create: `Codigo/src/revarq/domain/models/release_metrics_record.py`
- Test: `Codigo/tests/unit/domain/models/test_release_metrics_record.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.repo_id import RepoId


def test_first_release_has_no_period_values() -> None:
    record = ReleaseMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(0),
        asi=0.42,
        delta_i_release=None,
        mean_sar_period=None,
    )

    assert record.asi == 0.42
    assert record.delta_i_release is None
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha de ``metricas_release.csv``."""

from dataclasses import dataclass

from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId

__all__ = ["ReleaseMetricsRecord"]


@dataclass(frozen=True, slots=True)
class ReleaseMetricsRecord:
    repo_id: RepoId
    release_index: ReleaseIndex
    asi: float | None
    delta_i_release: float | None
    mean_sar_period: float | None
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/release_metrics_record.py Codigo/tests/unit/domain/models/test_release_metrics_record.py
git commit -m "feat(domain): add ReleaseMetricsRecord"
```

---

### Task 026: `ProgressRecord`

Branch `pipeline/026-progress-record` · Base `pipeline/025-release-metrics-record` · Título `feat(domain): add ProgressRecord`
Resumo: linha do checkpoint `progresso_Pn.csv` (etapa, unidade, status, quando, motivo).

**Files:**
- Create: `Codigo/src/revarq/domain/models/progress_record.py`
- Test: `Codigo/tests/unit/domain/models/test_progress_record.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus


def test_reason_defaults_to_missing() -> None:
    record = ProgressRecord(
        stage="collect-prs",
        unit="psf__requests",
        status=ProgressStatus.OK,
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    assert record.reason is None


def test_rejects_naive_timestamp() -> None:
    with pytest.raises(ContractViolation, match="updated_at"):
        ProgressRecord(
            stage="collect-prs",
            unit="psf__requests",
            status=ProgressStatus.OK,
            updated_at=datetime(2026, 1, 1),  # noqa: DTZ001
        )
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Linha do checkpoint ``progresso_Pn.csv``."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.timestamps import require_aware

__all__ = ["ProgressRecord"]


@dataclass(frozen=True, slots=True)
class ProgressRecord:
    stage: str
    unit: str
    status: ProgressStatus
    updated_at: datetime
    reason: str | None = None

    def __post_init__(self) -> None:
        require_aware(self.updated_at, "updated_at")
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/domain/models/progress_record.py Codigo/tests/unit/domain/models/test_progress_record.py
git commit -m "feat(domain): add ProgressRecord"
```

---

### Task 027: Portas de storage

Branch `pipeline/027-storage-ports` · Base `pipeline/026-progress-record` · Título `feat(ports): add RecordReader and RecordWriter ports`
Resumo: a porta de "onde salvar", genérica no tipo do registro. Qualquer adapter (CSV, banco de dados) implementa essas duas interfaces.

**Files:**
- Create: `Codigo/src/revarq/ports/storage.py`
- Test: `Codigo/tests/unit/ports/__init__.py` (vazio), `Codigo/tests/unit/ports/test_storage.py`

- [ ] **Step 1: Escrever o teste** (garante que uma implementação estrutural satisfaz as portas; o mypy confere a tipagem)

```python
from collections.abc import Callable, Iterable

from revarq.ports.storage import RecordReader, RecordWriter


class _ListStorage:
    def __init__(self) -> None:
        self.items: list[int] = []

    def read_all(self) -> list[int]:
        return list(self.items)

    def replace_matching(self, predicate: Callable[[int], bool], records: Iterable[int]) -> None:
        self.items = [item for item in self.items if not predicate(item)] + list(records)

    def overwrite(self, records: Iterable[int]) -> None:
        self.items = list(records)


def test_structural_implementation_satisfies_ports() -> None:
    storage = _ListStorage()
    writer: RecordWriter[int] = storage
    reader: RecordReader[int] = storage

    writer.overwrite([1, 2, 3])
    writer.replace_matching(lambda item: item == 2, [20])

    assert reader.read_all() == [1, 3, 20]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError: No module named 'revarq.ports.storage'`.

- [ ] **Step 3: Implementar**

```python
"""Porta de persistência de registros (o "onde salvar" do pipeline)."""

from collections.abc import Callable, Iterable
from typing import Protocol

__all__ = ["RecordReader", "RecordWriter"]


class RecordReader[R](Protocol):
    def read_all(self) -> list[R]:
        """Devolve todos os registros gravados (lista vazia se não houver nenhum)."""
        ...


class RecordWriter[R](Protocol):
    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        """Remove os registros em que ``predicate`` é verdadeiro e grava ``records``, atomicamente."""
        ...

    def overwrite(self, records: Iterable[R]) -> None:
        """Substitui todo o conteúdo por ``records``, atomicamente."""
        ...
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed. `uv run mypy` sem erros.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/ports/storage.py Codigo/tests/unit/ports
git commit -m "feat(ports): add RecordReader and RecordWriter ports"
```

---

### Task 028: Protocolo `Codec` e `TextCodec`

Branch `pipeline/028-codec-text` · Base `pipeline/027-storage-ports` · Título `feat(storage): add Codec protocol and TextCodec`
Resumo: um codec converte um valor de domínio para texto de célula e de volta. Esta tarefa cria o protocolo e o codec de texto.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/__init__.py`, `Codigo/src/revarq/adapters/storage/codecs/__init__.py` (ambos `__all__: list[str] = []`)
- Create: `Codigo/src/revarq/adapters/storage/codecs/codec.py`, `Codigo/src/revarq/adapters/storage/codecs/text_codec.py`
- Test: `Codigo/tests/unit/adapters/__init__.py`, `Codigo/tests/unit/adapters/storage/__init__.py`, `Codigo/tests/unit/adapters/storage/codecs/__init__.py` (vazios), `Codigo/tests/unit/adapters/storage/codecs/test_text_codec.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.adapters.storage.codecs.codec import Codec
from revarq.adapters.storage.codecs.text_codec import TextCodec


def test_text_round_trips_unchanged() -> None:
    codec: Codec[str] = TextCodec()

    assert codec.encode("v2.31.0") == "v2.31.0"
    assert codec.decode("v2.31.0") == "v2.31.0"
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar** `codec.py`

```python
"""Conversão entre um valor de domínio e o texto de uma célula."""

from typing import Protocol

__all__ = ["Codec"]


class Codec[T](Protocol):
    def encode(self, value: T) -> str: ...

    def decode(self, raw: str) -> T: ...
```

`text_codec.py`:

```python
"""Codec de texto livre."""

__all__ = ["TextCodec"]


class TextCodec:
    def encode(self, value: str) -> str:
        return value

    def decode(self, raw: str) -> str:
        return raw
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage Codigo/tests/unit/adapters
git commit -m "feat(storage): add Codec protocol and TextCodec"
```

---

### Task 029: `IntegerCodec`

Branch `pipeline/029-integer-codec` · Base `pipeline/028-codec-text` · Título `feat(storage): add IntegerCodec`
Resumo: inteiros sem casas decimais. Rejeita booleanos e texto inválido.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/codecs/integer_codec.py`
- Test: `Codigo/tests/unit/adapters/storage/codecs/test_integer_codec.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.adapters.storage.codecs.integer_codec import IntegerCodec
from revarq.domain.errors import ContractViolation


def test_round_trip() -> None:
    codec = IntegerCodec()

    assert codec.encode(42) == "42"
    assert codec.decode("42") == 42


def test_encode_rejects_booleans() -> None:
    with pytest.raises(ContractViolation):
        IntegerCodec().encode(True)


@pytest.mark.parametrize("raw", ["4.0", "abc", "", "NA"])
def test_decode_rejects_non_integers(raw: str) -> None:
    with pytest.raises(ContractViolation):
        IntegerCodec().decode(raw)
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Codec de inteiros."""

from revarq.domain.errors import ContractViolation

__all__ = ["IntegerCodec"]


class IntegerCodec:
    def encode(self, value: int) -> str:
        if isinstance(value, bool):
            raise ContractViolation(f"expected an integer, got boolean {value!r}")
        return str(value)

    def decode(self, raw: str) -> int:
        try:
            return int(raw)
        except ValueError as error:
            raise ContractViolation(f"invalid integer: {raw!r}") from error
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 6 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/codecs/integer_codec.py Codigo/tests/unit/adapters/storage/codecs/test_integer_codec.py
git commit -m "feat(storage): add IntegerCodec"
```

---

### Task 030: `DecimalCodec`

Branch `pipeline/030-decimal-codec` · Base `pipeline/029-integer-codec` · Título `feat(storage): add DecimalCodec`
Resumo: números com casas fixas e ponto decimal (4 para razões, 2 para horas), sem `-0`, `nan` ou `inf`.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/codecs/decimal_codec.py`
- Test: `Codigo/tests/unit/adapters/storage/codecs/test_decimal_codec.py`

- [ ] **Step 1: Escrever o teste**

```python
import math

import pytest

from revarq.adapters.storage.codecs.decimal_codec import DecimalCodec
from revarq.domain.errors import ContractViolation


@pytest.mark.parametrize(
    ("places", "value", "expected"),
    [(4, 0.123456, "0.1235"), (2, 48.0, "48.00"), (4, 1.0, "1.0000"), (4, -0.25, "-0.2500")],
)
def test_encode_uses_fixed_places(places: int, value: float, expected: str) -> None:
    assert DecimalCodec(places).encode(value) == expected


def test_encode_drops_sign_of_negative_zero() -> None:
    assert DecimalCodec(4).encode(-0.00001) == "0.0000"


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_encode_rejects_non_finite(value: float) -> None:
    with pytest.raises(ContractViolation):
        DecimalCodec(4).encode(value)


def test_decode_parses_float() -> None:
    assert DecimalCodec(4).decode("0.1235") == pytest.approx(0.1235)


@pytest.mark.parametrize("raw", ["abc", "nan", "0,5"])
def test_decode_rejects_invalid(raw: str) -> None:
    with pytest.raises(ContractViolation):
        DecimalCodec(4).decode(raw)


def test_negative_places_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        DecimalCodec(-1)
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Codec de números decimais com casas fixas e ponto decimal."""

import math

from revarq.domain.errors import ContractViolation

__all__ = ["DecimalCodec"]


class DecimalCodec:
    def __init__(self, places: int) -> None:
        if places < 0:
            raise ContractViolation(f"decimal places must be >= 0, got {places}")
        self._places = places

    def encode(self, value: float) -> str:
        self._require_finite_number(value)
        text = f"{value:.{self._places}f}"
        return self._without_negative_zero(text)

    def decode(self, raw: str) -> float:
        try:
            value = float(raw)
        except ValueError as error:
            raise ContractViolation(f"invalid decimal: {raw!r}") from error
        self._require_finite_number(value)
        return value

    def _require_finite_number(self, value: float) -> None:
        if isinstance(value, bool) or not math.isfinite(value):
            raise ContractViolation(f"invalid decimal: {value!r}")

    def _without_negative_zero(self, text: str) -> str:
        if text.startswith("-") and float(text) == 0:
            return text[1:]
        return text
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 13 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/codecs/decimal_codec.py Codigo/tests/unit/adapters/storage/codecs/test_decimal_codec.py
git commit -m "feat(storage): add DecimalCodec"
```

---

### Task 031: `DateTimeCodec`

Branch `pipeline/031-datetime-codec` · Base `pipeline/030-decimal-codec` · Título `feat(storage): add DateTimeCodec`
Resumo: datas UTC ISO 8601, reaproveitando os utilitários de timestamp do domínio.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/codecs/datetime_codec.py`
- Test: `Codigo/tests/unit/adapters/storage/codecs/test_datetime_codec.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

import pytest

from revarq.adapters.storage.codecs.datetime_codec import DateTimeCodec
from revarq.domain.errors import ContractViolation


def test_round_trip() -> None:
    codec = DateTimeCodec()
    moment = datetime(2025, 3, 14, 18, 22, 5, tzinfo=UTC)

    assert codec.encode(moment) == "2025-03-14T18:22:05Z"
    assert codec.decode("2025-03-14T18:22:05Z") == moment


def test_decode_rejects_other_formats() -> None:
    with pytest.raises(ContractViolation):
        DateTimeCodec().decode("14/03/2025")
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Codec de datas UTC no formato do contrato."""

from datetime import datetime

from revarq.domain.models.timestamps import parse_utc_iso, to_utc_iso

__all__ = ["DateTimeCodec"]


class DateTimeCodec:
    def encode(self, value: datetime) -> str:
        return to_utc_iso(value)

    def decode(self, raw: str) -> datetime:
        return parse_utc_iso(raw)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/codecs/datetime_codec.py Codigo/tests/unit/adapters/storage/codecs/test_datetime_codec.py
git commit -m "feat(storage): add DateTimeCodec"
```

---

### Task 032: `FlagCodec`

Branch `pipeline/032-flag-codec` · Base `pipeline/031-datetime-codec` · Título `feat(storage): add FlagCodec`
Resumo: booleano gravado como `0`/`1` (ex.: `amostra_delta`).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/codecs/flag_codec.py`
- Test: `Codigo/tests/unit/adapters/storage/codecs/test_flag_codec.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.adapters.storage.codecs.flag_codec import FlagCodec
from revarq.domain.errors import ContractViolation


@pytest.mark.parametrize(("value", "raw"), [(True, "1"), (False, "0")])
def test_round_trip(value: bool, raw: str) -> None:
    codec = FlagCodec()

    assert codec.encode(value) == raw
    assert codec.decode(raw) is value


@pytest.mark.parametrize("raw", ["true", "2", "", "sim"])
def test_decode_rejects_other_values(raw: str) -> None:
    with pytest.raises(ContractViolation):
        FlagCodec().decode(raw)
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Codec de booleanos gravados como ``0`` ou ``1``."""

from types import MappingProxyType

from revarq.domain.errors import ContractViolation

__all__ = ["FlagCodec"]

_DECODED = MappingProxyType({"1": True, "0": False})


class FlagCodec:
    def encode(self, value: bool) -> str:
        return "1" if value else "0"

    def decode(self, raw: str) -> bool:
        if raw not in _DECODED:
            raise ContractViolation(f"invalid flag: {raw!r} (expected 0 or 1)")
        return _DECODED[raw]
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 6 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/codecs/flag_codec.py Codigo/tests/unit/adapters/storage/codecs/test_flag_codec.py
git commit -m "feat(storage): add FlagCodec"
```

---

### Task 033: `EnumCodec`

Branch `pipeline/033-enum-codec` · Base `pipeline/032-flag-codec` · Título `feat(storage): add generic EnumCodec`
Resumo: codec genérico para qualquer `StrEnum` do domínio.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/codecs/enum_codec.py`
- Test: `Codigo/tests/unit/adapters/storage/codecs/test_enum_codec.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.domain.errors import ContractViolation
from revarq.domain.models.repository_status import RepositoryStatus


def test_round_trip() -> None:
    codec = EnumCodec(RepositoryStatus)

    assert codec.encode(RepositoryStatus.EXTRACTOR_FAILURE) == "falha_extrator"
    assert codec.decode("reserva") is RepositoryStatus.RESERVE


def test_decode_rejects_unknown_value() -> None:
    with pytest.raises(ContractViolation, match="RepositoryStatus"):
        EnumCodec(RepositoryStatus).decode("aprovado")
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Codec genérico para enums de texto do domínio."""

from enum import StrEnum

from revarq.domain.errors import ContractViolation

__all__ = ["EnumCodec"]


class EnumCodec[E: StrEnum]:
    def __init__(self, enum_type: type[E]) -> None:
        self._enum_type = enum_type

    def encode(self, value: E) -> str:
        return value.value

    def decode(self, raw: str) -> E:
        try:
            return self._enum_type(raw)
        except ValueError as error:
            raise ContractViolation(f"invalid {self._enum_type.__name__}: {raw!r}") from error
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/codecs/enum_codec.py Codigo/tests/unit/adapters/storage/codecs/test_enum_codec.py
git commit -m "feat(storage): add generic EnumCodec"
```

---

### Task 034: `TextListCodec`

Branch `pipeline/034-text-list-codec` · Base `pipeline/033-enum-codec` · Título `feat(storage): add TextListCodec`
Resumo: listas separadas por `;`. Lista vazia vira célula vazia.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/codecs/text_list_codec.py`
- Test: `Codigo/tests/unit/adapters/storage/codecs/test_text_list_codec.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.adapters.storage.codecs.text_list_codec import TextListCodec
from revarq.domain.errors import ContractViolation


@pytest.mark.parametrize(
    ("items", "raw"), [(("C7", "C9"), "C7;C9"), (("core",), "core"), ((), "")]
)
def test_round_trip(items: tuple[str, ...], raw: str) -> None:
    codec = TextListCodec()

    assert codec.encode(items) == raw
    assert codec.decode(raw) == items


def test_encode_rejects_item_with_separator() -> None:
    with pytest.raises(ContractViolation):
        TextListCodec().encode(("a;b",))
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Codec de listas de texto separadas por ``;``."""

from revarq.domain.errors import ContractViolation

__all__ = ["TextListCodec"]

_SEPARATOR = ";"


class TextListCodec:
    def encode(self, value: tuple[str, ...]) -> str:
        self._require_no_separator(value)
        return _SEPARATOR.join(value)

    def decode(self, raw: str) -> tuple[str, ...]:
        if raw == "":
            return ()
        return tuple(raw.split(_SEPARATOR))

    def _require_no_separator(self, items: tuple[str, ...]) -> None:
        for item in items:
            if _SEPARATOR in item:
                raise ContractViolation(f"list item contains separator: {item!r}")
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 4 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/codecs/text_list_codec.py Codigo/tests/unit/adapters/storage/codecs/test_text_list_codec.py
git commit -m "feat(storage): add TextListCodec"
```

---

### Task 035: `StringValueCodec`

Branch `pipeline/035-string-value-codec` · Base `pipeline/034-text-list-codec` · Título `feat(storage): add StringValueCodec for value objects`
Resumo: codec genérico para value objects que têm `__str__` e um parser (`RepoId`, `Sha`, `ReleaseIndex`, `WindowIndex`).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/codecs/string_value_codec.py`
- Test: `Codigo/tests/unit/adapters/storage/codecs/test_string_value_codec.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.adapters.storage.codecs.string_value_codec import StringValueCodec
from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId


def test_round_trips_repo_id() -> None:
    codec = StringValueCodec(RepoId.parse)

    assert codec.encode(RepoId("psf", "requests")) == "psf__requests"
    assert codec.decode("psf__requests") == RepoId("psf", "requests")


def test_round_trips_release_index() -> None:
    codec = StringValueCodec(ReleaseIndex.parse)

    assert codec.encode(ReleaseIndex(2)) == "R2"
    assert codec.decode("R2") == ReleaseIndex(2)


def test_parser_errors_propagate() -> None:
    with pytest.raises(ContractViolation):
        StringValueCodec(ReleaseIndex.parse).decode("X")
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Codec genérico para value objects com ``__str__`` e um parser."""

from collections.abc import Callable

__all__ = ["StringValueCodec"]


class StringValueCodec[T]:
    def __init__(self, parse: Callable[[str], T]) -> None:
        self._parse = parse

    def encode(self, value: T) -> str:
        return str(value)

    def decode(self, raw: str) -> T:
        return self._parse(raw)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 3 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/codecs/string_value_codec.py Codigo/tests/unit/adapters/storage/codecs/test_string_value_codec.py
git commit -m "feat(storage): add StringValueCodec for value objects"
```

---

### Task 036: Instâncias compartilhadas de codecs

Branch `pipeline/036-shared-codecs` · Base `pipeline/035-string-value-codec` · Título `feat(storage): add shared codec instances`
Resumo: as regras de formato do contrato (4 casas para razões, 2 para horas etc.) ficam definidas uma única vez e são reaproveitadas por todos os schemas.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/codecs/shared.py`
- Test: `Codigo/tests/unit/adapters/storage/codecs/test_shared.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

from revarq.adapters.storage.codecs import shared
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex


def test_ratio_uses_four_places_and_hours_two() -> None:
    assert shared.RATIO.encode(0.5) == "0.5000"
    assert shared.HOURS.encode(1.5) == "1.50"


def test_value_object_codecs() -> None:
    assert shared.REPO_ID.decode("psf__requests") == RepoId("psf", "requests")
    assert shared.SHA.decode("A" * 40) == Sha("a" * 40)
    assert shared.RELEASE_INDEX.decode("R1") == ReleaseIndex(1)
    assert shared.WINDOW_INDEX.decode("W1") == WindowIndex(1)


def test_scalar_codecs() -> None:
    assert shared.TEXT.encode("x") == "x"
    assert shared.INTEGER.encode(3) == "3"
    assert shared.FLAG.encode(True) == "1"
    assert shared.TEXT_LIST.encode(("a", "b")) == "a;b"
    assert shared.UTC_DATETIME.encode(datetime(2025, 1, 1, tzinfo=UTC)) == "2025-01-01T00:00:00Z"
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ImportError`.

- [ ] **Step 3: Implementar**

```python
"""Codecs com as regras de formato do contrato, definidos uma única vez."""

from typing import Final

from revarq.adapters.storage.codecs.datetime_codec import DateTimeCodec
from revarq.adapters.storage.codecs.decimal_codec import DecimalCodec
from revarq.adapters.storage.codecs.flag_codec import FlagCodec
from revarq.adapters.storage.codecs.integer_codec import IntegerCodec
from revarq.adapters.storage.codecs.string_value_codec import StringValueCodec
from revarq.adapters.storage.codecs.text_codec import TextCodec
from revarq.adapters.storage.codecs.text_list_codec import TextListCodec
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex

__all__ = [
    "FLAG",
    "HOURS",
    "INTEGER",
    "RATIO",
    "RELEASE_INDEX",
    "REPO_ID",
    "SHA",
    "TEXT",
    "TEXT_LIST",
    "UTC_DATETIME",
    "WINDOW_INDEX",
]

TEXT: Final = TextCodec()
INTEGER: Final = IntegerCodec()
RATIO: Final = DecimalCodec(places=4)
HOURS: Final = DecimalCodec(places=2)
UTC_DATETIME: Final = DateTimeCodec()
FLAG: Final = FlagCodec()
TEXT_LIST: Final = TextListCodec()
REPO_ID: Final = StringValueCodec(RepoId.parse)
SHA: Final = StringValueCodec(Sha)
RELEASE_INDEX: Final = StringValueCodec(ReleaseIndex.parse)
WINDOW_INDEX: Final = StringValueCodec(WindowIndex.parse)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 3 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/codecs/shared.py Codigo/tests/unit/adapters/storage/codecs/test_shared.py
git commit -m "feat(storage): add shared codec instances"
```

---

### Task 037: `Column`

Branch `pipeline/037-column` · Base `pipeline/036-shared-codecs` · Título `feat(storage): add Column mapping attribute to cell`
Resumo: liga um atributo do registro a uma coluna do contrato. Também aplica a regra "ausente = célula vazia".

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/column.py`
- Test: `Codigo/tests/unit/adapters/storage/test_column.py`

- [ ] **Step 1: Escrever o teste**

```python
from dataclasses import dataclass

import pytest

from revarq.adapters.storage.codecs.shared import INTEGER, TEXT_LIST
from revarq.adapters.storage.column import Column
from revarq.domain.errors import ContractViolation


@dataclass(frozen=True)
class _Row:
    size: int | None
    tags: tuple[str, ...]


def test_encodes_attribute_with_codec() -> None:
    assert Column("tamanho", "size", INTEGER).encode_from(_Row(3, ())) == "3"


def test_optional_missing_value_becomes_empty_cell() -> None:
    column = Column("tamanho", "size", INTEGER, optional=True)

    assert column.encode_from(_Row(None, ())) == ""
    assert column.decode("") is None


def test_required_missing_value_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="tamanho"):
        Column("tamanho", "size", INTEGER).encode_from(_Row(None, ()))


def test_required_empty_cell_is_delegated_to_codec() -> None:
    with pytest.raises(ContractViolation):
        Column("tamanho", "size", INTEGER).decode("")


def test_empty_list_is_an_empty_cell_even_when_required() -> None:
    column = Column("etiquetas", "tags", TEXT_LIST)

    assert column.encode_from(_Row(1, ())) == ""
    assert column.decode("") == ()
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Coluna do contrato: liga um atributo do registro a uma célula."""

from dataclasses import dataclass

from revarq.adapters.storage.codecs.codec import Codec
from revarq.domain.errors import ContractViolation

__all__ = ["Column"]

_EMPTY_CELL = ""


@dataclass(frozen=True, slots=True)
class Column[T]:
    name: str
    attribute: str
    codec: Codec[T]
    optional: bool = False

    def encode_from(self, record: object) -> str:
        value = getattr(record, self.attribute)
        if value is None:
            return self._encode_missing()
        return self.codec.encode(value)

    def decode(self, raw: str) -> T | None:
        if raw == _EMPTY_CELL and self.optional:
            return None
        return self.codec.decode(raw)

    def _encode_missing(self) -> str:
        if self.optional:
            return _EMPTY_CELL
        raise ContractViolation(f"column {self.name!r} is required but the value is missing")
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 5 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/column.py Codigo/tests/unit/adapters/storage/test_column.py
git commit -m "feat(storage): add Column mapping attribute to cell"
```

---

### Task 038: `Schema`

Branch `pipeline/038-schema` · Base `pipeline/037-column` · Título `feat(storage): add declarative Schema`
Resumo: descreve um arquivo do contrato (nome, pasta, colunas em ordem e chave) e converte registro ↔ linha. É independente do formato (CSV ou outro).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schema.py`
- Test: `Codigo/tests/unit/adapters/storage/test_schema.py`

- [ ] **Step 1: Escrever o teste**

```python
from dataclasses import dataclass

import pytest

from revarq.adapters.storage.codecs.shared import INTEGER, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.errors import ContractViolation


@dataclass(frozen=True)
class _Point:
    label: str
    size: int | None


def _schema() -> Schema[_Point]:
    return Schema(
        name="pontos",
        folder="dados",
        record_type=_Point,
        columns=(
            Column("rotulo", "label", TEXT),
            Column("tamanho", "size", INTEGER, optional=True),
        ),
        key=("rotulo",),
    )


def test_header_follows_column_order() -> None:
    assert _schema().header == ("rotulo", "tamanho")


def test_encode_and_decode_round_trip() -> None:
    schema = _schema()
    row = schema.encode(_Point("a", None))

    assert row == {"rotulo": "a", "tamanho": ""}
    assert schema.decode(row) == _Point("a", None)


def test_key_of_extracts_key_cells() -> None:
    assert _schema().key_of({"rotulo": "a", "tamanho": "1"}) == ("a",)


def test_rejects_duplicated_columns() -> None:
    with pytest.raises(ContractViolation, match="duplicated"):
        Schema(
            name="x",
            folder="dados",
            record_type=_Point,
            columns=(Column("rotulo", "label", TEXT), Column("rotulo", "size", INTEGER)),
            key=("rotulo",),
        )


def test_rejects_key_with_unknown_column() -> None:
    with pytest.raises(ContractViolation, match="key"):
        Schema(
            name="x",
            folder="dados",
            record_type=_Point,
            columns=(Column("rotulo", "label", TEXT),),
            key=("id",),
        )
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Descrição declarativa de um arquivo do contrato de dados."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from revarq.adapters.storage.column import Column
from revarq.domain.errors import ContractViolation

__all__ = ["Schema"]


@dataclass(frozen=True, slots=True)
class Schema[R]:
    name: str
    folder: str
    record_type: Callable[..., R]
    columns: tuple[Column[Any], ...]
    key: tuple[str, ...]

    def __post_init__(self) -> None:
        self._require_unique_columns()
        self._require_known_key_columns()

    @property
    def header(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.columns)

    def encode(self, record: R) -> dict[str, str]:
        return {column.name: column.encode_from(record) for column in self.columns}

    def decode(self, row: Mapping[str, str]) -> R:
        values = {column.attribute: column.decode(row[column.name]) for column in self.columns}
        return self.record_type(**values)

    def key_of(self, row: Mapping[str, str]) -> tuple[str, ...]:
        return tuple(row[name] for name in self.key)

    def _require_unique_columns(self) -> None:
        if len(set(self.header)) != len(self.header):
            raise ContractViolation(f"schema {self.name!r} has duplicated columns")

    def _require_known_key_columns(self) -> None:
        unknown = sorted(set(self.key) - set(self.header))
        if unknown:
            raise ContractViolation(f"schema {self.name!r} key uses unknown columns: {unknown}")
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 5 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schema.py Codigo/tests/unit/adapters/storage/test_schema.py
git commit -m "feat(storage): add declarative Schema"
```

---

### Task 039: Schema `repos`

Branch `pipeline/039-schema-repos` · Base `pipeline/038-schema` · Título `feat(storage): add repos schema`
Resumo: colunas, ordem e chave de `repos_Pn.csv` (seção 3.2 do plano piloto).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/__init__.py` (`__all__: list[str] = []`), `Codigo/src/revarq/adapters/storage/schemas/repos.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/__init__.py` (vazio), `Codigo/tests/unit/adapters/storage/schemas/test_repos.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus


def test_header_matches_data_contract() -> None:
    assert REPOS_SCHEMA.header == (
        "repo_id",
        "integrante",
        "linguagem",
        "n_releases_estaveis",
        "n_prs_merged_total",
        "pct_prs_com_revisao",
        "pct_prs_bot",
        "n_modulos",
        "status",
        "criterio_reprovado",
    )
    assert REPOS_SCHEMA.key == ("repo_id",)
    assert (REPOS_SCHEMA.name, REPOS_SCHEMA.folder) == ("repos", "dados")


def test_rejected_repository_round_trip() -> None:
    record = RepositoryRecord(
        repo_id=RepoId("psf", "requests"),
        member=Member.P5,
        language=Language.PYTHON,
        status=RepositoryStatus.REJECTED,
        stable_release_count=12,
        failed_criteria=("C7", "C9"),
    )

    row = REPOS_SCHEMA.encode(record)

    assert row["pct_prs_bot"] == ""
    assert row["criterio_reprovado"] == "C7;C9"
    assert REPOS_SCHEMA.decode(row) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema de ``repos_Pn.csv`` (seção 3.2)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, REPO_ID, TEXT_LIST
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus

__all__ = ["REPOS_SCHEMA"]

REPOS_SCHEMA: Final = Schema(
    name="repos",
    folder="dados",
    record_type=RepositoryRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("integrante", "member", EnumCodec(Member)),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("n_releases_estaveis", "stable_release_count", INTEGER, optional=True),
        Column("n_prs_merged_total", "merged_pr_total", INTEGER, optional=True),
        Column("pct_prs_com_revisao", "reviewed_pr_ratio", RATIO, optional=True),
        Column("pct_prs_bot", "bot_pr_ratio", RATIO, optional=True),
        Column("n_modulos", "module_count", INTEGER, optional=True),
        Column("status", "status", EnumCodec(RepositoryStatus)),
        Column("criterio_reprovado", "failed_criteria", TEXT_LIST),
    ),
    key=("repo_id",),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas Codigo/tests/unit/adapters/storage/schemas
git commit -m "feat(storage): add repos schema"
```

---

### Task 040: Schema `releases`

Branch `pipeline/040-schema-releases` · Base `pipeline/039-schema-repos` · Título `feat(storage): add releases schema`
Resumo: colunas, ordem e chave de `releases_Pn.csv` (seção 3.3).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/releases.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/test_releases.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_header_matches_data_contract() -> None:
    assert RELEASES_SCHEMA.header == ("repo_id", "release_idx", "tag", "commit_sha", "release_date")
    assert RELEASES_SCHEMA.key == ("repo_id", "release_idx")
    assert (RELEASES_SCHEMA.name, RELEASES_SCHEMA.folder) == ("releases", "dados")


def test_round_trip() -> None:
    record = ReleaseRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(5),
        tag="v2.32.0",
        commit_sha=Sha("c" * 40),
        release_date=datetime(2024, 5, 20, 12, 0, tzinfo=UTC),
    )

    row = RELEASES_SCHEMA.encode(record)

    assert row["release_idx"] == "R5"
    assert row["release_date"] == "2024-05-20T12:00:00Z"
    assert RELEASES_SCHEMA.decode(row) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema de ``releases_Pn.csv`` (seção 3.3)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import RELEASE_INDEX, REPO_ID, SHA, TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.release_record import ReleaseRecord

__all__ = ["RELEASES_SCHEMA"]

RELEASES_SCHEMA: Final = Schema(
    name="releases",
    folder="dados",
    record_type=ReleaseRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("release_idx", "release_index", RELEASE_INDEX),
        Column("tag", "tag", TEXT),
        Column("commit_sha", "commit_sha", SHA),
        Column("release_date", "release_date", UTC_DATETIME),
    ),
    key=("repo_id", "release_idx"),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas/releases.py Codigo/tests/unit/adapters/storage/schemas/test_releases.py
git commit -m "feat(storage): add releases schema"
```

---

### Task 041: Schema `pr_dados`

Branch `pipeline/041-schema-pr-dados` · Base `pipeline/040-schema-releases` · Título `feat(storage): add pr_dados schema`
Resumo: colunas, ordem e chave de `pr_dados_Pn.csv` (seção 3.4).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/pull_requests.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/test_pull_requests.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex


def test_header_matches_data_contract() -> None:
    assert PULL_REQUESTS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "integrante",
        "janela",
        "created_at",
        "merged_at",
        "merge_commit_sha",
        "parent_sha",
        "n_revisores",
        "n_comentarios",
        "n_iteracoes",
        "tempo_merge_h",
        "arquivos_alterados",
        "arquivos_discutidos",
        "linhas_alteradas",
        "tipo_pr",
        "modulos_tocados",
        "n_modulos_tocados",
        "total_modulos",
        "amostra_delta",
    )
    assert PULL_REQUESTS_SCHEMA.key == ("repo_id", "pr_id")
    assert (PULL_REQUESTS_SCHEMA.name, PULL_REQUESTS_SCHEMA.folder) == ("pr_dados", "dados")


def test_round_trip() -> None:
    record = PullRequestRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=42,
        member=Member.P5,
        window=WindowIndex(2),
        created_at=datetime(2024, 1, 1, tzinfo=UTC),
        merged_at=datetime(2024, 1, 2, 12, tzinfo=UTC),
        merge_commit_sha=Sha("a" * 40),
        parent_sha=Sha("b" * 40),
        reviewer_count=2,
        comment_count=5,
        iteration_count=1,
        merge_time_hours=36.0,
        changed_files=4,
        discussed_files=2,
        changed_lines=120,
        pr_type=PullRequestType.FIX,
        touched_modules=("api", "core"),
        touched_module_count=2,
        total_modules=7,
        in_delta_sample=True,
    )

    row = PULL_REQUESTS_SCHEMA.encode(record)

    assert row["tempo_merge_h"] == "36.00"
    assert row["modulos_tocados"] == "api;core"
    assert row["amostra_delta"] == "1"
    assert PULL_REQUESTS_SCHEMA.decode(row) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema de ``pr_dados_Pn.csv`` (seção 3.4)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import (
    FLAG,
    HOURS,
    INTEGER,
    REPO_ID,
    SHA,
    TEXT_LIST,
    UTC_DATETIME,
    WINDOW_INDEX,
)
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType

__all__ = ["PULL_REQUESTS_SCHEMA"]

PULL_REQUESTS_SCHEMA: Final = Schema(
    name="pr_dados",
    folder="dados",
    record_type=PullRequestRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("integrante", "member", EnumCodec(Member)),
        Column("janela", "window", WINDOW_INDEX),
        Column("created_at", "created_at", UTC_DATETIME),
        Column("merged_at", "merged_at", UTC_DATETIME),
        Column("merge_commit_sha", "merge_commit_sha", SHA),
        Column("parent_sha", "parent_sha", SHA),
        Column("n_revisores", "reviewer_count", INTEGER),
        Column("n_comentarios", "comment_count", INTEGER),
        Column("n_iteracoes", "iteration_count", INTEGER),
        Column("tempo_merge_h", "merge_time_hours", HOURS),
        Column("arquivos_alterados", "changed_files", INTEGER),
        Column("arquivos_discutidos", "discussed_files", INTEGER),
        Column("linhas_alteradas", "changed_lines", INTEGER),
        Column("tipo_pr", "pr_type", EnumCodec(PullRequestType)),
        Column("modulos_tocados", "touched_modules", TEXT_LIST),
        Column("n_modulos_tocados", "touched_module_count", INTEGER),
        Column("total_modulos", "total_modules", INTEGER),
        Column("amostra_delta", "in_delta_sample", FLAG),
    ),
    key=("repo_id", "pr_id"),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas/pull_requests.py Codigo/tests/unit/adapters/storage/schemas/test_pull_requests.py
git commit -m "feat(storage): add pr_dados schema"
```

---

### Task 042: Schema `arestas`

Branch `pipeline/042-schema-arestas` · Base `pipeline/041-schema-pr-dados` · Título `feat(storage): add arestas schema`
Resumo: colunas, ordem e chave de `arestas_Pn.csv` (seção 3.5).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/edges.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/test_edges.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.adapters.storage.schemas.edges import EDGES_SCHEMA
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_header_matches_data_contract() -> None:
    assert EDGES_SCHEMA.header == (
        "repo_id",
        "commit_sha",
        "arquivo_origem",
        "arquivo_destino",
        "extrator",
    )
    assert EDGES_SCHEMA.key == ("repo_id", "commit_sha", "arquivo_origem", "arquivo_destino")
    assert (EDGES_SCHEMA.name, EDGES_SCHEMA.folder) == ("arestas", "dados")


def test_round_trip() -> None:
    record = EdgeRecord(
        repo_id=RepoId("psf", "requests"),
        commit_sha=Sha("a" * 40),
        source_file="src/requests/api.py",
        target_file="src/requests/sessions.py",
        extractor="grimp 3.5",
    )

    assert EDGES_SCHEMA.decode(EDGES_SCHEMA.encode(record)) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema de ``arestas_Pn.csv`` (seção 3.5)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import REPO_ID, SHA, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.edge_record import EdgeRecord

__all__ = ["EDGES_SCHEMA"]

EDGES_SCHEMA: Final = Schema(
    name="arestas",
    folder="dados",
    record_type=EdgeRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("commit_sha", "commit_sha", SHA),
        Column("arquivo_origem", "source_file", TEXT),
        Column("arquivo_destino", "target_file", TEXT),
        Column("extrator", "extractor", TEXT),
    ),
    key=("repo_id", "commit_sha", "arquivo_origem", "arquivo_destino"),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas/edges.py Codigo/tests/unit/adapters/storage/schemas/test_edges.py
git commit -m "feat(storage): add arestas schema"
```

---

### Task 043: Schema `acoplamento`

Branch `pipeline/043-schema-acoplamento` · Base `pipeline/042-schema-arestas` · Título `feat(storage): add acoplamento schema`
Resumo: colunas, ordem e chave de `acoplamento_Pn.csv` (seção 3.6).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/coupling.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/test_coupling.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.adapters.storage.schemas.coupling import COUPLING_SCHEMA
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_header_matches_data_contract() -> None:
    assert COUPLING_SCHEMA.header == (
        "repo_id",
        "release_idx",
        "commit_sha",
        "modulo",
        "ca",
        "ce",
        "i",
        "extrator",
    )
    assert COUPLING_SCHEMA.key == ("repo_id", "release_idx", "modulo")
    assert (COUPLING_SCHEMA.name, COUPLING_SCHEMA.folder) == ("acoplamento", "dados")


def test_module_outside_asi_has_empty_instability() -> None:
    record = CouplingRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(0),
        commit_sha=Sha("a" * 40),
        module="isolated",
        afferent=0,
        efferent=0,
        instability=None,
        extractor="grimp 3.5",
    )

    row = COUPLING_SCHEMA.encode(record)

    assert row["i"] == ""
    assert COUPLING_SCHEMA.decode(row) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema de ``acoplamento_Pn.csv`` (seção 3.6)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, RELEASE_INDEX, REPO_ID, SHA, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.coupling_record import CouplingRecord

__all__ = ["COUPLING_SCHEMA"]

COUPLING_SCHEMA: Final = Schema(
    name="acoplamento",
    folder="dados",
    record_type=CouplingRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("release_idx", "release_index", RELEASE_INDEX),
        Column("commit_sha", "commit_sha", SHA),
        Column("modulo", "module", TEXT),
        Column("ca", "afferent", INTEGER),
        Column("ce", "efferent", INTEGER),
        Column("i", "instability", RATIO, optional=True),
        Column("extrator", "extractor", TEXT),
    ),
    key=("repo_id", "release_idx", "modulo"),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas/coupling.py Codigo/tests/unit/adapters/storage/schemas/test_coupling.py
git commit -m "feat(storage): add acoplamento schema"
```

---

### Task 044: Schema `delta_pr`

Branch `pipeline/044-schema-delta-pr` · Base `pipeline/043-schema-acoplamento` · Título `feat(storage): add delta_pr schema`
Resumo: colunas, ordem e chave de `delta_pr_Pn.csv` (seção 3.7).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/deltas.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/test_deltas.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.adapters.storage.schemas.deltas import DELTAS_SCHEMA
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_header_matches_data_contract() -> None:
    assert DELTAS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "sha_pre",
        "sha_pos",
        "asi_pre",
        "asi_pos",
        "delta_i",
        "delta_relativo",
        "status_calculo",
    )
    assert DELTAS_SCHEMA.key == ("repo_id", "pr_id")
    assert (DELTAS_SCHEMA.name, DELTAS_SCHEMA.folder) == ("delta_pr", "dados")


def test_round_trip() -> None:
    record = DeltaRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=42,
        sha_pre=Sha("a" * 40),
        sha_pos=Sha("b" * 40),
        status=CalculationStatus.OK,
        asi_pre=0.5,
        asi_pos=0.625,
        delta_i=0.125,
        delta_relative=0.0625,
    )

    row = DELTAS_SCHEMA.encode(record)

    assert row["delta_relativo"] == "0.0625"
    assert DELTAS_SCHEMA.decode(row) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema de ``delta_pr_Pn.csv`` (seção 3.7)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, REPO_ID, SHA
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord

__all__ = ["DELTAS_SCHEMA"]

DELTAS_SCHEMA: Final = Schema(
    name="delta_pr",
    folder="dados",
    record_type=DeltaRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("sha_pre", "sha_pre", SHA),
        Column("sha_pos", "sha_pos", SHA),
        Column("asi_pre", "asi_pre", RATIO, optional=True),
        Column("asi_pos", "asi_pos", RATIO, optional=True),
        Column("delta_i", "delta_i", RATIO, optional=True),
        Column("delta_relativo", "delta_relative", RATIO, optional=True),
        Column("status_calculo", "status", EnumCodec(CalculationStatus)),
    ),
    key=("repo_id", "pr_id"),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas/deltas.py Codigo/tests/unit/adapters/storage/schemas/test_deltas.py
git commit -m "feat(storage): add delta_pr schema"
```

---

### Task 045: Schema `metricas_pr`

Branch `pipeline/045-schema-metricas-pr` · Base `pipeline/044-schema-delta-pr` · Título `feat(storage): add metricas_pr schema`
Resumo: colunas, ordem e chave de `metricas_pr.csv` (seção 3.8).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/pull_request_metrics.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/test_pull_request_metrics.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId


def test_header_matches_data_contract() -> None:
    assert PULL_REQUEST_METRICS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "dr",
        "ti",
        "ar",
        "sar",
        "delta_i",
        "delta_relativo",
        "linhas_alteradas",
        "modulos_prop",
        "tipo_pr",
    )
    assert PULL_REQUEST_METRICS_SCHEMA.key == ("repo_id", "pr_id")
    assert (PULL_REQUEST_METRICS_SCHEMA.name, PULL_REQUEST_METRICS_SCHEMA.folder) == (
        "metricas_pr",
        "metricas",
    )


def test_round_trip() -> None:
    record = PullRequestMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=7,
        review_density=1.25,
        iteration_rate=0.5,
        relative_coverage=0.5,
        review_activity_score=0.4125,
        changed_lines=80,
        modules_ratio=0.2,
        pr_type=PullRequestType.FEAT,
    )

    row = PULL_REQUEST_METRICS_SCHEMA.encode(record)

    assert row["delta_i"] == ""
    assert PULL_REQUEST_METRICS_SCHEMA.decode(row) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema de ``metricas_pr.csv`` (seção 3.8)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, REPO_ID
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_type import PullRequestType

__all__ = ["PULL_REQUEST_METRICS_SCHEMA"]

PULL_REQUEST_METRICS_SCHEMA: Final = Schema(
    name="metricas_pr",
    folder="metricas",
    record_type=PullRequestMetricsRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("dr", "review_density", RATIO),
        Column("ti", "iteration_rate", RATIO),
        Column("ar", "relative_coverage", RATIO),
        Column("sar", "review_activity_score", RATIO),
        Column("delta_i", "delta_i", RATIO, optional=True),
        Column("delta_relativo", "delta_relative", RATIO, optional=True),
        Column("linhas_alteradas", "changed_lines", INTEGER),
        Column("modulos_prop", "modules_ratio", RATIO),
        Column("tipo_pr", "pr_type", EnumCodec(PullRequestType)),
    ),
    key=("repo_id", "pr_id"),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas/pull_request_metrics.py Codigo/tests/unit/adapters/storage/schemas/test_pull_request_metrics.py
git commit -m "feat(storage): add metricas_pr schema"
```

---

### Task 046: Schema `metricas_release`

Branch `pipeline/046-schema-metricas-release` · Base `pipeline/045-schema-metricas-pr` · Título `feat(storage): add metricas_release schema`
Resumo: colunas, ordem e chave de `metricas_release.csv` (seção 3.8).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/release_metrics.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/test_release_metrics.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.repo_id import RepoId


def test_header_matches_data_contract() -> None:
    assert RELEASE_METRICS_SCHEMA.header == (
        "repo_id",
        "release_idx",
        "asi",
        "delta_i_release",
        "sar_medio_periodo",
    )
    assert RELEASE_METRICS_SCHEMA.key == ("repo_id", "release_idx")
    assert (RELEASE_METRICS_SCHEMA.name, RELEASE_METRICS_SCHEMA.folder) == (
        "metricas_release",
        "metricas",
    )


def test_round_trip() -> None:
    record = ReleaseMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(0),
        asi=0.42,
        delta_i_release=None,
        mean_sar_period=None,
    )

    assert RELEASE_METRICS_SCHEMA.decode(RELEASE_METRICS_SCHEMA.encode(record)) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema de ``metricas_release.csv`` (seção 3.8)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import RATIO, RELEASE_INDEX, REPO_ID
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord

__all__ = ["RELEASE_METRICS_SCHEMA"]

RELEASE_METRICS_SCHEMA: Final = Schema(
    name="metricas_release",
    folder="metricas",
    record_type=ReleaseMetricsRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("release_idx", "release_index", RELEASE_INDEX),
        Column("asi", "asi", RATIO, optional=True),
        Column("delta_i_release", "delta_i_release", RATIO, optional=True),
        Column("sar_medio_periodo", "mean_sar_period", RATIO, optional=True),
    ),
    key=("repo_id", "release_idx"),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas/release_metrics.py Codigo/tests/unit/adapters/storage/schemas/test_release_metrics.py
git commit -m "feat(storage): add metricas_release schema"
```

---

### Task 047: Schema `progresso`

Branch `pipeline/047-schema-progresso` · Base `pipeline/046-schema-metricas-release` · Título `feat(storage): add progresso schema`
Resumo: arquivo de checkpoint em `logs/progresso_Pn.csv`.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/schemas/progress.py`
- Test: `Codigo/tests/unit/adapters/storage/schemas/test_progress.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus


def test_header_and_location() -> None:
    assert PROGRESS_SCHEMA.header == ("etapa", "unidade", "status", "atualizado_em", "motivo")
    assert PROGRESS_SCHEMA.key == ("etapa", "unidade")
    assert (PROGRESS_SCHEMA.name, PROGRESS_SCHEMA.folder) == ("progresso", "logs")


def test_round_trip() -> None:
    record = ProgressRecord(
        stage="collect-prs",
        unit="psf__requests",
        status=ProgressStatus.FAILURE,
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        reason="HTTP 404",
    )

    assert PROGRESS_SCHEMA.decode(PROGRESS_SCHEMA.encode(record)) == record
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Schema do checkpoint ``logs/progresso_Pn.csv``."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus

__all__ = ["PROGRESS_SCHEMA"]

PROGRESS_SCHEMA: Final = Schema(
    name="progresso",
    folder="logs",
    record_type=ProgressRecord,
    columns=(
        Column("etapa", "stage", TEXT),
        Column("unidade", "unit", TEXT),
        Column("status", "status", EnumCodec(ProgressStatus)),
        Column("atualizado_em", "updated_at", UTC_DATETIME),
        Column("motivo", "reason", TEXT, optional=True),
    ),
    key=("etapa", "unidade"),
)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/schemas/progress.py Codigo/tests/unit/adapters/storage/schemas/test_progress.py
git commit -m "feat(storage): add progresso schema"
```

---

### Task 048: `AtomicFileWriter`

Branch `pipeline/048-atomic-file-writer` · Base `pipeline/047-schema-progresso` · Título `feat(storage): add AtomicFileWriter`
Resumo: grava em arquivo temporário e troca com `os.replace`. Uma queda nunca deixa um arquivo pela metade.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/csv/__init__.py` (`__all__: list[str] = []`), `Codigo/src/revarq/adapters/storage/csv/atomic_file_writer.py`
- Test: `Codigo/tests/unit/adapters/storage/csv/__init__.py` (vazio), `Codigo/tests/unit/adapters/storage/csv/test_atomic_file_writer.py`

- [ ] **Step 1: Escrever o teste**

```python
import os
from pathlib import Path

import pytest

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter


def test_writes_content_creating_parent_directories(tmp_path: Path) -> None:
    target = tmp_path / "dados" / "repos_P1.csv"

    AtomicFileWriter().write_text(target, "a,b\n")

    assert target.read_text(encoding="utf-8") == "a,b\n"


def test_leaves_no_temporary_files(tmp_path: Path) -> None:
    AtomicFileWriter().write_text(tmp_path / "x.csv", "1\n")

    assert [path.name for path in tmp_path.iterdir()] == ["x.csv"]


def test_failure_keeps_previous_content_and_cleans_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "x.csv"
    target.write_text("old\n", encoding="utf-8")

    def _failing_replace(source: str, destination: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", _failing_replace)

    with pytest.raises(OSError, match="disk full"):
        AtomicFileWriter().write_text(target, "new\n")

    assert target.read_text(encoding="utf-8") == "old\n"
    assert [path.name for path in tmp_path.iterdir()] == ["x.csv"]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Escrita atômica de arquivos de texto (temporário + rename)."""

import os
import tempfile
from pathlib import Path

__all__ = ["AtomicFileWriter"]


class AtomicFileWriter:
    def write_text(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
        )
        temporary = Path(temporary_name)
        try:
            self._fill(descriptor, content)
            os.replace(temporary, path)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise

    def _fill(self, descriptor: int, content: str) -> None:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 3 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/csv Codigo/tests/unit/adapters/storage/csv
git commit -m "feat(storage): add AtomicFileWriter"
```

---

### Task 049: `CsvRecordReader`

Branch `pipeline/049-csv-record-reader` · Base `pipeline/048-atomic-file-writer` · Título `feat(storage): add CsvRecordReader adapter`
Resumo: lê um CSV do contrato, valida cabeçalho e número de células e devolve registros de domínio. Arquivo inexistente equivale a lista vazia.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/csv/csv_record_reader.py`
- Test: `Codigo/tests/unit/adapters/storage/csv/test_csv_record_reader.py`

- [ ] **Step 1: Escrever o teste**

```python
from pathlib import Path

import pytest

from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex

_HEADER = "repo_id,release_idx,tag,commit_sha,release_date\n"
_ROW = f"psf__requests,R0,v1.0,{'a' * 40},2024-01-01T00:00:00Z\n"


def test_missing_file_reads_as_empty(tmp_path: Path) -> None:
    assert CsvRecordReader(tmp_path / "none.csv", RELEASES_SCHEMA).read_all() == []


def test_header_only_reads_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_text(_HEADER, encoding="utf-8")

    assert CsvRecordReader(path, RELEASES_SCHEMA).read_all() == []


def test_reads_records(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_text(_HEADER + _ROW, encoding="utf-8")

    [release] = CsvRecordReader(path, RELEASES_SCHEMA).read_all()

    assert release.release_index == ReleaseIndex(0)
    assert release.tag == "v1.0"


def test_rejects_unexpected_header(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_text("repo_id,tag\n", encoding="utf-8")

    with pytest.raises(ContractViolation, match="header"):
        CsvRecordReader(path, RELEASES_SCHEMA).read_all()


def test_rejects_row_with_wrong_cell_count(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_text(_HEADER + "psf__requests,R0\n", encoding="utf-8")

    with pytest.raises(ContractViolation, match=":2"):
        CsvRecordReader(path, RELEASES_SCHEMA).read_all()
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Adapter CSV de leitura para qualquer schema do contrato."""

import csv
from pathlib import Path

from revarq.adapters.storage.schema import Schema
from revarq.domain.errors import ContractViolation

__all__ = ["CsvRecordReader"]

_FIRST_DATA_LINE = 2


class CsvRecordReader[R]:
    def __init__(self, path: Path, schema: Schema[R]) -> None:
        self._path = path
        self._schema = schema

    def read_all(self) -> list[R]:
        return [self._schema.decode(row) for row in self._read_rows()]

    def _read_rows(self) -> list[dict[str, str]]:
        lines = self._read_lines()
        if not lines:
            return []
        header, *body = lines
        self._require_expected_header(header)
        return [
            self._to_row(line_number, cells)
            for line_number, cells in enumerate(body, start=_FIRST_DATA_LINE)
        ]

    def _read_lines(self) -> list[list[str]]:
        if not self._path.exists():
            return []
        with self._path.open(encoding="utf-8", newline="") as handle:
            return list(csv.reader(handle))

    def _require_expected_header(self, header: list[str]) -> None:
        if tuple(header) != self._schema.header:
            raise ContractViolation(
                f"{self._path.name}: unexpected header {header}, "
                f"expected {list(self._schema.header)}"
            )

    def _to_row(self, line_number: int, cells: list[str]) -> dict[str, str]:
        expected = len(self._schema.header)
        if len(cells) != expected:
            raise ContractViolation(
                f"{self._path.name}:{line_number}: expected {expected} cells, got {len(cells)}"
            )
        return dict(zip(self._schema.header, cells, strict=True))
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 5 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/csv/csv_record_reader.py Codigo/tests/unit/adapters/storage/csv/test_csv_record_reader.py
git commit -m "feat(storage): add CsvRecordReader adapter"
```

---

### Task 050: `CsvRecordWriter`

Branch `pipeline/050-csv-record-writer` · Base `pipeline/049-csv-record-reader` · Título `feat(storage): add idempotent CsvRecordWriter adapter`
Resumo: grava os registros com escrita atômica, chave única e linhas ordenadas pela chave. Regravar a mesma unidade gera o mesmo arquivo (idempotência).

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/csv/csv_record_writer.py`
- Test: `Codigo/tests/unit/adapters/storage/csv/test_csv_record_writer.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.csv.csv_record_writer import CsvRecordWriter
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _release(repo: str, position: int, tag: str = "v1") -> ReleaseRecord:
    return ReleaseRecord(
        repo_id=RepoId.parse(repo),
        release_index=ReleaseIndex(position),
        tag=tag,
        commit_sha=Sha("a" * 40),
        release_date=datetime(2024, 1, 1, tzinfo=UTC),
    )


def _writer(path: Path) -> CsvRecordWriter[ReleaseRecord]:
    return CsvRecordWriter(path, RELEASES_SCHEMA, AtomicFileWriter())


def test_overwrite_writes_header_and_sorted_rows(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"

    _writer(path).overwrite([_release("b__b", 0), _release("a__a", 1), _release("a__a", 0)])

    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "repo_id,release_idx,tag,commit_sha,release_date"
    assert [line.split(",")[:2] for line in lines[1:]] == [
        ["a__a", "R0"],
        ["a__a", "R1"],
        ["b__b", "R0"],
    ]


def test_replace_matching_swaps_only_selected_records(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    writer = _writer(path)
    writer.overwrite([_release("a__a", 0), _release("b__b", 0)])

    writer.replace_matching(
        lambda record: record.repo_id == RepoId.parse("a__a"), [_release("a__a", 0, tag="v2")]
    )

    tags = {(str(r.repo_id), r.tag) for r in CsvRecordReader(path, RELEASES_SCHEMA).read_all()}
    assert tags == {("a__a", "v2"), ("b__b", "v1")}


def test_replaying_same_unit_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    writer = _writer(path)
    writer.overwrite([_release("b__b", 0)])

    def _unit() -> None:
        writer.replace_matching(
            lambda record: record.repo_id == RepoId.parse("a__a"), [_release("a__a", 0)]
        )

    _unit()
    first = path.read_text(encoding="utf-8")
    _unit()

    assert path.read_text(encoding="utf-8") == first


def test_rejects_duplicated_keys(tmp_path: Path) -> None:
    with pytest.raises(ContractViolation, match="duplicated"):
        _writer(tmp_path / "x.csv").overwrite([_release("a__a", 0), _release("a__a", 0)])
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Adapter CSV de escrita, atômico e idempotente, para qualquer schema."""

import csv
import io
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.schema import Schema
from revarq.domain.errors import ContractViolation

__all__ = ["CsvRecordWriter"]

_MAX_REPORTED_KEYS = 5


class CsvRecordWriter[R]:
    def __init__(self, path: Path, schema: Schema[R], file_writer: AtomicFileWriter) -> None:
        self._path = path
        self._schema = schema
        self._file_writer = file_writer
        self._reader = CsvRecordReader(path, schema)

    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        kept = [record for record in self._reader.read_all() if not predicate(record)]
        self._store([*kept, *records])

    def overwrite(self, records: Iterable[R]) -> None:
        self._store(list(records))

    def _store(self, records: list[R]) -> None:
        rows = [self._schema.encode(record) for record in records]
        self._require_unique_keys(rows)
        rows.sort(key=self._schema.key_of)
        self._file_writer.write_text(self._path, self._render(rows))

    def _require_unique_keys(self, rows: list[dict[str, str]]) -> None:
        counts = Counter(self._schema.key_of(row) for row in rows)
        duplicated = sorted(key for key, count in counts.items() if count > 1)
        if duplicated:
            raise ContractViolation(
                f"{self._path.name}: duplicated keys {duplicated[:_MAX_REPORTED_KEYS]}"
            )

    def _render(self, rows: list[dict[str, str]]) -> str:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=self._schema.header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue()
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 4 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/csv/csv_record_writer.py Codigo/tests/unit/adapters/storage/csv/test_csv_record_writer.py
git commit -m "feat(storage): add idempotent CsvRecordWriter adapter"
```

---

### Task 051: `StorageBackend` e `CsvStorageBackend`

Branch `pipeline/051-csv-storage-backend` · Base `pipeline/050-csv-record-writer` · Título `feat(storage): add StorageBackend protocol and CSV backend`
Resumo: um backend entrega leitor e escritor para qualquer schema e sufixo (`P1`, `consolidado`). Esta tarefa cria o protocolo e o primeiro adapter, o CSV.

**Files:**
- Create: `Codigo/src/revarq/adapters/storage/backend.py`, `Codigo/src/revarq/adapters/storage/csv/csv_storage_backend.py`
- Test: `Codigo/tests/unit/adapters/storage/csv/test_csv_storage_backend.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime
from pathlib import Path

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus


def test_path_follows_folder_and_suffix_convention(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)

    assert backend.path_for(PROGRESS_SCHEMA, "P3") == tmp_path / "logs" / "progresso_P3.csv"


def test_writer_and_reader_share_the_same_file(tmp_path: Path) -> None:
    backend: StorageBackend = CsvStorageBackend(tmp_path)
    record = ProgressRecord(
        stage="collect-prs",
        unit="psf__requests",
        status=ProgressStatus.OK,
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    backend.writer(PROGRESS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PROGRESS_SCHEMA, "P1").read_all() == [record]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar** `backend.py`

```python
"""Backend de storage: fábrica de leitores e escritores por schema."""

from typing import Protocol

from revarq.adapters.storage.schema import Schema
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["StorageBackend"]


class StorageBackend(Protocol):
    def reader[R](self, schema: Schema[R], suffix: str) -> RecordReader[R]: ...

    def writer[R](self, schema: Schema[R], suffix: str) -> RecordWriter[R]: ...
```

`csv/csv_storage_backend.py`:

```python
"""Backend CSV: ``<data_dir>/<pasta>/<schema>_<sufixo>.csv``."""

from pathlib import Path
from typing import Any

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.csv.csv_record_writer import CsvRecordWriter
from revarq.adapters.storage.schema import Schema
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["CsvStorageBackend"]


class CsvStorageBackend:
    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._file_writer = AtomicFileWriter()

    def reader[R](self, schema: Schema[R], suffix: str) -> RecordReader[R]:
        return CsvRecordReader(self.path_for(schema, suffix), schema)

    def writer[R](self, schema: Schema[R], suffix: str) -> RecordWriter[R]:
        return CsvRecordWriter(self.path_for(schema, suffix), schema, self._file_writer)

    def path_for(self, schema: Schema[Any], suffix: str) -> Path:
        return self._data_dir / schema.folder / f"{schema.name}_{suffix}.csv"
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/storage/backend.py Codigo/src/revarq/adapters/storage/csv/csv_storage_backend.py Codigo/tests/unit/adapters/storage/csv/test_csv_storage_backend.py
git commit -m "feat(storage): add StorageBackend protocol and CSV backend"
```

---

### Task 052: `StorageFactory`

Branch `pipeline/052-storage-factory` · Base `pipeline/051-csv-storage-backend` · Título `feat(factories): add StorageFactory strategy registry`
Resumo: escolhe o backend pelo nome configurado (`storage.adapter`). Para adicionar um banco de dados, basta registrar um novo builder aqui.

**Files:**
- Create: `Codigo/src/revarq/factories/storage_factory.py`
- Test: `Codigo/tests/unit/factories/__init__.py` (vazio), `Codigo/tests/unit/factories/test_storage_factory.py`

- [ ] **Step 1: Escrever o teste**

```python
from pathlib import Path

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.domain.errors import ConfigurationError
from revarq.factories.storage_factory import StorageFactory


def test_creates_csv_backend_by_default(tmp_path: Path) -> None:
    assert isinstance(StorageFactory().create("csv", tmp_path), CsvStorageBackend)


def test_unknown_adapter_lists_available_ones(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="available: csv"):
        StorageFactory().create("postgres", tmp_path)


def test_custom_backends_can_be_registered(tmp_path: Path) -> None:
    created: list[Path] = []

    def _build(data_dir: Path) -> StorageBackend:
        created.append(data_dir)
        return CsvStorageBackend(data_dir)

    factory = StorageFactory({"memory": _build})

    factory.create("memory", tmp_path)

    assert created == [tmp_path]
    assert factory.available == ("memory",)
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Escolhe o backend de storage pelo nome configurado (strategy + factory)."""

from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.domain.errors import ConfigurationError

__all__ = ["BackendBuilder", "StorageFactory"]

type BackendBuilder = Callable[[Path], StorageBackend]

_DEFAULT_BACKENDS: Final[Mapping[str, BackendBuilder]] = MappingProxyType(
    {"csv": CsvStorageBackend}
)


class StorageFactory:
    def __init__(self, backends: Mapping[str, BackendBuilder] = _DEFAULT_BACKENDS) -> None:
        self._backends = backends

    @property
    def available(self) -> tuple[str, ...]:
        return tuple(sorted(self._backends))

    def create(self, adapter: str, data_dir: Path) -> StorageBackend:
        builder = self._backends.get(adapter)
        if builder is None:
            raise ConfigurationError(
                f"unknown storage adapter {adapter!r}; available: {', '.join(self.available)}"
            )
        return builder(data_dir)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 3 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/factories/storage_factory.py Codigo/tests/unit/factories
git commit -m "feat(factories): add StorageFactory strategy registry"
```

---

### Task 053: Fake `InMemoryRecords`

Branch `pipeline/053-fake-in-memory-records` · Base `pipeline/052-storage-factory` · Título `test: add InMemoryRecords storage fake`
Resumo: fake das portas de storage, reaproveitado por todos os testes de casos de uso.

**Files:**
- Create: `Codigo/tests/fakes/__init__.py` (vazio), `Codigo/tests/fakes/in_memory_records.py`
- Test: `Codigo/tests/unit/fakes/__init__.py` (vazio), `Codigo/tests/unit/fakes/test_in_memory_records.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.ports.storage import RecordReader, RecordWriter
from tests.fakes.in_memory_records import InMemoryRecords


def test_behaves_like_reader_and_writer() -> None:
    records = InMemoryRecords([1, 2, 3])
    reader: RecordReader[int] = records
    writer: RecordWriter[int] = records

    writer.replace_matching(lambda item: item >= 2, [9])

    assert reader.read_all() == [1, 9]


def test_overwrite_replaces_everything() -> None:
    records = InMemoryRecords([1])

    records.overwrite([5, 6])

    assert records.read_all() == [5, 6]


def test_read_all_returns_a_copy() -> None:
    records = InMemoryRecords([1])

    records.read_all().append(2)

    assert records.read_all() == [1]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError: No module named 'tests.fakes'`.

- [ ] **Step 3: Implementar** `Codigo/tests/fakes/in_memory_records.py`

```python
"""Fake em memória das portas RecordReader e RecordWriter."""

from collections.abc import Callable, Iterable

__all__ = ["InMemoryRecords"]


class InMemoryRecords[R]:
    def __init__(self, records: Iterable[R] = ()) -> None:
        self._records: list[R] = list(records)

    def read_all(self) -> list[R]:
        return list(self._records)

    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        kept = [record for record in self._records if not predicate(record)]
        self._records = [*kept, *records]

    def overwrite(self, records: Iterable[R]) -> None:
        self._records = list(records)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 3 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/tests/fakes Codigo/tests/unit/fakes
git commit -m "test: add InMemoryRecords storage fake"
```

---

### Task 054: Portas `Clock` e `Sleeper`

Branch `pipeline/054-clock-ports` · Base `pipeline/053-fake-in-memory-records` · Título `feat(ports): add Clock and Sleeper ports`
Resumo: o tempo atual e a espera ficam atrás de portas, para testar rate limit, retry e checkpoint sem `sleep` real.

**Files:**
- Create: `Codigo/src/revarq/ports/clock.py`
- Test: `Codigo/tests/unit/ports/test_clock.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

from revarq.ports.clock import Clock, Sleeper


class _FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC)


class _RecordingSleeper:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.calls.append(seconds)


def test_structural_implementations_satisfy_ports() -> None:
    clock: Clock = _FixedClock()
    sleeper: Sleeper = _RecordingSleeper()

    sleeper.sleep(1.5)

    assert clock.now().year == 2026
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Portas de tempo: relógio e espera."""

from datetime import datetime
from typing import Protocol

__all__ = ["Clock", "Sleeper"]


class Clock(Protocol):
    def now(self) -> datetime:
        """Instante atual, sempre com fuso UTC."""
        ...


class Sleeper(Protocol):
    def sleep(self, seconds: float) -> None: ...
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/ports/clock.py Codigo/tests/unit/ports/test_clock.py
git commit -m "feat(ports): add Clock and Sleeper ports"
```

---

### Task 055: `SystemClock` e `SystemSleeper`

Branch `pipeline/055-system-clock` · Base `pipeline/054-clock-ports` · Título `feat(system): add SystemClock and SystemSleeper adapters`
Resumo: implementações reais das portas de tempo.

**Files:**
- Create: `Codigo/src/revarq/adapters/system/__init__.py` (`__all__: list[str] = []`), `Codigo/src/revarq/adapters/system/system_clock.py`, `Codigo/src/revarq/adapters/system/system_sleeper.py`
- Test: `Codigo/tests/unit/adapters/system/__init__.py` (vazio), `Codigo/tests/unit/adapters/system/test_system_time.py`

- [ ] **Step 1: Escrever o teste**

```python
import time
from datetime import UTC

import pytest

from revarq.adapters.system.system_clock import SystemClock
from revarq.adapters.system.system_sleeper import SystemSleeper


def test_clock_returns_utc_now() -> None:
    assert SystemClock().now().tzinfo is UTC


def test_sleeper_delegates_to_time_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[float] = []
    monkeypatch.setattr(time, "sleep", calls.append)

    SystemSleeper().sleep(2.5)

    assert calls == [2.5]


def test_sleeper_ignores_non_positive_durations(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[float] = []
    monkeypatch.setattr(time, "sleep", calls.append)

    SystemSleeper().sleep(-1)

    assert calls == []
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar** `system_clock.py`

```python
"""Relógio real em UTC."""

from datetime import UTC, datetime

__all__ = ["SystemClock"]


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)
```

`system_sleeper.py`:

```python
"""Espera real."""

import time

__all__ = ["SystemSleeper"]


class SystemSleeper:
    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 3 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/system Codigo/tests/unit/adapters/system
git commit -m "feat(system): add SystemClock and SystemSleeper adapters"
```

---

### Task 056: Fakes `FakeClock` e `FakeSleeper`

Branch `pipeline/056-fake-clock` · Base `pipeline/055-system-clock` · Título `test: add FakeClock and FakeSleeper`
Resumo: relógio controlável. O sleeper fake avança o relógio e registra cada espera.

**Files:**
- Create: `Codigo/tests/fakes/fake_clock.py`
- Test: `Codigo/tests/unit/fakes/test_fake_clock.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime, timedelta

from revarq.ports.clock import Clock, Sleeper
from tests.fakes.fake_clock import FakeClock, FakeSleeper


def test_clock_starts_at_given_instant_and_advances() -> None:
    start = datetime(2026, 3, 1, tzinfo=UTC)
    clock = FakeClock(start)
    port: Clock = clock

    clock.advance(60)

    assert port.now() == start + timedelta(seconds=60)


def test_sleeper_records_and_advances_clock() -> None:
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    port: Sleeper = sleeper
    before = clock.now()

    port.sleep(30)

    assert clock.now() - before == timedelta(seconds=30)
    assert sleeper.sleeps == [30]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Relógio e espera controláveis para testes."""

from datetime import UTC, datetime, timedelta
from typing import Final

__all__ = ["FakeClock", "FakeSleeper"]

_DEFAULT_START: Final = datetime(2026, 1, 1, tzinfo=UTC)


class FakeClock:
    def __init__(self, start: datetime = _DEFAULT_START) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)


class FakeSleeper:
    def __init__(self, clock: FakeClock) -> None:
        self._clock = clock
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self._clock.advance(seconds)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/tests/fakes/fake_clock.py Codigo/tests/unit/fakes/test_fake_clock.py
git commit -m "test: add FakeClock and FakeSleeper"
```

---

### Task 057: Porta `RunLogger`

Branch `pipeline/057-run-logger-port` · Base `pipeline/056-fake-clock` · Título `feat(ports): add RunLogger port`
Resumo: registro de eventos (sorteios, falhas e motivos) em `logs/`.

**Files:**
- Create: `Codigo/src/revarq/ports/run_logger.py`
- Test: `Codigo/tests/unit/ports/test_run_logger.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.ports.run_logger import RunLogger


class _ListLogger:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def info(self, message: str) -> None:
        self.lines.append(message)

    def failure(self, unit: str, reason: str) -> None:
        self.lines.append(f"{unit}: {reason}")


def test_structural_implementation_satisfies_port() -> None:
    logger: RunLogger = _ListLogger()

    logger.info("seed 42")
    logger.failure("psf__requests", "HTTP 404")
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Porta de registro de eventos de uma execução."""

from typing import Protocol

__all__ = ["RunLogger"]


class RunLogger(Protocol):
    def info(self, message: str) -> None: ...

    def failure(self, unit: str, reason: str) -> None: ...
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/ports/run_logger.py Codigo/tests/unit/ports/test_run_logger.py
git commit -m "feat(ports): add RunLogger port"
```

---

### Task 058: `FileRunLogger`

Branch `pipeline/058-file-run-logger` · Base `pipeline/057-run-logger-port` · Título `feat(logging): add FileRunLogger adapter`
Resumo: grava uma linha por evento, com timestamp UTC, num arquivo de `logs/`.

**Files:**
- Create: `Codigo/src/revarq/adapters/run_logging/__init__.py` (`__all__: list[str] = []`), `Codigo/src/revarq/adapters/run_logging/file_run_logger.py`
- Test: `Codigo/tests/unit/adapters/run_logging/__init__.py` (vazio), `Codigo/tests/unit/adapters/run_logging/test_file_run_logger.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime
from pathlib import Path

from revarq.adapters.run_logging.file_run_logger import FileRunLogger
from tests.fakes.fake_clock import FakeClock


def test_appends_timestamped_lines(tmp_path: Path) -> None:
    path = tmp_path / "logs" / "collect-prs_P1.log"
    logger = FileRunLogger(path, FakeClock(datetime(2026, 1, 1, 12, tzinfo=UTC)))

    logger.info("sampled 20 PRs with seed 42")
    logger.failure("psf__requests", "HTTP 404")

    assert path.read_text(encoding="utf-8").splitlines() == [
        "2026-01-01T12:00:00Z INFO sampled 20 PRs with seed 42",
        "2026-01-01T12:00:00Z FAILURE psf__requests: HTTP 404",
    ]


def test_keeps_previous_lines(tmp_path: Path) -> None:
    path = tmp_path / "run.log"
    path.write_text("old\n", encoding="utf-8")

    FileRunLogger(path, FakeClock()).info("new")

    assert path.read_text(encoding="utf-8").splitlines()[0] == "old"
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Logger de execução que grava em arquivo de texto."""

from pathlib import Path

from revarq.domain.models.timestamps import to_utc_iso
from revarq.ports.clock import Clock

__all__ = ["FileRunLogger"]


class FileRunLogger:
    def __init__(self, path: Path, clock: Clock) -> None:
        self._path = path
        self._clock = clock

    def info(self, message: str) -> None:
        self._append("INFO", message)

    def failure(self, unit: str, reason: str) -> None:
        self._append("FAILURE", f"{unit}: {reason}")

    def _append(self, level: str, message: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(f"{to_utc_iso(self._clock.now())} {level} {message}\n")
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/run_logging Codigo/tests/unit/adapters/run_logging
git commit -m "feat(logging): add FileRunLogger adapter"
```

---

### Task 059: Fake `FakeRunLogger`

Branch `pipeline/059-fake-run-logger` · Base `pipeline/058-file-run-logger` · Título `test: add FakeRunLogger`
Resumo: logger em memória para conferir eventos nos testes.

**Files:**
- Create: `Codigo/tests/fakes/fake_run_logger.py`
- Test: `Codigo/tests/unit/fakes/test_fake_run_logger.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.ports.run_logger import RunLogger
from tests.fakes.fake_run_logger import FakeRunLogger


def test_collects_infos_and_failures() -> None:
    fake = FakeRunLogger()
    logger: RunLogger = fake

    logger.info("seed 42")
    logger.failure("psf__requests", "HTTP 404")

    assert fake.infos == ["seed 42"]
    assert fake.failures == [("psf__requests", "HTTP 404")]
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Logger em memória para testes."""

__all__ = ["FakeRunLogger"]


class FakeRunLogger:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.failures: list[tuple[str, str]] = []

    def info(self, message: str) -> None:
        self.infos.append(message)

    def failure(self, unit: str, reason: str) -> None:
        self.failures.append((unit, reason))
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/tests/fakes/fake_run_logger.py Codigo/tests/unit/fakes/test_fake_run_logger.py
git commit -m "test: add FakeRunLogger"
```

---

### Task 060: Porta `ProgressStore`

Branch `pipeline/060-progress-store-port` · Base `pipeline/059-fake-run-logger` · Título `feat(ports): add ProgressStore port`
Resumo: consulta e marca o status `(etapa, unidade)` do checkpoint.

**Files:**
- Create: `Codigo/src/revarq/ports/progress_store.py`
- Test: `Codigo/tests/unit/ports/test_progress_store.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.progress_store import ProgressStore


class _DictProgress:
    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], ProgressStatus] = {}

    def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
        return self.entries.get((stage, unit))

    def mark(
        self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
    ) -> None:
        self.entries[(stage, unit)] = status


def test_structural_implementation_satisfies_port() -> None:
    progress: ProgressStore = _DictProgress()

    progress.mark("collect-prs", "psf__requests", ProgressStatus.OK)

    assert progress.status_of("collect-prs", "psf__requests") is ProgressStatus.OK
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Porta do checkpoint de unidades de trabalho."""

from typing import Protocol

from revarq.domain.models.progress_status import ProgressStatus

__all__ = ["ProgressStore"]


class ProgressStore(Protocol):
    def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
        """Status registrado da unidade, ou ``None`` se ela nunca rodou."""
        ...

    def mark(
        self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
    ) -> None: ...
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/ports/progress_store.py Codigo/tests/unit/ports/test_progress_store.py
git commit -m "feat(ports): add ProgressStore port"
```

---

### Task 061: `RecordProgressStore`

Branch `pipeline/061-record-progress-store` · Base `pipeline/060-progress-store-port` · Título `feat(progress): add RecordProgressStore over storage ports`
Resumo: o checkpoint reaproveita a porta de storage. Funciona com CSV hoje e com qualquer backend futuro.

**Files:**
- Create: `Codigo/src/revarq/adapters/progress/__init__.py` (`__all__: list[str] = []`), `Codigo/src/revarq/adapters/progress/record_progress_store.py`
- Test: `Codigo/tests/unit/adapters/progress/__init__.py` (vazio), `Codigo/tests/unit/adapters/progress/test_record_progress_store.py`

- [ ] **Step 1: Escrever o teste**

```python
from datetime import UTC, datetime

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.fake_clock import FakeClock
from tests.fakes.in_memory_records import InMemoryRecords

_NOW = datetime(2026, 2, 1, tzinfo=UTC)


def _store(records: InMemoryRecords[ProgressRecord]) -> RecordProgressStore:
    return RecordProgressStore(records, records, FakeClock(_NOW))


def test_unknown_unit_has_no_status() -> None:
    assert _store(InMemoryRecords()).status_of("collect-prs", "psf__requests") is None


def test_mark_then_read_status() -> None:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    store = _store(records)

    store.mark("collect-prs", "psf__requests", ProgressStatus.FAILURE, "HTTP 502")

    assert store.status_of("collect-prs", "psf__requests") is ProgressStatus.FAILURE
    assert records.read_all() == [
        ProgressRecord("collect-prs", "psf__requests", ProgressStatus.FAILURE, _NOW, "HTTP 502")
    ]


def test_marking_again_replaces_previous_entry() -> None:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    store = _store(records)

    store.mark("collect-prs", "psf__requests", ProgressStatus.FAILURE, "HTTP 502")
    store.mark("collect-prs", "psf__requests", ProgressStatus.OK)

    assert [record.status for record in records.read_all()] == [ProgressStatus.OK]


def test_units_are_scoped_by_stage() -> None:
    store = _store(InMemoryRecords())

    store.mark("collect-prs", "psf__requests", ProgressStatus.OK)

    assert store.status_of("collect-releases", "psf__requests") is None
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Checkpoint persistido através das portas de storage."""

from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.clock import Clock
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["RecordProgressStore"]


class RecordProgressStore:
    def __init__(
        self,
        reader: RecordReader[ProgressRecord],
        writer: RecordWriter[ProgressRecord],
        clock: Clock,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._clock = clock

    def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
        record = self._find(stage, unit)
        return None if record is None else record.status

    def mark(
        self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
    ) -> None:
        entry = ProgressRecord(stage, unit, status, self._clock.now(), reason)
        self._writer.replace_matching(lambda record: _is_unit(record, stage, unit), [entry])

    def _find(self, stage: str, unit: str) -> ProgressRecord | None:
        matches = (record for record in self._reader.read_all() if _is_unit(record, stage, unit))
        return next(matches, None)


def _is_unit(record: ProgressRecord, stage: str, unit: str) -> bool:
    return record.stage == stage and record.unit == unit
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 4 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/adapters/progress Codigo/tests/unit/adapters/progress
git commit -m "feat(progress): add RecordProgressStore over storage ports"
```

---

### Task 062: Políticas de retomada (`SkipPolicy`)

Branch `pipeline/062-skip-policy` · Base `pipeline/061-record-progress-store` · Título `feat(application): add resume and force skip policies`
Resumo: strategy que decide se uma unidade já concluída é pulada (retomada, o padrão) ou refeita (`--force`). Assim o executor não precisa de flag booleana.

**Files:**
- Create: `Codigo/src/revarq/application/skip_policy.py`
- Test: `Codigo/tests/unit/application/__init__.py` (vazio), `Codigo/tests/unit/application/test_skip_policy.py`

- [ ] **Step 1: Escrever o teste**

```python
from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.skip_policy import SkipCompletedUnits, SkipNothing, SkipPolicy
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.fake_clock import FakeClock
from tests.fakes.in_memory_records import InMemoryRecords


def _progress() -> RecordProgressStore:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    return RecordProgressStore(records, records, FakeClock())


def test_resume_policy_skips_only_completed_units() -> None:
    progress = _progress()
    progress.mark("stage", "done", ProgressStatus.OK)
    progress.mark("stage", "broken", ProgressStatus.FAILURE, "boom")
    policy: SkipPolicy = SkipCompletedUnits(progress)

    assert policy.should_skip("stage", "done") is True
    assert policy.should_skip("stage", "broken") is False
    assert policy.should_skip("stage", "new") is False


def test_force_policy_never_skips() -> None:
    policy: SkipPolicy = SkipNothing()

    assert policy.should_skip("stage", "done") is False
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Estratégias de retomada: pular unidades concluídas ou refazer todas."""

from typing import Protocol

from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.progress_store import ProgressStore

__all__ = ["SkipCompletedUnits", "SkipNothing", "SkipPolicy"]


class SkipPolicy(Protocol):
    def should_skip(self, stage: str, unit: str) -> bool: ...


class SkipCompletedUnits:
    """Padrão: retoma de onde parou, pulando unidades com status ``ok``."""

    def __init__(self, progress: ProgressStore) -> None:
        self._progress = progress

    def should_skip(self, stage: str, unit: str) -> bool:
        return self._progress.status_of(stage, unit) is ProgressStatus.OK


class SkipNothing:
    """Usada com ``--force``: refaz todas as unidades selecionadas."""

    def should_skip(self, stage: str, unit: str) -> bool:
        return False
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 2 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/application/skip_policy.py Codigo/tests/unit/application
git commit -m "feat(application): add resume and force skip policies"
```

---

### Task 063: `UnitOfWorkRunner`

Branch `pipeline/063-unit-of-work-runner` · Base `pipeline/062-skip-policy` · Título `feat(application): add idempotent UnitOfWorkRunner`
Resumo: executor genérico usado por todas as etapas. Pula o que está concluído, isola falhas por unidade, registra o checkpoint e deixa passar `ContractViolation` e interrupções.

**Files:**
- Create: `Codigo/src/revarq/application/unit_of_work.py`
- Test: `Codigo/tests/unit/application/test_unit_of_work.py`

- [ ] **Step 1: Escrever o teste**

```python
import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.skip_policy import SkipCompletedUnits, SkipNothing, SkipPolicy
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation, PermanentError, TransientError
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords

_STAGE = "collect-prs"


class _Harness:
    def __init__(self) -> None:
        records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(records, records, FakeClock())
        self.logger = FakeRunLogger()
        self.executed: list[str] = []

    def runner(self, policy: SkipPolicy | None = None) -> UnitOfWorkRunner:
        chosen = policy if policy is not None else SkipCompletedUnits(self.progress)
        return UnitOfWorkRunner(_STAGE, self.progress, chosen, self.logger)

    def work(self, unit: str) -> None:
        self.executed.append(unit)
        if unit == "transient":
            raise TransientError("HTTP 502")
        if unit == "permanent":
            raise PermanentError("HTTP 404")


def test_runs_pending_units_and_marks_them_ok() -> None:
    harness = _Harness()

    summary = harness.runner().run(["a", "b"], harness.work)

    assert summary == RunSummary(completed=("a", "b"), skipped=(), failed=())
    assert harness.progress.status_of(_STAGE, "a") is ProgressStatus.OK


def test_skips_units_already_completed() -> None:
    harness = _Harness()
    harness.progress.mark(_STAGE, "a", ProgressStatus.OK)

    summary = harness.runner().run(["a", "b"], harness.work)

    assert harness.executed == ["b"]
    assert summary.skipped == ("a",)


def test_failures_are_isolated_recorded_and_logged() -> None:
    harness = _Harness()

    summary = harness.runner().run(["transient", "permanent", "ok"], harness.work)

    assert summary.failed == ("transient", "permanent")
    assert summary.completed == ("ok",)
    assert summary.has_failures is True
    assert harness.progress.status_of(_STAGE, "permanent") is ProgressStatus.FAILURE
    assert harness.logger.failures == [("transient", "HTTP 502"), ("permanent", "HTTP 404")]


def test_failed_units_are_retried_on_next_run() -> None:
    harness = _Harness()
    harness.progress.mark(_STAGE, "a", ProgressStatus.FAILURE, "boom")

    summary = harness.runner().run(["a"], harness.work)

    assert summary.completed == ("a",)


def test_force_policy_reruns_completed_units() -> None:
    harness = _Harness()
    harness.progress.mark(_STAGE, "a", ProgressStatus.OK)

    harness.runner(SkipNothing()).run(["a"], harness.work)

    assert harness.executed == ["a"]


def test_contract_violation_aborts_the_stage() -> None:
    harness = _Harness()

    def _broken(unit: str) -> None:
        raise ContractViolation("bad data")

    with pytest.raises(ContractViolation):
        harness.runner().run(["a"], _broken)


def test_interruption_leaves_unit_unmarked() -> None:
    harness = _Harness()

    def _interrupted(unit: str) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        harness.runner().run(["a"], _interrupted)

    assert harness.progress.status_of(_STAGE, "a") is None
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Executor idempotente de unidades de trabalho, com checkpoint por unidade."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from revarq.application.skip_policy import SkipPolicy
from revarq.domain.errors import PermanentError, TransientError
from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger

__all__ = ["RunSummary", "UnitOfWorkRunner"]


@dataclass(frozen=True, slots=True)
class RunSummary:
    completed: tuple[str, ...]
    skipped: tuple[str, ...]
    failed: tuple[str, ...]

    @property
    def has_failures(self) -> bool:
        return bool(self.failed)


class UnitOfWorkRunner:
    def __init__(
        self,
        stage: str,
        progress: ProgressStore,
        skip_policy: SkipPolicy,
        logger: RunLogger,
    ) -> None:
        self._stage = stage
        self._progress = progress
        self._skip_policy = skip_policy
        self._logger = logger

    def run(self, units: Iterable[str], work: Callable[[str], None]) -> RunSummary:
        completed: list[str] = []
        skipped: list[str] = []
        failed: list[str] = []
        for unit in units:
            if self._skip_policy.should_skip(self._stage, unit):
                skipped.append(unit)
            elif self._execute(unit, work):
                completed.append(unit)
            else:
                failed.append(unit)
        return RunSummary(tuple(completed), tuple(skipped), tuple(failed))

    def _execute(self, unit: str, work: Callable[[str], None]) -> bool:
        try:
            work(unit)
        except (TransientError, PermanentError) as error:
            self._record_failure(unit, str(error))
            return False
        self._progress.mark(self._stage, unit, ProgressStatus.OK)
        return True

    def _record_failure(self, unit: str, reason: str) -> None:
        self._progress.mark(self._stage, unit, ProgressStatus.FAILURE, reason)
        self._logger.failure(unit, reason)
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 7 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/application/unit_of_work.py Codigo/tests/unit/application/test_unit_of_work.py
git commit -m "feat(application): add idempotent UnitOfWorkRunner"
```

---

### Task 064: `TomlSection`

Branch `pipeline/064-toml-section` · Base `pipeline/063-unit-of-work-runner` · Título `feat(config): add typed TomlSection reader`
Resumo: leitor tipado de TOML. Cada getter valida o tipo e informa o caminho completo da chave no erro (ex.: `github.strategies.releases`).

**Files:**
- Create: `Codigo/src/revarq/config/toml_section.py`
- Test: `Codigo/tests/unit/config/__init__.py` (vazio), `Codigo/tests/unit/config/test_toml_section.py`

- [ ] **Step 1: Escrever o teste**

```python
from pathlib import Path

import pytest

from revarq.config.toml_section import TomlSection
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member


def _section() -> TomlSection:
    return TomlSection(
        "",
        {
            "run": {"member": "P2", "seed": 42, "ratio": 0.5, "flag": True},
            "bots": {"extra_logins": ["dependabot", "renovate"]},
        },
    )


def test_reads_typed_values() -> None:
    run = _section().section("run")

    assert run.string("member") == "P2"
    assert run.integer("seed") == 42
    assert run.number("ratio") == 0.5
    assert run.number("seed") == 42.0
    assert run.choice("member", Member) is Member.P2
    assert _section().section("bots").string_list("extra_logins") == ("dependabot", "renovate")


def test_has_reports_presence() -> None:
    assert _section().has("run") is True
    assert _section().has("github") is False


def test_missing_key_reports_full_path() -> None:
    with pytest.raises(ConfigurationError, match=r"run\.data_dir"):
        _section().section("run").string("data_dir")


@pytest.mark.parametrize(
    ("getter", "key"),
    [("string", "seed"), ("integer", "flag"), ("number", "flag"), ("integer", "member")],
)
def test_wrong_type_is_rejected(getter: str, key: str) -> None:
    run = _section().section("run")

    with pytest.raises(ConfigurationError, match=rf"run\.{key}"):
        getattr(run, getter)(key)


def test_string_list_rejects_non_strings() -> None:
    section = TomlSection("bots", {"extra_logins": ["ok", 3]})

    with pytest.raises(ConfigurationError, match=r"bots\.extra_logins"):
        section.string_list("extra_logins")


def test_choice_lists_allowed_values() -> None:
    section = TomlSection("run", {"member": "P9"})

    with pytest.raises(ConfigurationError, match="P1, P2, P3, P4, P5, P6"):
        section.choice("member", Member)


def test_load_reads_file(tmp_path: Path) -> None:
    path = tmp_path / "revarq.toml"
    path.write_text('[run]\nmember = "P1"\n', encoding="utf-8")

    assert TomlSection.load(path).section("run").string("member") == "P1"


def test_load_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="not found"):
        TomlSection.load(tmp_path / "missing.toml")


def test_load_reports_invalid_toml(tmp_path: Path) -> None:
    path = tmp_path / "revarq.toml"
    path.write_text("[run\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="invalid TOML"):
        TomlSection.load(path)
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar**

```python
"""Leitura tipada de seções TOML, com erros que apontam a chave exata."""

import tomllib
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import Self

from revarq.domain.errors import ConfigurationError

__all__ = ["TomlSection"]


class TomlSection:
    def __init__(self, path: str, values: Mapping[str, object]) -> None:
        self._path = path
        self._values = values

    @classmethod
    def load(cls, file: Path) -> Self:
        try:
            with file.open("rb") as handle:
                values = tomllib.load(handle)
        except FileNotFoundError as error:
            raise ConfigurationError(f"configuration file not found: {file}") from error
        except tomllib.TOMLDecodeError as error:
            raise ConfigurationError(f"invalid TOML in {file}: {error}") from error
        return cls("", values)

    def has(self, key: str) -> bool:
        return key in self._values

    def section(self, key: str) -> Self:
        value = self._require(key)
        if not isinstance(value, dict):
            raise self._type_error(key, "a table")
        return type(self)(self._qualified(key), value)

    def string(self, key: str) -> str:
        value = self._require(key)
        if not isinstance(value, str):
            raise self._type_error(key, "a string")
        return value

    def integer(self, key: str) -> int:
        value = self._require(key)
        if isinstance(value, bool) or not isinstance(value, int):
            raise self._type_error(key, "an integer")
        return value

    def number(self, key: str) -> float:
        value = self._require(key)
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise self._type_error(key, "a number")
        return float(value)

    def string_list(self, key: str) -> tuple[str, ...]:
        value = self._require(key)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise self._type_error(key, "a list of strings")
        return tuple(value)

    def choice[E: StrEnum](self, key: str, enum_type: type[E]) -> E:
        raw = self.string(key)
        try:
            return enum_type(raw)
        except ValueError as error:
            allowed = ", ".join(member.value for member in enum_type)
            raise ConfigurationError(
                f"{self._qualified(key)} must be one of: {allowed}"
            ) from error

    def _require(self, key: str) -> object:
        if key not in self._values:
            raise ConfigurationError(f"missing configuration key: {self._qualified(key)}")
        return self._values[key]

    def _qualified(self, key: str) -> str:
        return f"{self._path}.{key}" if self._path else key

    def _type_error(self, key: str, expected: str) -> ConfigurationError:
        return ConfigurationError(f"{self._qualified(key)} must be {expected}")
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 12 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/config/toml_section.py Codigo/tests/unit/config
git commit -m "feat(config): add typed TomlSection reader"
```

---

### Task 065: `AppConfig` e `load_config`

Branch `pipeline/065-app-config` · Base `pipeline/064-toml-section` · Título `feat(config): load run and storage sections`
Resumo: carrega `[run]` (integrante, pasta de dados relativa ao arquivo de config, semente) e `[storage]` (adapter). Os próximos planos acrescentam as outras seções.

**Files:**
- Create: `Codigo/src/revarq/config/app_config.py`, `Codigo/src/revarq/config/loader.py`
- Test: `Codigo/tests/unit/config/test_loader.py`

- [ ] **Step 1: Escrever o teste**

```python
from pathlib import Path

import pytest

from revarq.config.app_config import AppConfig, RunConfig, StorageConfig
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member

_VALID = """
[run]
member = "P3"
data_dir = "../dados"
seed = 42

[storage]
adapter = "csv"
"""


def _write(tmp_path: Path, content: str) -> Path:
    config_dir = tmp_path / "Codigo"
    config_dir.mkdir()
    path = config_dir / "revarq.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_run_and_storage_sections(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config == AppConfig(
        run=RunConfig(member=Member.P3, data_dir=(tmp_path / "dados").resolve(), seed=42),
        storage=StorageConfig(adapter="csv"),
    )


def test_data_dir_is_relative_to_config_file(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config.run.data_dir.is_absolute()
    assert config.run.data_dir.name == "dados"


def test_invalid_member_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"run\.member"):
        load_config(_write(tmp_path, _VALID.replace('"P3"', '"P7"')))


def test_missing_storage_section_is_reported(tmp_path: Path) -> None:
    content = _VALID.split("[storage]")[0]

    with pytest.raises(ConfigurationError, match="storage"):
        load_config(_write(tmp_path, content))
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ModuleNotFoundError`.

- [ ] **Step 3: Implementar** `app_config.py`

```python
"""Configuração tipada do pipeline."""

from dataclasses import dataclass
from pathlib import Path

from revarq.domain.models.member import Member

__all__ = ["AppConfig", "RunConfig", "StorageConfig"]


@dataclass(frozen=True, slots=True)
class RunConfig:
    member: Member
    data_dir: Path
    seed: int


@dataclass(frozen=True, slots=True)
class StorageConfig:
    adapter: str


@dataclass(frozen=True, slots=True)
class AppConfig:
    run: RunConfig
    storage: StorageConfig
```

`loader.py`:

```python
"""Carrega ``revarq.toml`` para ``AppConfig``."""

from pathlib import Path

from revarq.config.app_config import AppConfig, RunConfig, StorageConfig
from revarq.config.toml_section import TomlSection
from revarq.domain.models.member import Member

__all__ = ["load_config"]


def load_config(path: Path) -> AppConfig:
    root = TomlSection.load(path)
    return AppConfig(
        run=_parse_run(root.section("run"), path.parent),
        storage=_parse_storage(root.section("storage")),
    )


def _parse_run(section: TomlSection, base_dir: Path) -> RunConfig:
    return RunConfig(
        member=section.choice("member", Member),
        data_dir=(base_dir / section.string("data_dir")).resolve(),
        seed=section.integer("seed"),
    )


def _parse_storage(section: TomlSection) -> StorageConfig:
    return StorageConfig(adapter=section.string("adapter"))
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 4 passed.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/src/revarq/config/app_config.py Codigo/src/revarq/config/loader.py Codigo/tests/unit/config/test_loader.py
git commit -m "feat(config): load run and storage sections"
```

---

### Task 066: `revarq.example.toml`

Branch `pipeline/066-example-config` · Base `pipeline/065-app-config` · Título `chore(config): add example configuration file`
Resumo: config de exemplo versionada. Cada integrante copia para `revarq.toml` (ignorado pelo git) e ajusta `member`. Um teste garante que o exemplo sempre carrega.

**Files:**
- Create: `Codigo/revarq.example.toml`
- Test: `Codigo/tests/unit/config/test_example_config.py`

- [ ] **Step 1: Escrever o teste**

```python
from pathlib import Path

from revarq.config.loader import load_config
from revarq.domain.models.member import Member

_EXAMPLE = Path(__file__).resolve().parents[3] / "revarq.example.toml"


def test_example_config_is_valid() -> None:
    config = load_config(_EXAMPLE)

    assert config.run.member is Member.P1
    assert config.run.seed == 42
    assert config.storage.adapter == "csv"
```

- [ ] **Step 2: Rodar e ver falhar.** Expected: `ConfigurationError: configuration file not found`.

- [ ] **Step 3: Criar `Codigo/revarq.example.toml`**

```toml
# Copie para revarq.toml (ignorado pelo git) e ajuste "member".

[run]
member = "P1"            # P1 a P6
data_dir = "../dados"    # relativo a este arquivo
seed = 42                # semente de todos os sorteios

[storage]
adapter = "csv"          # backends disponíveis: csv
```

- [ ] **Step 4: Rodar e ver passar.** Expected: 1 passed. Rodar também a verificação completa com cobertura:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest --cov=revarq --cov-fail-under=90
```
Expected: tudo verde, cobertura ≥ 90%.

- [ ] **Step 5: Commit e publicação** (procedimento padrão)

```bash
git add Codigo/revarq.example.toml Codigo/tests/unit/config/test_example_config.py
git commit -m "chore(config): add example configuration file"
```

---

## Ao final do Plano 1

- 66 PRs empilhados, de `pipeline/001-scaffold` a `pipeline/066-example-config`, todos com CI verde.
- Próximo passo: escrever o **Plano 2 (Domínio)** a partir do código real, seguindo o roadmap.
