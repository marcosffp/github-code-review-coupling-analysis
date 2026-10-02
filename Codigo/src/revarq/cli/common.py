"""Opções comuns dos comandos e o laço que roda uma etapa e devolve o código de saída."""

import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError, ContractViolation, RevarqError
from revarq.domain.models.repo_id import RepoId
from revarq.factories.container import Container

__all__ = [
    "DEFAULT_CONFIG",
    "EXIT_CONFIGURATION",
    "EXIT_FAILURE",
    "EXIT_OK",
    "CliArgs",
    "Stage",
    "format_summary",
    "note_ignored_options",
    "parse_options",
    "run_stage",
    "single_step",
]

DEFAULT_CONFIG: Final = "revarq.toml"
EXIT_OK: Final = 0
EXIT_FAILURE: Final = 1
EXIT_CONFIGURATION: Final = 2
_IGNORED_OPTIONS_NOTE: Final = "note: --only/--force have no effect on this stage"


@dataclass(frozen=True, slots=True)
class CliArgs:
    config_path: Path
    options: StageOptions


class Stage(Protocol):
    """O que o comando precisa de uma etapa: rodar com as opções e devolver o resumo."""

    def run(self, options: StageOptions) -> RunSummary: ...


class _SingleStep:
    """Etapa sem unidades de trabalho (consolidar, métricas): uma ação, uma unidade."""

    def __init__(self, name: str, action: Callable[[], None]) -> None:
        self._name = name
        self._action = action

    def run(self, options: StageOptions) -> RunSummary:
        note_ignored_options(options)
        self._action()
        return RunSummary((self._name,), (), ())


def note_ignored_options(options: StageOptions) -> None:
    """Avisa em stderr quando ``--only`` ou ``--force`` foi dado a uma etapa que os ignora."""
    if options.only or options.force:
        print(_IGNORED_OPTIONS_NOTE, file=sys.stderr)


def single_step(name: str, action: Callable[[], None]) -> Stage:
    """Adapta ``action`` a ``Stage``; uma exceção da ação aborta o comando."""
    return _SingleStep(name, action)


def _repo_id(value: str) -> RepoId:
    try:
        return RepoId.parse(value)
    except ContractViolation as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def parse_options(argv: Sequence[str] | None, description: str) -> CliArgs:
    """Lê ``--config``, ``--only`` (repetível, ``owner__name``) e ``--force``.

    Argumento inválido termina o programa com o código 2, como faz o ``argparse``.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--config", type=Path, default=Path(DEFAULT_CONFIG), help="arquivo TOML")
    parser.add_argument(
        "--only",
        action="append",
        type=_repo_id,
        default=[],
        metavar="OWNER__NAME",
        help="processa só este repositório (pode repetir)",
    )
    parser.add_argument("--force", action="store_true", help="refaz também as unidades concluídas")
    parsed = parser.parse_args(argv)
    return CliArgs(parsed.config, StageOptions(frozenset(parsed.only), parsed.force))


def format_summary(stage: str, summary: RunSummary, reasons: Mapping[str, str]) -> str:
    """Texto curto: a contagem e, para cada unidade que falhou, o nome e o motivo, se houver."""
    counts = (
        f"{stage}: {len(summary.completed)} completed, "
        f"{len(summary.skipped)} skipped, {len(summary.failed)} failed"
    )
    failed = [_failed_line(unit, reasons.get(unit)) for unit in summary.failed]
    return "\n".join([counts, *failed])


def _failed_line(unit: str, reason: str | None) -> str:
    return f"  failed {unit}: {' '.join(reason.split())}" if reason else f"  failed {unit}"


def run_stage(
    argv: Sequence[str] | None,
    description: str,
    pick: Callable[[Container], Stage],
    stage: str,
) -> int:
    """Carrega a configuração, roda a etapa escolhida, imprime o resumo e dá o código de saída.

    ``stage`` é o nome do checkpoint da etapa, usado no resumo e para buscar os motivos das
    falhas. Códigos: 0 sem falhas, 1 com unidades que falharam ou etapa abortada, 2 para
    configuração inválida.
    """
    args = parse_options(argv, description)
    try:
        return _run(args, pick, stage)
    except ConfigurationError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return EXIT_CONFIGURATION
    except RevarqError as error:
        print(f"{stage} aborted: {error}", file=sys.stderr)
        return EXIT_FAILURE


def _run(args: CliArgs, pick: Callable[[Container], Stage], stage: str) -> int:
    config = load_config(args.config_path)
    with Container(config) as container:
        summary = pick(container).run(args.options)
        reasons = container.failure_reasons(stage) if summary.has_failures else {}
    print(format_summary(stage, summary, reasons))
    return EXIT_FAILURE if summary.has_failures else EXIT_OK
