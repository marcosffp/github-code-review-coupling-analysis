from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.ports.repository_search import RepositorySearch


class _StubSearch:
    def __init__(self) -> None:
        self.calls: list[tuple[Language, int, int]] = []

    def search(self, language: Language, min_stars: int, limit: int) -> tuple[RepoId, ...]:
        self.calls.append((language, min_stars, limit))
        return (RepoId("a", "b"),)


def test_structural_implementation_satisfies_port() -> None:
    stub = _StubSearch()
    search: RepositorySearch = stub

    result = search.search(Language.TYPESCRIPT, 100, 10)

    assert result == (RepoId("a", "b"),)
    assert stub.calls == [(Language.TYPESCRIPT, 100, 10)]
