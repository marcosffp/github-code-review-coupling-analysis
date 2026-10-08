import pytest

from revarq.domain.errors import ContractViolation
from tests.fakes.pr_edge_builders import (
    failed_pr_edge_row,
    pr_edge_row,
    pr_edge_rows_without_production,
)


def test_the_three_row_shapes_are_valid() -> None:
    assert pr_edge_row().churn_total == 3
    assert failed_pr_edge_row().churn_total is None
    assert pr_edge_rows_without_production().churn_total == 0


def test_an_ok_row_needs_every_response() -> None:
    with pytest.raises(ContractViolation, match="every response"):
        pr_edge_row(churn_total=None)
    with pytest.raises(ContractViolation, match="every response"):
        pr_edge_row(boundary_delta_per_file=None)


def test_an_ok_row_has_no_reason_and_needs_production_files_and_the_module_mark() -> None:
    with pytest.raises(ContractViolation, match="no reason"):
        pr_edge_row(reason="x")
    with pytest.raises(ContractViolation, match="production files"):
        pr_edge_row(production_files=0)
    with pytest.raises(ContractViolation, match="module mark"):
        pr_edge_row(creates_or_removes_module=None)


def test_a_failed_row_needs_a_reason_and_no_responses() -> None:
    with pytest.raises(ContractViolation, match="needs a reason"):
        failed_pr_edge_row(reason=None)
    with pytest.raises(ContractViolation, match="non-blank"):
        failed_pr_edge_row(reason=" ")
    with pytest.raises(ContractViolation, match="no responses"):
        failed_pr_edge_row(churn_total=0)


def test_a_row_without_production_files_has_zero_responses_and_no_per_file_values() -> None:
    with pytest.raises(ContractViolation, match="no reason"):
        pr_edge_rows_without_production(reason="x")
    with pytest.raises(ContractViolation, match="no reason"):
        pr_edge_rows_without_production(production_files=1)
    with pytest.raises(ContractViolation, match="zero responses"):
        pr_edge_rows_without_production(churn_total=1)
    with pytest.raises(ContractViolation, match="zero responses"):
        pr_edge_rows_without_production(churn_total_per_file=0.0)


def test_counts_must_not_be_negative_except_the_signed_delta() -> None:
    assert pr_edge_row(boundary_delta=-2, churn_between=2).boundary_delta == -2
    with pytest.raises(ContractViolation, match="non-negative"):
        pr_edge_row(churn_between=-1)
