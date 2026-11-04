"""Valida o funil v1.3 contra a API real do GitHub, em pasta temporária (só leitura).

Uso (na pasta ``Codigo``, com os tokens em ``GITHUB_TOKENS``)::

    uv run python tools/validate_funnel_real.py pallets__click:python sindresorhus__ky:typescript

Cada argumento é ``owner__name:linguagem``. O script avalia cada repositório pelo mesmo
avaliador do ``revarq-select-repos`` e imprime, por RQ, a decisão e cada critério, com o custo
de cada etapa. Nada é gravado fora de uma pasta temporária; o clone da estrutura vai para ela.
"""

import os
import re
import sys
import tempfile
from pathlib import Path

from revarq.application.funnel_v13.evidence import COUNT_FIRST, COUNT_LAST
from revarq.config.loader import load_config
from revarq.domain.funnel.states import Rq
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.factories.container import Container

_EXAMPLE = Path(__file__).resolve().parents[1] / "revarq.example.toml"
_STRUCTURAL = ("A1", "S1", "S2", "A2")


def main(arguments: list[str]) -> int:
    if not arguments:
        print(__doc__)
        return 2
    candidates = [
        (RepoId.parse(name), Language(language))
        for name, language in (argument.split(":") for argument in arguments)
    ]
    root = Path(tempfile.mkdtemp(prefix="revarq-real-"))
    text = _EXAMPLE.read_text(encoding="utf-8")
    text = re.sub(r'^data_dir = "[^"]*"', f'data_dir = "{root / "data"}"', text, flags=re.MULTILINE)
    text = re.sub(r'^adapter = "[^"]*"', 'adapter = "sqlite"', text, flags=re.MULTILINE)
    path = root / "revarq.toml"
    path.write_text(text + '\n[study]\nwindow_end = "2026-10-23"\n', encoding="utf-8")
    config = load_config(path)
    print(f"temporary data dir: {config.run.data_dir}")
    print(f"count window: {COUNT_FIRST} .. {COUNT_LAST}")
    with Container(config, os.environ) as container:
        evaluate = container.funnel_evaluator()
        for repo, language in candidates:
            _show(repo, language, evaluate(repo, language))
    return 0


def _show(repo: RepoId, language: Language, verdict: object) -> None:
    print("=" * 72)
    print(repo.value, language.value)
    for rq, (decision, failed) in verdict.decisions.items():  # type: ignore[attr-defined]
        print(f"  {rq.value}: {decision.value} {failed or ''}")
    outcomes = verdict.outcomes  # type: ignore[attr-defined]
    for code, outcome in outcomes[Rq.RQ1].items():
        print(f"    {code}: {outcome.state.value} | {outcome.detail}")
    for rq in (Rq.RQ2, Rq.RQ3, Rq.RQ4):
        for code, outcome in outcomes[rq].items():
            if code in _STRUCTURAL:
                print(f"    [{rq.value}] {code}: {outcome.state.value} | {outcome.detail}")
    for stage, cost in verdict.costs.items():  # type: ignore[attr-defined]
        print(
            f"  cost {stage}: {cost.seconds:.1f}s cpu={cost.cpu_seconds:.2f}s "
            f"graphql={cost.graphql_requests} rest={cost.rest_requests} "
            f"search={cost.search_requests} wait={cost.rate_limit_wait_seconds:.1f}s "
            f"discarded={cost.discarded} kept={cost.kept}"
        )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
