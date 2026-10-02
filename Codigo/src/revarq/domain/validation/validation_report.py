"""Resultado consolidado das regras de validação."""

from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.validation_rule import ValidationRule
from revarq.domain.validation.violation import Violation

__all__ = ["ValidationReport", "validate"]

_OK = "OK"


@dataclass(frozen=True, slots=True)
class ValidationReport:
    violations: tuple[Violation, ...]

    @property
    def passed(self) -> bool:
        return not self.violations

    def render(self) -> str:
        if self.passed:
            return _OK
        return "\n".join(_render_line(violation) for violation in self.violations)


def validate(dataset: ContractDataset, rules: Sequence[ValidationRule]) -> ValidationReport:
    violations = [violation for rule in rules for violation in rule.check(dataset)]
    return ValidationReport(tuple(violations))


def _render_line(violation: Violation) -> str:
    return f"[{violation.rule}] {violation.file} {violation.key}: {violation.message}"
