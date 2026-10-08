"""A coleta corrigida retoma sem rebuscar, respeita ``--force`` e ``--only`` e não depende de jobs.

Conta as buscas do GitHub falso por PR (``CensusPullRequestSource.fetched``) e prova a
concorrência com ``threading.Barrier``, nunca com tempo.
"""

from collections import Counter
from pathlib import Path

import pytest

from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.cli.check_repo import main as check_repo
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.collect_releases import main as collect_releases
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from tests.e2e.census_run import PIPELINE, CensusRun
from tests.e2e.world import build_census_world
from tests.fakes.scenario import Scenario

_ADAPTERS = ("csv", "sqlite")
_PREPARATION = (collect_releases, check_repo)
_FAILING_RELEASE = "v1.3.0"  # fecha a janela 3: as janelas 1 e 2 já estão gravadas


def _prepared(directory: Path, adapter: str) -> CensusRun:
    run = CensusRun(directory, adapter, world=build_census_world())
    assert run.run(_PREPARATION) == [0, 0]
    return run


def _arm_the_failure(run: CensusRun, repo: RepoId) -> None:
    tag = next(tag for tag in Scenario().tags if tag.name == _FAILING_RELEASE)
    run.world.checkout.fail_on = {(repo, tag.commit_sha)}


def _fetched(run: CensusRun, repo: RepoId, numbers: frozenset[int], times: int) -> bool:
    return all(run.world.source.fetched[(repo, number)] == times for number in numbers)


