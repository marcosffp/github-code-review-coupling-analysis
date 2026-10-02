import pytest

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.search_mapping import repo_ids_from_search_page
from revarq.domain.errors import PermanentError
from revarq.domain.models.repo_id import RepoId


def _item(full_name: object) -> dict[str, object]:
    return {"id": 1, "full_name": full_name, "stargazers_count": 10, "fork": False}


def test_page_with_two_items() -> None:
    page = {
        "total_count": 2,
        "incomplete_results": False,
        "items": [_item("Spring-Projects/spring-framework"), _item("google/guava")],
    }

    result = repo_ids_from_search_page(JsonReader(page))

    assert result.items == (
        RepoId("spring-projects", "spring-framework"),
        RepoId("google", "guava"),
    )
    assert result.skipped == ()


def test_invalid_name_becomes_reason_and_order_is_kept() -> None:
    page = {"items": [_item("google/guava"), _item("no-slash"), _item("apache/kafka")]}

    result = repo_ids_from_search_page(JsonReader(page))

    assert result.items == (RepoId("google", "guava"), RepoId("apache", "kafka"))
    assert len(result.skipped) == 1
    assert "no-slash" in result.skipped[0]


def test_item_without_full_name_becomes_reason() -> None:
    page = {"items": [{"id": 1}]}

    result = repo_ids_from_search_page(JsonReader(page))

    assert result.items == ()
    assert "full_name" in result.skipped[0]


def test_empty_items_list() -> None:
    result = repo_ids_from_search_page(JsonReader({"items": []}))

    assert result.items == ()
    assert result.skipped == ()


def test_missing_items_is_permanent_error() -> None:
    with pytest.raises(PermanentError, match=r"items"):
        repo_ids_from_search_page(JsonReader({"total_count": 0}))
