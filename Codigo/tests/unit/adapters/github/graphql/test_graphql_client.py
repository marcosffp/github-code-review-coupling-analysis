import pytest

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.http.http_types import HttpResponse
from revarq.domain.errors import (
    ConfigurationError,
    FailFastAbort,
    PermanentError,
    RepositoryUnavailable,
    TransientError,
)
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_ENDPOINT = "https://api.github.com/graphql"


def _execute(response: HttpResponse) -> tuple[object, FakeHttpClient]:
    fake = FakeHttpClient([response])
    return GraphQLClient(fake, _ENDPOINT).execute("{ a }", {"n": 1}, "repo-1"), fake


def test_returns_data() -> None:
    data, _ = _execute(json_response({"data": {"repository": {"id": "R1"}}}))

    assert data == {"repository": {"id": "R1"}}


def test_sends_query_and_variables_as_post() -> None:
    _, fake = _execute(json_response({"data": {}}))

    (request,) = fake.requests
    assert request.method == "POST"
    assert request.url == _ENDPOINT
    assert request.scope == "repo-1"
    assert request.json_body == {"query": "{ a }", "variables": {"n": 1}}


def test_401_is_configuration_error() -> None:
    with pytest.raises(ConfigurationError, match="rejected the token"):
        _execute(json_response({"message": "Bad credentials"}, status=401))


@pytest.mark.parametrize("status", [403, 404, 410])
def test_other_4xx_is_permanent_error_with_status(status: int) -> None:
    with pytest.raises(PermanentError, match=str(status)):
        _execute(json_response({"message": "nope"}, status=status))


@pytest.mark.parametrize("status", [500, 502, 503])
def test_5xx_is_transient_error(status: int) -> None:
    with pytest.raises(TransientError, match=str(status)):
        _execute(json_response({}, status=status))


def test_unexpected_status_is_permanent_error() -> None:
    with pytest.raises(PermanentError, match="302"):
        _execute(json_response({}, status=302))


@pytest.mark.parametrize("error_type", ["RATE_LIMITED", "TIMEOUT", "INTERNAL"])
def test_transient_error_types_are_transient(error_type: str) -> None:
    body = {"data": None, "errors": [{"type": error_type, "message": "try later"}]}

    with pytest.raises(TransientError, match="try later"):
        _execute(json_response(body))


def test_untyped_timeout_with_null_data_is_transient() -> None:
    body = {"data": None, "errors": [{"message": "Something went wrong: Timeout on validation"}]}

    with pytest.raises(TransientError, match="Timeout"):
        _execute(json_response(body))


def test_untyped_timeout_with_partial_data_is_permanent() -> None:
    body = {"data": {"a": 1}, "errors": [{"message": "request timeout"}]}

    with pytest.raises(PermanentError):
        _execute(json_response(body))


def test_typed_error_mentioning_timeout_is_not_transient() -> None:
    body = {"data": None, "errors": [{"type": "WEIRD", "message": "timeout"}]}

    with pytest.raises(PermanentError):
        _execute(json_response(body))


def test_not_found_is_permanent_error_with_github_message() -> None:
    body = {"data": {"repository": None}, "errors": [{"type": "NOT_FOUND", "message": "gone"}]}

    with pytest.raises(PermanentError, match="gone"):
        _execute(json_response(body))


def test_a_missing_repository_is_unavailable_so_the_funnel_rejects_it_in_t1() -> None:
    body = {
        "data": {"repository": None},
        "errors": [
            {
                "type": "NOT_FOUND",
                "path": ["repository"],
                "message": "Could not resolve to a Repository with the name 'a/b'.",
            }
        ],
    }

    with pytest.raises(RepositoryUnavailable, match="Could not resolve"):
        _execute(json_response(body))


def test_a_not_found_outside_the_repository_stays_a_permanent_error() -> None:
    body = {
        "data": None,
        "errors": [{"type": "NOT_FOUND", "path": ["node"], "message": "no node"}],
    }

    with pytest.raises(PermanentError) as raised:
        _execute(json_response(body))

    assert not isinstance(raised.value, RepositoryUnavailable)


@pytest.mark.parametrize("error", [{"message": "no type"}, {"type": "WEIRD", "message": "odd"}])
def test_untyped_or_unknown_error_is_permanent_error(error: dict[str, str]) -> None:
    with pytest.raises(PermanentError, match=error["message"]):
        _execute(json_response({"data": None, "errors": [error]}))


def test_mixed_errors_are_permanent_and_list_all_messages() -> None:
    body = {
        "errors": [
            {"type": "TIMEOUT", "message": "slow"},
            {"type": "NOT_FOUND", "message": "missing"},
        ]
    }

    with pytest.raises(PermanentError, match="slow; missing"):
        _execute(json_response(body))


def test_malformed_errors_are_permanent_error() -> None:
    with pytest.raises(PermanentError):
        _execute(json_response({"errors": "boom"}))
    with pytest.raises(PermanentError):
        _execute(json_response({"errors": ["boom"]}))


def test_empty_errors_list_is_ignored() -> None:
    data, _ = _execute(json_response({"data": {"a": 1}, "errors": []}))

    assert data == {"a": 1}


@pytest.mark.parametrize("body", [{}, {"data": None}, {"data": [1]}])
def test_missing_data_is_permanent_error(body: dict[str, object]) -> None:
    with pytest.raises(PermanentError, match="data"):
        _execute(json_response(body))


def test_non_json_body_is_permanent_error() -> None:
    with pytest.raises(PermanentError):
        _execute(HttpResponse(200, {}, b"<html>"))


@pytest.mark.parametrize("status", [400, 422])
def test_a_malformed_query_aborts_the_stage(status: int) -> None:
    with pytest.raises(FailFastAbort, match=str(status)):
        _execute(json_response({"message": "nope"}, status=status))
