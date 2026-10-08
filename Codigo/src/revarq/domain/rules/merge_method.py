"""Método de merge inferido de dados baratos do PR (protocolo 5.4 e 7.2, lição L30).

O GitHub não informa como o PR foi integrado; infere-se do merge commit.

=====  ==========================================  ========
pais   assunto do merge commit                     resultado
=====  ==========================================  ========
>= 2   qualquer                                    ``merge``
1      termina com ``(#N)``, ``N`` = número do PR  ``squash``
1      sem ``(#N)`` do próprio PR                  ``unknown``
0      qualquer                                    ``unknown``
=====  ==========================================  ========

O caso ambíguo: com um só pai e sem ``(#N)``, o commit pode vir de um rebase-merge, de
um squash em que o autor apagou a referência ou de um merge feito por ferramenta externa.
Nada nos dados baratos separa essas hipóteses, então o resultado é ``unknown`` e a regra
**nunca chuta**. Por isso ``rebase`` não é devolvido por esta função: confirmá-lo exige
comparar os commits do PR com os do branch (autor, data, patch), o que fica para quem
tiver esses dados. O valor existe no enum para o contrato (``metodo_merge``) e para essa
confirmação futura. A referência ``(#N)`` só vale no **fim** do assunto, onde o GitHub a
acrescenta no squash; um ``(#N)`` no meio ou de outro PR não conta.

``pr_commit_count`` é validado (não negativo) e não altera o resultado: um squash de um ou
de vários commits produz o mesmo assunto.
"""

import re
from enum import StrEnum

from revarq.domain.errors import ContractViolation

__all__ = ["MergeMethod", "cited_pull_request_number", "infer_merge_method"]

_MERGE_COMMIT_PARENTS = 2
_TRAILING_REFERENCE = re.compile(r"\(#(\d+)\)\s*$")
_MERGE_PREFIX = re.compile(r"Merge pull request #(\d+)\b")


class MergeMethod(StrEnum):
    MERGE = "merge"
    SQUASH = "squash"
    REBASE = "rebase"
    UNKNOWN = "unknown"


def infer_merge_method(
    parent_count: int, pr_commit_count: int, merge_subject: str | None, pr_number: int
) -> MergeMethod:
    """Aplica a tabela do módulo; ``unknown`` sempre que a evidência não basta."""
    _require_valid(parent_count, pr_commit_count, pr_number)
    if parent_count >= _MERGE_COMMIT_PARENTS:
        return MergeMethod.MERGE
    if parent_count == 1 and _cites_pull_request(merge_subject, pr_number):
        return MergeMethod.SQUASH
    return MergeMethod.UNKNOWN


def _require_valid(parent_count: int, pr_commit_count: int, pr_number: int) -> None:
    if parent_count < 0 or pr_commit_count < 0:
        raise ContractViolation("parent_count and pr_commit_count must not be negative")
    if pr_number < 1:
        raise ContractViolation(f"PR number must be at least 1, got {pr_number}")


def cited_pull_request_number(subject: str | None) -> int | None:
    """Número de PR citado no assunto do commit de merge, ou ``None``.

    Vale a referência ``(#N)`` no fim do assunto (squash) e o prefixo
    ``Merge pull request #N`` (merge commit do GitHub); qualquer outra citação é ignorada.
    """
    if subject is None:
        return None
    match = _TRAILING_REFERENCE.search(subject) or _MERGE_PREFIX.match(subject)
    return None if match is None else int(match.group(1))


def _cites_pull_request(subject: str | None, pr_number: int) -> bool:
    if subject is None:
        return False
    match = _TRAILING_REFERENCE.search(subject)
    return match is not None and int(match.group(1)) == pr_number
