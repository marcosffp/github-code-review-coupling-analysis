"""Monta a sonda estrutural de um candidato a partir da grade e dos PRs do funil e a mede."""

from collections.abc import Callable, Sequence
from datetime import timedelta

from revarq.application.selection.structure_probe import PilotPullRequest, StructureProbe
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.ports.snapshot_source import WindowCommitSource

__all__ = ["StructureMeasurer", "pilot_pull_requests"]

_STRICTLY_BEFORE = timedelta(seconds=1)
NO_PULL_REQUESTS = "no pull request with parent, merge commit and file list"
NO_SNAPSHOT = "no commit on the default branch at the first or last window of the grid"


class StructureMeasurer:
    """Mede um candidato: primeiro e último snapshot da grade e os PRs-piloto.

    O primeiro snapshot é o commit do fim da janela 1 e o último, o do fim da última janela
    (os mesmos que ``collect-snapshots`` usaria). Sem esses commits ou sem PR comparável não há
    o que medir, e o candidato reprova com o motivo.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - cada peça é uma dependência distinta
        self,
        repo: RepoId,
        language: Language,
        grid: FixedWindowGrid,
        commits: WindowCommitSource,
        assess: Callable[[StructureProbe], StructureAssessment],
        pilot_prs: int,
    ) -> None:
        self._repo = repo
        self._language = language
        self._grid = grid
        self._commits = commits
        self._assess = assess
        self._pilot_prs = pilot_prs

    def measure(self, pull_requests: Sequence[PullRequest]) -> StructureAssessment:
        pilot = pilot_pull_requests(pull_requests, self._pilot_prs)
        if not pilot:
            return StructureAssessment(None, NO_PULL_REQUESTS)
        first = self._commits.last_commit_until(self._repo, self._grid.snapshot_moment(1))
        # o snapshot final é o último commit estritamente anterior ao corte (v1.3, 6.2): a fonte
        # devolve o commit "até" o instante, então o instante é um segundo antes do corte
        last = self._commits.last_commit_until(
            self._repo, self._grid.snapshot_moment(self._grid.count) - _STRICTLY_BEFORE
        )
        if first is None or last is None:
            return StructureAssessment(None, NO_SNAPSHOT)
        probe = StructureProbe(self._repo, self._language, first.sha, last.sha, pilot)
        return self._assess(probe)


def pilot_pull_requests(
    pull_requests: Sequence[PullRequest], count: int
) -> tuple[PilotPullRequest, ...]:
    """Até ``count`` PRs comparáveis, espaçados por igual na ordem de número (reprodutível).

    Comparável é o PR integrado com commit de merge, pai e lista de arquivos completa (até o
    limite da API; a lista truncada nunca bate com o diff).
    """
    usable = sorted((pr for pr in pull_requests if _comparable(pr)), key=lambda pr: pr.number)
    if len(usable) > count:
        usable = [usable[index * len(usable) // count] for index in range(count)]
    return tuple(_pilot(pr) for pr in usable)


def _comparable(pr: PullRequest) -> bool:
    has_commits = pr.merge_commit_sha is not None and pr.parent_sha is not None
    return has_commits and bool(pr.files) and not pr.truncated


def _pilot(pr: PullRequest) -> PilotPullRequest:
    assert pr.parent_sha is not None
    assert pr.merge_commit_sha is not None
    paths = {file.path for file in pr.files}
    paths |= {file.previous_path for file in pr.files if file.previous_path is not None}
    return PilotPullRequest(pr.parent_sha, pr.merge_commit_sha, frozenset(paths))
