from revarq.ports.run_logger import RunLogger


class _ListLogger:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def info(self, message: str) -> None:
        self.lines.append(message)

    def warning(self, message: str) -> None:
        self.lines.append(message)

    def failure(self, unit: str, reason: str) -> None:
        self.lines.append(f"{unit}: {reason}")


def test_structural_implementation_satisfies_port() -> None:
    logger: RunLogger = _ListLogger()

    logger.info("seed 42")
    logger.failure("psf__requests", "HTTP 404")
