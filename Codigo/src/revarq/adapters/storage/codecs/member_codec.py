"""Codec de ``Member``: o nome do integrante, validado."""

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member

__all__ = ["MemberCodec"]


class MemberCodec:
    def encode(self, value: Member) -> str:
        return value.value

    def decode(self, raw: str) -> Member:
        try:
            return Member(raw)
        except ValueError as error:
            raise ContractViolation(f"invalid Member: {raw!r}") from error
