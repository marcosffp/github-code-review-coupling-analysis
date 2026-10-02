"""Lista padrão de regras de validação usada pelo ``revarq-validate``.

Itens da seção 3.9 que não viram regra aqui, e onde cada um é garantido:

- coluna faltando, sobrando ou fora de ordem: o leitor CSV;
- SHA com tamanho errado: ``Sha``;
- data fora do formato UTC e valores ``NA`` e ``-``: os codecs;
- ``merged_at < created_at`` e arquivos discutidos acima dos alterados:
  ``PullRequestRecord``;
- ``i`` fora de [0, 1]: ``CouplingRecord``;
- chave duplicada, e coluna ou formato inválido: o ``CsvContractLoader`` as reporta como
  as violações ``duplicate_key`` e ``format``, e o escritor CSV recusa chave repetida na escrita.
"""

from revarq.domain.validation.delta_sample_consistency import DeltaSampleConsistency
from revarq.domain.validation.edge_commits_are_known import EdgeCommitsAreKnown
from revarq.domain.validation.edge_paths_are_relative import EdgePathsAreRelative
from revarq.domain.validation.extractor_consistent_per_repo import ExtractorConsistentPerRepo
from revarq.domain.validation.instability_matches_coupling import InstabilityMatchesCoupling
from revarq.domain.validation.minimum_pull_requests import MinimumPullRequests
from revarq.domain.validation.starter_has_all_releases import StarterHasAllReleases
from revarq.domain.validation.validation_rule import ValidationRule
from revarq.domain.validation.window_matches_releases import WindowMatchesReleases

__all__ = ["default_validation_rules"]


def default_validation_rules() -> tuple[ValidationRule, ...]:
    return (
        WindowMatchesReleases(),
        InstabilityMatchesCoupling(),
        EdgeCommitsAreKnown(),
        EdgePathsAreRelative(),
        ExtractorConsistentPerRepo(),
        StarterHasAllReleases(),
        MinimumPullRequests(),
        DeltaSampleConsistency(),
    )
