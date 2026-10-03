import json
from pathlib import Path

import pytest

from revarq.adapters.github.http.caching_client import CachingClient
from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.github.http.raw_response_archive import RawResponseArchive
from revarq.domain.errors import PermanentError
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_REQUEST = HttpRequest("POST", "https://api.github.com/graphql", "repo-1", json_body={"q": 1})


def _write_cached(tmp_path: Path, document: object) -> Path:
    path = RawResponseArchive(FakeHttpClient([]), tmp_path).path_for(_REQUEST)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_hit_does_not_call_inner(tmp_path: Path) -> None:
    _write_cached(tmp_path, {"request": {}, "status": 200, "body": {"data": {"x": 1}}})
    inner = FakeHttpClient([])

    response = CachingClient(inner, tmp_path).send(_REQUEST)

    assert response.status == 200
    assert inner.requests == []


def test_miss_calls_inner(tmp_path: Path) -> None:
    served = json_response({"data": {}})
    inner = FakeHttpClient([served])

    response = CachingClient(inner, tmp_path).send(_REQUEST)

    assert response is served
    assert inner.requests == [_REQUEST]


def test_hit_returns_the_stored_body_and_status(tmp_path: Path) -> None:
    _write_cached(tmp_path, {"request": {}, "status": 200, "body": {"data": {"n": [1, 2]}}})

    response = CachingClient(FakeHttpClient([]), tmp_path).send(_REQUEST)

    assert response.json() == {"data": {"n": [1, 2]}}
    assert dict(response.headers) == {}


def test_hit_is_independent_of_token(tmp_path: Path) -> None:
    _write_cached(tmp_path, {"request": {}, "status": 200, "body": {"ok": True}})
    authenticated = _REQUEST.with_header("authorization", "Bearer secret")

    response = CachingClient(FakeHttpClient([]), tmp_path).send(authenticated)

    assert response.json() == {"ok": True}


@pytest.mark.parametrize(
    "content",
    ["not json", "[1]", '{"status": 200}', '{"body": {}}', '{"status": "200", "body": {}}'],
)
def test_corrupted_file_is_permanent_error_with_path(tmp_path: Path, content: str) -> None:
    path = _write_cached(tmp_path, {})
    path.write_text(content, encoding="utf-8")

    with pytest.raises(PermanentError, match=r"\.json"):
        CachingClient(FakeHttpClient([]), tmp_path).send(_REQUEST)


def test_non_object_body_in_cache_is_permanent_error(tmp_path: Path) -> None:
    _write_cached(tmp_path, {"status": 200, "body": [1]})

    with pytest.raises(PermanentError):
        CachingClient(FakeHttpClient([]), tmp_path).send(_REQUEST)


def test_first_send_is_archived_and_second_comes_from_cache(tmp_path: Path) -> None:
    inner = FakeHttpClient([json_response({"data": {"v": 1}})])
    client = CachingClient(RawResponseArchive(inner, tmp_path), tmp_path)

    first = client.send(_REQUEST)
    second = client.send(_REQUEST)

    assert len(inner.requests) == 1
    assert first.json() == second.json() == {"data": {"v": 1}}


_LINK = '<https://api.github.com/search/repositories?page=2>; rel="next"'


def test_link_header_survives_the_archive_round_trip(tmp_path: Path) -> None:
    served = json_response({"items": []}, headers={"Link": _LINK, "x-ratelimit-remaining": "9"})
    client = CachingClient(RawResponseArchive(FakeHttpClient([served]), tmp_path), tmp_path)

    client.send(_REQUEST)
    cached = client.send(_REQUEST)

    assert cached.header("link") == _LINK


def test_only_the_link_header_is_archived_and_cached(tmp_path: Path) -> None:
    served = json_response(
        {"items": []},
        headers={"Link": _LINK, "x-ratelimit-remaining": "9", "set-cookie": "session=abc"},
    )
    client = CachingClient(RawResponseArchive(FakeHttpClient([served]), tmp_path), tmp_path)

    client.send(_REQUEST)
    cached = client.send(_REQUEST)
    archived = RawResponseArchive(FakeHttpClient([]), tmp_path).path_for(_REQUEST).read_text()

    assert cached.headers == {"link": _LINK}
    assert "x-ratelimit" not in archived
    assert "session=abc" not in archived


def test_a_response_without_link_is_cached_without_headers(tmp_path: Path) -> None:
    client = CachingClient(
        RawResponseArchive(FakeHttpClient([json_response({"data": {}})]), tmp_path), tmp_path
    )

    client.send(_REQUEST)

    assert client.send(_REQUEST).headers == {}


def test_a_file_archived_before_headers_were_kept_still_loads(tmp_path: Path) -> None:
    _write_cached(tmp_path, {"request": {}, "status": 200, "body": {"data": {}}})

    assert CachingClient(FakeHttpClient([]), tmp_path).send(_REQUEST).headers == {}


@pytest.mark.parametrize("headers", ["text", ["link"], {"link": 1}, {"link": ["x"]}])
def test_malformed_archived_headers_are_a_permanent_error(tmp_path: Path, headers: object) -> None:
    _write_cached(tmp_path, {"request": {}, "status": 200, "body": {}, "headers": headers})

    with pytest.raises(PermanentError, match="headers"):
        CachingClient(FakeHttpClient([]), tmp_path).send(_REQUEST)


def test_archived_headers_outside_the_allowlist_are_ignored(tmp_path: Path) -> None:
    _write_cached(
        tmp_path,
        {
            "request": {},
            "status": 200,
            "body": {},
            "headers": {"link": _LINK, "x-ratelimit-remaining": "0"},
        },
    )

    cached = CachingClient(FakeHttpClient([]), tmp_path).send(_REQUEST)

    assert cached.headers == {"link": _LINK}
