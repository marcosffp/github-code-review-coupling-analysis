"""Schema de ``candidatos_estrutura``: o piloto estrutural do candidato (5.5, 5.6)."""

from typing import Final

from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.shared import FLAG, INTEGER, RATIO, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord

__all__ = ["CANDIDATE_STRUCTURE_SCHEMA"]

CANDIDATE_STRUCTURE_SCHEMA: Final = Schema(
    name="candidatos_estrutura",
    folder="dados",
    record_type=CandidateStructureRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", LanguageCodec()),
        Column("aprovado", "passed", FLAG),
        Column("detalhe", "detail", TEXT),
        Column("n_modulos", "module_count", INTEGER, optional=True),
        Column("pct_maior_modulo", "largest_module_share", RATIO, optional=True),
        Column("pct_arestas_entre_modulos", "cross_edge_share", RATIO, optional=True),
        Column("pct_modulos_no_inicio", "retained_share", RATIO, optional=True),
        Column("pct_arquivos_com_aresta_saida", "edge_coverage", RATIO, optional=True),
        Column("razao_nao_resolvidos", "unresolved_ratio", RATIO, optional=True),
        Column("segundos_extracao", "extraction_seconds", RATIO, optional=True),
        Column("pct_diff_confere", "diff_agreement", RATIO, optional=True),
    ),
    key=("repo_id",),
)
