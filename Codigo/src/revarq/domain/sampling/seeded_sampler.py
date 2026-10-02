"""Sorteio reprodutível a partir de uma semente."""

import hashlib
import random
from collections.abc import Sequence

from revarq.domain.errors import ContractViolation

__all__ = ["SeededSampler"]


class SeededSampler:
    def __init__(self, seed: int) -> None:
        self._seed = seed

    def derive(self, label: str) -> "SeededSampler":
        """Cria um sorteador independente, com semente derivada de ``(seed, label)``."""
        digest = hashlib.sha256(f"{self._seed}:{label}".encode()).digest()
        return SeededSampler(int.from_bytes(digest[:8], "big"))

    def sample[T](self, items: Sequence[T], k: int) -> list[T]:
        if k < 0:
            raise ContractViolation(f"sample size must be >= 0, got {k}")
        return random.Random(self._seed).sample(list(items), min(k, len(items)))
