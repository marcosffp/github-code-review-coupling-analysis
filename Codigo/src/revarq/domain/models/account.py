"""Autor de PR, review ou comentário, como vem do GitHub."""

from dataclasses import dataclass

from revarq.domain.models.invariants import require_non_blank

__all__ = ["Account"]


@dataclass(frozen=True, slots=True)
class Account:
    login: str
    is_bot_type: bool = False

    def __post_init__(self) -> None:
        require_non_blank(self.login, "login")