@pytest.fixture(params=_ADAPTERS)
def adapter(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def clean(adapter: str, tmp_path: Path) -> CensusRun:
    """Uma execução sem falha, inteira, com a exportação: a referência."""
    run = CensusRun(tmp_path / "clean", adapter, world=build_census_world())
    assert run.pipeline() == [0] * len(PIPELINE)
    run.export()
    return run


def test_a_failure_in_the_middle_of_a_repository_keeps_the_pull_requests_saved_before_it(
    adapter: str, tmp_path: Path
) -> None:
    run = _prepared(tmp_path / "failing", adapter)
    victim = run.repos[0]
    _arm_the_failure(run, victim.repo_id)

    assert run.command(collect_prs) == 1

    stored = run.stored_numbers(victim.repo_id)
    assert run.world.checkout.failures == 1
    assert stored
    assert stored < victim.merged_into_default  # gravou os PRs das janelas 1 e 2 e parou
    assert max(stored) < max(victim.merged_into_default)
    for repo in run.repos[1:]:
        assert run.stored_numbers(repo.repo_id) == repo.merged_into_default


def test_the_resumed_run_does_not_fetch_a_stored_pull_request_again(
    adapter: str, tmp_path: Path
) -> None:
    run = _prepared(tmp_path / "resumed", adapter)
    victim = run.repos[0]
    _arm_the_failure(run, victim.repo_id)
    assert run.command(collect_prs) == 1
    stored = run.stored_numbers(victim.repo_id)
    run.world.checkout.fail_on = set()

    assert run.command(collect_prs) == 0

    source = run.world.source
    assert source.searches[victim.repo_id] == 2
    # a primeira execução buscou todos; a segunda só o que não estava gravado
    assert _fetched(run, victim.repo_id, stored, 1)
    assert stored < victim.merged_into_default
    assert _fetched(run, victim.repo_id, victim.merged_into_default - stored, 2)
    for repo in run.repos[1:]:
        assert source.searches[repo.repo_id] == 1  # as unidades prontas foram puladas
        assert _fetched(run, repo.repo_id, repo.merged_into_default, 1)
    assert run.stored_numbers(victim.repo_id) == victim.merged_into_default


def test_the_resumed_run_ends_with_the_same_rows_as_an_uninterrupted_one(
    adapter: str, clean: CensusRun, tmp_path: Path
) -> None:
    run = _prepared(tmp_path / "resumed", adapter)
    _arm_the_failure(run, run.repos[0].repo_id)
    assert run.command(collect_prs) == 1
    run.world.checkout.fail_on = set()
    assert run.pipeline() == [0] * len(PIPELINE)

    assert run.rows_of_pull_requests() == clean.rows_of_pull_requests()
    assert run.export() == clean.export()
    name = f"qc_coleta_{run.member.value}.csv"
    assert run.deterministic_logs()[name] == clean.deterministic_logs()[name]
    assert all(row.ok for row in run.qc_rows())


def test_a_complete_collection_fetches_nothing_when_run_again(clean: CensusRun) -> None:
    before = Counter(clean.world.source.fetched)

    assert clean.command(collect_prs) == 0

    assert clean.world.source.fetched == before


def test_force_collects_everything_again_and_gets_the_same_rows(clean: CensusRun) -> None:
    rows = clean.rows_of_pull_requests()
    name = f"qc_coleta_{clean.member.value}.csv"
    qc = clean.deterministic_logs()[name]

    assert clean.command(collect_prs, "--force") == 0

    for repo in clean.repos:
        assert _fetched(clean, repo.repo_id, repo.merged_into_default, 2)
    assert clean.rows_of_pull_requests() == rows
    assert clean.deterministic_logs()[name] == qc


def test_only_with_force_collects_just_that_repository_again(clean: CensusRun) -> None:
    chosen, *others = clean.repos

    assert clean.command(collect_prs, "--only", chosen.repo_id.value, "--force") == 0

    assert _fetched(clean, chosen.repo_id, chosen.merged_into_default, 2)
    for repo in others:
        assert _fetched(clean, repo.repo_id, repo.merged_into_default, 1)


def test_only_on_a_fresh_run_collects_just_that_repository(adapter: str, tmp_path: Path) -> None:
    run = _prepared(tmp_path / "only", adapter)
    chosen, *others = run.repos

    assert run.command(collect_prs, "--only", chosen.repo_id.value) == 0

    assert run.stored_numbers(chosen.repo_id) == chosen.merged_into_default
    assert all(run.stored_numbers(repo.repo_id) == frozenset() for repo in others)
    assert [row.repo_id for row in run.qc_rows()] == [chosen.repo_id]
    assert run.command(collect_prs) == 0  # o resto entra depois
    assert {pr.repo_id for pr in run.records(PULL_REQUESTS_SCHEMA)} == {
        repo.repo_id for repo in run.repos
    }
    assert _fetched(run, chosen.repo_id, chosen.merged_into_default, 1)


def test_the_repositories_are_collected_at_the_same_time(adapter: str, tmp_path: Path) -> None:
    world = build_census_world(rendezvous=3)
    run = CensusRun(tmp_path / "barrier", adapter, world=world)
    assert run.run(_PREPARATION, "--jobs", "3") == [0, 0]

    # cada busca espera as dos outros dois repositórios: só passa se rodarem juntas
    assert run.command(collect_prs, "--jobs", "3") == 0

    assert {repo.repo_id for repo in run.repos} == set(world.source.searches)


@pytest.mark.parametrize("language", list(Language))
def test_jobs_and_adapters_give_byte_identical_exports_and_quality_files(
    language: Language, tmp_path: Path
) -> None:
    runs = {
        (jobs, adapter): _full(tmp_path / f"{adapter}-{jobs}", adapter, jobs, language)
        for adapter in _ADAPTERS
        for jobs in (1, 4)
    }
    reference = runs[(1, "csv")]
    exported = reference.export()

    assert len(exported) > 10
    assert any(len(content) > 70_000 for content in exported.values())
    for key, run in runs.items():
        assert run.export() == exported, key
        assert run.deterministic_logs() == reference.deterministic_logs(), key


def _full(directory: Path, adapter: str, jobs: int, language: Language) -> CensusRun:
    run = CensusRun(directory, adapter, language=language)
    assert run.pipeline("--jobs", str(jobs)) == [0] * len(PIPELINE)
    return run


def test_a_run_interrupted_with_four_jobs_and_resumed_with_one_gives_the_same_export(
    adapter: str, clean: CensusRun, tmp_path: Path
) -> None:
    run = _prepared(tmp_path / "mixed", adapter)
    _arm_the_failure(run, run.repos[1].repo_id)
    assert run.command(collect_prs, "--jobs", "4") == 1
    run.world.checkout.fail_on = set()
    assert run.pipeline("--jobs", "1") == [0] * len(PIPELINE)

    assert run.export() == clean.export()
