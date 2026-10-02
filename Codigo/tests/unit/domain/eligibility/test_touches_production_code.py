from revarq.domain.eligibility.touches_production_code import TouchesProductionCode
from revarq.domain.rules.python_production_files import PythonProductionFiles
from tests.fakes.builders import changed_file, pull_request

_RULE = TouchesProductionCode(PythonProductionFiles())


def test_reason() -> None:
    assert _RULE.reason == "no_production_code"


def test_accepts_when_a_production_file_changed() -> None:
    pr = pull_request(files=[changed_file("README.md"), changed_file("src/core/a.py")])

    assert _RULE.accepts(pr)


def test_rejects_when_only_tests_changed() -> None:
    assert not _RULE.accepts(pull_request(files=[changed_file("tests/test_a.py")]))


def test_rejects_when_only_docs_changed() -> None:
    assert not _RULE.accepts(pull_request(files=[changed_file("docs/index.md")]))


def test_rejects_pull_request_without_files() -> None:
    assert not _RULE.accepts(pull_request(files=[]))
