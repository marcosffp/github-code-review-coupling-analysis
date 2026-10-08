"""Conjuntos nomeados de sensibilidade da população principal (protocolo 9)."""

from collections.abc import Callable, Iterable
from enum import StrEnum
from typing import Final

from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord

__all__ = ["SENSITIVITY_FILTERS", "SensitivitySet", "restrict"]


class SensitivitySet(StrEnum):
    """Cada valor é o rótulo do subconjunto da população principal."""

    ONLY_REVIEWED = "so_revisados"
    NO_BOTS = "sem_bots"
    NO_AI_AGENTS = "sem_agentes_ia"
    NO_MODULE_CHANGES = "sem_criacao_ou_remocao_de_modulo"
    NO_LARGE_PRS = "sem_prs_grandes"


SENSITIVITY_FILTERS: Final[dict[SensitivitySet, Callable[[PullRequestSarRecord], bool]]] = {
    SensitivitySet.ONLY_REVIEWED: lambda record: record.had_human_review,
    SensitivitySet.NO_BOTS: lambda record: not record.author_is_bot,
    SensitivitySet.NO_AI_AGENTS: lambda record: not record.author_is_ai_agent,
    # sem a marca (não calculada) o PR fica: só sai quem sabidamente cria ou remove módulo
    SensitivitySet.NO_MODULE_CHANGES: lambda record: record.creates_or_removes_module is not True,
    SensitivitySet.NO_LARGE_PRS: lambda record: not record.large,
}


def restrict(
    records: Iterable[PullRequestSarRecord], subset: SensitivitySet
) -> list[PullRequestSarRecord]:
    """Os registros do subconjunto nomeado, na ordem de entrada."""
    keep = SENSITIVITY_FILTERS[subset]
    return [record for record in records if keep(record)]
