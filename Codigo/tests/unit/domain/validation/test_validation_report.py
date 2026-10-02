from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.validation_report import ValidationReport, validate
from revarq.domain.validation.violation import Violation


class _StubRule:
    def __init__(self, code: str, violations: list[Violation]) -> None:
        self.code = code
        self._violations = violations

    def check(self, dataset: ContractDataset) -> list[Violation]:
        return list(self._violations)


def _dataset() -> ContractDataset:
    return ContractDataset((), (), (), (), (), ())


def test_no_violations_passes_and_renders_ok() -> None:
    report = validate(_dataset(), [_StubRule("a", [])])

    assert report.passed is True
    assert report.render() == "OK"


def test_no_rules_passes() -> None:
    assert validate(_dataset(), []).passed is True


def test_violations_are_joined_in_rule_order() -> None:
    first = Violation("a", "f1.csv", "k1", "m1")
    second = Violation("b", "f2.csv", "k2", "m2")
    third = Violation("b", "f2.csv", "k3", "m3")

    report = validate(_dataset(), [_StubRule("a", [first]), _StubRule("b", [second, third])])

    assert report.violations == (first, second, third)
    assert report.passed is False


def test_all_rules_run_even_when_an_earlier_one_fails() -> None:
    rules = [_StubRule("a", [Violation("a", "f", "k", "m")]), _StubRule("b", [])]

    assert len(validate(_dataset(), rules).violations) == 1


def test_render_has_one_line_per_violation() -> None:
    report = ValidationReport(
        (Violation("a", "f1.csv", "k1", "m1"), Violation("b", "f2.csv", "k2", "m2"))
    )

    assert report.render() == "[a] f1.csv k1: m1\n[b] f2.csv k2: m2"
