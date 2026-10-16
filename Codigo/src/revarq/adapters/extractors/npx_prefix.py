"""Pasta neutra para o ``npx``, que não pode enxergar o ``package.json`` do repositório."""

import tempfile
from pathlib import Path

__all__ = ["npx_prefix"]


def npx_prefix() -> str:
    """Caminho (criado se faltar) usado como ``--prefix`` do ``npx``.

    Sem isso o npm lê os ``workspaces`` do repositório clonado antes de rodar a ferramenta e
    aborta com ``EDUPLICATEWORKSPACE`` quando o monorepo repete o nome de um pacote (visto no
    ``vuejs/pinia``), ou tenta resolver dependências ``workspace:`` do projeto. Com o prefixo
    neutro a ferramenta roda no diretório do repositório, mas o npm não o trata como projeto.
    """
    folder = Path(tempfile.gettempdir()) / "revarq-npx-prefix"
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder)
