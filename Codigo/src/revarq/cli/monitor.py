"""Comando ``monitor``: o relatório de monitoramento do funil, lido do que já foi gravado."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from revarq.cli.common import DEFAULT_CONFIG, EXIT_CONFIGURATION, EXIT_FAILURE, EXIT_OK
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError, RevarqError
from revarq.factories.container import Container

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="print the funnel monitoring report")
    parser.add_argument("--config", type=Path, default=Path(DEFAULT_CONFIG), help="arquivo TOML")
    parser.add_argument(
        "--hours-left",
        type=float,
        default=None,
        metavar="H",
        help="horas úteis restantes até o prazo, para dizer se a projeção cabe",
    )
    args = parser.parse_args(argv)
    try:
        with Container(load_config(args.config)) as container:
            print(container.monitoring_report(args.hours_left).render())
    except ConfigurationError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return EXIT_CONFIGURATION
    except RevarqError as error:
        print(f"monitor aborted: {error}", file=sys.stderr)
        return EXIT_FAILURE
    return EXIT_OK
