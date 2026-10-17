"""``metricas_modulo_par``: SAR do módulo na janela, churn e ΔI no par de snapshots (v1.3, RQ3).

Une as duas metades da unidade da RQ3: a exposição (os PRs mesclados na janela ``k`` que tocam o
módulo) e o desfecho (o churn das arestas entre módulos de ``S_{k-1}`` a ``S_k``). O módulo de um
arquivo de PR vem do layout congelado do snapshot final, o mesmo que atribui o módulo às arestas.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from revarq.application.study_structure import SnapshotTables
from revarq.domain.errors import PermanentError
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.study_metrics_records import ModulePairRecord, ModuleTotalRecord
from revarq.domain.study.calendar import StudyCalendar
from revarq.domain.study.module_sar import module_unit_sars
from revarq.ports.frozen_layout_source import FrozenLayoutSource
from revarq.ports.run_logger import RunLogger

__all__ = ["PrObservation", "module_pair_records", "module_total_records"]


type _Key = tuple[RepoId, tuple[str, int]]


@dataclass(frozen=True, slots=True)
class PrObservation:
    """Um PR da população de ajuste: onde mexeu, quando foi mesclado e o SAR dele."""

    repo_id: RepoId
    merged_at: datetime
    production_paths: Collection[str]
    sar: float
    sar_residual: float | None


def module_pair_records(  # noqa: PLR0913, PLR0917 - as fontes da exposição e do desfecho
    observations: Sequence[PrObservation],
    tables: SnapshotTables,
    layouts: FrozenLayoutSource,
    languages: Mapping[RepoId, Language],
    repositories: Iterable[RepoId],
    calendar: StudyCalendar,
    logger: RunLogger,
) -> list[ModulePairRecord]:
    """Uma linha por módulo do layout e par ``p`` de 1 a 14 (o 14 é o par final de 41 dias).

    Só entram os repositórios dados em ``repositories`` que têm snapshots gravados.
    """
    last = calendar.count + 1
    by_repo: dict[RepoId, list[PrObservation]] = defaultdict(list)
    for item in observations:
        by_repo[item.repo_id].append(item)
    exposures: dict[RepoId, _Exposure] = {}
    values: list[tuple[RepoId, tuple[str, int], float]] = []
    for repo in sorted(repositories, key=lambda r: r.value):
        if tables.of(repo) is None:
            continue
        layout = _layout(layouts, repo, languages[repo], logger)
        exposures[repo] = _exposure(repo, by_repo[repo], layout, calendar)
        values += exposures[repo].values
    sar = module_unit_sars(values)  # um só encolhimento, com μ e τ² estimados sobre todos
    rows: list[ModulePairRecord] = []
    for repo, exposure in exposures.items():
        snaps = tables.of(repo)
        assert snaps is not None
        for module in snaps.modules:
            for pair in range(1, last + 1):
                moved = tables.pair(repo, module, pair - 1, pair, snaps)
                key = (repo, (module, pair))
                unit = sar.get(key)
                rows.append(
                    ModulePairRecord(
                        repo_id=repo,
                        language=languages[repo],
                        module=module,
                        pair=pair,
                        prs=exposure.counts[key],
                        sar_mean=None if unit is None else unit.mean,
                        sar_shrunk=None if unit is None else unit.shrunk,
                        sar_residual=exposure.residual.get(key) if unit is not None else None,
                        files_before=moved.files_before,
                        churn_between=moved.churn_between,
                        churn_total=moved.churn_total,
                        instability_before=moved.instability_before,
                        instability_after=moved.instability_after,
                        na_reason=moved.na_reason,
                        churn_added=moved.churn_added,
                    )
                )
    return rows


def _layout(
    layouts: FrozenLayoutSource, repo: RepoId, language: Language, logger: RunLogger
) -> FrozenLayout | None:
    try:
        return layouts.layout_of(repo, language)
    except PermanentError as error:
        logger.info(f"{repo.value}: no module SAR: {error}")
        return None


def _period(moment: datetime, calendar: StudyCalendar) -> int | None:
    """A janela de 1 a ``count``, ``count + 1`` no resto de 41 dias, ``None`` fora do período."""
    window = calendar.window_of(moment)
    if window is not None:
        return window
    start, end = calendar.remainder_bounds()
    return calendar.count + 1 if start <= moment.astimezone(start.tzinfo) < end else None


@dataclass(frozen=True, slots=True)
class _Exposure:
    """As observações de um repositório por ``(módulo, par)``, antes do encolhimento."""

    values: list[tuple[RepoId, tuple[str, int], float]]
    residual: dict[_Key, float]
    counts: Counter[_Key]


def _exposure(
    repo: RepoId,
    observations: Sequence[PrObservation],
    layout: FrozenLayout | None,
    calendar: StudyCalendar,
) -> _Exposure:
    """SAR de cada PR por ``(módulo, par)``, o resíduo médio e o nº de PRs."""
    values: list[tuple[RepoId, tuple[str, int], float]] = []
    residuals: dict[_Key, list[float]] = defaultdict(list)
    counts: Counter[_Key] = Counter()
    if layout is not None:
        for item in observations:
            period = _period(item.merged_at, calendar)
            if period is None:
                continue
            modules = {layout.module_of(path) for path in item.production_paths} - {None}
            for module in sorted(m for m in modules if m is not None):
                key = (repo, (module, period))
                values.append((repo, (module, period), item.sar))
                counts[key] += 1
                if item.sar_residual is not None:
                    residuals[key].append(item.sar_residual)
    mean_residual = {key: sum(v) / len(v) for key, v in residuals.items() if v}
    return _Exposure(values, mean_residual, counts)


def module_total_records(  # noqa: PLR0913, PLR0917 - as mesmas fontes de ``module_pair_records``
    observations: Sequence[PrObservation],
    tables: SnapshotTables,
    layouts: FrozenLayoutSource,
    languages: Mapping[RepoId, Language],
    repositories: Iterable[RepoId],
    calendar: StudyCalendar,
    logger: RunLogger,
) -> list[ModuleTotalRecord]:
    """Uma linha por módulo do layout: o SAR do período inteiro e a estrutura do snapshot final."""
    by_repo: dict[RepoId, list[PrObservation]] = defaultdict(list)
    for item in observations:
        by_repo[item.repo_id].append(item)
    counts: Counter[_Key] = Counter()
    values: list[tuple[RepoId, tuple[str, int], float]] = []
    usable: list[RepoId] = []
    for repo in sorted(repositories, key=lambda r: r.value):
        if tables.of(repo) is None:
            continue
        usable.append(repo)
        layout = _layout(layouts, repo, languages[repo], logger)
        for item in by_repo[repo] if layout is not None else ():
            if _period(item.merged_at, calendar) is None:
                continue
            assert layout is not None
            touched = {layout.module_of(p) for p in item.production_paths}
            for module in sorted(m for m in touched if m is not None):
                values.append((repo, (module, 0), item.sar))
                counts[(repo, (module, 0))] += 1
    sar = module_unit_sars(values)  # um só encolhimento sobre todos os repositórios
    rows: list[ModuleTotalRecord] = []
    for repo in usable:
        snaps = tables.of(repo)
        assert snaps is not None
        for module in snaps.modules:
            unit = sar.get((repo, (module, 0)))
            state = tables.final_state(snaps, module, calendar.count + 1)
            rows.append(
                ModuleTotalRecord(
                    repo,
                    languages[repo],
                    module,
                    counts[(repo, (module, 0))],
                    None if unit is None else unit.mean,
                    None if unit is None else unit.shrunk,
                    None if state is None else state[0],
                    None if state is None else state[1],
                    None if state is None else state[2],
                )
            )
    return rows
