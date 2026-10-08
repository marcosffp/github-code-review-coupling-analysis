"""A coleta corrigida é um censo: nenhum PR é filtrado e nenhum texto é alterado.

Roda as etapas 2 a 8 do pipeline, pelos comandos, com os dois adaptadores de storage e só fakes
nas bordas. O GitHub falso guarda, por repositório, os PRs que o piloto descartava ou errava
(bot, agente de IA, sem revisão, em pilha, grande, conta apagada, conexão truncada que se
completa, autor que comenta no próprio PR e texto difícil). A verdade vem dos dados do
cenário, nunca do código que está sendo testado.
"""

from pathlib import Path

import pytest

from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.application.pull_request_metrics import pull_request_metrics
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.validate import main as validate
from revarq.domain.models.account import AccountKind
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_record import GHOST_LOGIN
from revarq.domain.models.repo_id import RepoId
from tests.e2e.census_run import PIPELINE, CensusRun
from tests.e2e.world import build_census_world
from tests.fakes.census_github import continuation_pages
from tests.fakes.census_scenario import (
    AI_AGENT_LOGIN,
    BOT_LOGIN,
    HARD_TEXTS,
    LARGE_FILE_COUNT,
    OWN_COMMENTS_COUNTED,
    OWN_COMMENTS_PRODUCTION_FILES,
    TRUNCATED_CONVERSATION,
    TRUNCATED_INLINE,
)
from tests.fakes.scenario import NOW

_ADAPTERS = ("csv", "sqlite")
_BEFORE_VALIDATION = PIPELINE[:-1]


