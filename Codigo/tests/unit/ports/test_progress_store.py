from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.progress_store import ProgressStore


class _DictProgress:
    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], ProgressStatus] = {}

    def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
        return self.entries.get((stage, unit))

    def mark(
        self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
    ) -> None:
        self.entries[(stage, unit)] = status


def test_structural_implementation_satisfies_port() -> None:
    progress: ProgressStore = _DictProgress()

    progress.mark("collect-prs", "psf__requests", ProgressStatus.OK)

    assert progress.status_of("collect-prs", "psf__requests") is ProgressStatus.OK
