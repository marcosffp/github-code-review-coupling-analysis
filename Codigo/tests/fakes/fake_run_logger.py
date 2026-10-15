"""Logger em memória para testes."""

__all__ = ["FakeRunLogger"]


class FakeRunLogger:
    def __init__(self) -> None:
        self.infos: list[str] = []
        self.warnings: list[str] = []
        self.failures: list[tuple[str, str]] = []

    def info(self, message: str) -> None:
        self.infos.append(message)

    def warning(self, message: str) -> None:
        self.warnings.append(message)

    def failure(self, unit: str, reason: str) -> None:
        self.failures.append((unit, reason))
