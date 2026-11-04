"""O hash do ``revarq.toml`` congelado (documento v1.3, 8.6 e 9.1).

O hash identifica **os parâmetros científicos**, os que não podem mudar depois do primeiro pedido
da coleta: a semente e o grupo, a seleção (menos ``partition_margin``, que é cota de trabalho da
máquina) e os limiares, os critérios, a lista de bots, o estudo
(janelas, pesos do SAR), a análise e as versões dos extratores (``dependency-cruiser`` e
``typescript``). Fica de fora tudo o que é operacional e pode mudar com registro (8.6): o
integrante e a pasta de dados de cada máquina, o paralelismo, o GitHub, os caminhos e tempos das
ferramentas, o armazenamento e a seção ``[preflight]`` (que guarda o próprio hash).

Assim a mesma configuração dá o mesmo hash em todas as máquinas, e escrever o hash dentro do arquivo
não o muda.
"""

import hashlib
import json
import re
import tomllib
from pathlib import Path
from typing import Any, Final

from revarq.domain.errors import ConfigurationError

__all__ = ["config_fingerprint", "frozen_sections", "with_frozen_hashes"]

_SCIENTIFIC_SECTIONS: Final = ("selection", "criteria", "bots", "study", "analysis")
_SCIENTIFIC_RUN_KEYS: Final = ("seed", "members")
_OPERATIONAL_SELECTION_KEYS: Final = ("partition_margin", "walk_batch_floor")
"""Só dimensionam o trabalho de cada máquina: ``partition_margin`` (aprovados além da sua parte da
meta; quem ficou aquém do prefixo global precisa poder aumentá-la sem mudar o hash) e
``walk_batch_floor`` (tamanho mínimo do lote do percurso, que só evita lotes minúsculos quando o
rendimento da meta é baixo; o prefixo e a amostra não dependem dele)."""
_SCIENTIFIC_EXTRACTOR_KEYS: Final = ("dependency_cruiser_version", "typescript_version")
"""As versões dos extratores mudam as arestas medidas; o resto de ``[extractors]`` é operacional."""


def frozen_sections(document: dict[str, Any]) -> dict[str, Any]:
    """A parte do documento TOML que o hash cobre."""
    run = document.get("run", {})
    frozen: dict[str, Any] = {"run": {key: run[key] for key in _SCIENTIFIC_RUN_KEYS if key in run}}
    for name in _SCIENTIFIC_SECTIONS:
        if name in document:
            frozen[name] = document[name]
    if "selection" in frozen:
        frozen["selection"] = {
            key: value
            for key, value in frozen["selection"].items()
            if key not in _OPERATIONAL_SELECTION_KEYS
        }
    extractors = document.get("extractors", {})
    pinned = {key: extractors[key] for key in _SCIENTIFIC_EXTRACTOR_KEYS if key in extractors}
    if pinned:
        frozen["extractors"] = pinned
    return frozen


def config_fingerprint(path: Path) -> str:
    """SHA-256 em hexadecimal dos parâmetros científicos de ``path``."""
    try:
        document = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ConfigurationError(f"cannot read {path}: {error}") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigurationError(f"{path}: invalid TOML: {error}") from error
    canonical = json.dumps(
        frozen_sections(document), sort_keys=True, ensure_ascii=False, default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


_PREFLIGHT_HEADER: Final = re.compile(r"^\[preflight\][ \t]*(#.*)?$", re.MULTILINE)
_ANY_HEADER: Final = re.compile(r"^\[[^\]\n]+\][ \t]*(#.*)?$", re.MULTILINE)


def with_frozen_hashes(text: str, config_hash: str, bots_hash: str) -> str:
    """O texto do ``revarq.toml`` com ``expected_config_hash`` e ``expected_bots_hash`` ativos.

    Troca as duas chaves na seção ``[preflight]`` ativa, acrescenta as que faltam e, sem a seção,
    cria uma no fim do arquivo. Como a seção fica fora do hash, escrever os valores não os muda.
    """
    values = {"expected_config_hash": config_hash, "expected_bots_hash": bots_hash}
    header = _PREFLIGHT_HEADER.search(text)
    if header is None:
        lines = "".join(f'{key} = "{value}"\n' for key, value in values.items())
        return f"{text.rstrip()}\n\n[preflight]\n{lines}"
    nxt = _ANY_HEADER.search(text, header.end())
    end = len(text) if nxt is None else nxt.start()
    body = text[header.end() : end]
    for key, value in values.items():
        line = re.compile(rf"^[ \t]*{key}[ \t]*=.*$", re.MULTILINE)
        replacement = f'{key} = "{value}"'
        if line.search(body):
            body = line.sub(replacement, body, count=1)
        else:
            body = f"\n{replacement}{body}" if body.startswith("\n") else f"\n{replacement}\n{body}"
    return text[: header.end()] + body + text[end:]
