from datetime import UTC, datetime

from revarq.adapters.storage.codecs import shared
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex


def test_ratio_uses_four_places_and_hours_two() -> None:
    assert shared.RATIO.encode(0.5) == "0.5000"
    assert shared.HOURS.encode(1.5) == "1.50"


def test_value_object_codecs() -> None:
    assert shared.REPO_ID.decode("psf__requests") == RepoId("psf", "requests")
    assert shared.SHA.decode("A" * 40) == Sha("a" * 40)
    assert shared.RELEASE_INDEX.decode("R1") == ReleaseIndex(1)
    assert shared.WINDOW_INDEX.decode("W1") == WindowIndex(1)


def test_scalar_codecs() -> None:
    assert shared.TEXT.encode("x") == "x"
    assert shared.INTEGER.encode(3) == "3"
    assert shared.FLAG.encode(True) == "1"
    assert shared.TEXT_LIST.encode(("a", "b")) == "a;b"
    assert shared.UTC_DATETIME.encode(datetime(2025, 1, 1, tzinfo=UTC)) == "2025-01-01T00:00:00Z"
