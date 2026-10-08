"""Caminhos das pastas de dados (seção 3.5), a partir de ``run.data_dir``."""

from dataclasses import dataclass
from pathlib import Path

from revarq.domain.models.member import Member

__all__ = ["DataPaths"]


@dataclass(frozen=True, slots=True)
class DataPaths:
    root: Path

    @property
    def raw(self) -> Path:
        return self.root / "brutos"

    @property
    def data(self) -> Path:
        return self.root / "dados"

    @property
    def metrics(self) -> Path:
        return self.root / "metricas"

    @property
    def analysis(self) -> Path:
        return self.root / "analise"

    @property
    def charts(self) -> Path:
        return self.root / "graficos"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def export(self) -> Path:
        return self.root / "exportacao"

    @property
    def work(self) -> Path:
        return self.root / "work"

    @property
    def modules(self) -> Path:
        """Pasta do ``modules.json`` de cada repositório (``modulos/<owner__name>/``)."""
        return self.root / "modulos"

    def log_file(self, member: Member) -> Path:
        return self.logs / f"execucao_{member.value}.log"

    def validation_report(self, member: Member) -> Path:
        return self.logs / f"validacao_{member.value}.txt"

    def justifications(self, member: Member) -> Path:
        return self.logs / f"justificativas_{member.value}.txt"

    def collection_qc(self, member: Member) -> Path:
        return self.logs / f"qc_coleta_{member.value}.csv"

    def extractability(self, member: Member) -> Path:
        return self.logs / f"extratibilidade_{member.value}.csv"

    @property
    def validation(self) -> Path:
        """Pasta dos arquivos do gate da extração local ao diff (``validacao/``)."""
        return self.root / "validacao"

    def diff_local_summary(self, member: Member) -> Path:
        return self.validation / f"diff_local_resumo_{member.value}.csv"

    def run_metadata(self, member: Member) -> Path:
        return self.logs / f"metadados_{member.value}.json"
