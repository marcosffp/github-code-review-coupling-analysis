from revarq.application.funnel_v13.walk import walk_order
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId


def _repos(prefix: str, count: int) -> tuple[RepoId, ...]:
    return tuple(RepoId("acme", f"{prefix}-{n}") for n in range(count))


def test_languages_are_interleaved_by_hash_not_grouped() -> None:
    version = {Language.TYPESCRIPT: _repos("ts", 20), Language.PYTHON: _repos("py", 20)}

    order = walk_order(42, [version])

    languages = [language for _, language in order]
    assert len(order) == 40
    assert languages[:20] != [Language.TYPESCRIPT] * 20
    assert order == walk_order(42, [version])


def test_a_new_round_only_appends_and_never_reorders_what_was_seen() -> None:
    first = {Language.TYPESCRIPT: _repos("ts", 10), Language.PYTHON: _repos("py", 10)}
    second = {Language.TYPESCRIPT: _repos("ts", 15), Language.PYTHON: _repos("py", 15)}

    before = walk_order(42, [first])
    after = walk_order(42, [first, second])

    assert after[: len(before)] == before
    assert len(after) == 30
    assert len({repo for repo, _ in after}) == 30
