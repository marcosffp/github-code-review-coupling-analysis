"""``Container.record_run_metadata``: o arquivo de metadados nunca leva o valor do token."""

import json
from pathlib import Path

import httpx

from revarq.application.unit_of_work import RunSummary
from revarq.domain.models.member import Member
from revarq.domain.models.run_metadata import RunEnvironment
from revarq.factories.container import Container, ContainerOverrides
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.fake_clock import FakeClock

_TOKEN = "ghp_NEVER_WRITE_THIS_TOKEN_VALUE_0123456789"
_SECOND_TOKEN = "ghp_ANOTHER_SECRET_TOKEN_VALUE_ABCDEFGHIJ"


class _Probe:
    def probe(self) -> RunEnvironment:
        return RunEnvironment("a" * 40, {"python": "3.12.0"})


def _container(tmp_path: Path) -> Container:
    config = build_app_config(tmp_path, Member.P3)
    environ = {config.github.tokens_env: f"{_TOKEN},{_SECOND_TOKEN}"}
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200, json={"data": {"viewer": {"databaseId": 7, "login": "ana"}}}
        )
    )
    overrides = ContainerOverrides(clock=FakeClock(), transport=transport, environment=_Probe())
    return Container(config, environ, overrides)


def test_the_metadata_never_contains_a_token_value_even_when_the_tokens_were_read(
    tmp_path: Path,
) -> None:
    with _container(tmp_path) as container:
        container.github  # noqa: B018 - lê os tokens do ambiente e abre o cliente HTTP
        summary = RunSummary(("a",), (), ("acme__widgets",))

        container.record_run_metadata("collect-releases", summary)

    path = tmp_path / "data" / "logs" / "metadados_P3.json"
    text = path.read_text(encoding="utf-8")
    assert _TOKEN not in text
    assert _SECOND_TOKEN not in text
    document = json.loads(text)
    assert document["variavel_do_token"] == "GITHUB_TOKENS"
    stage = document["etapas"]["collect-releases"]
    assert stage["requisicoes"] == 0
    # sem registro de falha no checkpoint, o motivo fica vazio
    assert stage["unidades_com_falha"] == [{"unidade": "acme__widgets", "motivo": None}]


def test_a_stage_that_never_opened_github_records_null_http_counts(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        container.record_run_metadata("validate", RunSummary(("validate",), (), ()))

    document = json.loads((tmp_path / "data" / "logs" / "metadados_P3.json").read_text("utf-8"))
    assert document["etapas"]["validate"]["requisicoes"] is None
    assert document["codigo_hash"] == "a" * 40
