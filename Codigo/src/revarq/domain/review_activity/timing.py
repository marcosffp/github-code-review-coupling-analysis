"""``tempo_merge_h``: tempo entre a criação e o merge do PR."""

from datetime import UTC

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request import PullRequest

__all__ = ["merge_time_hours"]

_SECONDS_PER_HOUR = 3600


def merge_time_hours(pr: PullRequest) -> float:
    """Horas reais entre criação e merge; as datas vão para UTC antes da subtração.

    O Python ignora o deslocamento ao subtrair datas que compartilham o mesmo ``tzinfo``,
    o que erraria o resultado em mudanças de horário de verão.
    """
    if pr.merged_at is None:
        raise ContractViolation(f"PR {pr.number} is not merged")
    elapsed = pr.merged_at.astimezone(UTC) - pr.created_at.astimezone(UTC)
    return elapsed.total_seconds() / _SECONDS_PER_HOUR
