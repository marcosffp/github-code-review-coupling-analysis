"""Resultado do Preflight: uma linha por verificação e o código de saída."""

from dataclasses import dataclass

from revarq.domain.models.invariants import require_non_blank

__all__ = ["EXIT_ABORT", "EXIT_OK", "CheckResult", "PreflightReport"]

EXIT_OK = 0
EXIT_ABORT = 2


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    passed: bool
    detail: str

    def __post_init__(self) -> None:
        require_non_blank(self.name, "name")
        require_non_blank(self.detail, "detail")


@dataclass(frozen=True, slots=True)
class PreflightReport:
    results: tuple[CheckResult, ...]

    @property
    def passed(self) -> bool:
        return all(result.passed for result in self.results)

    @property
    def exit_code(self) -> int:
        return EXIT_OK if self.passed else EXIT_ABORT

    def failures(self) -> tuple[CheckResult, ...]:
        return tuple(result for result in self.results if not result.passed)

    def render(self) -> str:
        lines = [
            f"[{'ok' if result.passed else 'FAIL'}] {result.name}: {result.detail}"
            for result in self.results
        ]
        verdict = (
            "preflight passed" if self.passed else f"preflight FAILED ({len(self.failures())})"
        )
        return "\n".join([*lines, verdict])
