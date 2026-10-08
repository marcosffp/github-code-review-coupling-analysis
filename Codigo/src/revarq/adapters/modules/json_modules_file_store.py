"""``modules.json`` por repositório: conteúdo determinístico e gravação atômica."""

import json
from pathlib import Path

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.domain.models.language import Language
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_summary_record import ModuleSummaryRecord

__all__ = ["JsonModulesFileStore"]

_FILE_NAME = "modules.json"
_INDENT = 2


class JsonModulesFileStore:
    """Grava ``<pasta>/<owner__name>/modules.json``.

    As chaves saem em ordem fixa, os módulos em ordem de nome e o texto é UTF-8 sem escape, com
    uma quebra de linha no fim, então a mesma entrada gera os mesmos bytes e o arquivo pode ser
    versionado.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._writer = AtomicFileWriter()

    def write(
        self,
        language: Language,
        modules: tuple[ModuleRecord, ...],
        summary: ModuleSummaryRecord,
    ) -> None:
        path = self._directory / summary.repo_id.value / _FILE_NAME
        self._writer.write_text(path, _render(language, modules, summary))


def _render(
    language: Language, modules: tuple[ModuleRecord, ...], summary: ModuleSummaryRecord
) -> str:
    document = {
        "repositorio": summary.repo_id.value,
        "linguagem": language.value,
        "snapshot": {"janela": summary.window, "sha": summary.sha.value},
        "modulos": [_module(record) for record in sorted(modules, key=lambda r: r.module)],
        "estatisticas": {
            "n_modulos": summary.module_count,
            "n_arquivos_producao": summary.production_files,
            "n_arquivos_sem_dono": summary.unowned_files,
            "fracao_maior_modulo": summary.largest_share,
        },
    }
    return json.dumps(document, indent=_INDENT, ensure_ascii=False) + "\n"


def _module(record: ModuleRecord) -> dict[str, object]:
    return {
        "modulo": record.module,
        "raiz": record.root,
        "regra": record.rule.value,
        "n_arquivos": record.file_count,
    }
