"""Fábricas das linhas de ``modulos`` e ``modulos_resumo`` e do contrato que as contém."""

from dataclasses import replace
from typing import Any

from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.module_summary_record import ModuleSummaryRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["consistent_modules", "module_row", "module_summary"]


def module_row(
    module: str = "core",
    full_name: str = "o/r",
    *,
    root: str = "src/pkg",
    file_count: int = 3,
    rule: ModuleRule = ModuleRule.PYTHON_CORE,
    **overrides: Any,
) -> ModuleRecord:
    default = ModuleRecord(
        repo_id=RepoId.from_full_name(full_name),
        module=module,
        root=root,
        file_count=file_count,
        rule=rule,
    )
    return replace(default, **overrides)


def module_summary(full_name: str = "o/r", **overrides: Any) -> ModuleSummaryRecord:
    default = ModuleSummaryRecord(
        repo_id=RepoId.from_full_name(full_name),
        window=24,
        sha=Sha("a" * 40),
        module_count=2,
        production_files=5,
        unowned_files=0,
        largest_share=0.6,
    )
    return replace(default, **overrides)


def consistent_modules(
    full_name: str = "o/r",
) -> tuple[tuple[ModuleRecord, ...], tuple[ModuleSummaryRecord, ...]]:
    """Dois módulos (``core`` com 3 arquivos e ``pkg.api`` com 2) e o resumo que os confere."""
    modules = (
        module_row("core", full_name, root="src/pkg", file_count=3),
        module_row(
            "pkg.api",
            full_name,
            root="src/pkg/api",
            file_count=2,
            rule=ModuleRule.PYTHON_SUBPACKAGE,
        ),
    )
    return modules, (module_summary(full_name),)
