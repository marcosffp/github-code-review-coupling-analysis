"""Controle de qualidade da coleta de PRs (protocolo 7.12), conferido na validação."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.models.collection_qc_record import CollectionQcRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["CODE", "FILE", "QualityVerdict", "check_collection_quality"]

CODE = "collection_qc_failed"
FILE = "qc_coleta.csv"


@dataclass(frozen=True, slots=True)
class QualityVerdict:
    """As linhas de controle já com a contagem do armazenamento relida, e as violações."""

    records: tuple[CollectionQcRecord, ...]
    violations: tuple[Violation, ...]


def check_collection_quality(
    data: ContractDataset, saved: Sequence[CollectionQcRecord]
) -> QualityVerdict:
    """Relê do armazenamento a contagem de PRs e de truncados e a confronta com as buscas.

    Os fatos das buscas (soma, bordas, teto, anomalias) vêm da linha que a coleta gravou; só a
    contagem do armazenamento é refeita, para que o veredito valha para os dados de agora. Um
    repositório com PRs gravados e sem linha de controle reprova (a coleta não registrou
    nada). Cada repositório reprovado vira uma violação que o cita.
    """
    stored = Counter(pr.repo_id for pr in data.pull_requests)
    truncated = Counter(pr.repo_id for pr in data.pull_requests if pr.truncated)
    by_repo = {record.repo_id: record for record in saved}
    records = tuple(
        record.with_storage(stored[repo], truncated[repo])
        for repo, record in sorted(by_repo.items(), key=lambda item: item[0].value)
    )
    missing = sorted((repo for repo in stored if repo not in by_repo), key=lambda r: r.value)
    violations = [*(_violation(r.repo_id, r.problems()) for r in records if not r.ok)]
    violations.extend(_violation(repo, ["no collection QC row was recorded"]) for repo in missing)
    violations.sort(key=lambda violation: violation.key)
    return QualityVerdict(records, tuple(violations))


def _violation(repo: RepoId, problems: list[str]) -> Violation:
    return Violation(CODE, FILE, repo.value, "; ".join(problems))
