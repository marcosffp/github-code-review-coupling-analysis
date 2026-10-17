"""Comando ``freeze-config``: calcula e grava os hashes do congelamento (documento v1.3, 9.1)."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from revarq.application.preflight.preflight import bots_hash
from revarq.config.fingerprint import config_fingerprint, with_frozen_hashes
from revarq.config.loader import load_config
from revarq.domain.errors import RevarqError
from revarq.domain.preflight.report import EXIT_ABORT
from revarq.domain.rules.ai_agent_detector import AiAgentDetector

__all__ = ["main"]

DEFAULT_CONFIG = "revarq.toml"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="compute the freeze hashes; --write puts them in [preflight]"
    )
    parser.add_argument("--config", type=Path, default=Path(DEFAULT_CONFIG), help="arquivo TOML")
    parser.add_argument(
        "--write",
        action="store_true",
        help="grava expected_config_hash e expected_bots_hash em [preflight] do arquivo",
    )
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        digest = config_fingerprint(args.config)
        logins = [*AiAgentDetector(config.bots.ai_agent_logins).logins, *config.bots.extra_logins]
        bots = bots_hash(logins)
        if args.write:
            text = args.config.read_text(encoding="utf-8")
            args.config.write_text(with_frozen_hashes(text, digest, bots), encoding="utf-8")
    except (RevarqError, OSError) as error:
        print(f"freeze-config aborted: {error}", file=sys.stderr)
        return EXIT_ABORT
    print(f"expected_config_hash = {digest}")
    print(f"expected_bots_hash   = {bots}")
    print("written to [preflight]" if args.write else "not written (use --write)")
    return 0
