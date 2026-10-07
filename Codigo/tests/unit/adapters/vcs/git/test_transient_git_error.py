import pytest

from revarq.adapters.vcs.git.transient_git_error import is_transient_git_error

_RESET = (
    "git exited with 128: kex_exchange_identification: read: Connection reset by peer\n"
    "fatal: could not fetch abc from promisor remote"
)


@pytest.mark.parametrize(
    "message",
    [
        _RESET,
        "git exited with 128: fatal: early EOF",
        "git exited with 128: error: RPC failed; curl 56 GnuTLS recv error",
        "git exited with 128: ssh: connect to host github.com port 22: Connection timed out",
        "git exited with 128: fatal: the remote end hung up unexpectedly",
        "git exited with 128: fatal: Could not read from remote repository.",
        "git exited with 128: error: The requested URL returned error: 503",
        "git exited with 128: error: The requested URL returned error: 429",
        "git exited with 128: error: The requested URL returned error: 502",
        "GIT EXITED WITH 128: CONNECTION RESET BY PEER",
    ],
)
def test_transient_network_failures_are_recognised(message: str) -> None:
    assert is_transient_git_error(message)


@pytest.mark.parametrize(
    "message",
    [
        "git exited with 128: fatal: repository 'https://github.com/a/b.git/' not found",
        "git exited with 128: remote: Repository not found.",
        "git exited with 128: fatal: Authentication failed for 'https://github.com/a/b.git/'",
        "git exited with 128: git@github.com: Permission denied (publickey).\n"
        "fatal: Could not read from remote repository.",
        "git exited with 128: fatal: remote error: upload-pack: not our ref " + "a" * 40,
        "git exited with 128: fatal: invalid object name 'zzz'",
        "git exited with 128: error: The requested URL returned error: 404",
        "git exited with 1: something unrelated",
        "git timed out after 30.0s",
        "",
    ],
)
def test_permanent_failures_are_not_transient(message: str) -> None:
    assert not is_transient_git_error(message)
