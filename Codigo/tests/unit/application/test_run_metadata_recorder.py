from revarq.application.run_metadata_recorder import RunMetadataRecorder
from revarq.application.unit_of_work import RunSummary
from revarq.domain.models.run_metadata import (
    FailedUnit,
    HttpActivity,
    RunEnvironment,
    RunMetadata,
)
from tests.fakes.fake_clock import FakeClock


class _Store:
    def __init__(self) -> None:
        self.recorded: list[RunMetadata] = []

    def record(self, metadata: RunMetadata) -> None:
        self.recorded.append(metadata)


class _Probe:
    def __init__(self) -> None:
        self.calls = 0

    def probe(self) -> RunEnvironment:
        self.calls += 1
        return RunEnvironment("f" * 40, {"python": "3.12.0"})


def _recorder(store: _Store, probe: _Probe | None = None) -> RunMetadataRecorder:
    return RunMetadataRecorder(store, FakeClock(), probe or _Probe(), seed=42, token_env="TOK")


def test_records_the_environment_seed_clock_and_the_token_variable_name() -> None:
    store = _Store()
    clock = FakeClock()

    RunMetadataRecorder(store, clock, _Probe(), seed=7, token_env="MY_TOKENS").record(
        "validate", RunSummary(("u",), (), ()), {}, None
    )

    (metadata,) = store.recorded
    assert metadata.environment.code_hash == "f" * 40
    assert (metadata.seed, metadata.token_env) == (7, "MY_TOKENS")
    assert metadata.stage_run.stage == "validate"
    assert metadata.stage_run.executed_at == clock.now()
    assert metadata.stage_run.http is None


def test_lists_the_failed_units_with_their_reasons() -> None:
    store = _Store()
    summary = RunSummary(("a",), ("b",), ("c", "d"))

    _recorder(store).record("collect-releases", summary, {"c": "boom"}, None)

    assert store.recorded[0].stage_run.failed_units == (
        FailedUnit("c", "boom"),
        FailedUnit("d", None),
    )


def test_passes_the_http_counts_through() -> None:
    store = _Store()
    http = HttpActivity(5, 2, 0, 1, 3.0)

    _recorder(store).record("collect-prs", RunSummary((), (), ()), {}, http)

    assert store.recorded[0].stage_run.http == http


def test_probes_the_environment_once_per_recorded_run() -> None:
    store = _Store()
    probe = _Probe()
    recorder = _recorder(store, probe)

    recorder.record("a", RunSummary((), (), ()), {}, None)
    recorder.record("b", RunSummary((), (), ()), {}, None)

    assert probe.calls == 2
