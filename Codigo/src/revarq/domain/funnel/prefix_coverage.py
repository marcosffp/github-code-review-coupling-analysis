"""Conferência do prefixo global entre as máquinas (documento v1.3, seção 4.5)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["PrefixCoverage", "check_global_prefix", "require_same_configuration"]

_EXHAUSTED = 10**12
"""Fronteira de quem resolveu a fatia inteira."""


@dataclass(frozen=True, slots=True)
class PrefixCoverage:
    """``prefix`` é a posição global do aprovado de número ``target`` (``None`` se não chegou).

    ``frontiers`` é, por integrante, a última posição do trecho resolvido que ele avaliou sem
    interrupção. O prefixo vale só se todas as fronteiras o alcançam (``short`` lista as que não).
    """

    target: int
    approved: int
    prefix: int | None
    frontiers: Mapping[str, int]
    short: Mapping[str, int]
    duplicates_dropped: int
    approved_in_prefix: tuple[RepoId, ...] = ()
    """Os aprovados até a posição ``prefix`` (sem repetidos por ID): o conjunto que o estudo usa."""

    @property
    def covered(self) -> bool:
        return self.prefix is not None and not self.short

    def render(self) -> str:
        head = (
            f"global prefix: {self.approved} approved of {self.target}"
            + (f", prefix ends at position {self.prefix}" if self.prefix is not None else "")
            + (
                f", {self.duplicates_dropped} duplicate(s) by repository id dropped"
                if self.duplicates_dropped
                else ""
            )
        )
        lines = [head]
        lines += [
            f"  {name}: "
            + ("whole slice resolved" if pos >= _EXHAUSTED else f"resolved up to position {pos}")
            for name, pos in self.frontiers.items()
        ]
        if self.prefix is None:
            lines.append(f"  the union has fewer than {self.target} approved: keep collecting")
        for name, pos in self.short.items():
            lines.append(
                f"  {name} stopped at position {pos}, before {self.prefix}: raise "
                "[selection] partition_margin in its revarq.toml (it is not part of the frozen "
                "hash) and run scripts/coletar.sh again"
            )
        return "\n".join(lines)


def check_global_prefix(
    per_member: Mapping[str, Sequence[FunnelDecisionRecord]],
    target: int,
    slice_sizes: Mapping[str, int] | None = None,
) -> PrefixCoverage:
    """Une as decisões dos integrantes, tira o repositório repetido por ID e confere a cobertura.

    O prefixo global é o menor trecho da ordem que reúne ``target`` aprovados na união. Ele só é
    o verdadeiro se cada integrante avaliou e resolveu tudo da sua fatia até lá: a fatia de quem
    parou antes pode ter aprovados que entrariam no prefixo. Com ``slice_sizes`` (candidatos da
    fatia de cada integrante), quem resolveu a fatia inteira está coberto em qualquer posição:
    acabou a lista, não parou cedo.
    """
    if target < 1:
        raise ContractViolation("target must be positive")
    union = [record for records in per_member.values() for record in records]
    kept, dropped = _without_repeated_ids(union)
    ordered = sorted((r for r in kept if r.resolved), key=lambda r: r.position)
    approved = 0
    prefix: int | None = None
    for record in ordered:
        approved += record.approved
        if approved == target and prefix is None:
            prefix = record.position
    sizes = slice_sizes or {}
    frontiers = {name: _frontier(records, sizes.get(name)) for name, records in per_member.items()}
    short = {} if prefix is None else {n: f for n, f in frontiers.items() if f < prefix}
    inside = (
        ()
        if prefix is None
        else tuple(r.repo_id for r in ordered if r.approved and r.position <= prefix)
    )
    return PrefixCoverage(target, approved, prefix, frontiers, short, dropped, inside)


def require_same_configuration(
    per_member: Mapping[str, Sequence[FunnelDecisionRecord]],
    expected: tuple[str, str] | None = None,
) -> None:
    """Recusa decisões gravadas com configurações ou versões de critério diferentes (8.2 e 9.3).

    ``config_hash`` cobre os limiares e ``criterion_version`` a versão dos critérios; misturar
    integrantes, ou retomar uma pasta de dados, com valores diferentes juntaria resultados de
    critérios diferentes. ``expected`` é o par (hash, versão) da configuração atual: com ele,
    toda decisão precisa ser dela.
    """
    found = {
        (record.config_hash, record.criterion_version): member
        for member, records in per_member.items()
        for record in records
    }
    if expected is not None:
        found.setdefault(expected, "")
    if len(found) > 1:
        shown = ", ".join(
            f"{digest[:12]}/{version} ({member or 'current configuration'})"
            for (digest, version), member in sorted(found.items())
        )
        raise ContractViolation(f"decisions come from different configurations: {shown}")


def _frontier(records: Sequence[FunnelDecisionRecord], slice_size: int | None) -> int:
    last = 0
    resolved = 0
    for record in sorted(records, key=lambda r: r.position):
        if not record.resolved:
            break
        last = record.position
        resolved += 1
    if slice_size is not None and resolved >= slice_size:
        return _EXHAUSTED
    return last


def _without_repeated_ids(
    records: Sequence[FunnelDecisionRecord],
) -> tuple[list[FunnelDecisionRecord], int]:
    """O mesmo ``databaseId`` em dois nomes vale uma vez: fica o de menor posição global."""
    first: dict[int, FunnelDecisionRecord] = {}
    for record in records:
        key = record.database_id
        if key is not None and (key not in first or record.position < first[key].position):
            first[key] = record
    kept = [r for r in records if r.database_id is None or first[r.database_id] is r]
    return kept, len(records) - len(kept)
