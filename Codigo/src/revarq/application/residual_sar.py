"""SAR residual (protocolo 6.4): o SAR sem o efeito do tamanho, dos módulos e do tipo do PR."""

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.ports.regression_residuals import RegressionResiduals

__all__ = ["with_residual_sar"]

_MIN_PRS_PER_REPOSITORY = 2


def with_residual_sar(
    rows: Sequence[PullRequestSarRecord], regression: RegressionResiduals
) -> tuple[PullRequestSarRecord, ...]:
    """Preenche ``sar_residual`` em cada linha, mantendo a ordem de entrada.

    O resíduo é o do OLS do SAR principal sobre ``log1p(linhas)``, ``log1p(arquivos)``, o número
    de módulos tocados, o tipo do PR e o repositório (efeito fixo; a categoria de referência de
    cada fator fica por conta da porta, que lida com a colinearidade). Repositório com um só PR
    da população não tem variação interna: o efeito fixo o ajustaria por inteiro, então ele fica
    fora do ajuste e com ``sar_residual`` vazio (e não com um zero que pareceria uma medida).
    """
    sizes = Counter(row.repo_id for row in rows)
    fitted = [row for row in rows if sizes[row.repo_id] >= _MIN_PRS_PER_REPOSITORY]
    if not fitted:
        return tuple(rows)
    residuals = regression.residuals(
        [row.review_activity_score for row in fitted],
        [
            [math.log1p(row.changed_lines) for row in fitted],
            [math.log1p(row.changed_files) for row in fitted],
            [float(row.touched_module_count) for row in fitted],
        ],
        [[row.pr_type.value for row in fitted], [row.repo_id.value for row in fitted]],
    )
    by_key = {
        (row.repo_id, row.pr_id): residual for row, residual in zip(fitted, residuals, strict=True)
    }
    return tuple(replace(row, sar_residual=by_key.get((row.repo_id, row.pr_id))) for row in rows)
