import json
from pathlib import Path
from types import MappingProxyType

import pytest

from revarq.adapters.github.http.archive_path import archive_path
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.raw_response_archive import RawResponseArchive
from revarq.adapters.github.http.request_fingerprint import request_fingerprint
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_URL = "https://api.github.com/graphql"
_REQUEST = HttpRequest("POST", _URL, "repo-1", json_body={"query": "{ a }"})


def _archive(tmp_path: Path, response: HttpResponse) -> tuple[RawResponseArchive, FakeHttpClient]:
    fake = FakeHttpClient([response])
    return RawResponseArchive(fake, tmp_path), fake


def test_writes_file_at_expected_path(tmp_path: Path) -> None:
    archive, _ = _archive(tmp_path, json_response({"data": {"x": 1}}))

    response = archive.send(_REQUEST)

    expected = tmp_path / "repo-1" / f"{request_fingerprint(_REQUEST)}.json"
    assert archive.path_for(_REQUEST) == expected
    assert response.status == 200
    assert json.loads(expected.read_text(encoding="utf-8")) == {
        "request": {"method": "POST", "url": _URL, "json_body": {"query": "{ a }"}},
        "status": 200,
        "headers": {},
        "body": {"data": {"x": 1}},
    }


def test_response_is_returned_unchanged(tmp_path: Path) -> None:
    original = json_response({"data": {}})
    archive, _ = _archive(tmp_path, original)

    assert archive.send(_REQUEST) is original


@pytest.mark.parametrize("status", [301, 401, 403, 404, 500, 502])
def test_non_2xx_is_not_archived(tmp_path: Path, status: int) -> None:
    archive, _ = _archive(tmp_path, json_response({"message": "no"}, status=status))

    archive.send(_REQUEST)

    assert not archive.path_for(_REQUEST).exists()


def test_body_with_errors_is_not_archived(tmp_path: Path) -> None:
    archive, _ = _archive(tmp_path, json_response({"data": None, "errors": [{"message": "x"}]}))

    archive.send(_REQUEST)

    assert not archive.path_for(_REQUEST).exists()


def test_file_does_not_contain_token_or_headers(tmp_path: Path) -> None:
    request = _REQUEST.with_header("authorization", "Bearer secret-token-value")
    archive, _ = _archive(tmp_path, json_response({"data": {}}, headers={"x-secret": "hdr-value"}))

    archive.send(request)

    content = archive.path_for(request).read_text(encoding="utf-8")
    assert "secret-token-value" not in content
    assert "hdr-value" not in content
    assert "authorization" not in content


def test_archive_is_independent_of_token(tmp_path: Path) -> None:
    archive, _ = _archive(tmp_path, json_response({"data": {}}))

    assert archive.path_for(_REQUEST) == archive.path_for(
        _REQUEST.with_header("authorization", "Bearer other")
    )


def test_rewrite_replaces_file_without_leaving_temporaries(tmp_path: Path) -> None:
    fake = FakeHttpClient([json_response({"data": {"v": 1}}), json_response({"data": {"v": 2}})])
    archive = RawResponseArchive(fake, tmp_path)

    archive.send(_REQUEST)
    archive.send(_REQUEST)

    stored = json.loads(archive.path_for(_REQUEST).read_text(encoding="utf-8"))
    assert stored["body"] == {"data": {"v": 2}}
    assert [path.name for path in archive.path_for(_REQUEST).parent.iterdir()] == [
        archive.path_for(_REQUEST).name
    ]


@pytest.mark.parametrize(
    ("status", "body"), [(204, b""), (200, b"[1, 2]"), (200, b"not json"), (200, b"null")]
)
def test_2xx_without_json_object_body_is_returned_and_not_archived(
    tmp_path: Path, status: int, body: bytes
) -> None:
    original = HttpResponse(status, {}, body)
    archive, _ = _archive(tmp_path, original)

    assert archive.send(_REQUEST) is original
    assert not archive.path_for(_REQUEST).exists()


def test_nested_mapping_proxy_variables_are_archived(tmp_path: Path) -> None:
    variables = MappingProxyType({"ids": (1, 2), "inner": MappingProxyType({"a": 1})})
    request = HttpRequest("POST", _URL, "repo-1", json_body={"variables": variables})
    archive, _ = _archive(tmp_path, json_response({"data": {}}))

    archive.send(request)

    stored = json.loads(archive.path_for(request).read_text(encoding="utf-8"))
    assert stored["request"]["json_body"] == {"variables": {"ids": [1, 2], "inner": {"a": 1}}}


def test_archive_path_is_shared_with_the_caching_client(tmp_path: Path) -> None:
    assert archive_path(tmp_path, _REQUEST) == RawResponseArchive(
        FakeHttpClient([]), tmp_path
    ).path_for(_REQUEST)
