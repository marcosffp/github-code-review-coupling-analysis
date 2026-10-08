"""A história sintética dos dois repositórios do teste ponta a ponta da medição.

Cada repositório tem um commit base e 21 PRs; o PR ``n`` é o commit ``n`` (o pai é o commit
anterior). Quatro janelas fixas de 30 dias terminando em 2024-03-31: W1 tem os PRs 1 a 4, W2 os
PRs 5 a 10, W3 os PRs 11 a 14 e W4 os PRs 15 a 21. As respostas esperadas de cada PR, calculadas
à mão, ficam no próprio teste (``tests/e2e/test_measurement_stages.py``), não aqui.

Python (pacote ``pyapp`` em ``src/pyapp``): módulos ``core`` (arquivos soltos), ``pyapp.api``,
``pyapp.db`` e ``pyapp.cache`` (criado pelo PR 12). TypeScript (workspace ``tsapp``): pacotes
``packages/core``, ``packages/ui`` e ``packages/cache`` (criado pelo PR 12).
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.file_status import FileStatus

__all__ = [
    "GENERATED_FILES",
    "MERGE_DATES",
    "PY_BASE",
    "PY_STEPS",
    "RELEASE_AFTER",
    "TS_BASE",
    "TS_STEPS",
    "Step",
]

GENERATED_FILES: Final = 100

MERGE_DATES: Final[dict[int, datetime]] = {
    number: datetime(year, month, day, 12, tzinfo=UTC)
    for number, (year, month, day) in enumerate(
        (
            (2023, 12, 10),
            (2023, 12, 14),
            (2023, 12, 20),
            (2023, 12, 28),
            (2024, 1, 6),
            (2024, 1, 10),
            (2024, 1, 15),
            (2024, 1, 19),
            (2024, 1, 25),
            (2024, 1, 31),
            (2024, 2, 5),
            (2024, 2, 13),
            (2024, 2, 21),
            (2024, 2, 27),
            (2024, 3, 5),
            (2024, 3, 10),
            (2024, 3, 15),
            (2024, 3, 20),
            (2024, 3, 25),
            (2024, 3, 28),
            (2024, 3, 31),
        ),
        start=1,
    )
}
"""Data de merge de cada PR (as mesmas nos dois repositórios)."""

RELEASE_AFTER: Final[tuple[tuple[str, int, datetime], ...]] = (
    ("v1.0.0", 0, datetime(2023, 12, 4, 12, tzinfo=UTC)),
    ("v1.1.0", 4, datetime(2023, 12, 30, 12, tzinfo=UTC)),
    ("v1.2.0", 7, datetime(2024, 1, 16, 12, tzinfo=UTC)),
    ("v1.3.0", 12, datetime(2024, 2, 14, 12, tzinfo=UTC)),
    ("v1.4.0", 17, datetime(2024, 3, 16, 12, tzinfo=UTC)),
    ("v1.5.0", 21, datetime(2024, 3, 31, 18, tzinfo=UTC)),
)
"""Releases estáveis: nome, número do PR cujo commit é a release (0 = commit base) e data."""

type Contents = dict[str, str | None]


@dataclass(frozen=True, slots=True)
class Step:
    """Um PR: o que o commit escreve (``None`` apaga) e a lista de arquivos alterados do PR."""

    changes: Contents
    files: tuple[ChangedFile, ...]


def _file(
    path: str, status: FileStatus = FileStatus.MODIFIED, *, was: str | None = None
) -> ChangedFile:
    return ChangedFile(path, 1, 0, status, was)


def _generated(directory: str, extension: str, first: str, second: str) -> Step:
    """O PR grande: cem arquivos novos; o primeiro e o segundo têm um import cada."""
    changes: Contents = {}
    for index in range(GENERATED_FILES):
        text = {0: first, 1: second}.get(index, "")
        changes[f"{directory}/gen_{index:03d}{extension}"] = text
    files = tuple(_file(path, FileStatus.ADDED) for path in changes)
    return Step(changes, files)


def _one(path: str, text: str | None, status: FileStatus = FileStatus.MODIFIED) -> Step:
    return Step({path: text}, (_file(path, status),))


# --- Python -------------------------------------------------------------------------------------

_P = "src/pyapp"
_PY_CORE = f"{_P}/core.py"
_PY_VIEWS = f"{_P}/api/views.py"
_PY_MODELS = f"{_P}/db/models.py"
_PY_HELPERS = f"{_P}/db/helpers.py"
_PY_EXTRA = f"{_P}/api/extra.py"
_PY_MORE = f"{_P}/api/more.py"
_PY_STORE = f"{_P}/cache/store.py"
_PY_TEST = "tests/test_core.py"
_PY_EXTRA_TEXT = "from pyapp import core\nfrom pyapp.api import views\n"
_PY_CORE_VIEWS = "from pyapp.api import views\n"

PY_BASE: Final[Contents] = {
    f"{_P}/__init__.py": "",
    _PY_CORE: "",
    f"{_P}/api/__init__.py": "",
    _PY_VIEWS: "",
    f"{_P}/db/__init__.py": "",
    _PY_MODELS: "",
    _PY_HELPERS: "",
    _PY_TEST: "",
}

PY_STEPS: Final[tuple[Step, ...]] = (
    _one(_PY_VIEWS, "from pyapp.db import models\n"),  # 1
    _one(_PY_CORE, "# filler 2\n"),  # 2
    _one(_PY_MODELS, "from pyapp.db import helpers\n"),  # 3
    _one(_PY_HELPERS, "# filler 4\n"),  # 4
    _one(_PY_VIEWS, ""),  # 5
    _one(_PY_EXTRA, _PY_EXTRA_TEXT, FileStatus.ADDED),  # 6
    _one(_PY_TEST, "def test():\n    pass\n"),  # 7
    Step(  # 8
        {_PY_EXTRA: None, _PY_MORE: _PY_EXTRA_TEXT},
        (_file(_PY_MORE, FileStatus.RENAMED, was=_PY_EXTRA),),
    ),
    _one(_PY_MORE, None, FileStatus.REMOVED),  # 9
    _one(_PY_CORE, "# filler 10\n"),  # 10
    Step(  # 11
        {_PY_HELPERS: "from pyapp.db import models\n", _PY_MODELS: ""},
        (_file(_PY_HELPERS), _file(_PY_MODELS)),
    ),
    Step(  # 12
        {f"{_P}/cache/__init__.py": "", _PY_STORE: "from pyapp import core\n"},
        (
            _file(f"{_P}/cache/__init__.py", FileStatus.ADDED),
            _file(_PY_STORE, FileStatus.ADDED),
        ),
    ),
    _one(_PY_CORE, "# filler 13\n"),  # 13
    _one(_PY_VIEWS, "from pyapp.cache import store\n"),  # 14
    _one(_PY_CORE, _PY_CORE_VIEWS),  # 15
    _one(_PY_CORE, f"{_PY_CORE_VIEWS}# filler 16\n"),  # 16
    _one(_PY_VIEWS, "from pyapp.cache import store\nfrom pyapp.db import models\n"),  # 17
    _one(_PY_STORE, ""),  # 18
    _one(_PY_CORE, f"{_PY_CORE_VIEWS}# filler 19\n"),  # 19
    _one(_PY_CORE, f"{_PY_CORE_VIEWS}# filler 20\n"),  # 20
    _generated(  # 21
        f"{_P}/db", ".py", "from pyapp import core\n", "from pyapp.db import models\n"
    ),
)

# --- TypeScript ---------------------------------------------------------------------------------

_C = "packages/core/src"
_U = "packages/ui/src"
_K = "packages/cache/src"
_TS_BUTTON = f"{_U}/button.ts"
_TS_INDEX = f"{_U}/index.ts"
_TS_GRAPH = f"{_C}/graph.ts"
_TS_EXTRA = f"{_U}/extra.ts"
_TS_MORE = f"{_U}/more.ts"
_TS_CACHE = f"{_K}/index.ts"
_TS_TEST = f"{_U}/button.test.ts"
_CORE_IMPORT = "import { a } from '@acme/core';\n"
_TS_EXTRA_TEXT = f"{_CORE_IMPORT}import './button';\n"
_TS_INDEX_14 = "import './button';\nimport { c } from '@acme/cache';\n"


def _manifest(name: str) -> str:
    return json.dumps({"name": name, "main": "src/index.ts"})


TS_BASE: Final[Contents] = {
    "package.json": json.dumps({"name": "tsapp", "workspaces": ["packages/*"]}),
    "packages/core/package.json": _manifest("@acme/core"),
    f"{_C}/index.ts": "export const a = 1;\n",
    _TS_GRAPH: "export const g = 1;\n",
    "packages/ui/package.json": _manifest("@acme/ui"),
    _TS_INDEX: "export const u = 1;\n",
    _TS_BUTTON: "export const b = 1;\n",
    _TS_TEST: "",
}

TS_STEPS: Final[tuple[Step, ...]] = (
    _one(_TS_BUTTON, _CORE_IMPORT),  # 1
    _one(_TS_GRAPH, "export const g = 2;\n"),  # 2
    _one(_TS_BUTTON, f"{_CORE_IMPORT}import './index';\n"),  # 3
    _one(_TS_INDEX, "export const u = 4;\n"),  # 4
    _one(_TS_BUTTON, "import './index';\n"),  # 5
    _one(_TS_EXTRA, _TS_EXTRA_TEXT, FileStatus.ADDED),  # 6
    _one(_TS_TEST, "test('x', () => {});\n"),  # 7
    Step(  # 8
        {_TS_EXTRA: None, _TS_MORE: _TS_EXTRA_TEXT},
        (_file(_TS_MORE, FileStatus.RENAMED, was=_TS_EXTRA),),
    ),
    _one(_TS_MORE, None, FileStatus.REMOVED),  # 9
    _one(_TS_GRAPH, "export const g = 10;\n"),  # 10
    Step(  # 11
        {
            _TS_BUTTON: "export const b = 11;\n",
            _TS_INDEX: "import './button';\nexport const u = 11;\n",
        },
        (_file(_TS_BUTTON), _file(_TS_INDEX)),
    ),
    Step(  # 12
        {"packages/cache/package.json": _manifest("@acme/cache"), _TS_CACHE: _CORE_IMPORT},
        (
            _file("packages/cache/package.json", FileStatus.ADDED),
            _file(_TS_CACHE, FileStatus.ADDED),
        ),
    ),
    _one(_TS_GRAPH, "export const g = 13;\n"),  # 13
    _one(_TS_INDEX, f"{_TS_INDEX_14}export const u = 14;\n"),  # 14
    _one(_TS_GRAPH, "import { u } from '@acme/ui';\nexport const g = 15;\n"),  # 15
    _one(_TS_GRAPH, "import { u } from '@acme/ui';\nexport const g = 16;\n"),  # 16
    _one(_TS_BUTTON, f"{_CORE_IMPORT}export const b = 17;\n"),  # 17
    _one(_TS_CACHE, "export const k = 18;\n"),  # 18
    _one(_TS_INDEX, f"{_TS_INDEX_14}import 'react';\nexport const u = 19;\n"),  # 19
    _one(_TS_GRAPH, "import { u } from '@acme/ui';\nexport const g = 20;\n"),  # 20
    _generated(  # 21
        f"{_U}/gen", ".ts", _CORE_IMPORT, "import '../button';\n"
    ),
)
