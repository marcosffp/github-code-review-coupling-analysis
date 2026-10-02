from datetime import UTC, datetime

import pytest

from revarq.adapters.github.http.http_types import HttpResponse
from revarq.adapters.github.http.rate_limit_headers import (
    RateLimitStatus,
    is_rate_limited,
    is_secondary_rate_limit,
    rate_limit_status,
    retry_after_seconds,
)
from revarq.domain.errors import PermanentError
from tests.fakes.fake_http_client import json_response, rate_headers

_RESET = 1_700_000_000


def test_reads_remaining_and_reset() -> None:
    response = json_response({}, headers=rate_headers(remaining=42, reset_epoch=_RESET))

    assert rate_limit_status(response) == RateLimitStatus(
        remaining=42, reset_at=datetime.fromtimestamp(_RESET, UTC)
    )


@pytest.mark.parametrize("missing", ["x-ratelimit-remaining", "x-ratelimit-reset"])
def test_missing_header_gives_none(missing: str) -> None:
    headers = rate_headers(remaining=1, reset_epoch=_RESET)
    del headers[missing]

    assert rate_limit_status(json_response({}, headers=headers)) is None


@pytest.mark.parametrize(
    ("remaining", "reset"),
    [("abc", "100"), ("1", "soon"), ("-1", "100"), ("1.5", "100"), ("1", "99999999999999999999")],
)
def test_invalid_values_are_permanent_errors(remaining: str, reset: str) -> None:
    headers = {"x-ratelimit-remaining": remaining, "x-ratelimit-reset": reset}

    with pytest.raises(PermanentError):
        rate_limit_status(json_response({}, headers=headers))


def test_reads_retry_after() -> None:
    assert retry_after_seconds(json_response({}, headers={"retry-after": "30"})) == 30.0


def test_retry_after_absent_is_none() -> None:
    assert retry_after_seconds(json_response({})) is None


@pytest.mark.parametrize("value", ["soon", "-5", "nan", "inf"])
def test_invalid_retry_after_is_permanent_error(value: str) -> None:
    with pytest.raises(PermanentError):
        retry_after_seconds(json_response({}, headers={"retry-after": value}))


def test_403_with_exhausted_budget_is_rate_limited() -> None:
    response = json_response({}, status=403, headers=rate_headers(0, _RESET))

    assert is_rate_limited(response)


def test_429_with_exhausted_budget_is_rate_limited() -> None:
    assert is_rate_limited(json_response({}, status=429, headers=rate_headers(0, _RESET)))


def test_403_with_remaining_budget_is_not_rate_limited() -> None:
    response = json_response({}, status=403, headers=rate_headers(10, _RESET))

    assert not is_rate_limited(response)


def test_403_without_rate_headers_is_not_rate_limited() -> None:
    assert not is_rate_limited(json_response({}, status=403))


def test_secondary_rate_limit_with_retry_after_is_rate_limited() -> None:
    response = json_response(
        {}, status=403, headers={**rate_headers(10, _RESET), "retry-after": "60"}
    )

    assert is_rate_limited(response)


def test_200_with_rate_limited_error_and_exhausted_budget_is_rate_limited() -> None:
    body = {"errors": [{"type": "RATE_LIMITED", "message": "slow down"}]}

    assert is_rate_limited(json_response(body, headers=rate_headers(0, _RESET)))


def test_200_with_rate_limited_error_but_remaining_budget_is_not_rate_limited() -> None:
    body = {"errors": [{"type": "RATE_LIMITED"}]}

    assert not is_rate_limited(json_response(body, headers=rate_headers(5, _RESET)))


def test_reads_limit_header_when_present() -> None:
    headers = {**rate_headers(5, _RESET), "x-ratelimit-limit": "30"}

    status = rate_limit_status(json_response({}, headers=headers))

    assert status is not None
    assert status.limit == 30


def test_limit_is_none_when_header_is_absent() -> None:
    status = rate_limit_status(json_response({}, headers=rate_headers(5, _RESET)))

    assert status is not None
    assert status.limit is None


@pytest.mark.parametrize("value", ["many", "-1", "1.5"])
def test_invalid_limit_header_is_permanent_error(value: str) -> None:
    headers = {**rate_headers(5, _RESET), "x-ratelimit-limit": value}

    with pytest.raises(PermanentError):
        rate_limit_status(json_response({}, headers=headers))


@pytest.mark.parametrize("status", [403, 429])
@pytest.mark.parametrize(
    "message",
    [
        "You have exceeded a secondary rate limit. Please wait.",
        "You have triggered an abuse detection mechanism; SECONDARY RATE LIMIT",
    ],
)
def test_secondary_rate_limit_message_is_detected_without_retry_after(
    status: int, message: str
) -> None:
    response = json_response(
        {"message": message}, status=status, headers=rate_headers(4000, _RESET)
    )

    assert is_secondary_rate_limit(response)
    assert is_rate_limited(response)


def test_other_403_messages_are_not_secondary_rate_limits() -> None:
    response = json_response({"message": "Resource not accessible"}, status=403)

    assert not is_secondary_rate_limit(response)
    assert not is_rate_limited(response)


def test_secondary_message_on_other_statuses_is_ignored() -> None:
    assert not is_secondary_rate_limit(json_response({"message": "secondary rate limit"}))


def test_secondary_detection_tolerates_non_json_and_non_string_messages() -> None:
    assert not is_secondary_rate_limit(HttpResponse(403, {}, b"<html>"))
    assert not is_secondary_rate_limit(json_response({"message": 5}, status=403))


def test_rate_limited_graphql_error_is_detected_by_parsed_type() -> None:
    body = {"errors": [{"type": "NOT_FOUND"}, {"type": "RATE_LIMITED"}]}

    assert is_rate_limited(json_response(body, headers=rate_headers(0, _RESET)))


def test_rate_limited_text_in_a_message_is_not_a_rate_limit() -> None:
    body = {"errors": [{"type": "NOT_FOUND", "message": '"RATE_LIMITED" mentioned here'}]}

    assert not is_rate_limited(json_response(body, headers=rate_headers(0, _RESET)))


@pytest.mark.parametrize("errors", ["RATE_LIMITED", ["RATE_LIMITED"], [None]])
def test_malformed_errors_field_is_not_a_rate_limit(errors: object) -> None:
    assert not is_rate_limited(json_response({"errors": errors}, headers=rate_headers(0, _RESET)))


def test_normal_200_is_not_rate_limited() -> None:
    assert not is_rate_limited(json_response({"data": {}}, headers=rate_headers(0, _RESET)))


def test_non_json_200_body_is_not_rate_limited() -> None:
    response = HttpResponse(200, rate_headers(0, _RESET), b"<html>")

    assert not is_rate_limited(response)
