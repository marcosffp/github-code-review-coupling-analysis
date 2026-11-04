"""Opções comuns dos comandos e o laço que roda uma etapa e devolve o código de saída."""

import argparse
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, Protocol

from revarq.adapters.preflight.pid_lock import PidFileLock
from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary
from revarq.config.app_config import AUTO, AppConfig
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError, ContractViolation, FailFastAbort, RevarqError
from revarq.domain.models.invariants import MAX_JOBS, MIN_JOBS, require_jobs
from revarq.domain.models.repo_id import RepoId
from revarq.factories.container import Container

__all__ = [
    "DEFAULT_CONFIG",
    "EXIT_CONFIGURATION",
    "EXIT_FAILURE",
    "EXIT_FAIL_FAST",
    "EXIT_OK",
    "CliArgs",
    "Stage",
    "format_summary",
    "note_ignored_options",
    "parse_options",
    "run_parsed",
    "run_stage",
    "single_step",
]

DEFAULT_CONFIG: Final = "revarq.toml"
EXIT_OK: Final = 0
EXIT_FAILURE: Final = 1
EXIT_CONFIGURATION: Final = 2
EXIT_FAIL_FAST: Final = 3
_IGNORED_OPTIONS_NOTE: Final = "note: --only/--force have no effect on this stage"


@dataclass(frozen=True, slots=True)
class CliArgs:
    config_path: Path
    options: StageOptions
    jobs_given: bool = False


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


def _jobs(value: str) -> int:
    try:
        jobs = int(value)
        require_jobs(jobs, "--jobs")
    except (ValueError, ContractViolation) as error:
        raise argparse.ArgumentTypeError(
            f"--jobs must be an integer from {MIN_JOBS} to {MAX_JOBS}, got {value!r}"
        ) from error
    return jobs


def parse_options(argv: Sequence[str] | None, description: str) -> CliArgs:
    """Lê ``--config``, ``--only`` (repetível, ``owner__name``), ``--force`` e ``--jobs``.

    Sem ``--jobs``, ``jobs_given`` fica falso e o valor de ``[run] jobs`` vale (ver ``run_stage``).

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
    parser.add_argument(
        "--jobs",
        type=_jobs,
        default=None,
        metavar="N",
        help=f"threads por etapa, de {MIN_JOBS} a {MAX_JOBS} (padrão: [run] jobs)",
    )
    parsed = parser.parse_args(argv)
    options = StageOptions(frozenset(parsed.only), parsed.force, parsed.jobs or 1)
    return CliArgs(parsed.config, options, jobs_given=parsed.jobs is not None)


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
    *,
    exclusive: bool = False,
) -> int:
    """Carrega a configuração, roda a etapa escolhida, imprime o resumo e dá o código de saída.

    ``stage`` é o nome do checkpoint da etapa, usado no resumo e para buscar os motivos das
    falhas. Códigos: 0 sem falhas, 1 com unidades que falharam ou etapa abortada, 2 para
    configuração inválida, 3 para aborto do fail-fast (não adianta reiniciar).
    """
    return run_parsed(parse_options(argv, description), pick, stage, exclusive=exclusive)


def run_parsed(
    args: CliArgs, pick: Callable[[Container], Stage], stage: str, *, exclusive: bool = False
) -> int:
    """Como ``run_stage``, para um comando que lê os próprios argumentos (veja ``export_csv``)."""
    try:
        return _run(args, pick, stage, exclusive=exclusive)
    except ConfigurationError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return EXIT_CONFIGURATION
    except FailFastAbort as error:
        print(f"{stage} aborted by fail-fast: {error}", file=sys.stderr)
        return EXIT_FAIL_FAST
    except RevarqError as error:
        print(f"{stage} aborted: {error}", file=sys.stderr)
        return EXIT_FAILURE


def _run(args: CliArgs, pick: Callable[[Container], Stage], stage: str, *, exclusive: bool) -> int:
    config = load_config(args.config_path)
    with _exclusive(config, exclusive), Container(config) as container:
        jobs = args.options.jobs if args.jobs_given else config.run.jobs
        options = replace(args.options, jobs=container.auto_jobs() if jobs == AUTO else jobs)
        container.listing_jobs = options.jobs
        summary = pick(container).run(options)
        container.record_run_metadata(stage, summary)
        reasons = container.failure_reasons(stage) if summary.has_failures else {}
        metrics = container.http_metrics()
    print(format_summary(stage, summary, reasons))
    if metrics is not None:
        print(metrics.render())
    return EXIT_FAILURE if summary.has_failures else EXIT_OK


@contextmanager
def _exclusive(config: AppConfig, wanted: bool) -> Iterator[None]:
    """Trava exclusiva da pasta de dados nas etapas da coleta (documento v1.3, seção 9.1).

    Uma segunda instância viva sobre a mesma pasta não começa: recebe o código 2. A trava de um
    processo que morreu é refeita, então uma queda não bloqueia a retomada.
    """
    if not wanted:
        yield
        return
    lock = PidFileLock(config.run.data_dir)
    lock.acquire()
    try:
        yield
    finally:
        lock.release()
