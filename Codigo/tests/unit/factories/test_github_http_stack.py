from pathlib import Path

import httpx
import pytest

from revarq.adapters.github.http.http_types import HttpRequest
from revarq.domain.errors import ConfigurationError
from revarq.factories.github_http_stack import build_http_client, read_tokens
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.github_config_builders import build_github_config

_VARIABLE = "GITHUB_TOKENS"
_URL = "https://api.github.com/graphql"


def test_reads_a_single_token() -> None:
    assert read_tokens({_VARIABLE: "abc"}, _VARIABLE) == ("abc",)


def test_reads_several_tokens() -> None:
    assert read_tokens({_VARIABLE: "a,b,c"}, _VARIABLE) == ("a", "b", "c")


def test_strips_spaces_and_drops_empty_items() -> None:
    assert read_tokens({_VARIABLE: " a , ,b,, "}, _VARIABLE) == ("a", "b")


def test_absent_variable_is_a_configuration_error() -> None:
    with pytest.raises(ConfigurationError, match="set GITHUB_TOKENS with one or more"):
        read_tokens({}, _VARIABLE)


def test_repeated_token_is_a_configuration_error_without_the_value() -> None:
    with pytest.raises(ConfigurationError) as raised:
        read_tokens({_VARIABLE: "tok-secret, b ,tok-secret"}, _VARIABLE)

    assert str(raised.value) == "GITHUB_TOKENS lists the same token more than once"
    assert "tok-secret" not in str(raised.value)


@pytest.mark.parametrize("value", ["", "   ", " , ,"])
def test_empty_variable_is_a_configuration_error(value: str) -> None:
    with pytest.raises(ConfigurationError, match="set GITHUB_TOKENS with one or more"):
        read_tokens({_VARIABLE: value}, _VARIABLE)


def _post() -> HttpRequest:
    return HttpRequest(method="POST", url=_URL, scope="owner__repo", json_body={"query": "{a}"})


def test_stack_authenticates_archives_and_caches(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": {"ok": True}})

    clock = FakeClock()
    client = build_http_client(
        build_github_config(),
        ("secret-token",),
        tmp_path,
        clock,
        FakeSleeper(clock),
        transport=httpx.MockTransport(handler),
    )

    first = client.send(_post())
    second = client.send(_post())

    assert first.status == second.status == 200
    assert second.json() == {"data": {"ok": True}}
    assert len(seen) == 1
    assert seen[0].headers["authorization"] == "Bearer secret-token"
    archived = list((tmp_path / "owner__repo").glob("*.json"))
    assert len(archived) == 1
    assert "secret-token" not in archived[0].read_text(encoding="utf-8")
