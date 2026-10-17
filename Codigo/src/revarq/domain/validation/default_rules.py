"""Lista padrão de regras de validação usada pelo ``revarq-validate``.

Itens da seção 3.9 que não viram regra aqui, e onde cada um é garantido:

- coluna faltando, sobrando ou fora de ordem: o leitor CSV;
- SHA com tamanho errado: ``Sha``;
- data fora do formato UTC e valores ``NA`` e ``-``: os codecs;
- ``merged_at < created_at`` e arquivos discutidos acima dos alterados:
  ``PullRequestRecord``;
- ``i`` fora de [0, 1]: ``CouplingRecord``;
- as tabelas de detalhe do PR (arquivos, reviews, comentários e commits) são conferidas pelas
  quatro regras seguintes: filho sem PR, contagens que não batem e truncamento sem marcação;
- o layout de módulos congelado (``modulos`` e ``modulos_resumo``) é conferido pelas duas
  duas regras seguintes: arquivo de produção sem dono e módulo contêiner;
- o grafo por snapshot (``arestas_snapshot``, ``nao_resolvidos`` e ``snapshot_modulos``) é
  conferido pela última regra: registro de não resolvidos completo e razão dentro do corte;
- as respostas de acoplamento por PR (``pr_arestas``) são conferidas pelas duas regras seguintes:
  cobertura do censo e coerência das respostas;
- a fronteira por módulo e janela (``modulo_janela``) é conferida pela última regra: uma linha por
  módulo do layout e por janela com snapshot;
- o gate da extração local ao diff (``diff_local``) é conferido pela última regra;
- chave duplicada, e coluna ou formato inválido: o ``CsvContractLoader`` as reporta como
  as violações ``duplicate_key`` e ``format``, e o escritor CSV recusa chave repetida na escrita.
"""

from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.snapshot_plan import SnapshotPlan
from revarq.domain.validation.child_rows_have_pull_request import ChildRowsHavePullRequest
from revarq.domain.validation.comment_count_matches_rows import CommentCountMatchesRows
from revarq.domain.validation.delta_sample_consistency import DeltaSampleConsistency
from revarq.domain.validation.diff_local_gate import DiffLocalGate
from revarq.domain.validation.edge_commits_are_known import EdgeCommitsAreKnown
from revarq.domain.validation.edge_paths_are_relative import EdgePathsAreRelative
from revarq.domain.validation.extractor_consistent_per_repo import ExtractorConsistentPerRepo
from revarq.domain.validation.file_count_matches_rows import FileCountMatchesRows
from revarq.domain.validation.fixed_window_matches_merge_date import (
    FixedWindowMatchesMergeDate,
    WindowOf,
)
from revarq.domain.validation.instability_matches_coupling import InstabilityMatchesCoupling
from revarq.domain.validation.minimum_pull_requests import MinimumPullRequests
from revarq.domain.validation.module_window_complete import ModuleWindowComplete
from revarq.domain.validation.modules_cover_the_layout import ModulesCoverTheLayout
from revarq.domain.validation.no_container_module import NoContainerModule
from revarq.domain.validation.pr_edges_consistency import PrEdgesConsistency
from revarq.domain.validation.pr_edges_cover_the_census import PrEdgesCoverTheCensus
from revarq.domain.validation.snapshots_cover_the_grid import SnapshotsCoverTheGrid
from revarq.domain.validation.starter_has_all_releases import StarterHasAllReleases
from revarq.domain.validation.truncation_is_marked import TruncationIsMarked
from revarq.domain.validation.unresolved_ratio_within_limit import UnresolvedRatioWithinLimit
from revarq.domain.validation.validation_rule import ValidationRule
from revarq.domain.validation.window_matches_releases import WindowMatchesReleases

__all__ = ["default_validation_rules"]


def default_validation_rules(
    grid: FixedWindowGrid | None = None,
    unresolved_ratio_max: float = 0.3,
    diff_local_min_agreement: float = 0.95,
    snapshots: SnapshotPlan | None = None,
    pr_windows: WindowOf | None = None,
) -> tuple[ValidationRule, ...]:
    """As regras da 3.9; ``grid`` (``[study]``) liga a cobertura dos snapshots.

    ``snapshots`` (o plano de snapshots, se diferente da grade) tem prioridade na cobertura dos
    snapshots; ``pr_windows`` (o calendário v1.3) vale no lugar da grade para a janela dos PRs.
    ``unresolved_ratio_max`` é o corte de ``[study] unresolved_ratio_max`` da regra de
    extratibilidade; ``diff_local_min_agreement`` é o de ``[study] diff_local_min_agreement`` do
    gate da extração local ao diff.
    """
    return (
        WindowMatchesReleases(),
        InstabilityMatchesCoupling(),
        EdgeCommitsAreKnown(),
        EdgePathsAreRelative(),
        ExtractorConsistentPerRepo(),
        StarterHasAllReleases(),
        MinimumPullRequests(),
        DeltaSampleConsistency(),
        ChildRowsHavePullRequest(),
        CommentCountMatchesRows(),
        FileCountMatchesRows(),
        TruncationIsMarked(),
        SnapshotsCoverTheGrid(snapshots if snapshots is not None else grid),
        FixedWindowMatchesMergeDate(
            pr_windows if pr_windows is not None else grid,
            allow_unwindowed=pr_windows is not None,
        ),
        ModulesCoverTheLayout(),
        NoContainerModule(),
        UnresolvedRatioWithinLimit(unresolved_ratio_max),
        PrEdgesCoverTheCensus(),
        PrEdgesConsistency(),
        ModuleWindowComplete(),
        DiffLocalGate(diff_local_min_agreement),
    )
