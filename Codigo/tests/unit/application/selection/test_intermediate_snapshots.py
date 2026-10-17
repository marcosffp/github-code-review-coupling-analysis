from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path

import pytest

from revarq.application.funnel_v13.evidence import StructuralMeasures
from revarq.application.selection.intermediate_snapshots import IntermediateSnapshots
from revarq.domain.errors import PermanentError
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_extraction import SnapshotExtraction
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.study.calendar import STUDY_CALENDAR as CAL
from tests.fakes.builders import account, changed_file, pull_request, review
from tests.fakes.fake_local_code import FakeCheckout
from tests.fakes.fake_snapshot_source import FakeWindowCommitSource

_REPO = RepoId.from_full_name("o/r")
_LAYOUT = FrozenLayout(
    Language.PYTHON,
    ("src",),
    (
        FrozenModule("pkg.a", "src/pkg/a", ModuleRule.PYTHON_SUBPACKAGE),
        FrozenModule("pkg.b", "src/pkg/b", ModuleRule.PYTHON_SUBPACKAGE),
        FrozenModule("pkg.c", "src/pkg/c", ModuleRule.PYTHON_SUBPACKAGE),
    ),
)
_PASSING = StructuralMeasures(
    modules=5,
    modules_with_instability=5,
    cross_edges=25,
    production_files=100,
    parsed_files=100,
    edges=50,
    unresolved_edges=0,
    valid_pairs=None,
)


def _sha(index: int) -> Sha:
    return Sha(f"{index:040x}")


def _files(edges: int, *, broken: int = 0) -> list[str]:
    """``edges`` pares a/x_i.py -> b/y_i.py, mais ``broken`` arquivos de produção sem parse."""
    paths = [f"src/pkg/a/x{i}.py" for i in range(edges)]
    paths += [f"src/pkg/b/y{i}.py" for i in range(edges)]
    paths += [f"src/pkg/c/z{i}.py" for i in range(broken)]
    return paths


class _Layouts:
    def build(self, root: Path, files: tuple[str, ...]) -> FrozenLayout:
        return _LAYOUT


class _Extractor:
    """Uma aresta ``a -> b`` por par de arquivos; os ``z*`` não foram lidos."""

    def __init__(self, failing: frozenset[Sha] = frozenset()) -> None:
        self._failing = failing
        self.calls: list[str] = []

    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        self.calls.append(root.name)
        if Sha(root.name) in self._failing:
            raise PermanentError("boom")
        xs = sorted(f for f in files if "/a/" in f)
        ys = sorted(f for f in files if "/b/" in f)
        edges = tuple(FileEdge(x, y) for x, y in zip(xs, ys, strict=False))
        unparsed = tuple(f for f in files if "/c/" in f)
        return SnapshotExtraction("fake", edges, (), unparsed, len(files))


class _World:
    """Um repositório cujo snapshot ``S_k`` tem ``k + 1`` arestas entre módulos."""

    def __init__(
        self, *, first_snapshot: int = 0, broken: dict[int, int] | None = None, failing: int = -1
    ) -> None:
        self.shas: dict[int, Sha] = {}
        history: list[CommitPoint] = []
        files: dict[tuple[RepoId, Sha], Sequence[str]] = {}
        broken = broken or {}
        for k in range(first_snapshot, CAL.count + 2):
            moment = CAL.snapshot_moment(min(k, CAL.count)) - timedelta(days=1)
            if k == CAL.count + 1:
                moment = CAL.cutoff - timedelta(days=1)
            sha = _sha(k + 1)
            self.shas[k] = sha
            history.append(CommitPoint(sha, moment))
            files[(_REPO, sha)] = _files(k + 1, broken=broken.get(k, 0))
        self.history = history
        self.files = files
        self.commits = FakeWindowCommitSource({_REPO: history})
        self.checkout = FakeCheckout(files)
        self.extractor = _Extractor(
            frozenset({self.shas[failing]}) if failing >= 0 else frozenset()
        )

    def snapshots(self, thresholds: FunnelV13Thresholds | None = None) -> IntermediateSnapshots:
        return IntermediateSnapshots(
            commits=self.commits,
            checkout=self.checkout,
            layouts=lambda language: _Layouts(),
            extractors=lambda language: self.extractor,
            thresholds=thresholds or FunnelV13Thresholds(),
            bots=BotDetector(),
            ai_agents=AiAgentDetector(),
        )


def _prs(
    windows: dict[int, int], *, reviewed: bool = True, path: str = "src/pkg/a/x0.py"
) -> list[PullRequest]:
    """``windows[k]`` PRs humanos mesclados na janela ``k``, com um review válido cada."""
    prs: list[PullRequest] = []
    number = 0
    for window, count in windows.items():
        start, _ = CAL.bounds(window)
        for i in range(count):
            number += 1
            created = start + timedelta(hours=i)
            merged = created + timedelta(hours=30)
            reviews = (
                (review("bob", created + timedelta(hours=1), state=ReviewState.APPROVED),)
                if reviewed
                else ()
            )
            prs.append(
                pull_request(
                    number=number,
                    author=account("alice"),
                    created_at=created,
                    merged_at=merged,
                    reviews=reviews,
                    files=(changed_file(path),),
                )
            )
    return prs


