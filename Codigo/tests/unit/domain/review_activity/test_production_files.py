from revarq.domain.review_activity.production_files import count_production_files
from revarq.domain.rules.python_production_files import PythonProductionFiles
from tests.fakes.builders import changed_file, pull_request


def test_counts_only_production_files() -> None:
    pr = pull_request(
        files=[
            changed_file("src/a.py"),
            changed_file("src/b.py"),
            changed_file("tests/test_a.py"),
            changed_file("docs/guide.md"),
        ]
    )

    assert count_production_files(pr, PythonProductionFiles()) == 2


def test_pull_request_without_production_files_gives_zero() -> None:
    pr = pull_request(files=[changed_file("tests/test_a.py")])

    assert count_production_files(pr, PythonProductionFiles()) == 0
