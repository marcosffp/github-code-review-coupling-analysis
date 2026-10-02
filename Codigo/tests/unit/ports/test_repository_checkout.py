from pathlib import Path

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.repository_checkout import RepositoryCheckout


class _StaticCheckout:
    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        return Path("/work") / repo.owner / repo.name

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return ("a.py", "b.py")


def test_structural_implementation_satisfies_port() -> None:
    port: RepositoryCheckout = _StaticCheckout()

    path = port.checkout(RepoId("o", "n"), Sha("a" * 40))

    assert path == Path("/work/o/n")
    assert port.tracked_files(path) == ("a.py", "b.py")


def test_docstrings_define_failures_and_path_format() -> None:
    checkout_doc = RepositoryCheckout.checkout.__doc__ or ""
    tracked_doc = RepositoryCheckout.tracked_files.__doc__ or ""

    assert "PermanentError" in checkout_doc
    assert "ConfigurationError" in checkout_doc
    assert "ordenados" in tracked_doc
    assert "canônicos" in tracked_doc
