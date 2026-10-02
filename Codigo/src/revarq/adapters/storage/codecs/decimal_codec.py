"""Codec de números decimais com casas fixas e ponto decimal."""

import math
import re

from revarq.domain.errors import ContractViolation

__all__ = ["DecimalCodec"]

_DECIMAL_PATTERN = re.compile(r"-?[0-9]+(\.[0-9]+)?")


class DecimalCodec:
    def __init__(self, places: int) -> None:
        if places < 0:
            raise ContractViolation(f"decimal places must be >= 0, got {places}")
        self._places = places

    def encode(self, value: float) -> str:
        self._require_finite_number(value)
        text = f"{value:.{self._places}f}"
        return self._without_negative_zero(text)

    def decode(self, raw: str) -> float:
        if _DECIMAL_PATTERN.fullmatch(raw) is None:
            raise ContractViolation(f"invalid decimal: {raw!r}")
        value = float(raw)
        self._require_finite_number(value)
        return 0.0 if value == 0 else value

    def _require_finite_number(self, value: float) -> None:
        if isinstance(value, bool) or not math.isfinite(value):
            raise ContractViolation(f"invalid decimal: {value!r}")

    def _without_negative_zero(self, text: str) -> str:
        if text.startswith("-") and float(text) == 0:
            return text[1:]
        return text
