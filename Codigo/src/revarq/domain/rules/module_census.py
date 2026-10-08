"""Contagem de arquivos de produção por módulo de um layout congelado."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.rules.file_classification import classify_file

__all__ = ["LayoutCensus", "census_of", "without_empty_modules"]


@dataclass(frozen=True, slots=True)
class LayoutCensus:
    """Arquivos de produção do escopo do layout: por módulo, total e sem dono."""

    file_counts: tuple[tuple[str, int], ...]
    production_files: int
    unowned_files: int

    @property
    def largest_share(self) -> float | None:
        """Fração dos arquivos de produção do escopo que está no maior módulo."""
        if self.production_files == 0:
            return None
        return max((count for _, count in self.file_counts), default=0) / self.production_files


def census_of(layout: FrozenLayout, files: Iterable[str]) -> LayoutCensus:
    """Conta os arquivos de produção dentro do escopo do layout, por módulo dono."""
    counts: Counter[str] = Counter({module.name: 0 for module in layout.modules})
    unowned = 0
    total = 0
    for path in files:
        if not layout.in_scope(path) or not classify_file(path, layout.language).is_production:
            continue
        total += 1
        owner = layout.module_of(path)
        if owner is None:
            unowned += 1
        else:
            counts[owner] += 1
    return LayoutCensus(tuple(sorted(counts.items())), total, unowned)


def without_empty_modules(layout: FrozenLayout, files: Iterable[str]) -> FrozenLayout:
    """Layout sem os módulos que não recebem nenhum arquivo de produção de ``files``.

    Tirar um módulo vazio não muda o dono de nenhum arquivo de produção.
    """
    present = {name for name, count in census_of(layout, files).file_counts if count > 0}
    kept = tuple(module for module in layout.modules if module.name in present)
    return FrozenLayout(layout.language, layout.scope, kept)
