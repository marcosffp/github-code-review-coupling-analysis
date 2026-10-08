import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.qc.json_run_metadata_store import JsonRunMetadataStore
from revarq.domain.errors import ContractViolation
from revarq.domain.models.run_metadata import (
    FailedUnit,
    HttpActivity,
    RunEnvironment,
    RunMetadata,
    StageRun,
)

_WHEN = datetime(2026, 3, 4, 5, 6, 7, tzinfo=UTC)
_TOOLS = {"python": "3.12.1", "node": "v20.1.0", "grimp": "3.5"}


def _metadata(
    stage: str = "collect-pull-requests",
    http: HttpActivity | None = None,
    failed: tuple[FailedUnit, ...] = (),
    code_hash: str = "a" * 40,
) -> RunMetadata:
    return RunMetadata(
        RunEnvironment(code_hash, _TOOLS),
        seed=42,
        token_env="GITHUB_TOKENS",
        stage_run=StageRun(stage, _WHEN, http, failed),
    )


def _read(path: Path) -> dict[str, object]:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def test_the_file_has_the_documented_fields(tmp_path: Path) -> None:
    path = tmp_path / "logs" / "metadados_P1.json"
    http = HttpActivity(
        requests=10,
        network_requests=4,
        retry_waits=1,
        rate_limit_waits=2,
        rate_limit_wait_seconds=7.5,
    )
    failed = (FailedUnit("acme__widgets", "boom"), FailedUnit("acme__gadgets", None))

    JsonRunMetadataStore(path).record(_metadata(http=http, failed=failed))

    assert _read(path) == {
        "data_da_coleta": "2026-03-04T05:06:07Z",
        "codigo_hash": "a" * 40,
        "ferramentas": _TOOLS,
        "semente": 42,
        "variavel_do_token": "GITHUB_TOKENS",
        "etapas": {
            "collect-pull-requests": {
                "executada_em": "2026-03-04T05:06:07Z",
                "requisicoes": 10,
                "requisicoes_na_rede": 4,
                "acertos_de_cache": 6,
                "esperas_por_retry": 1,
                "esperas_por_rate_limit": 2,
                "segundos_de_espera_por_rate_limit": 7.5,
                "unidades_com_falha": [
                    {"unidade": "acme__widgets", "motivo": "boom"},
                    {"unidade": "acme__gadgets", "motivo": None},
                ],
            }
        },
    }


def test_a_stage_that_did_not_use_github_records_null_counts(tmp_path: Path) -> None:
    path = tmp_path / "m.json"

    JsonRunMetadataStore(path).record(_metadata(stage="validate"))

    stage = _read(path)["etapas"]
    assert isinstance(stage, dict)
    assert stage["validate"]["requisicoes"] is None
    assert stage["validate"]["unidades_com_falha"] == []


def test_each_stage_keeps_its_own_entry_and_a_rerun_replaces_only_its_own(tmp_path: Path) -> None:
    path = tmp_path / "m.json"
    store = JsonRunMetadataStore(path)
    store.record(_metadata(stage="collect-releases"))
    store.record(_metadata(stage="collect-pull-requests"))

    store.record(_metadata(stage="collect-releases", failed=(FailedUnit("a__b", "x"),)))

    stages = _read(path)["etapas"]
    assert isinstance(stages, dict)
    assert list(stages) == ["collect-pull-requests", "collect-releases"]
    assert stages["collect-releases"]["unidades_com_falha"] == [{"unidade": "a__b", "motivo": "x"}]
    assert stages["collect-pull-requests"]["unidades_com_falha"] == []


def test_the_run_wide_fields_follow_the_latest_execution(tmp_path: Path) -> None:
    path = tmp_path / "m.json"
    store = JsonRunMetadataStore(path)
    store.record(_metadata(code_hash="1" * 40))

    store.record(_metadata(code_hash="2" * 40))

    assert _read(path)["codigo_hash"] == "2" * 40


def test_the_file_is_deterministic_and_leaves_no_temporary(tmp_path: Path) -> None:
    path = tmp_path / "logs" / "m.json"
    store = JsonRunMetadataStore(path)
    store.record(_metadata())
    first = path.read_bytes()

    store.record(_metadata())

    assert path.read_bytes() == first
    assert first.endswith(b"\n")
    assert [item.name for item in path.parent.iterdir()] == ["m.json"]


def test_an_unreadable_existing_file_is_a_contract_violation(tmp_path: Path) -> None:
    path = tmp_path / "m.json"
    path.write_text("not json", encoding="utf-8")

    with pytest.raises(ContractViolation, match="unreadable run metadata"):
        JsonRunMetadataStore(path).record(_metadata())
