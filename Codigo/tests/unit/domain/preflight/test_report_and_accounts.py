from revarq.domain.models.member import Member
from revarq.domain.preflight.accounts import TokenIdentity, account_conflicts, shared_accounts
from revarq.domain.preflight.report import CheckResult, PreflightReport


def test_report_exit_code_and_render() -> None:
    ok = CheckResult("a", True, "fine")
    bad = CheckResult("b", False, "broken")

    assert PreflightReport((ok,)).exit_code == 0
    report = PreflightReport((ok, bad))
    assert report.exit_code == 2
    assert report.failures() == (bad,)
    assert "[FAIL] b: broken" in report.render()
    assert report.render().endswith("preflight FAILED (1)")


def test_shared_accounts_and_conflicts() -> None:
    mine = TokenIdentity("t1", "1", "ana")
    twin = TokenIdentity("t2", "1", "ana")
    other = TokenIdentity("t3", "2", "bia")

    assert shared_accounts([mine, twin, other]) == {"1": ("t1", "t2")}
    assert account_conflicts([mine, other], {"2": Member.P2}, Member.P1) == [
        "account 2 (bia) belongs to P2"
    ]
    assert account_conflicts([mine], {"1": Member.P1}, Member.P1) == []
