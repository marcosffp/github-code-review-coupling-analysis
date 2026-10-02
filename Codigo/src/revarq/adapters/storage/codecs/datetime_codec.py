"""Codec de datas UTC no formato do contrato."""

from datetime import datetime

from revarq.domain.models.timestamps import parse_utc_iso, to_utc_iso

__all__ = ["DateTimeCodec"]


class DateTimeCodec:
    def encode(self, value: datetime) -> str:
        return to_utc_iso(value)

    def decode(self, raw: str) -> datetime:
        return parse_utc_iso(raw)
