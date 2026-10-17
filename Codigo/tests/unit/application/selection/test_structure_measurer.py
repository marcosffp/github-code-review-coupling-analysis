from datetime import date, datetime, timedelta

from revarq.application.selection.structure_measurer import StructureMeasurer, pilot_pull_requests
from revarq.application.selection.structure_probe import StructureProbe
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from tests.fakes.builders import pull_request
from tests.fakes.structure_builders import structure_measures

REPO = RepoId("o", "r")
GRID = FixedWindowGrid(date(2024, 12, 31), days=30, count=4)


class _Commits:
    def __init__(self, known: dict[int, str] | None = None) -> None:
        self.moments: list[datetime] = []
        self.known = known

    def last_commit_until(self, repo: RepoId, moment: datetime) -> CommitPoint | None:
        self.moments.append(moment)
        if self.known is not None and len(self.moments) not in self.known:
            return None
        char = "1" if len(self.moments) == 1 else "2"
        return CommitPoint(Sha(char * 40), moment)


class _Assessor:
    def __init__(self) -> None:
        self.probes: list[StructureProbe] = []

    def assess(self, probe: StructureProbe) -> StructureAssessment:
        self.probes.append(probe)
        return StructureAssessment(structure_measures())


def _pr(number: int, **overrides: object) -> object:
    return pull_request(
        number=number,
        merge_commit_sha=Sha(f"{number:040x}"),
        parent_sha=Sha(f"{number + 1000:040x}"),
        files=(ChangedFile("a.py", 1, 0),),
        **overrides,
    )


def test_the_probe_uses_the_first_and_last_snapshot_of_the_grid() -> None:
    commits, assessor = _Commits(), _Assessor()
    measurer = StructureMeasurer(REPO, Language.PYTHON, GRID, commits, assessor.assess, 20)

    measurer.measure((_pr(1),))  # type: ignore[arg-type]

    probe = assessor.probes[0]
    assert commits.moments == [
        GRID.snapshot_moment(1),
        GRID.snapshot_moment(4) - timedelta(seconds=1),  # estritamente antes do corte
    ]
    assert (probe.first_sha, probe.last_sha) == (Sha("1" * 40), Sha("2" * 40))
    assert probe.language is Language.PYTHON


def test_the_pilot_keeps_the_listed_paths_with_the_renamed_original() -> None:
    renamed = ChangedFile("new.py", 1, 1, FileStatus.RENAMED, "old.py")
    pr = pull_request(
        number=5,
        merge_commit_sha=Sha("5" * 40),
        parent_sha=Sha("6" * 40),
        files=(renamed, ChangedFile("b.py", 1, 0)),
    )

    [pilot] = pilot_pull_requests((pr,), 20)

    assert pilot.listed_paths == frozenset({"new.py", "old.py", "b.py"})
    assert (pilot.parent, pilot.merge) == (Sha("6" * 40), Sha("5" * 40))


def test_the_pilot_skips_prs_that_cannot_be_compared_and_spreads_the_rest() -> None:
    truncated = pull_request(number=1, truncated=True, files=(ChangedFile("a", 1, 0),))
    orphan = pull_request(number=2, parent_sha=None, files=(ChangedFile("a", 1, 0),))
    empty = pull_request(number=3, files=())
    usable = [_pr(n) for n in range(10, 50)]

    pilot = pilot_pull_requests((truncated, orphan, empty, *usable), 20)  # type: ignore[arg-type]

    assert len(pilot) == 20
    assert pilot[0].merge == Sha(f"{10:040x}")
    assert pilot == pilot_pull_requests((truncated, orphan, empty, *usable), 20)  # type: ignore[arg-type]


def test_without_usable_prs_or_snapshots_the_candidate_cannot_be_measured() -> None:
    assessor = _Assessor()
    no_prs = StructureMeasurer(REPO, Language.PYTHON, GRID, _Commits(), assessor.assess, 20)
    no_commit = StructureMeasurer(REPO, Language.PYTHON, GRID, _Commits({}), assessor.assess, 20)

    assert no_prs.measure(()).failure == "no pull request with parent, merge commit and file list"
    assert no_commit.measure((_pr(1),)).failure == (  # type: ignore[arg-type]
        "no commit on the default branch at the first or last window of the grid"
    )
    assert assessor.probes == []
