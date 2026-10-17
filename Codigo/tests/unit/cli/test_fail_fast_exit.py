import pytest

from revarq.cli import common
from revarq.cli.common import EXIT_FAIL_FAST, EXIT_FAILURE, parse_options, run_parsed
from revarq.domain.errors import FailFastAbort, PermanentError


@pytest.mark.parametrize(
    ("error", "code"),
    [(FailFastAbort("same defect"), EXIT_FAIL_FAST), (PermanentError("other"), EXIT_FAILURE)],
)
def test_fail_fast_has_its_own_exit_code(
    monkeypatch: pytest.MonkeyPatch, error: Exception, code: int
) -> None:
    def boom(*_args: object, **_kwargs: object) -> int:
        raise error

    monkeypatch.setattr(common, "_run", boom)
    args = parse_options([], "test")

    assert run_parsed(args, lambda _c: None, "stage") == code  # type: ignore[arg-type,return-value]
