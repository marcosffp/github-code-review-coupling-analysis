"""Comparações com limiar compartilhadas pelos critérios, com o ``detail`` já formatado."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative, require_unit_interval

__all__ = ["Check", "at_least", "at_least_ratio", "at_most", "below_ratio", "combine"]


@dataclass(frozen=True, slots=True)
class Check:
    passed: bool
    detail: str
    value: str | None = field(default=None, compare=False)
    threshold: str | None = field(default=None, compare=False)


def at_least(name: str, value: float, threshold: float) -> Check:
    """Passa quando ``value >= threshold``; o valor medido deve ser finito e não negativo."""
    require_non_negative(value, name)
    if value >= threshold:
        return Check(True, f"{name}={value} >= {threshold}", str(value), f">= {threshold}")
    return Check(False, f"{name}={value} < {threshold}", str(value), f">= {threshold}")


def at_most(name: str, value: float, threshold: float) -> Check:
    """Passa quando ``value <= threshold``; o valor medido deve ser finito e não negativo."""
    require_non_negative(value, name)
    if value <= threshold:
        return Check(True, f"{name}={value} <= {threshold}", str(value), f"<= {threshold}")
    return Check(False, f"{name}={value} > {threshold}", str(value), f"<= {threshold}")


def at_least_ratio(name: str, value: float, threshold: float) -> Check:
    """Como ``at_least``, mas o valor medido deve estar em [0, 1]; fora disso, ContractViolation."""
    require_unit_interval(value, name)
    return at_least(name, value, threshold)


def below_ratio(name: str, value: float, threshold: float) -> Check:
    """Passa quando ``value < threshold`` (estrito: no limiar, reprova)."""
    require_unit_interval(value, name)
    if value < threshold:
        return Check(True, f"{name}={value} < {threshold}", str(value), f"< {threshold}")
    return Check(False, f"{name}={value} >= {threshold}", str(value), f"< {threshold}")


def combine(code: str, checks: Iterable[Check]) -> CriterionResult:
    """Passa quando todas passam; o ``detail`` lista todas se passou, ou só as reprovadas."""
    collected = tuple(checks)
    if not collected:
        raise ContractViolation(f"criterion {code} needs at least one check")
    failed = [check for check in collected if not check.passed]
    shown = failed or collected
    first = failed[0] if failed else collected[0]
    detail = "; ".join(check.detail for check in shown)
    return CriterionResult(code, not failed, detail, first.value, first.threshold)
