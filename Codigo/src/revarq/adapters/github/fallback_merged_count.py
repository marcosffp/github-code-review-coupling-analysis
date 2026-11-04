"""T6 com segunda estratégia: se a contagem GraphQL falha, tenta a REST (documento v1.3, 3.9)."""

from datetime import datetime

from revarq.domain.errors import PermanentError, RepositoryUnavailable, TransientError
from revarq.domain.models.repo_id import RepoId
from revarq.ports.merged_count import MergedCountSource
from revarq.ports.run_logger import RunLogger

__all__ = ["FallbackMergedCount"]


class FallbackMergedCount:
    """Falha técnica da primeira fonte (rede, 5xx, resposta inconsistente) tenta a segunda.

    Repositório ausente não tem segunda chance: a REST diria o mesmo. Se as duas falham, o erro
    da segunda sobe e o T6 fica ``FALHA``, nunca ``REPROVA``.
    """

    def __init__(
        self, primary: MergedCountSource, secondary: MergedCountSource, logger: RunLogger
    ) -> None:
        self._primary = primary
        self._secondary = secondary
        self._logger = logger

    def merged_count_between(
        self, repo: RepoId, start: datetime, end: datetime, base_branch: str | None = None
    ) -> int:
        try:
            return self._primary.merged_count_between(repo, start, end, base_branch)
        except RepositoryUnavailable:
            raise
        except (TransientError, PermanentError) as error:
            self._logger.info(f"{repo.value}: GraphQL merged count failed ({error}); trying REST")
            return self._secondary.merged_count_between(repo, start, end, base_branch)
