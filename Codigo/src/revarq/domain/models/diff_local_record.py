"""Linha de ``diff_local_Pn`` (protocolo 7.9, G5 e G6): um PR sorteado para o gate."""

from dataclasses import dataclass
from enum import StrEnum

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_unit_interval,
)
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.size_band import SizeBand
from revarq.domain.rules.merge_method import MergeMethod

__all__ = ["DiffLocalRecord", "DiffLocalStatus"]


class DiffLocalStatus(StrEnum):
    """O valor é o texto gravado em ``status``."""

    OK = "ok"
    FAILURE = "falha"


@dataclass(frozen=True, slots=True)
class DiffLocalRecord:
    """Comparação da extração local ao diff com a extração completa de um PR.

    As arestas comparadas são as do commit pai e as do commit de merge, restritas às origens que
    são arquivos de produção alterados pelo PR e já filtradas pelo layout congelado (a aresta
    ``ignorada`` fica fora), cada uma marcada com o lado de onde veio. ``only_local`` e
    ``only_full`` são as arestas de um lado só; ``agreement`` é a razão entre as arestas dos dois
    lados e a união delas (1 quando as duas listas são vazias). ``local_churn`` e ``full_churn``
    são ``|E_merge △ E_pai|`` de cada lado. ``outside_diff_edges`` conta as arestas que a
    extração completa viu mudar (em qualquer origem) com a origem fora dos arquivos do PR, e é
    o erro da falha do Java no piloto. ``diff_files`` e ``pr_files`` são os tamanhos da lista do
    ``git diff --name-only`` e da lista de ``pr_arquivos``; ``file_list_matches`` diz se são iguais
    (G2).

    Com ``status = falha`` só ``reason`` existe; com ``ok`` todas as medidas existem e são
    coerentes entre si.
    """

    repo_id: RepoId
    pr_id: int
    language: Language
    fixed_window: int
    size_band: SizeBand
    merge_method: MergeMethod
    status: DiffLocalStatus
    reason: str | None
    local_edges: int | None
    full_edges: int | None
    only_local: int | None
    only_full: int | None
    agreement: float | None
    local_churn: int | None
    full_churn: int | None
    outside_diff_edges: int | None
    diff_files: int | None
    pr_files: int | None
    file_list_matches: bool | None

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        if isinstance(self.fixed_window, bool) or self.fixed_window < 1:
            raise ContractViolation(f"PR {self.pr_id}: fixed_window must be >= 1")
        if self.status is DiffLocalStatus.OK:
            self._require_ok()
        else:
            self._require_failure()

    @property
    def measures(self) -> tuple[object, ...]:
        return (
            self.local_edges,
            self.full_edges,
            self.only_local,
            self.only_full,
            self.agreement,
            self.local_churn,
            self.full_churn,
            self.outside_diff_edges,
            self.diff_files,
            self.pr_files,
            self.file_list_matches,
        )

    def _require_failure(self) -> None:
        if self.reason is None:
            raise ContractViolation(f"PR {self.pr_id}: a failed row needs a reason")
        require_non_blank(self.reason, "reason")
        if any(value is not None for value in self.measures):
            raise ContractViolation(f"PR {self.pr_id}: a failed row has no measures")

    def _require_ok(self) -> None:
        if self.reason is not None:
            raise ContractViolation(f"PR {self.pr_id}: an ok row has no reason")
        if any(value is None for value in self.measures):
            raise ContractViolation(f"PR {self.pr_id}: an ok row needs every measure")
        self._require_coherent_counts()

    def _require_coherent_counts(self) -> None:
        local, full = _count(self.local_edges), _count(self.full_edges)
        only_local, only_full = _count(self.only_local), _count(self.only_full)
        for name in ("local_churn", "full_churn", "outside_diff_edges", "diff_files", "pr_files"):
            require_non_negative(_count(getattr(self, name)), name)
        require_unit_interval(_float(self.agreement), "agreement")
        if only_local > local or only_full > full or local - only_local != full - only_full:
            raise ContractViolation(
                f"PR {self.pr_id}: the edge counts are inconsistent "
                f"(local {local}, full {full}, only local {only_local}, only full {only_full})"
            )


def _count(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ContractViolation(f"expected a non-negative count, got {value!r}")
    return value


def _float(value: object) -> float:
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise ContractViolation(f"expected a number, got {value!r}")
    return float(value)
