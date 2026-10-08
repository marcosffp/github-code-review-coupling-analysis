"""Uma execução da medição nova (janelas, módulos, arestas por PR) sobre o mundo com git real."""

from pathlib import Path

from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.cli.aggregate_coupling import main as aggregate_coupling
from revarq.cli.aggregate_module_windows import main as aggregate_module_windows
from revarq.cli.analyze import main as analyze
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.collect_releases import main as collect_releases
from revarq.cli.collect_snapshots import main as collect_snapshots
from revarq.cli.compute_delta import main as compute_delta
from revarq.cli.compute_metrics import main as compute_metrics
from revarq.cli.consolidate import main as consolidate
from revarq.cli.define_modules import main as define_modules
from revarq.cli.extract_edges import main as extract_edges
from revarq.cli.extract_pr_edges import main as extract_pr_edges
from revarq.cli.extract_snapshot_edges import main as extract_snapshot_edges
from revarq.cli.validate import main as validate
from revarq.cli.validate_diff_local import main as validate_diff_local
from revarq.domain.models.language import Language
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from tests.e2e.census_run import CensusRun, Command
from tests.e2e.measurement_world import MeasurementWorld, Template, build_measurement_world

__all__ = ["ANALYSIS", "ANALYSIS_STAGES", "STAGES", "STUDY", "MeasurementRun"]

STUDY = '\n[study]\nwindow_end = "2024-03-31"\nwindow_count = 4\n'
"""Quatro janelas de 30 dias: (2023-12-03, 2024-01-02], ..., (2024-03-02, 2024-04-01]."""

ANALYSIS = "\n[analysis]\nbootstrap_replicates = 30\n"
"""Poucas reamostragens: o mundo é pequeno e o teste precisa ser rápido."""

STAGES: tuple[Command, ...] = (
    collect_releases,
    collect_snapshots,
    collect_prs,
    define_modules,
    extract_snapshot_edges,
    extract_pr_edges,
    aggregate_module_windows,
    extract_edges,
    aggregate_coupling,
    compute_delta,
    validate_diff_local,
    validate,
)
"""A ordem de execução: a medição nova entre a coleta e a validação; as etapas de ΔI (a medição
antiga, que o Plano 11 troca) rodam porque as regras de validação delas continuam valendo."""

ANALYSIS_STAGES: tuple[Command, ...] = (consolidate, compute_metrics, analyze)
"""Depois da medição: junta os integrantes, calcula as métricas e roda a análise."""

_MODULE_COUNT = 3


class MeasurementRun(CensusRun):
    """O repositório git sintético de uma linguagem (``P5`` Python, ``P6`` TypeScript)."""

    def __init__(
        self, directory: Path, adapter: str, template: Template, language: Language
    ) -> None:
        clones = directory.with_name(f"{directory.name}-clones")
        self.measurement: MeasurementWorld = build_measurement_world(template, clones, language)
        super().__init__(directory, adapter, language=language, world=self.measurement.census)
        self.config_file.write_text(self.config_file.read_text(encoding="utf-8") + STUDY + ANALYSIS)

    def write_roster(self) -> None:
        """Titulares já checados à mão (a etapa de checagem usa as ferramentas reais)."""
        starters = [
            RepositoryRecord(
                repo_id=repo.repo_id,
                member=self.member,
                language=repo.language,
                status=RepositoryStatus.STARTER,
                module_count=_MODULE_COUNT,
                draw_position=position,
            )
            for position, repo in enumerate(self.repos, start=1)
        ]
        self.backend.writer(REPOS_SCHEMA, self.member.value).overwrite(starters)

    def chain(self, *options: str) -> list[int]:
        """Todas as etapas, em ordem, com as mesmas opções; devolve o código de cada uma."""
        return self.run(STAGES, *options)

    def analysis_chain(self, *options: str) -> list[int]:
        """``consolidate``, ``compute-metrics`` e ``analyze``, com as mesmas opções."""
        return self.run(ANALYSIS_STAGES, *options)
