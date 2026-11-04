from typing import cast

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.v13_common import Confirmatory
from revarq.application.analysis.v13_rq3 import _guard_ok
from revarq.application.analysis.v13_run import _row


def _c1(*, guard_ok: bool) -> Confirmatory:
    return Confirmatory(
        "RQ3", "C1", "log_razao_de_chances_por_dp", "ok", 0.9, 0.7, 1.1, 0.001,
        (-0.2, 0.2), 100, 20, None, (5,) * 20, True, 0.0, 0.95, guard_ok,
    )  # fmt: skip


def test_guard_reads_the_first_row_of_the_prevalence_table() -> None:
    assert _guard_ok([["churn_entre>0", 10, 5, 0.5, 12.0, "ok"]])
    assert not _guard_ok([["churn_entre>0", 10, 9, 0.95, 12.0, "fora_da_faixa"]])
    assert not _guard_ok([])


def test_a_failed_guard_forces_the_inconclusive_label() -> None:
    context = cast(AnalysisContext, None)  # o caminho da guarda não consulta o contexto

    row = _row(context, _c1(guard_ok=False), 0.002)

    assert row[10] == "inconclusiva"
