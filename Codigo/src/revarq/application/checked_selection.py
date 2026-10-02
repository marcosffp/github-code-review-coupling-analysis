"""Titulares checados que as etapas 4 a 7 processam."""

from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.ports.run_logger import RunLogger

__all__ = ["select_checked_starters"]


def select_checked_starters(
    roster: RepositoryRoster, options: StageOptions, logger: RunLogger
) -> tuple[RepositoryRecord, ...]:
    """Titulares checados escolhidos por ``options``, por ``repo_id``.

    Cada titular escolhido que a etapa 3 ainda não checou (``module_count`` vazio) fica de fora
    e é registrado em uma linha de ``logger.info``: sem checagem não há layout de módulos.
    """
    checked = roster.checked_starters()
    skipped = set(roster.starters()) - set(checked)
    for record in sorted(skipped, key=lambda item: item.repo_id.value):
        if options.selects(record.repo_id):
            logger.info(f"{record.repo_id}: skipped, not checked yet (run revarq-check-repo)")
    return tuple(record for record in checked if options.selects(record.repo_id))
