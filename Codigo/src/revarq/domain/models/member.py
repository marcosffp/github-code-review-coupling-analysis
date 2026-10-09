"""Integrantes do grupo, donos dos arquivos ``_Pn``.

Um integrante é um nome validado. Os seis padrões (``P1`` a ``P6``) continuam disponíveis como
``Member.P1`` a ``Member.P6`` e são o que ``for member in Member`` percorre; com ``[run] members``
configurado o grupo tem outros nomes, validados por ``Member(nome)``.
"""

import re
from collections.abc import Iterator
from typing import ClassVar, Final, Self

__all__ = ["DEFAULT_MEMBER_NAMES", "Member"]

DEFAULT_MEMBER_NAMES: Final = ("P1", "P2", "P3", "P4", "P5", "P6")
_NAME: Final = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}")
_INTERNED: Final[dict[str, "Member"]] = {}


class _MemberMeta(type):
    def __iter__(cls) -> Iterator["Member"]:
        return iter([Member(name) for name in DEFAULT_MEMBER_NAMES])


class Member(str, metaclass=_MemberMeta):
    """Nome de integrante: letra seguida de letras, dígitos, ``_`` ou ``-`` (até 32 caracteres).

    As instâncias são internadas: ``Member("P1") is Member.P1``. Um nome inválido levanta
    ``ValueError``, como faria um enum.
    """

    P1: ClassVar["Member"]
    P2: ClassVar["Member"]
    P3: ClassVar["Member"]
    P4: ClassVar["Member"]
    P5: ClassVar["Member"]
    P6: ClassVar["Member"]

    def __new__(cls, name: str) -> Self:
        known = _INTERNED.get(name)
        if known is not None:
            return known  # type: ignore[return-value]
        if not isinstance(name, str) or _NAME.fullmatch(name) is None:
            raise ValueError(
                f"{name!r} is not a valid member name: a letter followed by letters, digits, "
                "'_' or '-', up to 32 characters"
            )
        created = super().__new__(cls, name)
        _INTERNED[name] = created
        return created

    @property
    def value(self) -> str:
        return str.__str__(self)

    def __repr__(self) -> str:
        return f"Member({self.value!r})"


Member.P1 = Member("P1")
Member.P2 = Member("P2")
Member.P3 = Member("P3")
Member.P4 = Member("P4")
Member.P5 = Member("P5")
Member.P6 = Member("P6")