def _complete(world: _World, prs: list[PullRequest]) -> StructuralMeasures:
    return world.snapshots().complete(_REPO, Language.PYTHON, _PASSING, prs)


def test_valid_pairs_count_the_windows_with_exposure_and_growth() -> None:
    world = _World()
    prs = _prs(dict.fromkeys((1, 2, 3, 4, 5), 10))

    result = _complete(world, prs)

    assert result.valid_pairs == 5
    assert result.pairs is not None
    assert result.pairs.reviewed_by_window[:6] == (10, 10, 10, 10, 10, 0)
    # S_k tem k + 1 arestas entre módulos
    assert result.pairs.edges_by_snapshot == tuple(range(1, 15))
    assert result.pair_failure is None


def test_pairs_do_not_need_consecutive_windows() -> None:
    world = _World()

    result = _complete(world, _prs(dict.fromkeys((1, 3, 5, 7), 10)))

    assert result.valid_pairs == 4


def test_too_few_reviewed_prs_in_a_window_leaves_it_without_exposure() -> None:
    world = _World()
    prs = _prs({1: 10, 2: 9, 3: 10, 4: 10, 5: 10})

    assert _complete(world, prs).valid_pairs == 4  # a janela 2 tem 9 < n_min = 10


def test_snapshots_use_the_last_commit_strictly_before_t_k() -> None:
    world = _World()
    exactly_t3 = CommitPoint(_sha(99), CAL.snapshot_moment(3))
    world.history.append(exactly_t3)
    world.files[(_REPO, _sha(99))] = _files(40)

    result = _complete(world, _prs(dict.fromkeys((1, 2, 3), 10)))

    assert result.pairs is not None
    assert result.pairs.edges_by_snapshot[3] == 4  # o commit de T_3 em ponto ficou de fora
    assert (_REPO, _sha(99)) not in world.checkout.calls


def test_a_repository_younger_than_a_snapshot_has_na_there_not_a_failure() -> None:
    world = _World(first_snapshot=4)

    result = _complete(world, _prs(dict.fromkeys((1, 2, 3, 5, 6), 10)))

    assert result.pairs is not None
    assert result.pairs.edges_by_snapshot[:4] == (None, None, None, None)
    assert result.pair_failure is None
    assert result.valid_pairs == 2  # x_5 e x_6 têm S_5, S_6, S_7; as janelas 1 a 3 não têm E_k


def test_a_snapshot_with_low_parse_coverage_is_na() -> None:
    # S_2 tem 3 arquivos z (de 3+2+2 = 7 de produção) sem parse: 42% < 90%
    world = _World(broken={2: 3})

    result = _complete(world, _prs(dict.fromkeys((1, 2, 3), 10)))

    assert result.pairs is not None
    assert result.pairs.edges_by_snapshot[2] is None
    # g_1 e g_2 precisam de E_2, que falta; só a janela 3 tem E_3 e E_4: um par
    assert result.valid_pairs == 1


def test_a_permanent_failure_in_a_snapshot_is_a_pair_failure_not_a_rejection() -> None:
    world = _World()
    world.extractor = _Extractor(frozenset({_sha(5)}))

    result = _complete(world, _prs(dict.fromkeys((1, 2, 3), 10)))

    assert result.valid_pairs is None
    assert result.pair_failure is not None
    assert "boom" in result.pair_failure


def test_nothing_is_extracted_when_another_criterion_already_rejects_the_rq4() -> None:
    world = _World()
    few_humans = _prs({1: 10})  # 10 PRs humanos < A1 = 30

    result = _complete(world, few_humans)

    assert result is _PASSING
    assert world.checkout.calls == []


def test_a_failed_final_measurement_is_left_alone() -> None:
    world = _World()
    broken = StructuralMeasures(None, None, None, None, None, None, None, None, "boom")

    assert world.snapshots().complete(_REPO, Language.PYTHON, broken, _prs({1: 40})) is broken


def test_consecutive_snapshots_on_the_same_commit_are_extracted_once() -> None:
    world = _World()
    # remove os commits intermediários: todos os snapshots caem no mesmo
    only = world.history[-1]
    world.history[:] = [CommitPoint(only.sha, CAL.start - timedelta(days=1))]

    result = _complete(world, _prs(dict.fromkeys((1, 2, 3, 4), 10)))

    assert result.pairs is not None
    assert len(set(result.pairs.edges_by_snapshot)) == 1
    assert world.extractor.calls.count(only.sha.value) == 1


@pytest.mark.parametrize("reviewed", [False])
def test_unreviewed_prs_give_no_exposure(reviewed: bool) -> None:
    world = _World()

    assert (
        _complete(world, _prs(dict.fromkeys((1, 2, 3, 4, 5), 10), reviewed=reviewed)).valid_pairs
        == 0
    )


def test_reviewed_prs_without_production_files_do_not_count_toward_a2() -> None:
    """A mesma população do ``x_k`` das métricas: só PR com arquivo de produção entra."""
    world = _World()
    prs = _prs(dict.fromkeys((1, 2, 3, 4, 5), 10), path="tests/test_x.py")

    result = _complete(world, prs)

    assert result.valid_pairs == 0
    assert result.pairs is not None
    assert sum(result.pairs.reviewed_by_window) == 0