@pytest.fixture(
    scope="module",
    params=[(a, lang) for a in _ADAPTERS for lang in Language],
    ids=lambda case: f"{case[0]}-{case[1].value}",
)
def finished(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> CensusRun:
    """O pipeline inteiro (até a validação) e a exportação, por adaptador e por linguagem.

    Um integrante tem uma única linguagem, então Python (3 repositórios) e TypeScript (1) são
    dois integrantes, P5 e P6, cada um com o seu pipeline.
    """
    adapter, language = request.param
    directory = tmp_path_factory.mktemp(f"{adapter}-{language.value}") / "run"
    run = CensusRun(directory, adapter, language=language)
    assert run.pipeline() == [0] * len(PIPELINE)
    run.export()
    return run


def github_merged_count(run: CensusRun, repo: RepoId) -> int:
    """O total de integrados que o GitHub falso informa, sem passar pelo código testado."""
    info = run.world.overrides.info
    assert info is not None
    return info.merged_pull_request_count(repo, NOW)


def test_the_world_has_repositories_in_python_and_typescript() -> None:
    world = build_census_world()

    assert [repo.repo_id.name for repo in world.repos] == [
        "widgets",
        "gadgets",
        "gizmos",
        "sprockets",
    ]
    assert {repo.language for repo in world.repos} == {Language.PYTHON, Language.TYPESCRIPT}
    assert {language.value for language in Language} == {"python", "typescript"}


def test_the_number_of_collected_pull_requests_is_the_number_of_merged_ones(
    finished: CensusRun,
) -> None:
    for repo in finished.repos:
        expected = repo.merged_into_default
        assert len(expected) >= 20
        assert finished.stored_numbers(repo.repo_id) == expected
        assert github_merged_count(finished, repo.repo_id) == len(expected)


def test_every_kind_the_pilot_dropped_is_in_the_tables(finished: CensusRun) -> None:
    for repo in finished.repos:
        stored = finished.stored_numbers(repo.repo_id)
        for kind in (
            "bot",
            "ai_agent",
            "unreviewed",
            "stacked",
            "large",
            "ghost",
            "truncated",
            "own_comments",
            "hard_text",
        ):
            numbers = repo.numbers_of(kind)
            assert numbers, kind
            assert set(numbers) <= stored, (repo.repo_id, kind)


def test_only_what_is_not_merged_into_the_default_branch_stays_out(finished: CensusRun) -> None:
    for repo in finished.repos:
        stored = finished.stored_numbers(repo.repo_id)
        left_out = {pr.number for pr in repo.pull_requests} - stored
        assert left_out == {*repo.numbers_of("feature_base"), *repo.numbers_of("unmerged")}


def test_bots_agents_and_deleted_accounts_are_flagged_not_dropped(finished: CensusRun) -> None:
    for repo in finished.repos:
        by_id = {pr.pr_id: pr for pr in finished.pull_requests(repo.repo_id)}
        for number in repo.numbers_of("bot"):
            assert by_id[number].author_login == BOT_LOGIN
            assert by_id[number].author_is_bot
        for number in repo.numbers_of("ai_agent"):
            assert by_id[number].author_login == AI_AGENT_LOGIN
            assert by_id[number].author_is_ai_agent
        for number in repo.numbers_of("ghost"):
            assert by_id[number].author_login == GHOST_LOGIN
            assert not by_id[number].author_is_bot


def test_a_pull_request_nobody_reviewed_is_kept_with_zero_review_activity(
    finished: CensusRun,
) -> None:
    for repo in finished.repos:
        by_id = {pr.pr_id: pr for pr in finished.pull_requests(repo.repo_id)}
        for number in repo.numbers_of("unreviewed"):
            record = by_id[number]
            assert not record.had_human_review
            assert record.reviewer_count == 0
            assert record.comment_count == 0  # o "thanks" do autor não é revisão


def test_a_large_pull_request_keeps_every_file(finished: CensusRun) -> None:
    files = finished.records(PULL_REQUEST_FILES_SCHEMA)
    for repo in finished.repos:
        (number,) = repo.numbers_of("large")
        record = next(pr for pr in finished.pull_requests(repo.repo_id) if pr.pr_id == number)
        stored = [f for f in files if f.repo_id == repo.repo_id and f.pr_id == number]
        assert record.large
        assert record.total_changed_files == record.changed_files == LARGE_FILE_COUNT
        assert len(stored) == LARGE_FILE_COUNT
        assert len({f.path for f in stored}) == LARGE_FILE_COUNT


def test_a_stacked_pull_request_is_collected_with_its_merge_details(finished: CensusRun) -> None:
    for repo in finished.repos:
        (number,) = repo.numbers_of("stacked")
        record = next(pr for pr in finished.pull_requests(repo.repo_id) if pr.pr_id == number)
        assert record.base_ref == "main"
        assert len(record.merge_parents) == 2
        assert record.merge_subject_pr_number == number


def test_a_truncated_connection_is_completed_and_every_comment_is_stored(
    finished: CensusRun,
) -> None:
    inline = finished.records(INLINE_COMMENTS_SCHEMA)
    conversation = finished.records(CONVERSATION_COMMENTS_SCHEMA)
    expected_pages = 0
    for repo in finished.repos:
        (number,) = repo.numbers_of("truncated")
        record = next(pr for pr in finished.pull_requests(repo.repo_id) if pr.pr_id == number)
        mine = [c for c in inline if c.repo_id == repo.repo_id and c.pr_id == number]
        talk = [c for c in conversation if c.repo_id == repo.repo_id and c.pr_id == number]
        assert not record.truncated
        assert (len(mine), len(talk)) == (TRUNCATED_INLINE, TRUNCATED_CONVERSATION)
        assert len({c.comment_id for c in mine}) == TRUNCATED_INLINE
        expected_pages += sum(
            continuation_pages(repo.pull_request(n)) for n in repo.merged_into_default
        )
    assert expected_pages >= len(finished.repos) * 3  # 1 de arquivos, 1 inline, 1 de conversa
    assert finished.world.source.pages == expected_pages  # só as continuações de PRs buscados


def test_the_pull_request_author_never_counts_in_the_review_density(finished: CensusRun) -> None:
    for repo in finished.repos:
        (number,) = repo.numbers_of("own_comments")
        records = finished.pull_requests(repo.repo_id)
        record = next(pr for pr in records if pr.pr_id == number)
        # à mão: 2 inline + 1 de conversa do revisor; o autor (3 inline, 2 de conversa, uma
        # delas com o login em maiúsculas), o bot e a conta apagada ficam de fora
        assert record.production_files == OWN_COMMENTS_PRODUCTION_FILES
        assert record.comment_count == OWN_COMMENTS_COUNTED
        assert record.reviewer_count == 1
        metrics = {m.pr_id: m for m in pull_request_metrics(records, [])}
        assert metrics[number].review_density == 1.5  # 3 comentários / 2 arquivos de produção


def test_the_authors_own_comments_are_stored_and_marked(finished: CensusRun) -> None:
    inline = finished.records(INLINE_COMMENTS_SCHEMA)
    conversation = finished.records(CONVERSATION_COMMENTS_SCHEMA)
    for repo in finished.repos:
        (number,) = repo.numbers_of("own_comments")
        mine = [c for c in inline if c.repo_id == repo.repo_id and c.pr_id == number]
        talk = [c for c in conversation if c.repo_id == repo.repo_id and c.pr_id == number]
        assert (len(mine), len(talk)) == (7, 4)
        assert sum(c.author_is_pr_author for c in mine) == 3  # um com o login em maiúsculas
        assert sum(c.author_is_pr_author for c in talk) == 2
        deleted = [c for c in mine + talk if c.author_login == GHOST_LOGIN]
        assert len(deleted) == 2
        assert all(c.author_kind is AccountKind.UNKNOWN for c in deleted)
        assert sum(c.author_is_bot for c in mine) == 1


def test_comment_and_review_bodies_arrive_untouched_in_the_tables(finished: CensusRun) -> None:
    tables = (
        (REVIEWS_SCHEMA, "review_id", "R"),
        (INLINE_COMMENTS_SCHEMA, "comment_id", "C"),
        (CONVERSATION_COMMENTS_SCHEMA, "comment_id", "I"),
    )
    for schema, key, prefix in tables:
        rows = finished.records(schema)
        for repo in finished.repos:
            (number,) = repo.numbers_of("hard_text")
            found = {
                getattr(row, key): row.body
                for row in rows
                if row.repo_id == repo.repo_id and row.pr_id == number
            }
            expected = {f"{prefix}_{number}_{i}": text for i, text in enumerate(HARD_TEXTS, 1)}
            assert found == expected, (schema.name, repo.repo_id)


def test_comment_and_review_bodies_arrive_untouched_in_the_exported_csv(
    finished: CensusRun,
) -> None:
    for schema, key, prefix in (
        (REVIEWS_SCHEMA, "review_id", "R"),
        (INLINE_COMMENTS_SCHEMA, "comment_id", "C"),
        (CONVERSATION_COMMENTS_SCHEMA, "comment_id", "I"),
    ):
        exported = finished.read_exported(schema)
        assert exported == finished.records(schema)  # ida e volta, linha por linha
        for repo in finished.repos:
            (number,) = repo.numbers_of("hard_text")
            found = {
                getattr(row, key): row.body
                for row in exported
                if row.repo_id == repo.repo_id and row.pr_id == number
            }
            assert found == {f"{prefix}_{number}_{i}": text for i, text in enumerate(HARD_TEXTS, 1)}
    raw = finished.exported()[f"reviews_{finished.member.value}.csv"]
    assert HARD_TEXTS[0].encode("utf-8").replace(b'"', b'""') in raw  # as aspas viram "" no CSV


def test_the_exported_pull_request_tables_read_back_as_stored(finished: CensusRun) -> None:
    for schema in (
        PULL_REQUESTS_SCHEMA,
        PULL_REQUEST_FILES_SCHEMA,
        PULL_REQUEST_COMMITS_SCHEMA,
    ):
        assert finished.read_exported(schema) == finished.records(schema)


def test_the_collection_quality_is_ok_for_every_repository(finished: CensusRun) -> None:
    rows = finished.qc_rows()

    assert {row.repo_id for row in rows} == {repo.repo_id for repo in finished.repos}
    for row in rows:
        repo = next(r for r in finished.repos if r.repo_id == row.repo_id)
        assert row.ok
        assert row.stored_prs == row.search_sum == len(repo.merged_into_default)
        assert (row.searches_at_cap, row.truncated_prs) == (0, 0)
    assert finished.validation_report() == "OK\n"


def test_validation_passes_on_the_finished_collection(finished: CensusRun) -> None:
    assert finished.command(validate) == 0


@pytest.mark.parametrize("adapter", _ADAPTERS)
def test_deleting_one_stored_pull_request_makes_the_validation_fail_and_name_the_repository(
    adapter: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = CensusRun(tmp_path / adapter, adapter)
    assert run.pipeline() == [0] * len(PIPELINE)
    victim = run.repos[1]
    doomed = max(victim.merged_into_default)
    run.backend.writer(PULL_REQUESTS_SCHEMA, run.member.value).replace_matching(
        lambda pr: pr.repo_id == victim.repo_id and pr.pr_id == doomed, []
    )
    capsys.readouterr()

    assert run.command(validate) == 1

    out = capsys.readouterr().out
    report = run.validation_report()
    assert f"collection_qc_failed] qc_coleta.csv {victim.repo_id.value}" in out
    assert victim.repo_id.value in report
    others = [r.repo_id.value for r in run.repos if r is not victim]
    assert not any(f"collection_qc_failed] qc_coleta.csv {other}" in out for other in others)


@pytest.mark.parametrize("adapter", _ADAPTERS)
def test_a_pull_request_left_truncated_fails_the_quality_check_and_the_validation(
    adapter: str, tmp_path: Path
) -> None:
    world = build_census_world(leave_truncated=True)
    run = CensusRun(tmp_path / adapter, adapter, world=world)
    assert run.run(_BEFORE_VALIDATION) == [0] * len(_BEFORE_VALIDATION)

    assert run.command(validate) == 1

    assert all(row.truncated_prs == 1 and not row.ok for row in run.qc_rows())
    report = run.validation_report()
    assert all(repo.repo_id.value in report for repo in run.repos)
    assert "marked truncated" in report


@pytest.mark.parametrize("adapter", _ADAPTERS)
def test_collecting_without_a_checked_repository_stores_nothing(
    adapter: str, tmp_path: Path
) -> None:
    run = CensusRun(tmp_path / adapter, adapter)

    assert run.command(collect_prs) == 0

    assert run.records(PULL_REQUESTS_SCHEMA) == []
    assert run.world.source.searches == {}
