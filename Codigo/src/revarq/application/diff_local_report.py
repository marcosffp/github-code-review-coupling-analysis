"""Texto de ``validacao/diff_local_resumo_Pn.csv``: o resumo do gate por linguagem e repositório."""

import csv
import io
from collections.abc import Iterable
from typing import Final

from revarq.domain.models.diff_local_record import DiffLocalRecord
from revarq.domain.validation.diff_local_summary import (
    LanguageSummary,
    RepositorySummary,
    language_summaries,
    repository_summaries,
)

__all__ = ["HEADER", "render_diff_local_summary"]

HEADER: Final = (
    "escopo",
    "nome",
    "prs_sorteados",
    "prs_medidos",
    "prs_com_falha",
    "concordancia_media",
    "concordancia_minima",
    "prs_com_aresta_fora_do_diff",
    "arestas_fora_do_diff",
    "lista_confere",
    "concordancia_da_lista",
    "merge_merge",
    "merge_squash",
    "merge_rebase",
    "merge_unknown",
)
_UNKNOWN: Final = "NA"
_PLACES: Final = 4


def render_diff_local_summary(rows: Iterable[DiffLocalRecord]) -> str:
    """CSV com uma linha por linguagem e uma por repositório, nessa ordem, cada grupo ordenado.

    As colunas que não se aplicam ao escopo vão como ``NA``: a concordância e o que caiu fora do
    diff são da linguagem (G5, G6); a conferência da lista de arquivos é do repositório (G2). As
    quatro colunas de método de merge valem nos dois escopos.
    """
    records = list(rows)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(_language_cells(summary) for summary in language_summaries(records))
    writer.writerows(_repository_cells(summary) for summary in repository_summaries(records))
    return buffer.getvalue()


def _language_cells(summary: LanguageSummary) -> list[str]:
    return [
        "linguagem",
        summary.language.value,
        str(summary.sampled),
        str(summary.measured),
        str(summary.failed),
        _ratio(summary.mean_agreement),
        _ratio(summary.min_agreement),
        str(summary.pull_requests_outside_diff),
        str(summary.edges_outside_diff),
        _UNKNOWN,
        _UNKNOWN,
        *(str(count) for _, count in summary.merge_methods),
    ]


def _repository_cells(summary: RepositorySummary) -> list[str]:
    return [
        "repositorio",
        summary.repo_id.value,
        _UNKNOWN,
        str(summary.measured),
        _UNKNOWN,
        _UNKNOWN,
        _UNKNOWN,
        _UNKNOWN,
        _UNKNOWN,
        str(summary.list_matches),
        _ratio(summary.list_agreement),
        *(str(count) for _, count in summary.merge_methods),
    ]


def _ratio(value: float | None) -> str:
    return _UNKNOWN if value is None else f"{value:.{_PLACES}f}"
