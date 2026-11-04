"""Gravação por chave, em custo constante quando o armazenamento permite."""

from collections.abc import Callable, Sequence

from revarq.ports.storage import RecordWriter

__all__ = ["put"]


def put[R](writer: RecordWriter[R], records: Sequence[R], same_key: Callable[[R], bool]) -> None:
    """Insere ou substitui ``records`` pela chave natural.

    O SQLite tem ``upsert`` e grava em custo independente do tamanho da tabela. Sem ele (CSV),
    cai em ``replace_matching`` com ``same_key``, que relê o arquivo inteiro: serve para o piloto,
    mas é quadrático numa coleta de milhares de candidatos, por isso a coleta usa SQLite.
    """
    upsert = getattr(writer, "upsert", None)
    if upsert is not None:
        upsert(records)
    else:
        writer.replace_matching(same_key, records)
