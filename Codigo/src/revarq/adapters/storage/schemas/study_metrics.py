"""Schemas das métricas v1.3 (repositório, PR, repositório por janela e confiabilidade).

São ``metricas_repositorio``, ``metricas_pr_v13``, ``metricas_repo_janela`` e
``metricas_confiabilidade_v13``.

Os nomes levam ``v13`` onde já existe uma tabela do protocolo anterior (``metricas_pr_sar``), que
não muda: aquela mede o SAR por min-max/ranks simples sobre a grade de 30 dias.
"""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import (
    FLAG,
    HOURS,
    INTEGER,
    PRECISE_RATIO,
    REPO_ID,
    TEXT,
)
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.language import Language
from revarq.domain.models.study_metrics_records import (
    ModulePairRecord,
    ModuleTotalRecord,
    PullRequestActivityRecord,
    ReliabilityRecord,
    RepositoryReviewRecord,
    RepositoryWindowRecord,
)

__all__ = [
    "MODULE_PAIR_SCHEMA",
    "MODULE_TOTAL_SCHEMA",
    "RELIABILITY_SCHEMA",
    "REPOSITORY_REVIEW_SCHEMA",
    "REPOSITORY_WINDOW_SCHEMA",
    "STUDY_PULL_REQUEST_SCHEMA",
]

REPOSITORY_REVIEW_SCHEMA: Final = Schema(
    name="metricas_repositorio",
    folder="metricas",
    record_type=RepositoryReviewRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("n_prs_humanos", "human_prs", INTEGER),
        Column("n_prs_revisados", "reviewed_prs", INTEGER),
        Column("dr", "dr", PRECISE_RATIO, optional=True),
        Column("ti_horas", "ti_hours", HOURS, optional=True),
        Column("ar", "ar", PRECISE_RATIO, optional=True),
        Column("nr", "nr", INTEGER),
        Column("linhas_producao", "production_loc", INTEGER, optional=True),
        Column("idade_anos", "age_years", HOURS, optional=True),
        Column("tem_ci", "has_ci", FLAG, optional=True),
        Column("n_autores_prs", "contributors", INTEGER, optional=True),
    ),
    key=("repo_id",),
)

STUDY_PULL_REQUEST_SCHEMA: Final = Schema(
    name="metricas_pr_v13",
    folder="metricas",
    record_type=PullRequestActivityRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("janela", "window", INTEGER, optional=True),
        Column("n_arquivos_producao", "production_files", INTEGER),
        Column("c_pr", "comments_per_file", PRECISE_RATIO),
        Column("i_pr", "iteration_rate", PRECISE_RATIO),
        Column("a_pr", "coverage", PRECISE_RATIO),
        Column("n_pr", "reviewers", INTEGER),
        Column("n_reviews_validos", "valid_reviews", INTEGER),
        Column("rank_c", "rank_comments", PRECISE_RATIO),
        Column("rank_i", "rank_iterations", PRECISE_RATIO),
        Column("rank_a", "rank_coverage", PRECISE_RATIO),
        Column("rank_n", "rank_reviewers", PRECISE_RATIO),
        Column("sar", "sar", PRECISE_RATIO),
        Column("sar_igual", "sar_equal", PRECISE_RATIO),
        Column("sar_residual", "sar_residual", PRECISE_RATIO, optional=True),
        Column("linhas_alteradas", "changed_lines", INTEGER),
        Column("n_modulos_tocados", "touched_module_count", INTEGER),
    ),
    key=("repo_id", "pr_id"),
)

REPOSITORY_WINDOW_SCHEMA: Final = Schema(
    name="metricas_repo_janela",
    folder="metricas",
    record_type=RepositoryWindowRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("janela", "window", INTEGER),
        Column("n_prs", "prs", INTEGER),
        Column("n_prs_revisados", "reviewed_prs", INTEGER),
        Column("x_k", "exposure", PRECISE_RATIO, optional=True),
        Column("elegivel_rq4", "eligible_rq4", FLAG),
        Column("arestas_entre", "edges", INTEGER, optional=True),
        Column("crescimento", "growth", PRECISE_RATIO, optional=True),
        Column("arestas_entre_inicial", "edges_start", INTEGER, optional=True),
    ),
    key=("repo_id", "janela"),
)

RELIABILITY_SCHEMA: Final = Schema(
    name="metricas_confiabilidade_v13",
    folder="metricas",
    record_type=ReliabilityRecord,
    columns=(
        Column("escopo", "scope", TEXT),
        Column("n_unidades", "units", INTEGER),
        Column("n_observacoes", "observations", INTEGER),
        Column("icc", "icc", PRECISE_RATIO, optional=True),
        Column("tamanho_mediano", "median_size", HOURS, optional=True),
        Column("confiabilidade", "reliability", PRECISE_RATIO, optional=True),
        Column("veredito", "verdict", TEXT, optional=True),
    ),
    key=("escopo",),
)

MODULE_PAIR_SCHEMA: Final = Schema(
    name="metricas_modulo_par",
    folder="metricas",
    record_type=ModulePairRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("modulo", "module", TEXT),
        Column("par", "pair", INTEGER),
        Column("n_prs", "prs", INTEGER),
        Column("sar_medio", "sar_mean", PRECISE_RATIO, optional=True),
        Column("sar_encolhido", "sar_shrunk", PRECISE_RATIO, optional=True),
        Column("sar_residual", "sar_residual", PRECISE_RATIO, optional=True),
        Column("n_arquivos_anterior", "files_before", INTEGER, optional=True),
        Column("churn_entre", "churn_between", INTEGER, optional=True),
        Column("churn_total", "churn_total", INTEGER, optional=True),
        Column("i_anterior", "instability_before", PRECISE_RATIO, optional=True),
        Column("i_posterior", "instability_after", PRECISE_RATIO, optional=True),
        Column("motivo_na", "na_reason", TEXT, optional=True),
        Column("churn_entre_adicionadas", "churn_added", INTEGER, optional=True),
    ),
    key=("repo_id", "modulo", "par"),
)

MODULE_TOTAL_SCHEMA: Final = Schema(
    name="metricas_modulo_total",
    folder="metricas",
    record_type=ModuleTotalRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("modulo", "module", TEXT),
        Column("n_prs", "prs", INTEGER),
        Column("sar_medio", "sar_mean", PRECISE_RATIO, optional=True),
        Column("sar_encolhido", "sar_shrunk", PRECISE_RATIO, optional=True),
        Column("i_final", "instability", PRECISE_RATIO, optional=True),
        Column("b_final", "boundary", INTEGER, optional=True),
        Column("n_arquivos_final", "files", INTEGER, optional=True),
    ),
    key=("repo_id", "modulo"),
)
