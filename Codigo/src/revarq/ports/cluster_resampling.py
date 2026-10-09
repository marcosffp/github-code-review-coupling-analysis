"""Portas do bootstrap de repositórios e da análise de poder e atenuação."""

from collections.abc import Callable, Mapping, Sequence
from typing import Protocol

from revarq.domain.inference.resampling import BootstrapSummary, Reliability

__all__ = ["ClusterBootstrap", "StatisticalPower"]


class ClusterBootstrap(Protocol):
    def bootstrap_clusters[Row](
        self,
        data: Mapping[str, Sequence[Row]],
        statistic: Callable[[Sequence[Row]], float | None],
        n: int = 2000,
        seed: int = 42,
    ) -> BootstrapSummary:
        """Bootstrap de repositórios inteiros.

        ``data`` mapeia cada repositório às suas linhas. Cada reamostragem sorteia
        ``len(data)`` repositórios com reposição e passa à ``statistic`` as linhas deles
        concatenadas (um repositório sorteado duas vezes entra duas vezes). Uma estatística
        que devolve ``None``/NaN ou levanta erro numérico descarta a reamostragem. Determinístico
        dada a semente.
        """
        ...


class StatisticalPower(Protocol):
    def minimum_detectable_rho(
        self, n_effective: float, power: float, alpha: float = 0.05
    ) -> float | None:
        """Menor |rho| detectável (Fisher z, bicaudal); ``None`` com ``n_effective <= 3``."""
        ...

    def kish_effective_n(self, cluster_sizes: Sequence[int]) -> float:
        """n efetivo de Kish: ``(Σ n_i)² / Σ n_i²``."""
        ...

    def conservative_effective_n(self, cluster_sizes: Sequence[int]) -> int:
        """n efetivo conservador: o número de repositórios não vazios."""
        ...

    def split_half_reliability(
        self,
        units: Sequence[Sequence[float]],
        groups: Sequence[str],
        seed: int = 42,
        n_splits: int = 100,
    ) -> Reliability:
        """Confiabilidade split-half do SAR por unidade, dentro do repositório.

        Cada unidade (módulo x janela) traz os valores de SAR dos seus PRs.
        """
        ...

    def attenuation_corrected(self, rho: float, reliability: float) -> float | None:
        """Atenuação corrigida ``rho / sqrt(confiabilidade)``; ``None`` se a confiabilidade <= 0."""
        ...

    def ci_excludes(self, ci_low: float, ci_high: float, rho_threshold: float) -> bool:
        """Se o IC cabe em ``(-limiar, +limiar)``, isto é, exclui ``|rho| >= limiar``."""
        ...
