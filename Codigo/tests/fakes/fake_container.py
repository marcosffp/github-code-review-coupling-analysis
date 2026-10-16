"""Container falso para os testes dos comandos: devolve uma etapa falsa e registra o pedido."""

import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from types import SimpleNamespace, TracebackType
from typing import Any, Final, Self

import pytest

from revarq.adapters.github.http.http_metrics import HttpMetricsSnapshot
from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary

__all__ = ["FakeContainer", "FakeStage", "install_fake_container"]

_STAGE_METHODS: Final = frozenset(
    {
        "select_repositories",
        "collect_releases",
        "collect_snapshots",
        "check_repository",
        "collect_pull_requests",
        "define_modules",
        "extract_pr_edges",
        "aggregate_module_windows",
        "validate_diff_local",
        "extract_edges",
        "extract_snapshot_edges",
        "aggregate_coupling",
        "compute_delta",
        "validate_data",
        "consolidate",
        "compute_metrics",
        "analyze",
        "export_csv",
    }
)


class FakeStage:
    """Registra as chamadas a ``run`` e devolve ``result`` ou levanta ``error``."""

    def __init__(self, result: Any = None, error: Exception | None = None) -> None:
        self.result = RunSummary(("unit",), (), ()) if result is None else result
        self.error = error
        self.calls: list[tuple[Any, ...]] = []

    def run(self, *args: Any) -> Any:
        self.calls.append(args)
        if self.error is not None:
            raise self.error
        return self.result

    @property
    def options(self) -> StageOptions:
        options = self.calls[-1][0]
        assert isinstance(options, StageOptions)
        return options


class FakeContainer:
    def __init__(
        self,
        stage: FakeStage,
        reasons: Mapping[str, str] | None = None,
        *,
        config: object = None,
        metrics: HttpMetricsSnapshot | None = None,
    ) -> None:
        self.config = config
        self.stage = stage
        self.reasons = dict(reasons or {})
        self.requested: list[str] = []
        self.reasons_asked_for: list[str] = []
        self.closed = False
        self.metrics = metrics
        self.recorded: list[tuple[str, RunSummary]] = []
        self.automatic_jobs = 5

    def auto_jobs(self) -> int:
        return self.automatic_jobs

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.closed = True

    def http_metrics(self) -> HttpMetricsSnapshot | None:
        return self.metrics

    def record_run_metadata(self, stage: str, summary: RunSummary) -> None:
        self.recorded.append((stage, summary))

    def failure_reasons(self, stage: str) -> dict[str, str]:
        self.reasons_asked_for.append(stage)
        return self.reasons

    def __getattr__(self, name: str) -> Callable[[], FakeStage]:
        if name not in _STAGE_METHODS:
            raise AttributeError(name)

        def request() -> FakeStage:
            self.requested.append(name)
            return self.stage

        return request


def install_fake_container(  # noqa: PLR0913 - opções só por nome, todas opcionais
    monkeypatch: pytest.MonkeyPatch,
    stage: FakeStage,
    reasons: Mapping[str, str] | None = None,
    *,
    config_error: Exception | None = None,
    jobs: int = 1,
    metrics: HttpMetricsSnapshot | None = None,
    data_dir: Path | None = None,
) -> FakeContainer:
    """Troca ``load_config`` e ``Container`` de ``revarq.cli.common`` pelos falsos.

    ``jobs`` é o valor de ``[run] jobs`` que a configuração falsa devolve e ``data_dir``, a pasta
    de dados (a trava das etapas da coleta usa uma pasta temporária nova se faltar).
    """
    container = FakeContainer(stage, reasons, metrics=metrics)
    folder = data_dir if data_dir is not None else Path(tempfile.mkdtemp(prefix="revarq-fake-"))

    def load(path: Path) -> SimpleNamespace:
        if config_error is not None:
            raise config_error
        return SimpleNamespace(path=path, run=SimpleNamespace(jobs=jobs, data_dir=folder))

    monkeypatch.setattr("revarq.cli.common.load_config", load)
    monkeypatch.setattr("revarq.cli.common.Container", lambda _config: container)
    return container
